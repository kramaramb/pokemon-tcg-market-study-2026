"""Render the correction analysis and its offline dashboard from derived data."""

import base64
import json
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
        self.history=read_csv(folder/"historical_price_weekly.csv")
        self.cadence=read_csv(folder/"release_cadence_weekly.csv")
        self.months=read_csv(folder/"release_cadence_monthly.csv")
        self.weights={(r["measure"],r["comparison_selection"]):r for r in read_csv(folder/"release_weight_comparison.csv")}
        self.history_coverage=read_csv(folder/"historical_archive_coverage.csv")
        self.sales=read_csv(folder/"sales_history_status.csv")
        self.seller=read_csv(folder/"comparison_period_sales_context.csv")
        self.coverage=[r for r in read_csv(folder/"sales_coverage_weekly.csv") if r["period"]=="test"]
        self.checks=read_csv(folder/"historical_workbook_checks.csv")
        self.timing=read_csv(folder/"historical_timing_checks.csv")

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
          "Earlier weekly sales are missing, so historical spending weight is unknown."
        )

    def early_coverage(self):
        begin=[r for r in self.history if r["scope"]=="all" and r["date"][:4]=="2024"]
        priced=[int(r["quoted_printings"]) for r in begin]
        vals=[float(r["november_basket_value_covered_pct"]) for r in begin]
        return f"{min(priced):,}–{max(priced):,}",f"{min(vals):.1f}%–{max(vals):.1f}%"

    def coverage_note(self):
        first=next(r["from_date"] for r in self.sales if r["source"]=="First feed week with sale")
        m=[int(r["eligible_numeric_products"]) for r in self.coverage]
        return (f"Numeric catalog sales cover 25 weeks from June 1 through November 22, 2026. "
                f"{min(m):,}–{max(m):,} eligible product IDs have a numeric count each week, including zeros. "
                f"The earliest saved feed date is {date_label(first)}, a date marker. "
                "There are zero compatible September–November 2025 sales weeks.")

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


def image_tag(path,alt):
    value=base64.b64encode(path.read_bytes()).decode("ascii")
    return f'<img class="figure" width="1600" height="900" src="data:image/png;base64,{value}" alt="{escape(alt)}">'


def chart_data(s):
    out={}
    for scope in PRIMARY:
        result={}
        for key in ("real_spend","real_spend_carry","price_index","units"):
            v=[number(r[key]) for r in s.weekly[scope]]
            base=mean(v[:WINDOW])
            result[key]=[round(100*y/base,7) if y is not None else None for y in v]
        out[scope]=result
    return {"weeks":[r["week_end"] for r in s.weekly["all"]],"series":out}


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
        "CADENCE_IMAGE":image_tag(folder/"assets"/"release-cadence.png","Friday quote value, estimated spend and units for recently released sets."),
        "BACKDROP":escape(s.backdrop()),
        "BACKDROP_IMAGE":image_tag(folder/"assets"/"historical-prices.png","Linked Friday price indices for all products, singles and sealed."),
        "COUNTERPOINT":escape(s.counterpoint()),
        "COVERAGE":escape(s.coverage_note()),
        "PAIRED_HEAD":rows(PAIRED_HEADERS),"UNIT_HEAD":rows(UNIT_HEADERS),"HISTORY_HEAD":rows(HIST_HEADERS),
        "CORE_ROWS":html_rows(main),"UNIT_ROWS":html_rows(s.unit_row(k) for k in PRIMARY),
        "HISTORY_ROWS":html_rows(s.history_row(k) for k in SCOPES),
        "CADENCE_ROWS":html_rows(month_rows),"SENSITIVITY_ROWS":html_rows(s.sensitivity_rows()),
        "CHART_DATA":json.dumps(chart_data(s),ensure_ascii=False,allow_nan=False,separators=(",",":")).replace("<","\\u003c"),
    }
    html=Path(__file__).with_name("dashboard.html.in").read_text(encoding="utf-8")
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
| Earlier spend and units | **Inconclusive** | No like-for-like earlier sales weeks or independent channel pair. |

The all-products answer is **{s.headline().lower()}**. The full-span CPI assumption supports relative spend outperformance. The observed series and the broad price result lack the joint evidence required for a correction call. Who is selling or being squeezed out, influencer or fear-driven selling, reprint effects on scalpers, and Walmart raffles are untested context.

## Retained sales coverage

{s.coverage_note()}

{markerrows}

The seller report contains {pre_sum} of actual reported GMV across 28 ranked groups in April 18–May 17, including mixed-year groups and presales. This is a 30-day context measure with a different denominator from the weekly proxy. The six-month workbook weekly counts came from The Lab TCG. No sales histories were newly acquired.

## Methods, sources and reproduction

- **Fitting.** A linear trend uses actual calendar-week positions. Each measure is rebased to its mean over the first four common observations for that fit. Four-lag Bartlett Newey–West intervals account for paired covariance through the difference series. Theil–Sen is the median pairwise slope. A confirmed price fall and a positive spread interval support correction when Theil–Sen agrees. A confirmed price fall and a nonpositive spread interval support collapse when Theil–Sen agrees. The ratio interval uses Fieller's method.
- **Real dollars.** BLS all-items CPI-U, unadjusted, base June 2026. The October 26 week touches November. November CPI was scheduled for December 10. October 2025 CPI is also unavailable in the frozen BLS series. [BLS CPI table](https://www.bls.gov/regions/mid-atlantic/data/consumerpriceindexhistorical_us_table.htm) · [Release calendar](https://www.bls.gov/schedule/news_release/cpi.htm)
- **Spend.** Sum printing-level units times the corresponding weekly mean TCGplayer Market Price. Quotes stand in for realized transaction prices. Covered quantities and matching are documented in the [weekly sales audit](data/sales_coverage_weekly.csv). Direct unit validation is limited to the four workbook checks. [TCGplayer Market Price](https://help.tcgplayer.com/hc/en-us/articles/213588017-TCGplayer-Market-Price) · [The Lab terms](https://thelabtcg.com/terms)
- **Price and release sources.** TCGplayer Market Price via TCGCSV and the PokeFolio mirror. Expansion dates were checked against the publisher schedule. Sealed Value and Trading Card Axis are context only. [TCGCSV archives](https://tcgcsv.com/faq) · [Publisher schedule](https://press.pokemon.com/en/Items/Schedule/Pokemon-Trading-Card-Game?types=3)

**Reproduce the publication** with Python 3.12 from this folder. The offline command regenerates the report, charts and tests from published derived CSVs.

@@@sh
python -m pip install -r requirements.txt
python -B scripts/rebuild.py --scratch ../.scratch
@@@

**Rebuild from local authorized sources** with a copy of the read-only input workbook and the 121 cached archives.

@@@sh
python -B scripts/rebuild.py --workbook ../study.xlsx --scratch ../.scratch
@@@

The optional @--refresh-public@ flag refreshes permitted public price and reference sources. It makes no calls for new sales histories. Raw inputs stay outside this publication. [Paired tests](data/spend_price_tests.csv) · [Individual trends](data/trends.csv) · [Coverage audit](data/missing_data_audit.csv) · [Archive fingerprints](data/source_manifest.csv)

Study and charts by **@Kramaramb**. [MIT code license](LICENSE) · [CC BY 4.0 derived data license](DATA_LICENSE.md)
"""
    (folder/"README.md").write_text(report.replace("@@@",chr(96)*3).replace("@--refresh-public@",chr(96)+"--refresh-public"+chr(96)),
                                  encoding="utf-8",newline="\n")


def render(folder,data):
    s=Study(data)
    render_charts(folder/"assets",s.weekly,s.history,s.cadence)
    readme(folder,s)
    dashboard(folder,s)
