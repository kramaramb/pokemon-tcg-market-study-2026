"""Audit the date extent and weekly product coverage of the saved sales data."""

from collections import Counter, defaultdict
from datetime import timedelta
from math import fsum

from metrics import END, PROTOCOL, START, WEEKS, day, monday
from workbook import body


def source_range(source, first, last, granularity, observations, comparable, notes):
    return {"source":source,"from_date":first,"through_date":last,"granularity":granularity,
            "observations":observations,"scope_compatible_weekly_sales":comparable,"notes":notes}


def retained(book, variants):
    first = Counter(monday(r.first_feed) for r in variants if r.first_feed)
    last = Counter(monday(r.latest_feed) for r in variants if r.latest_feed)
    byweek = defaultdict(list)
    for product, _, _, _, _, week, _, _, price, count, spend, _ in body(book,"Sealed sales inputs"):
        if week and count is not None:
            byweek[day(week)].append((product,count,price,spend))
    sealed = []
    for week, rows in sorted(byweek.items()):
        sealed.append({
            "week_start":week,"week_end":week+timedelta(days=6),"products_with_recorded_count":len({r[0] for r in rows}),
            "products_with_positive_count":len({r[0] for r in rows if r[1] > 0}),
            "recorded_counts":sum(r[1] for r in rows),"estimated_spend_usd":fsum(r[3] or 0 for r in rows)
        })
    start = monday(day(PROTOCOL["comparison_start"]))
    positions = {w:i for i,w in enumerate(WEEKS)}
    coverage = []
    sealed_weeks = {day(r["week_start"]):r for r in sealed}
    for k in range(0,(END-start).days+1,7):
        w = start+timedelta(days=k)
        paired = positions.get(w)
        row = {
            "week_start":w,"week_end":w+timedelta(days=6),"period":"test" if paired is not None else "comparison",
            "first_sale_marker_printings":first[w],"latest_sale_marker_printings":last[w],
            "saved_numeric_printings":0,"saved_numeric_products":0,"eligible_numeric_printings":0,
            "eligible_numeric_products":0,"positive_eligible_products":0,"eligible_products":None,
            "recorded_units":None,"priced_units":None,"estimated_spend_usd":None,
            "sealed_curated_products":0,"comparable_2025_test_week":0 if paired is not None else None,
        }
        if paired is not None:
            end=w+timedelta(days=6)
            eligible = [v for v in variants if v.release<=end]
            present = [v for v in variants if v.units[paired] is not None]
            eligible_present = [v for v in eligible if v.units[paired] is not None]
            amount = fsum(v.units[paired]*(v.prices[paired] or 0) for v in present)
            row.update(saved_numeric_printings=len(present),saved_numeric_products=len({v.product for v in present}),
                       eligible_products=len({v.product for v in eligible}),
                       eligible_numeric_printings=len(eligible_present),
                       eligible_numeric_products=len({v.product for v in eligible_present}),
                       positive_eligible_products=len({v.product for v in eligible_present if v.units[paired]>0}),
                       recorded_units=sum(v.units[paired] for v in present),
                       priced_units=sum(v.units[paired] for v in present if v.prices[paired] is not None),
                       estimated_spend_usd=amount)
        if w in sealed_weeks:
            row["sealed_curated_products"]=sealed_weeks[w]["products_with_recorded_count"]
        coverage.append(row)

    seller=[]
    for row in book["TCGplayer sales reports"].iter_rows(min_row=9,max_row=14,values_only=True):
        label, groups, units, usd = row[:4]
        seller.append({"from_date":"2026-04-18","through_date":"2026-05-17","cohort_or_category":label,
                       "catalog_groups":groups,"reported_units":units,"reported_gmv_usd":usd})
    earlier = [w for w in coverage if w["saved_numeric_printings"] and w["period"]=="comparison"]
    if earlier:
        raise ValueError("Unexpected comparison-period quantity fields. Review the source layout.")
    present = [w for w in coverage if w["saved_numeric_printings"]]
    audit = [
        source_range("Saved catalog quantity columns",present[0]["week_start"],present[-1]["week_end"],"completed weeks",
                     len(present), "yes","Numeric cells including explicit zero. No saved 2025 quantities."),
        source_range("First feed week with sale",min(first),max(first),"date markers",sum(first.values()),"no",
                     "One earliest-sale date per reporting printing."),
        source_range("Latest feed week with sale",min(last),max(last),"date markers",sum(last.values()),"no",
                     "One latest-sale date per reporting printing. Metadata can include the week after the cutoff."),
        source_range("Earlier presale quantities",None,None,"undated totals",sum(v.earlier_presale_units for v in variants),"no",
                     "Aggregated quantities from before eligibility without dated weekly allocation."),
        source_range("Sealed Value workbook sample",sealed[0]["week_start"],sealed[-1]["week_end"],"completed weeks",len(sealed),"no",
                     "Curated sealed sample with varying coverage. All saved counts are in the test period."),
        source_range("Official April–May TCGplayer seller report","2026-04-18","2026-05-17","30-day set aggregates",
                     sum(r["catalog_groups"] for r in seller),"no","Actual dollars and units for ranked full sets, including mixed-year groups and presales."),
        source_range("Trading Card Axis workbook context","2026-06-01","2026-11-27","months or partial month",6,"no",
                     "Multi-venue singles ledger with a changing raw and graded mix."),
        source_range("Daily late-cutoff workbook check","2026-10-26","2026-11-27","days",33,"no",
                     "Daily context only. The core June–November test uses completed weeks through November 22."),
        source_range("Like-for-like September–November 2025 and 2026",
                     "2025-09-01","2026-11-22","paired completed weeks",0,"no","No dated 2025 quantities or dollars remain in the workbook."),
    ]
    return {"sales_coverage_weekly":coverage,"sales_history_status":audit,
            "comparison_period_sales_context":seller,"sealed_value_saved_weekly":sealed}
