"""Read aggregate-building inputs from a local, read-only study workbook."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import islice
from math import fsum, isclose, isfinite, sqrt
from statistics import mean, median
from xml.etree.ElementTree import fromstring
from zipfile import ZipFile

from metrics import END, EXCLUDED, SCOPES, START, WEEKS, WINDOW, change_pct, day, monday, weekly_deflators


@dataclass(frozen=True)
class Variant:
    product: int
    printing: str
    group: int
    segment: str
    cohort: str
    eligible: date
    release: date
    release_basis: str
    units: tuple
    prices: tuple
    first_feed: date | None
    latest_feed: date | None
    earlier_presale_units: int

    @property
    def is_fixed(self):
        return self.release <= START and all(p is not None for p in self.prices) and None not in self.units


def body(book, sheet):
    return islice(book[sheet].values, 1, None)


def read_variants(book):
    groups = {row[1]: row[0] for row in body(book, 'Set coverage')}
    evidence = {row[0]: row[7] for row in body(book, 'Catalog audit') if row[9] == 'In scope'}
    assert EXCLUDED <= set(groups.values())
    rows = []
    cells = book['Volume and price inputs'].values
    header = next(cells)
    size = len(WEEKS)
    quantity_headers, price_headers = header[15:15 + size], header[15 + size:15 + 2 * size]
    assert [x.removeprefix('Qty ') for x in quantity_headers] == [x.removeprefix('Market $ ') for x in price_headers]
    for row in cells:
        if row[0] is None:
            continue
        ident, _, printing, group, segment, cohort, first_eligible, status = row[:8]
        available = day(first_eligible)
        audited = evidence.get(ident)
        if audited is None:
            release, basis = available, 'price eligibility fallback'
        elif str(audited).isdigit():
            release, basis = date(int(audited), 1, 1), 'cohort-year proxy'
        else:
            release, basis = day(audited), 'dated release evidence'
        units = row[15:15 + size]
        prices = row[15 + size:15 + 2 * size]
        if status != 200 and any(q is not None for q in units):
            raise ValueError(f'Unexpected numeric units for unsuccessful response at {ident}/{printing}')
        if any(q is not None and (q < 0 or int(q) != q) for q in units):
            raise ValueError(f'Unexpected non-integer or negative units at {ident}/{printing}')
        if any(p is not None and (p <= 0 or not isfinite(p)) for p in prices):
            raise ValueError(f'Nonpositive or nonfinite workbook Market Price at {ident}/{printing}')
        rows.append(Variant(ident, printing, groups[group], segment, str(cohort), available,
                            release, basis, units, prices,
                            day(row[9]) if row[9] else None, day(row[10]) if row[10] else None,
                            int(row[14] or 0)))
    if len(set((r.product, r.printing) for r in rows)) != len(rows):
        raise ValueError('Duplicate product–printing labels in volume inputs')
    return rows


def catalog(variants):
    for r in sorted(variants, key=lambda item: (item.product, item.printing)):
        yield {'product_id': r.product, 'printing': r.printing, 'group_id': r.group,
               'segment': r.segment, 'release_cohort': r.cohort, 'price_eligible_from': r.eligible,
               'catalog_release_or_proxy': r.release, 'release_basis': r.release_basis,
               'fixed_panel': int(r.is_fixed)}


def assign_scopes(variants):
    cuts = {key: [] for key in SCOPES}
    for row in variants:
        keys = ['all', row.segment.lower(), row.cohort]
        if row.group not in EXCLUDED:
            keys.append('without')
        if row.is_fixed:
            keys.extend(('fixed', f'fixed_{row.segment.lower()}'))
        for key in keys:
            cuts[key].append(row)
    return cuts


# Each row holds counts and same-printing price sums for adjacent days. These
# fields can be added or subtracted across disjoint groups before re-chaining.
def read_daily_indexes(book):
    lookup = {}
    keep = {('All', 'All'), ('Sealed', 'All'), ('Singles', 'All')}
    keep |= {('All', y) for y in ('2023', '2024', '2025', '2026')}
    keep |= {('Group', str(g)) for g in EXCLUDED}
    for row in body(book, 'Daily index inputs'):
        series, cohort, d, original, quoted, matched, prior, current, basket = row
        key = (series, str(cohort))
        if key in keep and START <= day(d) <= END:
            lookup[key, day(d)] = (quoted, matched, prior or 0.0, current or 0.0, basket or 0.0, original)

    cuts = {'all': ('All', 'All'), 'sealed': ('Sealed', 'All'), 'singles': ('Singles', 'All'),
            **{cohort: ('All', cohort) for cohort in ('2023', '2024', '2025', '2026')},
            'without': ('All', 'All')}
    output = {}
    daily_rows = []
    for scope, key in cuts.items():
        index = 100.0
        weekly = defaultdict(list)
        for offset in range((END - START).days + 1):
            d = START + timedelta(days=offset)
            quoted, matched, prior, current, basket, original = lookup[key, d]
            if scope == 'without':
                removed = [lookup.get((('Group', str(g)), d), (0, 0, 0, 0, 0)) for g in sorted(EXCLUDED)]
                quoted, matched, prior, current, basket = (
                    value - sum(r[i] for r in removed) for i, value in enumerate((quoted, matched, prior, current, basket))
                )
            if offset:
                if min(prior, current, matched) <= 0:
                    raise ValueError(f'Missing daily Market Price overlap for {scope} at {d}')
                index *= current / prior
            if scope != 'without' and not isclose(index, original * 100 / lookup[key, START][5], rel_tol=3e-12):
                raise ValueError(f'Archived adjacent-day sums disagree with the cached index at {scope}/{d}')
            weekly[monday(d)].append((index, basket))
            daily_rows.append({'scope': scope, 'date': d, 'quoted_printings': quoted,
                               'overlap_printings': matched if offset else None,
                               'prior_overlap_usd': prior if offset else None,
                               'current_overlap_usd': current if offset else None,
                               'quote_basket_usd': basket, 'index_june_1_100': index})
        weekly_means = {week: (mean(p[0] for p in entries), mean(p[1] for p in entries))
                        for week, entries in weekly.items()}
        opening = mean(weekly_means[week][0] for week in WEEKS[:WINDOW])
        output[scope] = {week: (100 * level / opening, basket) for week, (level, basket) in weekly_means.items()}
    return output, daily_rows


def sales_weighted_fisher(variants):
    levels = [100.0]
    for i in range(1, len(WEEKS)):
        pairs = [(row.prices[i - 1], row.prices[i], row.units[i - 1], row.units[i])
                 for row in variants if row.prices[i - 1] is not None and row.prices[i] is not None
                 and row.units[i - 1] is not None and row.units[i] is not None]
        old_basket_then = fsum(p0 * q0 for p0, _, q0, _ in pairs)
        old_basket_now = fsum(p1 * q0 for _, p1, q0, _ in pairs)
        new_basket_then = fsum(p0 * q1 for p0, _, _, q1 in pairs)
        new_basket_now = fsum(p1 * q1 for _, p1, _, q1 in pairs)
        if not min(old_basket_then, old_basket_now, new_basket_then, new_basket_now):
            raise ValueError(f'No sold-unit overlap for the Fisher index at {WEEKS[i]}')
        levels.append(levels[-1] * sqrt((old_basket_now / old_basket_then) * (new_basket_now / new_basket_then)))
    basis = mean(levels[:WINDOW])
    return [100 * level / basis for level in levels]


def weekly_aggregates(cuts, daily_index, releases, cpi):
    launch = {monday(day(row['release_date'])) for row in releases}
    deflators = dict(weekly_deflators(cpi))
    for scope, variants in cuts.items():
        baskets = [fsum(row.prices[i] for row in variants if row.prices[i] is not None) for i in range(len(WEEKS))]
        basis = mean(baskets[:WINDOW])
        fisher_index = sales_weighted_fisher(variants)
        for i, week in enumerate(WEEKS):
            prices = [row.prices[i] for row in variants if row.prices[i] is not None]
            reports = [(row.units[i], row.prices[i]) for row in variants if row.units[i] is not None]
            units = sum(q for q, _ in reports) if reports else None
            matched = [(q, p) for q, p in reports if p is not None and q > 0]
            priced_units = sum(q for q, _ in matched) if reports else None
            spend = fsum(q * p for q, p in matched) if reports else None
            observed, carried = deflators[week]
            if scope in daily_index:
                price_index, basket = daily_index[scope][week]
                method = 'daily_matched_overlap'
            else:
                basket = baskets[i]
                price_index = 100 * basket / basis if basis else None
                method = 'constant_weekly_basket'
            yield {
                'scope': scope, 'week_start': week, 'week_end': week + timedelta(days=6),
                'launch_week': int(week in launch), 'nominal_spend': spend,
                'real_spend': spend * observed if spend is not None and observed is not None else None,
                'real_spend_carry': spend * carried if spend is not None and carried is not None else None,
                'units': units, 'priced_units': priced_units,
                'price_index': price_index, 'index_method': method, 'quote_basket_usd': basket,
                'sales_weighted_fisher': fisher_index[i],
                'sold_weighted_quote': spend / priced_units if priced_units else None,
                'median_quote': median(prices) if prices else None,
                'printings_quoted': len(prices), 'printings_with_qty_response': len(reports),
                'cpi_observed_factor': observed, 'cpi_carry_factor': carried,
            }


def check_cached_weeklies(book, weekly):
    by_scope = {(r['scope'], r['week_start']): r for r in weekly}
    old = list(islice(book['Weekly spend'].values, 30, 30 + len(WEEKS)))
    if len(old) != len(WEEKS):
        raise ValueError('Missing cached full-catalog weeklies')
    for week, cached in zip(WEEKS, old):
        label, cohort, week_end, index, _, fisher, _, _, nominal, units, priced, *tail = cached
        actual = by_scope['all', week]
        same_scope = label == 'All products' and cohort == 'All' and day(week_end) == week + timedelta(days=6)
        if not same_scope:
            raise ValueError(f'Unexpected cached rows at {week}')
        if not isclose(actual['nominal_spend'], nominal, abs_tol=0.005) or (actual['units'], actual['priced_units']) != (units, priced):
            raise ValueError(f'Weekly input reconstruction disagrees with cached spend or unit totals at {week}')
        if not isclose(actual['price_index'], index, abs_tol=1e-9):
            raise ValueError(f'Daily link reconstruction disagrees with the cached full price index at {week}')
        if not isclose(actual['sales_weighted_fisher'], fisher, abs_tol=1e-9):
            raise ValueError(f'Rebuilt sales-weighted Fisher index disagrees with the legacy index at {week}')
        if not isclose(by_scope['fixed', week]['nominal_spend'], tail[-1], abs_tol=0.005):
            raise ValueError(f'Fixed-catalog spend reconstruction disagrees with its cached total at {week}')


def sealed_cross_check(book):
    tracked, matched = defaultdict(dict), defaultdict(dict)
    for ident, _, _, _, _, week, panel, status, price, qty, *_ in body(book, 'Sealed sales inputs'):
        if status == 'Quote and count' and START <= day(week) <= END:
            tracked[day(week)][ident] = (price, qty)
            if panel == 'Yes':
                matched[day(week)][ident] = (price, qty)
    for scope, data in (('Sealed Value matched', matched), ('Sealed Value tracked', tracked)):
        previous = {}
        index = 100.0
        for week in WEEKS:
            current = data[week]
            overlap = sorted(previous.keys() & current.keys())
            if overlap:
                index *= fsum(current[k][0] for k in overlap) / fsum(previous[k][0] for k in overlap)
            yield {'scope': scope, 'week_start': week, 'products_with_quote_and_count': len(current),
                   'sales_count': sum(q for _, q in current.values()),
                   'estimated_spend': fsum(p * q for p, q in current.values()), 'price_index': index}
            previous = current


def axis_context(book):
    for row in islice(book['Singles spend context'].values, 5, 11):
        month, covered, sales, dollars, _, _, _, typical, *_ = row
        yield {'month': month, 'covered_days': covered, 'recorded_sales': sales, 'recorded_usd': dollars,
               'recorded_usd_per_day': dollars / covered, 'median_sale_usd': typical, 'source_url': row[-1]}


def diagnostics(book, variants, cuts, weekly):
    checks = list(islice(book['Sales coverage and checks'].values, 4, 9))
    nov27 = next(islice(book['November 27 check'].values, 5, None))
    sales_week = [r for r in weekly if r['scope'] == 'all']
    basket_open = {s: mean(r['quote_basket_usd'] for r in weekly
                          if r['scope'] == s and r['week_start'] in WEEKS[:WINDOW]) for s in ('sealed', 'all')}
    coverage_week = list(islice(book['Weekly spend'].values, 30, 30 + len(WEEKS)))
    cached_fixed = [r[-1] for r in coverage_week]
    cached_fixed_summary = next(islice(book['Spend by release year'].values, 5, None))
    rebuilt_fixed = [r['nominal_spend'] for r in weekly if r['scope'] == 'fixed']
    entries = {
        'catalog_products': len({r.product for r in variants}),
        'catalog_printings': len(variants),
        'products_with_sales_response': len({r.product for r in variants if None not in r.units}),
        'printings_without_sales_response': sum(all(q is None for q in r.units) for r in variants),
        'fixed_printings': len(cuts['fixed']),
        'fixed_cohort_year_proxy_printings': sum(r.release_basis == 'cohort-year proxy' for r in cuts['fixed']),
        'legacy_fixed_printings': cached_fixed_summary[12],
        'legacy_fixed_spend_change_pct': change_pct(mean(cached_fixed[:WINDOW]), mean(cached_fixed[-WINDOW:])),
        'max_fixed_weekly_difference_vs_legacy_usd': max(abs(a - b) for a, b in zip(rebuilt_fixed, cached_fixed)),
        'study_recorded_units': sum(r['units'] for r in sales_week),
        'study_priced_units': sum(r['priced_units'] for r in sales_week),
        'opening_sealed_quote_basket_share_pct': 100 * basket_open['sealed'] / basket_open['all'],
        'lowest_price_basket_coverage_pct': 100 * min(r[12] for r in coverage_week),
        'legacy_chart_validation_products': len({r[0] for r in checks}),
        'legacy_chart_validation_condition_weeks': sum(r[3] for r in checks),
        'legacy_chart_validation_official_units': sum(r[4] for r in checks),
        'legacy_chart_validation_feed_units': sum(r[5] for r in checks),
        'legacy_chart_validation_different_cells': sum(r[6] for r in checks),
        'legacy_chart_validation_absolute_unit_difference': sum(abs(r[5] - r[4]) for r in checks),
        'nov_27_partial_check_units': nov27[9],
        'nov_27_partial_check_estimated_usd': nov27[10],
        'nov_27_partial_check_spend_change_pct': 100 * nov27[3],
    }
    return [{'metric': key, 'value': value} for key, value in entries.items()]


def source_links(book, path):
    urls = set()
    with ZipFile(path) as workbook:
        files = set(workbook.namelist())
        for title in ('Methods and sources', 'TCGplayer sales reports'):
            sheet = book[title]._worksheet_path
            rels = sheet.replace('worksheets/', 'worksheets/_rels/') + '.rels'
            if rels in files:
                urls.update(link.get('Target') for link in fromstring(workbook.read(rels))
                            if link.get('TargetMode') == 'External')
    urls.update(r[11] for r in body(book, 'Set coverage') if r[11])
    urls.update(r['source_url'] for r in axis_context(book))
    return sorted(urls)
