# Pokémon TCG correction or collapse?

**Comparison** February 2024–May 2026 · **Test** June 1–November 22, 2026 · English TCGplayer · @Kramaramb

[Open the offline dashboard](index.html) · [Frozen protocol](scripts/protocol.json) · [Source manifest](data/source_manifest.csv)

## All products · Inconclusive

Through October 25, real estimated spend moved +9.5% and the price index moved +0.15%. The paired gap had a 95% interval of −10.3 to +29.1 pp. Holding October CPI through November, spend moved +29.0% and prices moved −1.7%. The gap was +30.7 points (+4.7 to +56.6 pp), and the price interval still included zero. New-set sales count as demand throughout the primary tests.

| Comparison | Weeks | Demand OLS (95% CI) | Price OLS (95% CI) | Demand − price (95% CI, pp) | Ratio (Fieller 95% CI) | Verdict |
| --- | --- | --- | --- | --- | --- | --- |
| All products · observed CPI | 21 | +9.5% (−10.1 to +29.1%) | +0.1% (−1.5 to +1.8%) | +9.4 (−10.3 to +29.1 pp) | 64.31 (unbounded) | Inconclusive |
| All products · held October CPI | 25 | +29.0% (+4.9 to +53.0%) | −1.7% (−4.2 to +0.9%) | +30.7 (+4.7 to +56.6 pp) | -17.19 (unbounded) | Inconclusive |
| Raw singles · observed CPI | 21 | −0.2% (−18.5 to +18.1%) | −20.3% (−22.7 to −18.0%) | +20.1 (+0.1 to +40.2 pp) | 0.01 (-0.82 to 1.00) | Supports correction |
| Raw singles · held October CPI | 25 | +1.7% (−11.4 to +14.8%) | −26.3% (−29.2 to −23.3%) | +28.0 (+12.6 to +43.3 pp) | -0.06 (-0.52 to 0.47) | Supports correction |
| Sealed · observed CPI | 21 | +23.4% (−8.9 to +55.6%) | +6.0% (+4.6 to +7.5%) | +17.3 (−14.1 to +48.8 pp) | 3.87 (-1.73 to 8.34) | Inconclusive |
| Sealed · held October CPI | 25 | +67.8% (+17.8 to +117.8%) | +5.7% (+3.6 to +7.9%) | +62.0 (+10.8 to +113.3 pp) | 11.82 (2.53 to 29.24) | Inconclusive |

The comparison uses all common weekly observations for each pair. The 21-week observed-CPI fit ends October 25. The 25-week case holds October's CPI for days in November. A ratio of spending change to price change below one implies outperformance when prices fall. When the price interval spans zero, the ratio can be unbounded. The paired spread avoids dividing by an uncertain price slope.

| Catalog | Observed CPI spend | Paired price | Spread | 25-week held-CPI spend | Paired price |
| --- | --- | --- | --- | --- | --- |
| All products | −2.1% | −0.4% | −2.8 pp | +15.4% | −1.8% |
| Raw singles | −7.1% | −21.3% | +12.9 pp | −1.5% | −27.1% |
| Sealed | +18.0% | +5.9% | +12.2 pp | +41.2% | +5.7% |

Observed real spend OLS and Theil–Sen disagree in direction for all products. In singles, the price decline is clear and the observed paired gap just excludes zero at +0.08 percentage points. Sealed prices rose in both fits. The result therefore differs by product type.

![All-products spend and price trends](assets/spend-vs-price.png)

Market Price uses 147 weekly snapshots from Feb 8, 2024 to Nov 27, 2026. Workbook spend and units cover weeks ending Jun 7, 2026 to Nov 22, 2026. TCGplayer’s 1-year sales history adds data for weeks ending Dec 7, 2025 to May 31, 2026. For these weeks, estimated spend uses reported units matched to archived Market Prices and is expressed in June 2026 dollars. The dashboard's Weekly spend versus price chart uses the linked archive index and shows each snapshot date on hover or keyboard focus. The additional archive dates link to adjacent Friday observations on matching eligible product and printing keys. The tests and figure above use the original workbook weeks and weekly averages of the workbook's daily price index. [TCGplayer collection coverage](data/tcgplayer_annual_weekly.csv).

## Release cadence and weight

One or two expansions were at most eight weeks old in 24 of 25 test weeks and 107 of 121 comparison weeks. Recent expansion quote weight was lighter. The monthly median was 2.4% versus 6.0% earlier (−3.6 percentage points). Recent expansions represented 24.8% of test-period estimated spend. The earlier release-weight comparison uses market quotes.

There were 3 verified expansion launches and 12 dated major sealed-family events across six test months. The comparison contains 15 expansion launches and 71 major sealed-family events across 28 months. The monthly quote-weight comparison remains lighter against January 2025–May 2026 and lighter against prior June–November months. The historical interquartile range was 4.3%–8.8%. The test median was 2.4%.

The 25-week test expansion share was 12.8% of recorded units. Adding recently released major sealed products outside those expansion groups gives 26.4% of estimated spend, using the union to prevent double counting. October's recent expansion spend share was 36.1%. Earlier spend and unit shares remain untested.

The cadence counts are scoped to verified English expansion releases and dated major sealed products in the workbook. Cases, displays and similar packaging are excluded from the major-event count. One group/date/family constitutes one event. Product dates and variant coverage are uneven. The calendar uses Friday months, with November truncated after the week ending November 22. The eight-week window includes launch week. The Classic Collection is linked to 30th Celebration for cadence weights.

[Monthly cadence](data/release_cadence_monthly.csv) · [Weekly quote, spend and unit shares](data/release_cadence_weekly.csv) · [Weight sensitivity](data/release_weight_comparison.csv) · [Dated events](data/release_events.csv)

![Weekly new-release weights](assets/release-cadence.png)

## Are more units changing hands?

| Catalog | Weeks | Units OLS (95% CI) | Price OLS (95% CI) | Verdict |
| --- | --- | --- | --- | --- |
| All products | 25 | +8.2% (−0.7 to +17.0%) | −1.7% (−4.2 to +0.9%) | Inconclusive |
| Raw singles | 25 | +7.3% (−1.4 to +16.1%) | −26.3% (−29.2 to −23.3%) | Inconclusive |
| Sealed | 25 | +37.9% (+5.8 to +70.0%) | +5.7% (+3.6 to +7.9%) | Inconclusive |

Recorded unit counts rose in the full catalog point estimate. Its 95% interval includes zero. Singles units are also uncertain despite falling prices. Sealed recorded more units with rising prices. The units criterion is inconclusive across the three all-product cuts.

## Price backdrop and actual observed peaks

The full Friday index peaked on May 29, 2026. November averaged −0.9% from that peak. The observed singles peak was Feb 9, 2024, with a −48.1% linked change by November. Only 18.6% of November singles quote value matched across that peak and all November Fridays. The exact matching subset moved +116.5%. Sealed moved +6.3% from its May 29, 2026 peak. The 2024 snapshots cover 2,984–5,270 related printings per week and 24.1%–39.8% of the November quote-value reference.

| Catalog | Observed peak date | Peak index | Nov. mean vs peak | Nov. 20 vs peak | Exact match quote value | Exact match Nov. vs peak |
| --- | --- | --- | --- | --- | --- | --- |
| All products | May 29, 2026 | 98.4 | −0.9% | −1.9% | 76.6% | +0.8% |
| Two launches excluded | May 29, 2026 | 98.4 | +0.5% | −0.1% | 84.6% | +0.8% |
| Fixed June catalog | May 29, 2026 | 98.3 | −0.3% | −0.9% | 99.5% | −0.3% |
| Raw singles | Feb 9, 2024 | 143.1 | −48.1% | −48.9% | 18.6% | +116.5% |
| Sealed | May 29, 2026 | 98.6 | +6.3% | +5.4% | 78.3% | +8.5% |
| Fixed June singles | Feb 9, 2024 | 143.9 | −47.3% | −48.2% | 26.3% | +116.5% |
| Fixed June sealed | May 29, 2026 | 98.5 | +7.5% | +7.2% | 99.5% | +7.5% |
| 2023 releases | May 29, 2026 | 98.4 | +10.2% | +9.9% | 72.6% | +4.9% |
| 2024 releases | May 29, 2026 | 98.2 | +9.1% | +9.2% | 94.6% | +8.1% |
| 2025 releases | Jan 17, 2025 | 124.9 | −19.8% | −20.4% | 8.6% | −12.2% |
| 2026 releases | Jan 9, 2026 | 150.9 | −54.9% | −56.2% | 0.5% | +1.0% |

Each peak is the highest actual Friday linked-index level in the comparison period. November uses the three completed November Fridays, with November 20 also shown separately. The index links adjacent positive quotes on identical product and printing keys. Date-eligible entrants enter the basket as data become available. The exact-match column recomputes the peak-to-November change on printings with every November quote and a quote at the peak date. The older singles result is composition-sensitive. Prices in the test table use weekly averages from the workbook's daily index, while this backdrop uses a consistent Friday frequency.

Recovered the 121 cached TCGCSV Fridays from February 9, 2024 through May 29, 2026. The workbook supplies all 25 test Fridays. For the 19 independently redownloaded Fridays, 193,664 matched quotes had 0 discrepancies. 31 printings had archived prices at least 182 days before their assigned release or proxy, so dates and coverage should be considered when reading historical comparisons.

![Historical weekly linked prices](assets/historical-prices.png)

![Historical cohorts](assets/historical-cohorts.png)

## Sensitivity and strongest counterargument

The two-set-excluded cut lost 41.5% of fitted real spend. The fixed June catalog lost 50.9%, and its full-span spend and units tests support collapse under the fixed-basket definition. The primary measures include real buying of new sets, so the cuts answer different questions.

| Comparison | Weeks | Demand OLS (95% CI) | Price OLS (95% CI) | Demand − price (95% CI, pp) | Ratio (Fieller 95% CI) | Verdict |
| --- | --- | --- | --- | --- | --- | --- |
| All products · observed CPI, drop launch weeks | 19 | +4.0% (−12.5 to +20.5%) | +0.2% (−1.4 to +1.8%) | +3.9 (−13.4 to +21.2 pp) | 25.39 (unbounded) | Inconclusive |
| All products · held CPI, drop launch weeks | 22 | +21.1% (−5.6 to +47.9%) | −1.6% (−4.2 to +1.1%) | +22.7 (−6.3 to +51.7 pp) | -13.42 (unbounded) | Inconclusive |
| Raw singles · observed CPI, drop launch weeks | 19 | −4.3% (−22.7 to +14.2%) | −20.3% (−22.6 to −17.9%) | +16.0 (−4.2 to +36.2 pp) | 0.21 (-0.65 to 1.23) | Inconclusive |
| Raw singles · held CPI, drop launch weeks | 22 | −1.3% (−15.8 to +13.3%) | −26.0% (−29.0 to −23.0%) | +24.7 (+7.7 to +41.7 pp) | 0.05 (-0.47 to 0.67) | Supports correction |
| Sealed · observed CPI, drop launch weeks | 19 | +15.9% (−5.1 to +36.8%) | +6.0% (+4.6 to +7.4%) | +9.8 (−11.0 to +30.6 pp) | 2.63 (-0.88 to 6.18) | Inconclusive |
| Sealed · held CPI, drop launch weeks | 22 | +53.0% (+0.1 to +105.8%) | +5.8% (+3.5 to +8.0%) | +47.2 (−7.3 to +101.7 pp) | 9.18 (0.01 to 27.45) | Inconclusive |
| Two launches excluded · observed CPI | 21 | −36.0% (−52.1 to −19.9%) | +0.1% (−1.7 to +1.8%) | −36.1 (−51.4 to −20.7 pp) | -492.47 (unbounded) | Inconclusive |
| Two launches excluded · held CPI | 25 | −41.5% (−56.0 to −27.0%) | −1.3% (−3.4 to +0.9%) | −40.2 (−54.2 to −26.3 pp) | 32.65 (unbounded) | Inconclusive |
| Two launches excluded · held CPI, drop launch weeks | 22 | −38.5% (−52.8 to −24.3%) | −1.2% (−3.3 to +1.0%) | −37.4 (−51.5 to −23.3 pp) | 33.45 (unbounded) | Inconclusive |
| Two launches excluded · units | 25 | −24.7% (−32.6 to −16.8%) | −1.3% (−3.4 to +0.9%) | −23.4 (−31.0 to −15.9 pp) | 19.42 (unbounded) | Inconclusive |
| Two launches excluded · units, drop launch weeks | 22 | −23.5% (−31.6 to −15.4%) | −1.2% (−3.3 to +1.0%) | −22.3 (−30.4 to −14.3 pp) | 20.40 (unbounded) | Inconclusive |
| Fixed June catalog · observed CPI | 21 | −46.8% (−55.6 to −38.0%) | −0.703% (−2.618 to +1.211%) | −46.1 (−56.1 to −36.1 pp) | 66.56 (unbounded) | Inconclusive |
| Fixed June catalog · held CPI | 25 | −50.9% (−60.7 to −41.1%) | −2.218% (−4.433 to −0.004%) | −48.6 (−60.2 to −37.1 pp) | 22.93 (9.68 to 13317.51) | Supports collapse |
| Fixed June catalog · held CPI, drop launch weeks | 22 | −50.5% (−60.7 to −40.2%) | −2.103% (−4.337 to +0.131%) | −48.4 (−60.3 to −36.5 pp) | 24.01 (unbounded) | Inconclusive |
| Fixed June catalog · units | 25 | −36.1% (−42.7 to −29.5%) | −2.218% (−4.433 to −0.004%) | −33.9 (−42.0 to −25.8 pp) | 16.27 (7.10 to 9165.67) | Supports collapse |
| Fixed June catalog · units, drop launch weeks | 22 | −36.2% (−42.6 to −29.9%) | −2.103% (−4.337 to +0.131%) | −34.1 (−42.0 to −26.2 pp) | 17.22 (unbounded) | Inconclusive |

The fixed June cut retains printings released by June 1 with saved quantities and market quotes in every week. The two-set exclusion removes TCGplayer groups 24722 and 24831, retaining the separately cataloged Classic Collection. Dropping the three expansion launch weeks keeps the rest of each set's activity in the series. The fixed-catalog price interval crosses zero after those weeks are dropped.

In the observed-CPI all-products test, changing the price measure to the matched sales-weighted Fisher index supports correction. That result depends on sales weights. The median quote weights each printing equally. The average quote on sold units changes with the sales mix.

| Comparison | Weeks | Demand OLS (95% CI) | Price OLS (95% CI) | Demand − price (95% CI, pp) | Ratio (Fieller 95% CI) | Verdict |
| --- | --- | --- | --- | --- | --- | --- |
| Sales-weighted Fisher | 21 | +9.5% (−10.1 to +29.1%) | −42.1% (−46.6 to −37.5%) | +51.6 (+32.5 to +70.7 pp) | -0.23 (-0.72 to 0.24) | Supports correction |
| Median printing quote | 21 | +9.5% (−10.1 to +29.1%) | +9.2% (+8.0 to +10.4%) | +0.3 (−19.3 to +19.9 pp) | 1.04 (-1.12 to 3.19) | Inconclusive |
| Average quote on sold units | 21 | +9.5% (−10.1 to +29.1%) | +4.0% (−6.9 to +14.8%) | +5.6 (−6.6 to +17.7 pp) | 2.41 (unbounded) | Inconclusive |

![Secondary real-spend cuts](assets/sensitivity-spend.png)

## Verdict by criterion

| Criterion | Verdict | Basis |
|---|---|---|
| All-products observed real spend versus price | **Inconclusive** | Gap +9.4 pp. 95% interval −10.3 to +29.1 pp. Price decline unconfirmed. |
| All-products held-CPI sensitivity | **Inconclusive** | Spend outperformed by +30.7 pp. The price interval includes zero. |
| All-products units | **Inconclusive** | Units +8.2% (−0.7 to +17.0%). |
| Raw singles | **Supports correction** | Observed real spend held up better than the falling price index. Unit growth remains uncertain. |
| Sealed | **Inconclusive** | Prices rose. A declining-price classification does not apply. |
| Release comparison | **Inconclusive for demand typicality** | Recent sets carried lighter quote weight. Their earlier spend weight is unavailable. |
| Historical price backdrop | **Inconclusive for the market regime** | The overall November index was close to its pre-June peak. Singles and sealed diverged. |
| Earlier spend and units | **Inconclusive** | The paired tests use the original workbook weeks. An independent channel comparison remains unavailable. |

The all-products answer is **inconclusive**. The full-span CPI assumption supports relative spend outperformance. The observed series and the broad price result lack the joint evidence required for a correction call. Who is selling or being squeezed out, influencer or fear-driven selling, reprint effects on scalpers, and Walmart raffles are untested context.

## Retained sales coverage

The workbook records catalog sales for 25 weeks from June 1 through November 22, 2026. 7,555–8,134 eligible product IDs have a numeric count each week, including zeros. The earliest saved feed date is Sep 8, 2025, a date marker.

| Workbook evidence | First date | Last date | Time grain | Observations |
| --- | --- | --- | --- | --- |
| Saved catalog quantity columns | 2026-06-01 | 2026-11-22 | completed weeks | 25 |
| First feed week with sale | 2025-09-08 | 2026-11-16 | date markers | 10915 |
| Latest feed week with sale | 2025-09-08 | 2026-11-23 | date markers | 10915 |
| Earlier presale quantities | — | — | undated totals | 43127 |
| Sealed Value workbook sample | 2026-06-01 | 2026-11-22 | completed weeks | 25 |
| Official April–May TCGplayer seller report | 2026-04-18 | 2026-05-17 | 30-day set aggregates | 28 |
| Trading Card Axis workbook context | 2026-06-01 | 2026-11-27 | months or partial month | 6 |
| Daily late-cutoff workbook check | 2026-10-26 | 2026-11-27 | days | 33 |
| Like-for-like September–November 2025 and 2026 | 2025-09-01 | 2026-11-22 | paired completed weeks | 0 |

The seller report contains $14.40M of actual reported GMV across 28 ranked groups in April 18–May 17, including mixed-year groups and presales. This is a 30-day context measure with a different denominator from the weekly proxy. The six-month workbook weekly counts came from The Lab TCG.

## Methods, sources and reproduction

- **Fitting.** A linear trend uses actual calendar-week positions. Each measure is rebased to its mean over the first four common observations for that fit. Four-lag Bartlett Newey–West intervals account for paired covariance through the difference series. Theil–Sen is the median pairwise slope. A confirmed price fall and a positive spread interval support correction when Theil–Sen agrees. A confirmed price fall and a nonpositive spread interval support collapse when Theil–Sen agrees. The ratio interval uses Fieller's method.
- **Real dollars.** BLS all-items CPI-U, unadjusted, base June 2026. The October 26 week touches November. November CPI was scheduled for December 10. October 2025 CPI is also unavailable in the frozen BLS series. [BLS CPI table](https://www.bls.gov/regions/mid-atlantic/data/consumerpriceindexhistorical_us_table.htm) · [Release calendar](https://www.bls.gov/schedule/news_release/cpi.htm)
- **Spend.** Sum printing-level units times the corresponding weekly mean TCGplayer Market Price. Quotes stand in for realized transaction prices. The workbook preserves four direct unit checks. The annual collection uses the headed Chromium collector in scripts/collect_tcgplayer_annual.py and matches English SKU quantities to the study catalog in scripts/tcgplayer_annual.py. The collection CSV records the number of eligible, requested, and reporting products, the priced quantity, and the overlap with workbook quantities for each week. [Weekly workbook sales audit](data/sales_coverage_weekly.csv) · [TCGplayer Market Price](https://help.tcgplayer.com/hc/en-us/articles/213588017-TCGplayer-Market-Price) · [The Lab terms](https://thelabtcg.com/terms)
- **Price and release sources.** TCGplayer Market Price via TCGCSV and the PokeFolio mirror. Expansion dates were checked against the publisher schedule. Sealed Value and Trading Card Axis are context only. [TCGCSV archives](https://tcgcsv.com/faq) · [Publisher schedule](https://press.pokemon.com/en/Items/Schedule/Pokemon-Trading-Card-Game?types=3)

**Reproduce the publication** with Python 3.12 from this folder. The offline command regenerates the report, charts and tests from published derived CSVs.

```sh
python -m pip install -r requirements.txt
python -B scripts/rebuild.py --scratch ../.scratch
```

**Rebuild from local authorized sources** with a copy of the read-only input workbook and the cached price archives. The long chart uses the archived comparison Fridays and any cached chart boundary snapshots listed in the source manifest.

```sh
python -B scripts/rebuild.py --workbook ../study.xlsx --scratch ../.scratch
```

The optional `--refresh-public` flag refreshes permitted public price and reference sources. Rebuilds use the derived TCGplayer annual-weekly CSV when available in the aggregates directory. Raw inputs stay outside this publication. [Paired tests](data/spend_price_tests.csv) · [Individual trends](data/trends.csv) · [Coverage audit](data/missing_data_audit.csv) · [Archive fingerprints](data/source_manifest.csv)

Study and charts by **@Kramaramb**. [MIT code license](LICENSE) · [CC BY 4.0 derived data license](DATA_LICENSE.md)
