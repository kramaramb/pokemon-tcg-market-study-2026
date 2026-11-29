"""Render the correction analysis and its offline dashboard from derived data."""

import json
from datetime import timedelta
from html import escape
from pathlib import Path
from statistics import mean

from charts import render_charts
from metrics import PROTOCOL, SCOPES, WINDOW, day, number, read_csv


PRIMARY = ("all","singles","sealed")
OBS = "real_spend"
CARRY = "real_spend_carry"
STD = "all_weeks"
NO_LAUNCH = "without_launch_weeks"
SNAPSHOT_START = "February 9, 2024"
LABELS = {**SCOPES, "all":"All products", "singles":"Raw singles", "sealed":"Sealed"}


def signed(v, digits=1):
    n=number(v)
    return "—" if n is None else f"{n:+.{digits}f}".replace("-","−").removeprefix("+") if n==0 else f"{n:+.{digits}f}".replace("-","−")


def pct(v,digits=1):
    return "—" if number(v) is None else signed(v,digits)+"%"


def ci(r, field, unit="%", digits=1):
    suffix = "_pp" if field=="difference" else "_pct"
    return (f"{signed(r[field+'_ci_low'+suffix],digits)} to {signed(r[field+'_ci_high'+suffix],digits)}"
            + (" pp" if unit=="pp" else "%"))


def trend(r,field,digits=1):
    return f"{pct(r[field+'_change_pct'],digits)} ({ci(r,field,digits=digits)})"


def plain(v,digits=1):
    u=number(v)
    return "—" if u is None else f"{u:.{digits}f}"


def money(v):
    return "$"+f"{float(v)/1e6:.2f}M"


def date_label(s):
    return day(s).strftime("%b %d, %Y").replace(" 0"," ") if s else "—"


def markdown(headers,rows):
    return "\n".join(["| "+" | ".join(headers)+" |","| "+" | ".join(["---"]*len(headers))+" |",
                      *("| "+" | ".join(str(v).replace("|","/") for v in r)+" |" for r in rows)])


def html_rows(rows):
    return "".join(f'<tr><th scope="row">{escape(str(row[0]))}</th>'
                   + "".join(f"<td>{escape(str(x))}</td>" for x in row[1:]) + "</tr>" for row in rows)


class Study:
    def __init__(self, folder):
        self.folder=folder
        weekly=read_csv(folder/"weekly.csv")
        self.weekly={scope:sorted((r for r in weekly if r["scope"]==scope),key=lambda r:r["week_start"]) for scope in SCOPES}
        self.tests={(r["scope"],r["demand_measure"],r["price_measure"],r["fit"]):r
                    for r in read_csv(folder/"spend_price_tests.csv")}
        self.peaks={r["scope"]:r for r in read_csv(folder/"historical_peaks.csv")}
        history = read_csv(folder/"historical_price_weekly.csv")
        self.history = [row for row in history if row["phase"] != "chart"]
        self.trend_history = {scope: {} for scope in PRIMARY}
        for row in sorted(history, key=lambda record: record["date"]):
            if row["scope"] in self.trend_history:
                snapshot = day(row["date"])
                week_end = (snapshot + timedelta(days=6 - snapshot.weekday())).isoformat()
                scope = self.trend_history[row["scope"]]
                if not scope.get(week_end, {}).get("quote_index"):
                    scope[week_end] = row
        self.cadence=read_csv(folder/"release_cadence_weekly.csv")
        self.months=read_csv(folder/"release_cadence_monthly.csv")
        self.weights={(r["measure"],r["comparison_selection"]):r for r in read_csv(folder/"release_weight_comparison.csv")}
        self.history_coverage=read_csv(folder/"historical_archive_coverage.csv")
        self.sales=read_csv(folder/"sales_history_status.csv")
        self.seller=read_csv(folder/"comparison_period_sales_context.csv")
        self.coverage=[r for r in read_csv(folder/"sales_coverage_weekly.csv") if r["period"]=="test"]
        self.checks=read_csv(folder/"historical_workbook_checks.csv")
        self.timing=read_csv(folder/"historical_timing_checks.csv")
        annual = folder/"tcgplayer_annual_weekly.csv"
        self.has_annual_sales = annual.is_file()
        self.annual_sales = {scope: {} for scope in PRIMARY}
        self.annual_capture = None
        if self.has_annual_sales:
            annual_rows = read_csv(annual)
            self.annual_capture = max((row for row in annual_rows if row["scope"] == "all"),
                                      key=lambda row: int(row["eligible_products"]), default=None)
            for row in annual_rows:
                scope, week = row["scope"], row["week_end"]
                if (scope not in self.annual_sales or row["complete_week"] != "1"
                    or PROTOCOL["period_start"] <= week <= PROTOCOL["period_end"]):
                    continue
                spend_available = row["spend_available"] == "1"
                values = {
                    "units": number(row["recorded_units"]) if row["units_available"] == "1" else None,
                    "real_spend": number(row["real_spend"]) if spend_available else None,
                    "real_spend_carry": number(row["real_spend_carry"]) if spend_available else None,
                }
                if all(value is None for value in values.values()):
                    continue
                if week in self.annual_sales[scope]:
                    raise ValueError(f"Duplicate TCGplayer annual week for {scope} on {week}")
                method = row.get("price_method") or row.get("price_basis")
                price_basis = {
                    "weekly_mean": "weekly mean Market Price",
                    "archive_weekly_mean": "weekly mean Market Price",
                    "friday_snapshot": "Friday Market Price",
                    "friday_archive": "Friday Market Price",
                }.get(method, "archived Market Price")
                if method == "weekly_mean" and row.get("price_quote_days"):
                    price_basis += f" ({row['price_quote_days']} archive days)"
                values["price_basis"] = price_basis
                self.annual_sales[scope][week] = values

    def t(self,scope="all",metric=OBS,fit=STD,price="price_index"):
        return self.tests[scope,metric,price,fit]

    def weight(self,metric, selection="all_comparison_months"):
        return self.weights[metric,selection]

    def paired_row(self,label,scope="all",metric=OBS,fit=STD,price="price_index"):
        r=self.t(scope,metric,fit,price)
        bounds = (f"{plain(r['ratio_ci_low'],2)} to {plain(r['ratio_ci_high'],2)}"
                  if r['ratio_ci_low'] else "unbounded")
        return (label,r["weeks"],trend(r,"demand"),trend(r,"price",3 if scope=="fixed" else 1),
                f"{signed(r['difference_pp'])} ({ci(r,'difference','pp')})",
                f"{plain(r['ratio'],2)} ({bounds})",r["verdict"])

    def unit_row(self,scope):
        r=self.t(scope,"units")
        return (LABELS[scope],r["weeks"],trend(r,"demand"),trend(r,"price"),r["verdict"])

    def sensitivity_rows(self):
        for scope in PRIMARY:
            yield self.paired_row(LABELS[scope]+" · observed CPI, drop launch weeks",scope,OBS,NO_LAUNCH)
            yield self.paired_row(LABELS[scope]+" · held CPI, drop launch weeks",scope,CARRY,NO_LAUNCH)
        for scope in ("without","fixed"):
            yield self.paired_row(LABELS[scope]+" · observed CPI",scope,OBS)
            yield self.paired_row(LABELS[scope]+" · held CPI",scope,CARRY)
            yield self.paired_row(LABELS[scope]+" · held CPI, drop launch weeks",scope,CARRY,NO_LAUNCH)
            yield self.paired_row(LABELS[scope]+" · units",scope,"units")
            yield self.paired_row(LABELS[scope]+" · units, drop launch weeks",scope,"units",NO_LAUNCH)

    def history_row(self,scope):
        r=self.peaks[scope]
        return (LABELS[scope],date_label(r["peak_date"]),plain(r["peak_index"],1),
                pct(r["november_mean_vs_peak_pct"]),pct(r["last_friday_vs_peak_pct"]),
                plain(r["matched_november_value_pct"])+"%" if r["matched_november_value_pct"] else "—",
                pct(r["same_printings_november_vs_peak_pct"]))

    def headline(self):
        return self.t()["verdict"]

    def summary(self):
        q=self.weight("recent_set_quote_share_pct")
        spend=self.weight("recent_set_spend_share_pct")
        before=[r for r in self.cadence if r["period"]=="comparison"]
        after=[r for r in self.cadence if r["period"]=="test"]
        c=lambda rs:sum(1 <= int(r["recent_english_expansions"]) <= 2 for r in rs)
        return (
          f"One or two expansions were at most eight weeks old in {c(after)} of {len(after)} test weeks "
          f"and {c(before)} of {len(before)} comparison weeks. ",
          f"Recent expansion quote weight was {q['weight_verdict'].lower()}. The monthly median "
          f"was {plain(q['test_monthly_median_pct'])}% versus {plain(q['comparison_monthly_median_pct'])}% earlier "
          f"({signed(q['difference_vs_comparison_median_pp'])} percentage points). ",
          f"Recent expansions represented {plain(spend['test_pooled_pct'])}% of test-period estimated spend. "
          "The earlier release-weight comparison uses market quotes."
        )

    def early_coverage(self):
        begin=[r for r in self.history if r["scope"]=="all" and r["date"][:4]=="2024"]
        priced=[int(r["quoted_printings"]) for r in begin]
        vals=[float(r["november_basket_value_covered_pct"]) for r in begin]
        return f"{min(priced):,}–{max(priced):,}",f"{min(vals):.1f}%–{max(vals):.1f}%"

    def coverage_note(self):
        first=next(r["from_date"] for r in self.sales if r["source"]=="First feed week with sale")
        m=[int(r["eligible_numeric_products"]) for r in self.coverage]
        return (f"The workbook records catalog sales for 25 weeks from June 1 through November 22, 2026. "
                f"{min(m):,}–{max(m):,} eligible product IDs have a numeric count each week, including zeros. "
                f"The earliest saved feed date is {date_label(first)}, a date marker.")

    def trend_coverage(self):
        dates = [row["date"] for row in self.trend_history["all"].values() if row["quote_index"]]
        sales = self.weekly["all"]
        coverage = (
            f"Market Price uses {len(dates)} weekly snapshots from {date_label(dates[0])} to {date_label(dates[-1])}. "
            f"Workbook spend and units cover weeks ending {date_label(sales[0]['week_end'])} to {date_label(sales[-1]['week_end'])}."
        )
        if not self.has_annual_sales:
            return coverage
        direct = sorted({week for weeks in self.annual_sales.values() for week in weeks})
        if not direct:
            sample = self.annual_capture
            if sample is None:
                return coverage
            return (
                coverage + f" The annual TCGplayer collection returned histories for "
                f"{int(sample['response_products']):,} of {int(sample['eligible_products']):,} eligible product IDs. "
                "The collection CSV reports sample totals and coverage by week."
            )
        return (
            coverage + f" TCGplayer’s 1-year sales history adds data for weeks ending {date_label(direct[0])} to "
            f"{date_label(direct[-1])}. For these weeks, estimated spend uses "
            "reported units matched to archived Market Prices and is expressed in June 2026 dollars."
        )

    def primary_narrative(self):
        core=self.t()
        full=self.t(metric=CARRY)
        return (
            f"Through October 25, real estimated spend moved {pct(core['demand_change_pct'])} and the price index "
            f"moved {pct(core['price_change_pct'],2)}. The paired gap had a 95% interval of "
            f"{ci(core,'difference','pp')}. Holding October CPI through November, spend moved "
            f"{pct(full['demand_change_pct'])} and prices moved {pct(full['price_change_pct'])}. "
            f"The gap was {signed(full['difference_pp'])} points ({ci(full,'difference','pp')}), "
            "and the price interval still included zero."
        )

    def counterpoint(self):
        no=self.t("without",CARRY)
        fixed=self.t("fixed",CARRY)
        return (f"The two-set-excluded cut lost {plain(abs(float(no['demand_change_pct'])))}% of fitted real spend. "
                f"The fixed June catalog lost {plain(abs(float(fixed['demand_change_pct'])))}%, "
                "and its full-span spend and units tests support collapse under the fixed-basket definition. "
                "The primary measures include real buying of new sets, so the cuts answer different questions.")

    def backdrop(self):
        whole=self.peaks["all"]
        single=self.peaks["singles"]
        sealed=self.peaks["sealed"]
        counts,coverage=self.early_coverage()
        return (f"The full Friday index peaked on {date_label(whole['peak_date'])}. November averaged "
                f"{pct(whole['november_mean_vs_peak_pct'])} from that peak. The observed singles peak was "
                f"{date_label(single['peak_date'])}, with a {pct(single['november_mean_vs_peak_pct'])} linked change by November. "
                f"Only {plain(single['matched_november_value_pct'])}% of November singles quote value matched across "
                f"that peak and all November Fridays. The exact matching subset moved "
                f"{pct(single['same_printings_november_vs_peak_pct'])}. Sealed moved {pct(sealed['november_mean_vs_peak_pct'])} "
                f"from its {date_label(sealed['peak_date'])} peak. The 2024 snapshots cover {counts} related printings "
                f"per week and {coverage} of the November quote-value reference.")


PAIRED_HEADERS = ("Comparison","Weeks","Demand OLS (95% CI)","Price OLS (95% CI)",
                  "Demand − price (95% CI, pp)","Ratio (Fieller 95% CI)","Verdict")
UNIT_HEADERS = ("Catalog","Weeks","Units OLS (95% CI)","Price OLS (95% CI)","Verdict")
HIST_HEADERS = ("Catalog","Observed peak date","Peak index","Nov. mean vs peak","Nov. 20 vs peak","Exact match quote value","Exact match Nov. vs peak")


def chart_data(s):
    colors = {"spend": "#72e4cc", "price": "#cbb6ff", "units": "#ffcb80"}
    chart_specs = {
        "testFrom": PROTOCOL["period_start"],
        "testTo": PROTOCOL["period_end"],
    }

    def series(label, color, rows, field, kind, **details):
        return {"label": label, "color": color, "kind": kind,
                "values": [number(row[field]) for row in rows], **details}

    weeks = sorted(
        set(s.trend_history["all"]) | {row["week_end"] for row in s.weekly["all"]} |
        {week for rows in s.annual_sales.values() for week in rows}
    )
    by_catalog = {}
    for scope in PRIMARY:
        weekly = {row["week_end"]: row for row in s.weekly[scope]}
        test_rows = [weekly.get(week, {}) for week in weeks]
        quotes = [s.trend_history[scope].get(week, {}) for week in weeks]
        annual = [s.annual_sales[scope].get(week, {}) for week in weeks]
        sales_rows = [test or direct for test, direct in zip(test_rows, annual)]

        def rebased(values):
            base = mean([value for value, test in zip(values, test_rows) if test and value is not None][:WINDOW])
            return [round(100 * value / base, 7) if value is not None else None for value in values]

        observed = [number(row.get("real_spend")) for row in sales_rows]
        carried = [number(row.get("real_spend_carry")) for row in sales_rows]
        imputed = [value is None and carried[i] is not None for i, value in enumerate(observed)]
        observed_index, carried_index = rebased(observed), rebased(carried)
        unit_counts = [number(row.get("units")) for row in sales_rows]
        source_flags = {"direct": [bool(row) for row in annual]} if s.has_annual_sales else {}
        price_basis = {"priceBasis": [row.get("price_basis") for row in annual]} if s.has_annual_sales else {}
        by_catalog[scope] = [
            {"label": "Real spend", "color": colors["spend"], "kind": "spendIndex", "imputed": imputed,
             "values": [carried_index[i] if imputed[i] else v for i, v in enumerate(observed_index)],
             "actual": [carried[i] if imputed[i] else v for i, v in enumerate(observed)], **source_flags, **price_basis},
            {"label": "Market Price", "color": colors["price"], "kind": "index",
             "values": [number(row.get("quote_index")) for row in quotes],
             "snapshotDates": [row.get("date") for row in quotes]},
            {"label": "Units sold", "color": colors["units"], "kind": "unitsIndex",
             "values": rebased(unit_counts), "actual": unit_counts, "dash": [2, 4], **source_flags},
        ]

    chart_specs["trends"] = {
        "dates": weeks, "dateLabel": "Week ending",
        "unit": "index", "views": by_catalog,
    }
    chart_specs["cadence"] = {
        "dates": [row["friday"] for row in s.cadence], "dateLabel": "Friday sample",
        "unit": "percent",
        "series": [
            series("Quote value", colors["price"], s.cadence, "recent_set_quote_share_pct", "percent"),
            series("Estimated spend", colors["spend"], s.cadence, "recent_set_spend_share_pct", "percent"),
            series("Units sold", colors["units"], s.cadence, "recent_set_unit_share_pct", "percent", dash=[2, 4]),
        ],
    }
    chart_specs["backdrop"] = {
        "dates": [row["date"] for row in s.history if row["scope"] == "all"],
        "dateLabel": "Friday sample", "unit": "index",
        "series": [
            series(label, colors[color], [row for row in s.history if row["scope"] == scope], "quote_index", "index")
            for scope, label, color in (
                ("all", "All products", "spend"), ("singles", "Raw singles", "price"), ("sealed", "Sealed", "units")
            )
        ],
    }
    return chart_specs


def dashboard(folder,s):
    rows=lambda t:"".join(f'<th scope="col">{escape(x)}</th>' for x in t)
    main = [s.paired_row(LABELS[scope]+" · observed CPI",scope) for scope in PRIMARY]
    main += [s.paired_row(LABELS[scope]+" · held October CPI",scope,CARRY) for scope in PRIMARY]
    month_rows=((r["month"],r["english_expansions"],r["major_sealed_family_events"],
                 plain(r["recent_set_quote_share_pct"])+"%" if r["recent_set_quote_share_pct"] else "—",
                 plain(r["recent_set_spend_share_pct"])+"%" if r["recent_set_spend_share_pct"] else "—",
                 r["weekly_recent_expansions_mean"][:4]) for r in s.months)
    support=s.t(metric=CARRY)
    values={
        "VERDICT":escape(s.headline()+" for all products"),
        "HEADLINE":escape(s.primary_narrative()),
        "SUPPORT_SPEND":escape(pct(support["demand_change_pct"])),
        "SUPPORT_PRICE":escape(pct(support["price_change_pct"])),
        "SUPPORT_UNITS":escape(pct(s.t(metric="units")["demand_change_pct"])),
        "CADENCE_SUMMARY":escape("".join(s.summary())),
        "TREND_COVERAGE":escape(s.trend_coverage()),
        "ANNUAL_COVERAGE_LINK":(
            ' <a href="data/tcgplayer_annual_weekly.csv">TCGplayer collection coverage</a>.' if s.has_annual_sales else ""
        ),
        "BACKDROP":escape(s.backdrop()),
        "COUNTERPOINT":escape(s.counterpoint()),
        "COVERAGE":escape(s.coverage_note()),
        "PAIRED_HEAD":rows(PAIRED_HEADERS),"UNIT_HEAD":rows(UNIT_HEADERS),"HISTORY_HEAD":rows(HIST_HEADERS),
        "CORE_ROWS":html_rows(main),"UNIT_ROWS":html_rows(s.unit_row(k) for k in PRIMARY),
        "HISTORY_ROWS":html_rows(s.history_row(k) for k in SCOPES),
        "CADENCE_ROWS":html_rows(month_rows),"SENSITIVITY_ROWS":html_rows(s.sensitivity_rows()),
        "CHART_DATA":json.dumps(chart_data(s),ensure_ascii=False,allow_nan=False,separators=(",",":")).replace("<","\\u003c"),
    }
    source = Path(__file__).parent
    values.update(CHART_STYLE=(source/"chart-interactions.css").read_text(encoding="utf-8"),
                  CHART_SCRIPT=(source/"chart-interactions.js").read_text(encoding="utf-8"))
    html=(source/"dashboard.html.in").read_text(encoding="utf-8")
    for key,value in values.items():
        html=html.replace("{{"+key+"}}",value)
    (folder/"index.html").write_text(html,encoding="utf-8",newline="\n")


def readme(folder,s):
    a=s.t()
    carry=s.t(metric=CARRY)
    primary = markdown(PAIRED_HEADERS,[
        s.paired_row(LABELS[scope]+" · "+tag,scope,measure)
        for scope in PRIMARY for measure,tag in ((OBS,"observed CPI"),(CARRY,"held October CPI"))
    ])
    units=markdown(UNIT_HEADERS,[s.unit_row(scope) for scope in PRIMARY])
    sen=markdown(("Catalog","Observed CPI spend","Paired price","Spread","25-week held-CPI spend","Paired price"),
        [(LABELS[k],pct(s.t(k)["demand_sen_pct"]),pct(s.t(k)["price_sen_pct"]),
          signed(s.t(k)["difference_sen_pp"])+" pp",pct(s.t(k,CARRY)["demand_sen_pct"]),pct(s.t(k,CARRY)["price_sen_pct"])) for k in PRIMARY])
    history=markdown(HIST_HEADERS,[s.history_row(k) for k in SCOPES])
    sensitivity=markdown(PAIRED_HEADERS,list(s.sensitivity_rows()))
    q=s.weight("recent_set_quote_share_pct")
    q2=s.weight("recent_set_quote_share_pct","2025_to_may_2026")
    season=s.weight("recent_set_quote_share_pct","calendar_months_june_to_nov")
    unitshare=s.weight("recent_set_unit_share_pct")
    union=s.weight("recent_union_spend_share_pct")
    matched=sum(int(r["matched_printings"]) for r in s.checks)
    differences=sum(int(r["different_matched_quotes"]) for r in s.checks)
    markerrows=markdown(("Workbook evidence","First date","Last date","Time grain","Observations"),
        [(r["source"],r["from_date"] or "—",r["through_date"] or "—",r["granularity"],str(r["observations"])) for r in s.sales])
    alternates=markdown(PAIRED_HEADERS,[s.paired_row(label,"all",OBS,STD,price) for price,label in (
        ("sales_weighted_fisher","Sales-weighted Fisher"),("median_quote","Median printing quote"),
        ("sold_weighted_quote","Average quote on sold units"))])
    exp=[r for r in s.months if r["period"]=="test"]
    base=[r for r in s.months if r["period"]=="comparison"]
    eb,et=(sum(int(r["english_expansions"]) for r in v) for v in (base,exp))
    mb,mt=(sum(int(r["major_sealed_family_events"]) for r in v) for v in (base,exp))
    pre_sum=money(sum(float(r["reported_gmv_usd"]) for r in s.seller if r["reported_gmv_usd"]))
    few=sum(int(r["printings_with_archived_quote_182d_before_release_or_proxy"])
            for r in s.timing)
    annual_link = " [TCGplayer collection coverage](data/tcgplayer_annual_weekly.csv)." if s.has_annual_sales else ""
    annual_method = (
        " The annual collection uses the headed Chromium collector in "
        "scripts/collect_tcgplayer_annual.py and matches English SKU quantities to the study catalog in "
        "scripts/tcgplayer_annual.py. The collection CSV records the number of eligible, requested, and reporting "
        "products, the priced quantity, and the overlap with workbook quantities for each week."
        if s.has_annual_sales else ""
    )
    report=f"""# Pokémon TCG correction or collapse?

**Comparison** February 2024–May 2026 · **Test** June 1–November 22, 2026 · English TCGplayer · @Kramaramb

[Open the offline dashboard](index.html) · [Frozen protocol](scripts/protocol.json) · [Source manifest](data/source_manifest.csv)

## All products · {s.headline()}

{s.primary_narrative()} New-set sales count as demand throughout the primary tests.

{primary}

The comparison uses all common weekly observations for each pair. The 21-week observed-CPI fit ends October 25. The 25-week case holds October's CPI for days in November. A ratio of spending change to price change below one implies outperformance when prices fall. When the price interval spans zero, the ratio can be unbounded. The paired spread avoids dividing by an uncertain price slope.

{sen}

Observed real spend OLS and Theil–Sen disagree in direction for all products. In singles, the price decline is clear and the observed paired gap just excludes zero at {signed(s.t('singles')['difference_ci_low_pp'],2)} percentage points. Sealed prices rose in both fits. The result therefore differs by product type.

![All-products spend and price trends](assets/spend-vs-price.png)

{s.trend_coverage()} The dashboard's Weekly spend versus price chart uses the linked archive index and shows each snapshot date on hover or keyboard focus. The additional archive dates link to adjacent Friday observations on matching eligible product and printing keys. The tests and figure above use the original workbook weeks and weekly averages of the workbook's daily price index.{annual_link}

## Release cadence and weight

{''.join(s.summary())}

There were {et} verified expansion launches and {mt} dated major sealed-family events across six test months. The comparison contains {eb} expansion launches and {mb} major sealed-family events across {len(base)} months. The monthly quote-weight comparison remains {q2['weight_verdict'].lower()} against January 2025–May 2026 and {season['weight_verdict'].lower()} against prior June–November months. The historical interquartile range was {plain(q['comparison_monthly_q1_pct'])}%–{plain(q['comparison_monthly_q3_pct'])}%. The test median was {plain(q['test_monthly_median_pct'])}%.

The 25-week test expansion share was {plain(unitshare['test_pooled_pct'])}% of recorded units. Adding recently released major sealed products outside those expansion groups gives {plain(union['test_pooled_pct'])}% of estimated spend, using the union to prevent double counting. October's recent expansion spend share was {plain(next(r['recent_set_spend_share_pct'] for r in exp if r['month']=='2026-10'))}%. Earlier spend and unit shares remain untested.

The cadence counts are scoped to verified English expansion releases and dated major sealed products in the workbook. Cases, displays and similar packaging are excluded from the major-event count. One group/date/family constitutes one event. Product dates and variant coverage are uneven. The calendar uses Friday months, with November truncated after the week ending November 22. The eight-week window includes launch week. The Classic Collection is linked to 30th Celebration for cadence weights.

[Monthly cadence](data/release_cadence_monthly.csv) · [Weekly quote, spend and unit shares](data/release_cadence_weekly.csv) · [Weight sensitivity](data/release_weight_comparison.csv) · [Dated events](data/release_events.csv)

![Weekly new-release weights](assets/release-cadence.png)

## Are more units changing hands?

{units}

Recorded unit counts rose in the full catalog point estimate. Its 95% interval includes zero. Singles units are also uncertain despite falling prices. Sealed recorded more units with rising prices. The units criterion is inconclusive across the three all-product cuts.

## Price backdrop and actual observed peaks

{s.backdrop()}

{history}

Each peak is the highest actual Friday linked-index level in the comparison period. November uses the three completed November Fridays, with November 20 also shown separately. The index links adjacent positive quotes on identical product and printing keys. Date-eligible entrants enter the basket as data become available. The exact-match column recomputes the peak-to-November change on printings with every November quote and a quote at the peak date. The older singles result is composition-sensitive. Prices in the test table use weekly averages from the workbook's daily index, while this backdrop uses a consistent Friday frequency.

Recovered the 121 cached TCGCSV Fridays from {SNAPSHOT_START} through May 29, 2026. The workbook supplies all 25 test Fridays. For the 19 independently redownloaded Fridays, {matched:,} matched quotes had {differences:,} discrepancies. {few} printings had archived prices at least 182 days before their assigned release or proxy, so dates and coverage should be considered when reading historical comparisons.

![Historical weekly linked prices](assets/historical-prices.png)

![Historical cohorts](assets/historical-cohorts.png)

## Sensitivity and strongest counterargument

{s.counterpoint()}

{sensitivity}

The fixed June cut retains printings released by June 1 with saved quantities and market quotes in every week. The two-set exclusion removes TCGplayer groups 24722 and 24831, retaining the separately cataloged Classic Collection. Dropping the three expansion launch weeks keeps the rest of each set's activity in the series. The fixed-catalog price interval crosses zero after those weeks are dropped.

In the observed-CPI all-products test, changing the price measure to the matched sales-weighted Fisher index supports correction. That result depends on sales weights. The median quote weights each printing equally. The average quote on sold units changes with the sales mix.

{alternates}

![Secondary real-spend cuts](assets/sensitivity-spend.png)

## Verdict by criterion

| Criterion | Verdict | Basis |
|---|---|---|
| All-products observed real spend versus price | **{a['verdict']}** | Gap {signed(a['difference_pp'])} pp. 95% interval {ci(a,'difference','pp')}. Price decline unconfirmed. |
| All-products held-CPI sensitivity | **{carry['verdict']}** | Spend outperformed by {signed(carry['difference_pp'])} pp. The price interval includes zero. |
| All-products units | **{s.t('all','units')['verdict']}** | Units {trend(s.t('all','units'),'demand')}. |
| Raw singles | **{s.t('singles')['verdict']}** | Observed real spend held up better than the falling price index. Unit growth remains uncertain. |
| Sealed | **{s.t('sealed')['verdict']}** | Prices rose. A declining-price classification does not apply. |
| Release comparison | **Inconclusive for demand typicality** | Recent sets carried lighter quote weight. Their earlier spend weight is unavailable. |
| Historical price backdrop | **Inconclusive for the market regime** | The overall November index was close to its pre-June peak. Singles and sealed diverged. |
| Earlier spend and units | **Inconclusive** | The paired tests use the original workbook weeks. An independent channel comparison remains unavailable. |

The all-products answer is **{s.headline().lower()}**. The full-span CPI assumption supports relative spend outperformance. The observed series and the broad price result lack the joint evidence required for a correction call. Who is selling or being squeezed out, influencer or fear-driven selling, reprint effects on scalpers, and Walmart raffles are untested context.

## Retained sales coverage

{s.coverage_note()}

{markerrows}

The seller report contains {pre_sum} of actual reported GMV across 28 ranked groups in April 18–May 17, including mixed-year groups and presales. This is a 30-day context measure with a different denominator from the weekly proxy. The six-month workbook weekly counts came from The Lab TCG.

## Methods, sources and reproduction

- **Fitting.** A linear trend uses actual calendar-week positions. Each measure is rebased to its mean over the first four common observations for that fit. Four-lag Bartlett Newey–West intervals account for paired covariance through the difference series. Theil–Sen is the median pairwise slope. A confirmed price fall and a positive spread interval support correction when Theil–Sen agrees. A confirmed price fall and a nonpositive spread interval support collapse when Theil–Sen agrees. The ratio interval uses Fieller's method.
- **Real dollars.** BLS all-items CPI-U, unadjusted, base June 2026. The October 26 week touches November. November CPI was scheduled for December 10. October 2025 CPI is also unavailable in the frozen BLS series. [BLS CPI table](https://www.bls.gov/regions/mid-atlantic/data/consumerpriceindexhistorical_us_table.htm) · [Release calendar](https://www.bls.gov/schedule/news_release/cpi.htm)
- **Spend.** Sum printing-level units times the corresponding weekly mean TCGplayer Market Price. Quotes stand in for realized transaction prices. The workbook preserves four direct unit checks.{annual_method} [Weekly workbook sales audit](data/sales_coverage_weekly.csv) · [TCGplayer Market Price](https://help.tcgplayer.com/hc/en-us/articles/213588017-TCGplayer-Market-Price) · [The Lab terms](https://thelabtcg.com/terms)
- **Price and release sources.** TCGplayer Market Price via TCGCSV and the PokeFolio mirror. Expansion dates were checked against the publisher schedule. Sealed Value and Trading Card Axis are context only. [TCGCSV archives](https://tcgcsv.com/faq) · [Publisher schedule](https://press.pokemon.com/en/Items/Schedule/Pokemon-Trading-Card-Game?types=3)

**Reproduce the publication** with Python 3.12 from this folder. The offline command regenerates the report, charts and tests from published derived CSVs.

@@@sh
python -m pip install -r requirements.txt
python -B scripts/rebuild.py --scratch ../.scratch
@@@

**Rebuild from local authorized sources** with a copy of the read-only input workbook and the cached price archives. The long chart uses the archived comparison Fridays and any cached chart boundary snapshots listed in the source manifest.

@@@sh
python -B scripts/rebuild.py --workbook ../study.xlsx --scratch ../.scratch
@@@

The optional @--refresh-public@ flag refreshes permitted public price and reference sources. Rebuilds use the derived TCGplayer annual-weekly CSV when available in the aggregates directory. Raw inputs stay outside this publication. [Paired tests](data/spend_price_tests.csv) · [Individual trends](data/trends.csv) · [Coverage audit](data/missing_data_audit.csv) · [Archive fingerprints](data/source_manifest.csv)

Study and charts by **@Kramaramb**. [MIT code license](LICENSE) · [CC BY 4.0 derived data license](DATA_LICENSE.md)
"""
    (folder/"README.md").write_text(report.replace("@@@",chr(96)*3).replace("@--refresh-public@",chr(96)+"--refresh-public"+chr(96)),
                                  encoding="utf-8",newline="\n")


def render(folder,data):
    s=Study(data)
    render_charts(folder/"assets",s.weekly,s.history,s.cadence)
    readme(folder,s)
    dashboard(folder,s)
