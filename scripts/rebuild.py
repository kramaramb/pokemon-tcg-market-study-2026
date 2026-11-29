"""Rebuild the correction study from the read-only workbook, archive cache, or aggregates."""

import argparse
import json
import os
import sys
from pathlib import Path
from shutil import copyfile

sys.dont_write_bytecode = True

from correction import paired_tests
from metrics import day, number, period_statistics, read_csv, write_csv
from provenance import add_requests, audit_rows, cpi_rows, release_rows, sha256, source_manifest, update_annual_audit


ROOT = Path(__file__).resolve().parents[1]
REPLAY = (
    "weekly", "daily_price_links", "catalog_keys", "cpi_monthly", "release_calendar",
    "coverage", "axis_monthly_context", "source_manifest", "missing_data_audit",
    "historical_peaks", "historical_price_weekly", "historical_archive_coverage",
    "historical_timing_checks", "historical_workbook_checks",
    "sales_coverage_weekly", "sales_history_status", "comparison_period_sales_context",
    "sealed_value_saved_weekly", "release_events", "release_cadence_weekly",
    "release_cadence_monthly", "release_weight_comparison",
)


def from_workbook(path, data, scratch, references, download):
    from openpyxl import load_workbook

    from cadence import compute
    from historical import run
    from sales_history import retained
    from workbook import (assign_scopes, axis_context, body, catalog, check_cached_weeklies,
                          diagnostics, read_daily_indexes, read_variants, source_links, weekly_aggregates)
    original = sha256(path)
    book = load_workbook(path, read_only=True, data_only=True, keep_links=False)
    try:
        variants = read_variants(book)
        grouped = assign_scopes(variants)
        dates = {r[0]: day(r[2]) for r in body(book, "Set coverage")}
        releases = list(release_rows(dates, references))
        cpi = list(cpi_rows(references))
        daily, daily_rows = read_daily_indexes(book)
        weekly = list(weekly_aggregates(grouped, daily, releases, {r["month"]:number(r["cpi_u"]) for r in cpi}))
        check_cached_weeklies(book, weekly)
        write_csv(data/"catalog_keys.csv", catalog(variants))
        history, quotes, fridays = run(data/"catalog_keys.csv", data, scratch, download=download, workbook=path)
        bundle = {
            "weekly":weekly, "daily_price_links":daily_rows, "cpi_monthly":cpi, "release_calendar":releases,
            "coverage":diagnostics(book, variants, grouped, weekly), "axis_monthly_context":axis_context(book),
            "missing_data_audit":audit_rows(history, references),
            "source_manifest":add_requests(
                source_manifest(original, list(body(book, "Snapshot manifest")), source_links(book, path)), scratch, references),
            **compute(book,releases,read_csv(data/"catalog_keys.csv"),variants,weekly,fridays,quotes),
            **retained(book,variants),
        }
        bundle={key:list(rows) for key,rows in bundle.items()}
    finally:
        book.close()
    if sha256(path) != original:
        raise RuntimeError("The input workbook changed during the rebuild")
    for key,rows in bundle.items():
        write_csv(data/f"{key}.csv",rows)
    print(f"Rebuilt {len(weekly)} catalog-weeks from {len(variants)} printing keys. Workbook hash {original}.",flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workbook",type=Path,help="Rebuild from an authorized local workbook opened read-only")
    parser.add_argument("--aggregates",type=Path,default=ROOT/"data",help="Replay from published derived CSVs")
    parser.add_argument("--output",type=Path,default=ROOT,help="Publication directory")
    parser.add_argument("--scratch",type=Path,default=ROOT.parent/".scratch",help="Archive cache and plotting scratch")
    parser.add_argument("--public-history",action="store_true",help="Compatibility flag. Workbook builds always use the archive cache.")
    parser.add_argument("--refresh-public",action="store_true",help="Refresh allowed public archives and reference data for a workbook build")
    parser.add_argument("--tables-only",action="store_true",help="Skip the report, dashboard and charts")
    args=parser.parse_args()
    folder = args.output.resolve()
    data = folder/"data"
    source = args.aggregates.resolve()
    scratch = args.scratch.resolve()
    scratch.mkdir(parents=True,exist_ok=True)

    if args.workbook:
        refs_path=scratch/"reference-values.json"
        if args.refresh_public:
            from public_inputs import refresh
            references=refresh(scratch/"reference-sources",scratch/"reference-requests.csv")
            refs_path.write_text(json.dumps(references,ensure_ascii=False,sort_keys=True)+"\n",encoding="utf-8")
        else:
            references=json.loads(refs_path.read_text(encoding="utf-8")) if refs_path.is_file() else {}
        from_workbook(args.workbook.resolve(),data,scratch,references,args.refresh_public)
    else:
        if args.refresh_public:
            parser.error("--refresh-public requires the read-only workbook")
        if source!=data:
            data.mkdir(parents=True,exist_ok=True)
            for name in REPLAY:
                copyfile(source/f"{name}.csv",data/f"{name}.csv")

    annual = source/"tcgplayer_annual_weekly.csv"
    if source != data and annual.is_file():
        copyfile(annual, data/annual.name)
    published_annual = data/annual.name
    if published_annual.is_file():
        update_annual_audit(data, published_annual, scratch)

    weekly=read_csv(data/"weekly.csv")
    trends=period_statistics(weekly)
    comparisons=list(paired_tests(weekly))
    write_csv(data/"trends.csv",trends)
    write_csv(data/"spend_price_tests.csv",comparisons)
    if not args.tables_only:
        os.environ["MPLCONFIGDIR"]=str(scratch/"matplotlib")
        from presentation import render
        render(folder,data)
    print(f"Computed {len(comparisons)} paired tests and {len(trends)} individual trends.",flush=True)


if __name__=="__main__":
    main()
