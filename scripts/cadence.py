"""Release counts and trailing-eight-week weights on observed weekly data."""

from collections import defaultdict
from datetime import timedelta
from math import fsum
from re import search
from statistics import mean, median, quantiles

import numpy as np

from metrics import END, PROTOCOL, START, WEEKS, day
from workbook import body


FIRST = day(PROTOCOL["comparison_start"])
AGE = timedelta(weeks=PROTOCOL["recent_release_weeks"], days=-1)
ALIAS = {int(k):int(v) for k,v in PROTOCOL["associated_expansion_groups"].items()}
FAMILIES = (
    ("Ultra-premium collection", r"\bultra[- ]premium collection"),
    ("Super-premium collection", r"\bsuper[- ]premium collection"),
    ("Premium collection", r"\bpremium (?:figure )?collection"),
    ("Elite Trainer Box", r"\belite trainer box"),
    ("Booster bundle", r"\bbooster bundle"),
    ("Booster box", r"\bbooster box"),
)


def family(label):
    text = label.casefold()
    if search(r"\b(?:case|empty|display|half|display box|art set)\b",text):
        return None
    for name, pattern in FAMILIES:
        if search(pattern,text):
            return name
    return None


def major_releases(book):
    group_ids = {r[1]:r[0] for r in body(book, "Set coverage")}
    events = defaultdict(set)
    major = {}
    for product, label, group, segment, _, _, _, evidence, _, scope, *_ in body(book,"Catalog audit"):
        if scope != "In scope" or segment != "Sealed" or not evidence or len(str(evidence)) < 10:
            continue
        role = family(label)
        if not role:
            continue
        released = day(evidence)
        if FIRST - AGE <= released <= END:
            events[released, group, group_ids[group], role].add(product)
            major[product] = released
    rows = [{"date":d,"type":"major sealed family","name":role,"group_id":gid,"group_name":group,
             "catalog_product_ids":len(products)}
            for (d,group,gid,role),products in sorted(events.items())]
    return major, rows


def ratio(value, total):
    return 100 * value / total if total else None


def recent_sets(releases, friday):
    return {group for group, row in releases.items() if friday-AGE<=day(row["release_date"])<=friday}


def quote_and_sales(catalog, variants, index, major, releases, dates, quotes):
    week_index = {w+timedelta(days=4):i for i,w in enumerate(WEEKS)}
    keys = {(r.product,r.printing):r for r in variants}
    records = [keys[(int(r["product_id"]),r["printing"])] for r in catalog]
    groups = np.array([ALIAS.get(v.group,v.group) for v in records])
    for i,friday in enumerate(dates):
        active = recent_sets(releases,friday)
        expansion = np.isin(groups,sorted(active))
        recent_major = np.array([friday-AGE<=major[r.product]<=friday if r.product in major else False for r in records])
        union = expansion | recent_major
        row = {
            "friday":friday,"week_start":friday-timedelta(days=4),"week_end":friday+timedelta(days=2),
            "month":str(friday)[:7],"period":"test" if friday>=START else "comparison",
            "recent_english_expansions":len(active),
            "recent_set_names":" | ".join(releases[g]["expansion"] for g in sorted(active)),
            "quoted_printings":int(np.isfinite(quotes[i]).sum()),
            "quote_basket_usd":float(np.nansum(quotes[i])),
            "recent_set_quote_basket_usd":float(np.nansum(quotes[i,expansion])),
            "recent_union_quote_basket_usd":float(np.nansum(quotes[i,union])),
            "catalog_units":None,"recent_set_units":None,"recent_union_units":None,
            "estimated_spend_usd":None,"recent_set_spend_usd":None,"recent_union_spend_usd":None,
        }
        if friday in week_index:
            j = week_index[friday]
            units = np.array([r.units[j] or 0 for r in records])
            prices = np.array([r.prices[j] or 0.0 for r in records])
            spend = units * prices
            row.update(catalog_units=int(units.sum()),recent_set_units=int(units[expansion].sum()),
                       recent_union_units=int(units[union].sum()),estimated_spend_usd=float(spend.sum()),
                       recent_set_spend_usd=float(spend[expansion].sum()),recent_union_spend_usd=float(spend[union].sum()))
            expected = index[WEEKS[j]]
            if abs(float(spend.sum())-expected["nominal_spend"])>1e-6 or int(units.sum())!=expected["units"]:
                raise ValueError(f"Release weight denominators disagree with the weekly market at {friday}")
        yield row


SHARES = {
    "recent_set_quote_share_pct":("recent_set_quote_basket_usd","quote_basket_usd"),
    "recent_union_quote_share_pct":("recent_union_quote_basket_usd","quote_basket_usd"),
    "recent_set_spend_share_pct":("recent_set_spend_usd","estimated_spend_usd"),
    "recent_union_spend_share_pct":("recent_union_spend_usd","estimated_spend_usd"),
    "recent_set_unit_share_pct":("recent_set_units","catalog_units"),
    "recent_union_unit_share_pct":("recent_union_units","catalog_units"),
}


def pooled(rows, field):
    a,b = SHARES[field]
    use = [r for r in rows if r[b] is not None and r[b] > 0]
    return ratio(fsum(r[a] for r in use), fsum(r[b] for r in use))


def summarize_months(cadence, release_rows):
    end_month = END.isoformat()[:7]
    end = (END.year-FIRST.year)*12 + END.month-FIRST.month
    for i in range(end+1):
        month = f"{FIRST.year+(FIRST.month-1+i)//12}-{(FIRST.month-1+i)%12+1:02d}"
        weeks = [r for r in cadence if r["month"]==month and r["quoted_printings"]>0]
        events = [r for r in release_rows if str(r["date"])[:7]==month]
        expansions = [r for r in events if r["type"]=="English expansion"]
        major = [r for r in events if r["type"]=="major sealed family"]
        yield {
            "month":month,"period":"test" if month>=str(START)[:7] else "comparison",
            "month_partial":int(month==end_month or month==str(FIRST)[:7]),
            "english_expansions":len(expansions),"expansion_names":" | ".join(r["name"] for r in expansions),
            "major_sealed_family_events":len(major),
            "sampled_price_weeks":len(weeks),
            "saved_market_sales_weeks":sum(r["catalog_units"] is not None for r in weeks),
            "weekly_recent_expansions_mean":mean(r["recent_english_expansions"] for r in weeks) if weeks else None,
            "weeks_with_one_or_two_recent_expansions":sum(1<=r["recent_english_expansions"]<=2 for r in weeks),
            **{k:pooled(weeks,k) for k in SHARES}
        }


def compare(monthly, weekly):
    for measure in SHARES:
        tests = [r[measure] for r in monthly if r["period"]=="test" and r[measure] is not None]
        selections = (
            ("all_comparison_months",lambda r:True),
            ("2025_to_may_2026",lambda r:"2025-01"<=r["month"]<"2026-06"),
            ("calendar_months_june_to_nov",lambda r:6<=int(r["month"][5:])<=11)
        )
        for label, choose in selections:
            baselines = [r[measure] for r in monthly if r["period"]=="comparison" and r[measure] is not None and choose(r)]
            baseweeks = [r for r in weekly if r["period"]=="comparison" and choose(r)]
            testweeks = [r for r in weekly if r["period"]=="test"]
            test_md = median(tests) if tests else None
            comp_md = median(baselines) if baselines else None
            first, _, third = quantiles(baselines, n=4, method="inclusive") if len(baselines)>1 else (None,None,None)
            if first is None or test_md is None:
                status = "Inconclusive: no comparable comparison-month series"
            else:
                status = "Heavier" if test_md>third else "Lighter" if test_md<first else "Typical"
            yield {
                "measure":measure,"comparison_selection":label,"comparison_months":len(baselines),"test_months":len(tests),
                "comparison_monthly_median_pct":comp_md,"comparison_monthly_q1_pct":first,"comparison_monthly_q3_pct":third,
                "test_monthly_median_pct":test_md,"difference_vs_comparison_median_pp":test_md-comp_md
                    if test_md is not None and comp_md is not None else None,
                "comparison_pooled_pct":pooled(baseweeks,measure),"test_pooled_pct":pooled(testweeks,measure),
                "weight_verdict":status,
            }


def compute(book,releases,catalog,variants,weekly,dates,quotes):
    major, event_rows = major_releases(book)
    official={int(r["tcgplayer_group_id"]):r for r in releases}
    event_rows.extend({"date":day(r["release_date"]),"type":"English expansion","name":r["expansion"],
                      "group_id":gid,"group_name":None,"catalog_product_ids":None}
                      for gid,r in official.items())
    event_rows = sorted((r for r in event_rows if FIRST<=r["date"]<=END),key=lambda r:(r["date"],r["type"],r["group_id"],r["name"]))
    index = {day(r["week_start"]):r for r in weekly if r["scope"]=="all"}
    weights = list(quote_and_sales(catalog,variants,index,major,official,dates,quotes))
    for w in weights:
        w.update({k:pooled([w],k) for k in SHARES})
    months = list(summarize_months(weights,event_rows))
    return {
        "release_events":event_rows,"release_cadence_weekly":weights,
        "release_cadence_monthly":months,"release_weight_comparison":list(compare(months,weights))
    }
