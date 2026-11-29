"""Build matched historical quote comparisons from permissioned public archives."""
import argparse
import csv
import hashlib
import io
import json
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path, PurePosixPath

sys.dont_write_bytecode = True

import numpy as np

from archive_prices import FIRST_ARCHIVE, price_members
from metrics import PROTOCOL, SCOPES, START, WINDOW, change_pct, day, read_csv, write_csv
from provenance import sha256
from weekly_archives import archive_paths, baseline_dates, study_dates


COMPARISON_START = day(PROTOCOL["comparison_start"])
COMPARISON_END = day(PROTOCOL["comparison_end"])


def membership(row, scope):
    if scope == "all": return True
    if scope == "without": return int(row["group_id"]) not in PROTOCOL["excluded_group_ids"]
    if scope.startswith("fixed"):
        return row["fixed_panel"] == "1" and (scope == "fixed" or row["segment"].lower() == scope[6:])
    if scope.isdigit(): return row["release_cohort"] == scope
    return row["segment"].lower() == scope


def archive_quotes(path, groups, keys, current):
    quotes = {}
    alternate = {}
    ambiguous = set()
    for name, content in price_members(path, groups):
        group = PurePosixPath(name.replace("\\","/")).parts[-2]
        raw = content.decode("utf-8-sig")
        rows = csv.DictReader(io.StringIO(raw)) if name.endswith(".csv") else json.loads(raw)["results"]
        for row in rows:
            k = int(row["productId"]), row["subTypeName"]
            mapped = keys.get(k)
            val = row.get("marketPrice")
            if mapped is None or val in (None,"","null"):
                continue
            price = float(val)
            if not np.isfinite(price) or price <= 0:
                continue
            kidx, owned_group = mapped
            if owned_group == group:
                if kidx in quotes and quotes[kidx] != price:
                    raise ValueError(f"Duplicate inconsistent archive quote in {path.name}")
                quotes[kidx] = price
            elif not current:
                if kidx in alternate and alternate[kidx] != price:
                    ambiguous.add(kidx)
                alternate[kidx] = price
    unseen = {k: p for k,p in alternate.items() if k not in quotes and k not in ambiguous}
    return {**quotes, **unseen}, len(unseen), len(ambiguous - set(quotes))


def matrix(archives, catalog, scratch, fixed_fingerprint):
    dates = list(archives)
    keys = {(int(x["product_id"]),x["printing"]):(i,x["group_id"]) for i,x in enumerate(catalog)}
    groups = {g for i,g in keys.values()}
    fingerprints = [fixed_fingerprint, "price-matrix-v1"]
    for d,path in archives.items():
        fingerprint = path.with_suffix(path.suffix+".json") if path else None
        fingerprints.append([str(d),json.loads(fingerprint.read_text(encoding="utf-8"))["sha256"] if fingerprint else None])
    receipt = hashlib.sha256(json.dumps(fingerprints,separators=(",",":")).encode()).hexdigest()
    compressed = scratch / f"quote-matrix-{receipt}.npz"
    if compressed.exists():
        with np.load(compressed,allow_pickle=False) as cached:
            return cached["raw"],cached["migrated"],cached["ambiguous"],cached["sources"]
    raw = np.full((len(dates),len(catalog)),np.nan)
    shifted, conflict, source_ok = (np.zeros(len(dates),dtype=int) for _ in range(3))
    def work(entry):
        d,path=entry
        if path is None:
            return {},0,0
        return archive_quotes(path,groups,keys,d >= START)
    with ThreadPoolExecutor(max_workers=4) as workers:
        for i,(quotes,moved,ambiguous) in enumerate(workers.map(work,archives.items())):
            if quotes:
                raw[i,list(quotes)] = list(quotes.values())
            shifted[i],conflict[i],source_ok[i] = moved,ambiguous,int(bool(quotes))
            if (i+1)%25==0 or i+1==len(dates):
                print(f"Parsed {i+1}/{len(dates)} archive dates",flush=True)
    scratch.mkdir(parents=True,exist_ok=True)
    tmp = compressed.with_suffix(".tmp")
    with tmp.open("wb") as dest:
        np.savez_compressed(dest,raw=raw,migrated=shifted,ambiguous=conflict,sources=source_ok)
    tmp.replace(compressed)
    return raw,shifted,conflict,source_ok


def eligibility(raw, dates, catalog):
    allowed = raw.copy()
    release = [day(x["catalog_release_or_proxy"]) for x in catalog]
    eligible = [day(x["price_eligible_from"]) for x in catalog]
    for i,d in enumerate(dates):
        dates_for_cut = release if d < START else eligible
        allowed[i,[d < e for e in dates_for_cut]] = np.nan
    return allowed


def workbook_checks(path, dates, catalog, quotes):
    if path is None:
        return None, []
    from openpyxl import load_workbook
    initial = sha256(path)
    recent = study_dates()
    dates_to_indices = {d:i for i,d in enumerate(dates)}
    known = {(int(r["product_id"]),r["printing"]):i for i,r in enumerate(catalog)}
    expected = np.full((len(recent),len(known)),np.nan)
    book=load_workbook(path,read_only=True,data_only=True,keep_links=False)
    try:
        rows=iter(book["SKU price history"].values)
        header=next(rows)
        cols=[header.index(str(d)) for d in recent]
        for row in rows:
            j=known.get((row[0],row[5]))
            if j is not None:
                expected[:,j]=np.array([row[c] if row[c] is not None else np.nan for c in cols])
    finally:
        book.close()
    if initial!=sha256(path):
        raise ValueError("Read-only workbook fingerprint changed during the historical comparison")
    results=[]
    for i,d in enumerate(recent):
        a,b=expected[i],quotes[dates_to_indices[d]]
        same=np.isfinite(a)&np.isfinite(b)
        results.append({
            "date":d,"workbook_printings":int(np.isfinite(a).sum()),"archive_printings":int(np.isfinite(b).sum()),
            "matched_printings":int(same.sum()),"different_matched_quotes":int((~np.isclose(a[same],b[same],rtol=0,atol=1e-8)).sum()),
            "workbook_matched_basket_usd":float(a[same].sum()),"archive_matched_basket_usd":float(b[same].sum()),
            "matched_basket_difference_pct":change_pct(float(a[same].sum()),float(b[same].sum())),
        })
    return expected, results


def links(data):
    levels = np.full(len(data),np.nan)
    segments = np.zeros(len(data),dtype=int)
    matches = np.zeros(len(data),dtype=int)
    previous, value, segment = None, 100.0, 0
    for i,row in enumerate(data):
        active=np.isfinite(row)
        if not active.any():
            continue
        if previous is not None:
            overlap=active & np.isfinite(data[previous])
            matches[i]=int(overlap.sum())
            if overlap.any():
                value *= float(row[overlap].sum()/data[previous,overlap].sum())
            else:
                value=100.0
                segment += 1
        levels[i],segments[i],previous=value,segment,i
    return levels,segments,matches


def averages(quotes):
    count = np.isfinite(quotes).sum(axis=0)
    return np.divide(np.nansum(quotes,axis=0), count, out=np.full(quotes.shape[1],np.nan), where=count>0)


def comparisons(dates, quotes, sources, catalog):
    start_rows = [i for i, d in enumerate(dates) if d >= START][:WINDOW]
    late_rows = [i for i, d in enumerate(dates) if d.year == START.year and d.month == 11]
    result, series = [], []
    for scope in SCOPES:
        members = np.array([membership(row,scope) for row in catalog])
        q = quotes[:,members]
        levels, segments, matches = links(q)
        initial = levels[start_rows]
        if np.isfinite(initial).any():
            levels *= 100 / float(np.nanmean(initial))
        active = np.isfinite(q)
        late_price = averages(q[late_rows])
        late_total = float(np.nansum(late_price))
        latest = [i for i in late_rows if np.isfinite(levels[i])]
        ref_segment = segments[latest[-1]] if latest else None
        baseline = [i for i,d in enumerate(dates) if COMPARISON_START<=d<=COMPARISON_END
                    and np.isfinite(levels[i]) and segments[i]==ref_segment]
        for i,d in enumerate(dates):
            comparable = active[i] & np.isfinite(late_price)
            series.append({
                "scope":scope,"date":d,"phase":"comparison" if d<START else "test",
                "quote_index":float(levels[i]) if np.isfinite(levels[i]) else None,
                "quoted_printings":int(active[i].sum()),"link_overlap_printings":int(matches[i]),
                "quote_basket_usd":float(np.nansum(q[i])) if active[i].any() else None,
                "november_basket_value_covered_pct":100*float(late_price[comparable].sum())/late_total if late_total else None,
                "has_observed_snapshot":int(sources[i]),"link_segment":int(segments[i]) if active[i].any() else None,
            })
        row={
            "scope":scope,"status":"available" if baseline and latest else "unavailable",
            "comparison_first_quote":dates[baseline[0]] if baseline else None,
            "comparison_weeks_with_index":len(baseline),
            "peak_date":None,"peak_index":None,"peak_printings":None,"november_weeks":len(latest),
            "november_mean_index":None,"november_mean_vs_peak_pct":None,
            "last_friday":None,"last_friday_index":None,"last_friday_vs_peak_pct":None,
            "november_printings":int(np.isfinite(late_price).sum()),"matched_printings":None,
            "matched_november_value_pct":None,"same_printings_november_vs_peak_pct":None,
        }
        if baseline and latest:
            peak=max(baseline,key=lambda i:(levels[i],-i))
            late = float(levels[latest].mean())
            last = latest[-1]
            matched=active[peak] & active[latest].all(axis=0)
            selected = q[latest][:,matched].mean(axis=0)
            row.update(peak_date=dates[peak], peak_index=float(levels[peak]), peak_printings=int(active[peak].sum()),
                november_mean_index=late, november_mean_vs_peak_pct=change_pct(float(levels[peak]),late),
                last_friday=dates[last],last_friday_index=float(levels[last]),
                last_friday_vs_peak_pct=change_pct(float(levels[peak]),float(levels[last])),
                matched_printings=int(matched.sum()),
                matched_november_value_pct=100*float(selected.sum())/late_total if late_total else None,
                same_printings_november_vs_peak_pct=change_pct(float(q[peak,matched].sum()),float(selected.sum())))
        result.append(row)
    return result,series


def timing_audit(raw,dates,catalog):
    buckets=Counter()
    for col,r in enumerate(catalog):
        key=(r["release_cohort"],r["release_basis"],r["segment"])
        for i in np.flatnonzero(np.isfinite(raw[:,col])):
            if dates[i] < day(r["catalog_release_or_proxy"])-timedelta(days=182):
                buckets[key]+=1
                break
    return [{"release_cohort":y,"release_basis":basis,"segment":seg,"printings_with_archived_quote_182d_before_release_or_proxy":n}
            for (y,basis,seg),n in sorted(buckets.items())]


def chart_boundary_rows(archives, catalog, scratch, fingerprint, quotes, weeks, anchors):
    """Link the archive boundary observations to the nearest study snapshot."""
    dates = tuple(archives)
    raw, _, _, sources = matrix(archives, catalog, scratch, fingerprint)
    eligible = eligibility(raw, dates, catalog)
    for i, anchor_index in enumerate((0, -1)):
        if not sources[i]:
            continue
        for scope in SCOPES:
            anchor = anchors[scope, weeks[anchor_index]]
            if anchor["quote_index"] is None:
                continue
            members = np.array([membership(row, scope) for row in catalog])
            observed = eligible[i, members]
            reference = quotes[anchor_index, members]
            present = np.isfinite(observed)
            common = present & np.isfinite(reference)
            if not common.any():
                continue
            yield {
                **anchor,
                "date": dates[i],
                "phase": "chart",
                "quote_index": anchor["quote_index"] * float(observed[common].sum() / reference[common].sum()),
                "quoted_printings": int(present.sum()),
                "link_overlap_printings": int(common.sum()),
                "quote_basket_usd": float(observed[present].sum()),
                "november_basket_value_covered_pct": None,
                "has_observed_snapshot": 1,
            }


def run(catalog_file, output, scratch, *, download=False, workbook=None):
    catalog=read_csv(catalog_file)
    if "fixed_panel" not in catalog[0]:
        raise ValueError("Use catalog_keys.csv from rebuild.py with the fixed panel membership flag")
    dates=baseline_dates()+study_dates()
    cache=scratch/"historical-prices"
    if download:
        archives=archive_paths(cache,True,scratch/"archive-refresh-requests.csv",dates)
    else:
        archives=archive_paths(cache,False,scratch/"historical-archive-requests.csv")
        archives.update(archive_paths(cache,False,scratch/"study-friday-requests.csv",study_dates()))
    fingerprint = sha256(catalog_file)
    raw,migrated,ambiguous,sources=matrix(archives,catalog,scratch,fingerprint)
    q=eligibility(raw,dates,catalog)
    saved,checks=workbook_checks(workbook,dates,catalog,q)
    effective=sources.copy()
    if saved is not None:
        for i, values in zip(range(len(baseline_dates()),len(dates)),saved):
            if np.isfinite(values).any():
                q[i]=values
                effective[i]=1
    coverage=[{"date":d,"part":"baseline" if d<START else "study","usable_archive":int(sources[i]),
               "used_for_comparison":int(effective[i]),
               "comparison_source":"study workbook" if d>=START and saved is not None and effective[i] else
                   "public archive" if sources[i] else "unavailable",
               "raw_quotes":int(np.isfinite(raw[i]).sum()),"release_eligible_quotes":int(np.isfinite(q[i]).sum()),
               "migrated_group_matches":int(migrated[i]),"ambiguous_group_matches_excluded":int(ambiguous[i])}
              for i,d in enumerate(dates)]
    summary,weekly=comparisons(dates,q,effective,catalog)
    boundaries = (FIRST_ARCHIVE, dates[-1] + timedelta(weeks=1))
    chart_archives = archive_paths(cache, download, scratch/"chart-price-requests.csv", boundaries)
    anchors = {(row["scope"], row["date"]): row for row in weekly if row["date"] in (dates[0], dates[-1])}
    chart_rows = chart_boundary_rows(chart_archives, catalog, scratch, fingerprint, q, dates, anchors)
    write_csv(output/"historical_peaks.csv",summary)
    write_csv(output/"historical_price_weekly.csv", [*weekly, *chart_rows])
    write_csv(output/"historical_archive_coverage.csv",coverage)
    hist=timing_audit(raw,dates,catalog)
    write_csv(output/"historical_timing_checks.csv",hist,
              ("release_cohort","release_basis","segment","printings_with_archived_quote_182d_before_release_or_proxy"))
    if checks:
        write_csv(output/"historical_workbook_checks.csv",checks)
    print(f"{sum(sources[:len(baseline_dates())])} cached baseline Friday archives; {len(dates)} total comparison weeks")
    return coverage, q, dates


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--scratch",type=Path,required=True)
    parser.add_argument("--download",action="store_true")
    parser.add_argument("--workbook",type=Path)
    args=parser.parse_args()
    run(args.catalog,args.output,args.scratch,download=args.download,workbook=args.workbook)


if __name__=="__main__":
    main()
