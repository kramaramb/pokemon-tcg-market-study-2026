# Pokémon TCG market study, May–November 2026

[@Kramaramb](https://x.com/Kramaramb)

Interactive dashboard: https://kramaramb.github.io/pokemon-tcg-market-study-2026/

This repository is the open-source release of a study of the English-language Pokémon Trading Card Game catalog on TCGplayer, from Scarlet & Violet Base through Delta Reign. It publishes derived weekly indexes, coverage tables, methods, and dashboards. It does not republish raw per-product TCGplayer or TCGCSV price or sales rows.

## The question

The bear-market claim predicts that market prices and spend both decline. The alternative predicts that estimated spend outpaces prices.

The headline comparison is the full tracked catalog, including eligible new releases as they appear. It uses four-week averages for June 1–28 and October 26–November 22, 2026, across 25 completed Monday–Sunday sale weeks (June 1 through November 22). Daily price observations through November 27 are included in the catalog price indexes; a separate late-cutoff spend check is also reported.

## Headline findings

For the full catalog (all products, all release years, including eligible launches):

- Estimated spend went from about $2.94 million per week to $3.83 million per week, **+30.5%**.
- The market price index moved **−1.4%**.
- Units sold moved **+3.4%**.
- Estimated spend outpaced the price index by **31.9 percentage points**.

The same comparison on the fixed June 1 catalog (printings already released by June 1, with a complete run of quoted weeks) shows a price move of **−1.7%** and estimated spend of **−44.1%**. Later releases account for the difference between the tracked-catalog spend increase and the fixed-catalog spend decline.

A separate daily check through November 27, included so that Black Friday is in the window, shows estimated spend **+48.2%** and prices **−2.0%**. The main dashboard and the figures above use the same weekly method at both ends of the comparison.

These percentages are the study’s published rounded figures. `python3 scripts/verify_headline.py` recomputes the exact values from the CSVs.

## Method

Definitions below follow the study’s Methods and sources sheet (`data/methods_and_sources.csv`). They are not restated from memory.

**Catalog.** TCGCSV English Pokémon category 3. Products have distinct numeric IDs, including individual cards, sealed packaging, and multiple versions. Miscellaneous Cards & Products (MCAP, TCGplayer group 2374) eligible sealed and singles count once in the total. Cases are included in the headline; a case-excluded sensitivity is shown in the tables.

**Study range.** Scarlet & Violet Base (March 31, 2023) through Delta Reign (November 6, 2026). Physical product releases within the eligible groups can enter through November 27.

**Price feed.** TCGplayer Market Price in USD, which derives from recent sales. TCGCSV relays TCGplayer’s catalog and `marketPrice` by product and printing. Only positive quotes are used. Daily snapshots come from PokeFolio’s TCGCSV mirror, with original TCGCSV archives filling a mirror gap. `data/snapshot_manifest.csv` lists the exact download URLs and SHA-256 digests.

**Daily price index.** The first eligible observation is set to 100. Each day multiplies the prior index by the sum of current overlap quotes divided by the sum of prior quotes for those same rows. A new SKU’s first price leaves the level of the index unchanged.

**Weekly price measure.** The main price measure averages those daily chained market indexes within each week. Additional price measures use covered printings or a Fisher index weighted by matched sales quantities. On the weekly dashboard charts, **100 is the average of the first four completed weeks** (June 1–28).

**Spend.** For the catalog-wide volume estimate, spend sums eligible units sold times the same printing’s mean daily TCGplayer Market Price for the week. One printing-level market price values all conditions. An NM/Unopened sensitivity limits the units to those conditions. Weekly spend can differ from paid order totals because of actual sale prices and multipiece orders. Recorded units without a quote stay in unit totals and do not contribute to main estimated spend. Launch weeks can include presales within that week.

**Tracked vs fixed assortment.** The tracked assortment includes newly released products as they appear. Its price index links week-over-week overlaps, and its estimated spend sums all observed eligible rows. The fixed catalog keeps printings released by June 1 that have market quotes in every full week (and a sales response, as the methods sheet describes).

The comparison is descriptive.

## Coverage

The study scanned 10,028 TCGplayer product records in 44 catalog groups. 8,220 products qualified, including 585 MCAP entries. Sales histories covered 10,924 of 10,933 market-priced printings. Weekly market prices matched 99.94% of recorded units (13,675,802 of 13,684,042 units).

Official TCGplayer history charts were checked across 4 products and 350 condition-weeks. 3 cells differed, with 7 units of absolute difference among 10,153 official units. Details are in `data/sales_coverage_official_chart_checks.csv`.

## Limitations

- Estimated spend is merchandise dollars implied by units × market quote, not TCGplayer gross merchandise value or paid order totals.
- A single printing-level market price is applied across conditions in the main spend series.
- Some MCAP release dates remain unverified. The catalog audit records the basis used for each product.
- The headline includes cases; excluding them is a sensitivity, not the headline.
- A curated Sealed Value sample of ETBs, booster bundles, booster boxes, and collection products is reported separately. That sample is not the catalog-wide spend series, and the Sealed Value snapshot used here had no Delta Reign observations.
- Trading Card Axis monthly singles dollars are a cross-check only. That ledger includes raw and graded sales, and its captured mix changes across months.
- Comparable catalog-wide TCGplayer gross spend for singles and MCAP would require dated completed-sale amounts and sold quantities, or trustworthy SKU-by-period dollar totals. Those are not in this release.

## Sources

Market prices and catalog identifiers originate from [TCGplayer](https://www.tcgplayer.com/). Catalog and price archives are relayed by [TCGCSV](https://tcgcsv.com/). Daily snapshots used in this study also came from [PokeFolio’s TCGCSV mirror](https://github.com/landonrroy/pokefolio-data). This release is not affiliated with or endorsed by those sources.

Other sources cited in the methods sheet include the Pokémon Company’s release calendar, Celadon, Bulbapedia, Pokémon.com, Sealed Value (sealed sample only), Trading Card Axis (singles context), official TCGplayer sales reports, and The Lab TCG’s public sales-count API documentation. URLs are in `data/methods_and_sources.csv`.

## What’s in this repository, and what is not

Included: derived and aggregated tables (weekly indexes, summaries, coverage, catalog audit, methods, snapshot manifest), a product list with IDs and group IDs only (no prices), the dashboards, and a short verification script.

Not included: the original Excel workbook’s raw per-product sheets — weekly quantities and market prices by product (`Volume and price inputs`), per-SKU price history (`SKU price history`), and per-SKU sealed weekly quotes and counts (`Sealed sales inputs`). Those rows mirror third-party TCGplayer / TCGCSV (and Sealed Value) product-level data. The product list and snapshot manifest are here so the derived series can be rebuilt from the originals.

## How to reproduce the headline

From the repository root, with Python 3 and no third-party packages:

```bash
python3 scripts/verify_headline.py
```

The script reads `data/weekly_indexes.csv` and `data/dashboard_headline.csv`, recomputes the four-week opening and closing averages for the full catalog, and checks the published rounded figures (+30.5% spend, −1.4% prices, +3.4% units, 31.9 point gap).

To rebuild the underlying quotes from source, use `data/product_list.csv` for in-scope product and group IDs and `data/snapshot_manifest.csv` for snapshot URLs and SHA-256 digests from TCGCSV and the PokeFolio mirror. This repository does not ship a full rebuild pipeline.

The phone-friendly dashboard is `index.html` (GitHub Pages). `dashboard-desktop.html` is the original desktop dashboard. Both read the same embedded data object that is also exported as `data/dashboard_data.json`.

## File map

| Path | What it is |
| --- | --- |
| `index.html` | Mobile dashboard (GitHub Pages home) |
| `dashboard-desktop.html` | Original desktop dashboard |
| `data/dashboard_data.json` | Embedded dashboard data object |
| `data/weekly_indexes.csv` | Weekly price, spend, and units indexes, plus spend and unit levels, by scope, release year, and membership mode (`include_launches` or `fixed`) |
| `data/dashboard_headline.csv` | Opening-to-closing four-week averages from the study Dashboard sheet |
| `data/group_summaries.csv` | Opening, closing, and change fields exported from the dashboard data object |
| `data/weekly_spend.csv` | Full weekly estimates by scope, release year, and set, including dollar and unit levels |
| `data/weekly_spend_all_products.csv` | Compact 25-week series for the full catalog, including fixed-catalog units |
| `data/spend_by_release_year.csv` | Price, spend, unit, and sensitivity results by scope and release year |
| `data/price_cohorts.csv` | Chained, fixed-endpoint, and median price moves by scope and cohort |
| `data/sales_coverage_by_scope.csv` | Sales-history and price-basket coverage by scope, year, and set |
| `data/sales_coverage_official_chart_checks.csv` | Official TCGplayer chart vs feed unit checks |
| `data/set_coverage.csv` | Catalog groups scanned, in-scope counts, and group-level price moves |
| `data/catalog_audit.csv` | Product-level scope, segment, cohort, and release-evidence audit (no prices) |
| `data/product_list.csv` | Product ID, name, group ID, and group name only |
| `data/daily_index_inputs.csv` | Daily chained indexes and overlap-basket totals by series and cohort |
| `data/november_27_check_summary.csv` | Late-cutoff (through November 27) spend and price check |
| `data/november_27_daily_vs_weekly.csv` | Daily vs weekly unit totals for the late window |
| `data/november_27_daily_inputs.csv` | Daily units and estimated spend used in that check |
| `data/sealed_spend.csv` | Sealed Value sample price and spend comparisons |
| `data/sealed_spend_later_releases.csv` | Later sealed products’ contribution to late-window spend |
| `data/sealed_weekly_series.csv` | Weekly series for the sealed sample |
| `data/readout_sealed_sample.csv` | Sealed-sample summary from the Readout sheet |
| `data/readout_price_by_release_year.csv` | Price moves by release year from the Readout sheet |
| `data/singles_spend_context.csv` | Trading Card Axis monthly singles context |
| `data/tcgplayer_sales_reports_may_cohorts.csv` | Official April 18–May 17 reported dollars by cohort |
| `data/tcgplayer_sales_reports_set_detail.csv` | Official May actuals and November ranks by group |
| `data/tcgplayer_sales_reports_matched_singles_prices.csv` | Matched top-selling singles price baskets, June vs October |
| `data/snapshot_manifest.csv` | Snapshot URLs and SHA-256 digests |
| `data/methods_and_sources.csv` | Methods sheet, including source URLs |
| `scripts/verify_headline.py` | Recomputes the headline from the CSVs |
| `assets/` | Chart images used in the announcement |

## License

Data, dashboards, charts, and documentation are licensed under [CC BY 4.0](DATA_LICENSE.md). Code in `scripts/` is licensed under the [MIT License](LICENSE).
