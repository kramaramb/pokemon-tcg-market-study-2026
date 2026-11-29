"""Aggregate cached TCGplayer annual SKU buckets and matched Market Price quotes."""

import argparse
import json
import sys
from collections import defaultdict
from datetime import date, timedelta
from math import fsum, isfinite
from pathlib import Path
from zipfile import BadZipFile

import numpy as np

from historical import eligibility, matrix
from metrics import WEEKS, day, monday, number, read_csv, weekly_deflators, write_csv
from provenance import sha256
from weekly_archives import archive_paths, baseline_dates, study_dates
from workbook import read_variants


ROOT = Path(__file__).resolve().parents[1]
SCOPES = ('all', 'singles', 'sealed')
CONDITIONS = {
    'singles': frozenset(('near mint', 'lightly played', 'moderately played', 'heavily played', 'damaged')),
    'sealed': frozenset(('unopened',)),
}
WEEK = timedelta(days=7)
SUNDAY = timedelta(days=6)
FRIDAY = timedelta(days=4)


def quantity(value):
    if type(value) is int and value >= 0:
        return value
    if isinstance(value, str) and value.isdecimal():
        return int(value)
    raise ValueError(f'invalid quantitySold {value!r}')


def product_quantities(path, catalog_printings, incomplete_week):
    """Return numeric quantities by matching printing key and start date."""
    with path.open(encoding='utf-8-sig') as source:
        payload = json.load(source)
    if not isinstance(payload, dict) or 'result' not in payload:
        raise ValueError('unexpected annual response envelope')
    result = payload['result']
    if result is None and payload.get('count') == 0:
        return {}
    if not isinstance(result, list) or payload.get('count') != len(result):
        raise ValueError('unexpected annual response envelope')
    totals = defaultdict(int)
    seen = {}
    for sku in result:
        printing = catalog_printings.get((sku.get('variant') or '').strip().casefold())
        if printing is None or (sku.get('language') or '').strip().casefold() != 'english':
            continue
        idx, segment = printing
        if (sku.get('condition') or '').strip().casefold() not in CONDITIONS[segment]:
            continue
        if not sku.get('skuId'):
            raise ValueError('missing skuId on a matching series')
        sku_id = str(sku['skuId'])
        for bucket in sku['buckets']:
            week = date.fromisoformat(bucket['bucketStartDate'])
            if week.weekday() != 0:
                raise ValueError(f'annual bucket does not start on Monday: {week}')
            value = bucket.get('quantitySold')
            if week >= incomplete_week or value in (None, ''):
                continue
            units = quantity(value)
            source_key = sku_id, week
            match = idx, units
            if source_key in seen:
                if seen[source_key] != match:
                    raise ValueError(f'conflicting duplicate SKU {sku_id} at {week}')
                continue
            seen[source_key] = match
            totals[idx, week] += units
    return totals


def cached_quantities(responses, requests, catalog, incomplete_week):
    keys = defaultdict(dict)
    releases = []
    for idx, row in enumerate(catalog):
        segment = row['segment'].casefold()
        printing = row['printing'].casefold()
        product_printings = keys[int(row['product_id'])]
        if segment not in CONDITIONS or printing in product_printings:
            raise ValueError(f'invalid or duplicate catalog key {row}')
        product_printings[printing] = idx, segment
        releases.append(day(row['catalog_release_or_proxy']))

    statuses = {int(row['product_id']): row['status'] for row in read_csv(requests)} if requests else {}
    attempted = set(statuses)
    responded = set()
    by_week = defaultdict(dict)
    invalid = []
    for path in sorted(responses.glob('*.json')):
        if not path.stem.isdecimal():
            continue
        product = int(path.stem)
        if product not in keys or product in responded:
            continue
        attempted.add(product)
        try:
            records = product_quantities(path, keys[product], incomplete_week)
        except (OSError, ValueError, TypeError, AttributeError, KeyError) as error:
            invalid.append((product, str(error)))
            statuses[product] = 'invalid_payload'
            continue
        responded.add(product)
        for (idx, week), units in records.items():
            if releases[idx] <= week + SUNDAY:
                by_week[week][idx] = units
    for product, reason in invalid[:5]:
        print(f'Unusable response for {product}: {reason}', file=sys.stderr)
    if invalid:
        print(f'{len(invalid)} saved responses were unusable', file=sys.stderr)
    not_found = {product for product, status in statuses.items() if status == '404'} - responded
    return by_week, attempted, responded, not_found, releases


def saved_weekly_means(path, fingerprint, columns):
    if not path.is_file():
        return {}
    try:
        with np.load(path, allow_pickle=False) as saved:
            if saved['catalog_sha256'].item() != fingerprint:
                raise ValueError('catalog fingerprint does not match')
            weeks = tuple(date.fromisoformat(str(week)) for week in saved['weeks'])
            prices = saved['prices']
            days = saved['snapshot_days']
            if prices.shape != (len(weeks), columns) or days.shape != (len(weeks),):
                raise ValueError('unexpected price matrix dimensions')
            if len(set(weeks)) != len(weeks) or any(week.weekday() != 0 for week in weeks):
                raise ValueError('weeks must be distinct Mondays')
            if not np.issubdtype(days.dtype, np.integer) or np.any((days < 0) | (days > 7)):
                raise ValueError('invalid snapshot day counts')
            return {
                week: (row, 'archive_weekly_mean', 'weekly_mean', int(count))
                for week, row, count in zip(weeks, prices, days)
                if count and np.any(np.isfinite(row) & (row > 0))
            }
    except (OSError, ValueError, TypeError, KeyError, BadZipFile) as error:
        print(f'Ignoring unusable weekly price matrix {path}: {error}', file=sys.stderr)
        return {}


def archive_weekly_quotes(catalog_path, catalog, scratch, weeks, weekly_quotes=None):
    cache = scratch / 'historical-prices'
    fingerprint = sha256(catalog_path)
    weekly_quotes = weekly_quotes or scratch / 'tcgplayer-annual' / 'weekly-price-quotes.npz'
    means = saved_weekly_means(weekly_quotes, fingerprint, len(catalog))
    archives = archive_paths(cache, False, scratch / 'historical-archive-requests.csv', baseline_dates())
    archives.update(archive_paths(cache, False, scratch / 'study-friday-requests.csv', study_dates()))
    raw, _, _, sources = matrix(archives, catalog, scratch, fingerprint)
    quotes = eligibility(raw, tuple(archives), catalog)
    saved = {
        d - FRIDAY: (row, 'friday_archive', 'friday_snapshot', 1)
        for d, row, ok in zip(archives, quotes, sources) if ok
    }

    extra = sorted(week + FRIDAY for week in weeks if week + FRIDAY not in archives and
                   (week not in means or means[week][3] == 1))
    if extra:
        paths = archive_paths(cache, False, scratch / 'tcgplayer-annual' / 'extra-price-requests.csv', extra)
        raw, _, _, sources = matrix(paths, catalog, scratch, fingerprint)
        quotes = eligibility(raw, tuple(paths), catalog)
        saved.update({
            d - FRIDAY: (row, 'friday_archive', 'friday_snapshot', 1)
            for d, row, ok in zip(paths, quotes, sources) if ok
        })
    saved.update({week: entry for week, entry in means.items() if entry[3] > 1 or week not in saved})
    return saved


def workbook_reference(path, catalog):
    if path is None:
        return None
    from openpyxl import load_workbook

    fingerprint = sha256(path)
    book = load_workbook(path, read_only=True, data_only=True, keep_links=False)
    try:
        rows = {(row.product, row.printing): row for row in read_variants(book)}
        variants = [rows.get((int(row['product_id']), row['printing'])) for row in catalog]
    finally:
        book.close()
    if fingerprint != sha256(path):
        raise ValueError('The workbook changed during the comparison')
    return variants


def scope_row(scope, week, members, eligible, products, attempts, numbers, pricing, factors, reference):
    attempted, responded, not_found = attempts
    prices, basis, method, days = pricing
    ids = {products[i] for i in eligible}
    reported = {i: numbers[i] for i in eligible if i in numbers}
    quoted = {
        i: prices[i] for i in eligible
        if prices is not None and prices[i] is not None and isfinite(prices[i]) and prices[i] > 0
    }
    matched = [(units, quoted[i]) for i, units in reported.items() if i in quoted and units > 0]
    units = sum(reported.values()) if reported else None
    priced = sum(qty for qty, _ in matched) if reported else None
    nominal = fsum(qty * price for qty, price in matched) if priced or units == 0 else None
    observed, carry = factors
    has_units = bool(reported) and ids <= (responded | not_found)

    workbook_total = overlap = exact = api_units = workbook_units = difference = None
    if reference is not None:
        expected = {i: reference[i] for i in members if reference[i] is not None}
        common = expected.keys() & reported.keys()
        workbook_total = sum(expected.values()) if expected else None
        overlap = len(common)
        exact = sum(reported[i] == expected[i] for i in common)
        if common:
            api_units = sum(reported[i] for i in common)
            workbook_units = sum(expected[i] for i in common)
            difference = sum(abs(reported[i] - expected[i]) for i in common)

    return {
        'scope': scope, 'week_start': week, 'week_end': week + SUNDAY,
        'complete_week': 1, 'units_available': int(has_units), 'spend_available': int(has_units and nominal is not None),
        'eligible_products': len(ids), 'eligible_printings': len(eligible),
        'attempted_products': len(ids & attempted), 'response_products': len(ids & responded),
        'not_found_products': len(ids & not_found), 'reported_products': len({products[i] for i in reported}),
        'reported_printings': len(reported), 'quoted_printings': len(quoted),
        'recorded_units': units, 'priced_units': priced,
        'nominal_spend': nominal, 'real_spend': nominal * observed if nominal is not None and observed is not None else None,
        'real_spend_carry': nominal * carry if nominal is not None and carry is not None else None,
        'price_basis': basis, 'price_method': method, 'price_quote_days': days,
        'cpi_observed_factor': observed, 'cpi_carry_factor': carry,
        'workbook_units': workbook_total, 'overlap_printings': overlap, 'overlap_exact_printings': exact,
        'overlap_api_units': api_units, 'overlap_workbook_units': workbook_units,
        'overlap_absolute_unit_difference': difference,
    }


def run(responses, requests, as_of, catalog_path, cpi_path, scratch, output, workbook=None, weekly_quotes=None):
    catalog = read_csv(catalog_path)
    cpi = {row['month']: number(row['cpi_u']) for row in read_csv(cpi_path)}
    incomplete = monday(as_of)
    numbers, attempted, responded, not_found, releases = cached_quantities(responses, requests, catalog, incomplete)
    if not numbers:
        raise ValueError('No eligible completed weeks found in the annual responses')
    first = min(numbers)
    weeks = tuple(first + timedelta(days=i) for i in range(0, (incomplete - first).days, 7))
    quotes = archive_weekly_quotes(catalog_path, catalog, scratch, weeks, weekly_quotes)
    reference = workbook_reference(workbook, catalog)
    positions = {week: idx for idx, week in enumerate(WEEKS)}
    products = [int(row['product_id']) for row in catalog]
    members = {
        scope: [i for i, row in enumerate(catalog) if scope == 'all' or row['segment'].casefold() == scope]
        for scope in SCOPES
    }

    rows = []
    for week, factors in weekly_deflators(cpi, weeks):
        reference_units = None
        pricing = quotes.get(week, (None, None, None, 0))
        if reference is not None and week in positions:
            position = positions[week]
            observed = [row.prices[position] if row is not None else None for row in reference]
            pricing = observed, 'workbook_weekly_mean', 'weekly_mean', 7
            reference_units = [row.units[position] if row is not None else None for row in reference]
        for scope, indices in members.items():
            eligible = [i for i in indices if releases[i] <= week + SUNDAY]
            row = scope_row(scope, week, indices, eligible, products, (attempted, responded, not_found),
                            numbers.get(week, {}), pricing, factors, reference_units)
            rows.append({**row, 'capture_date': as_of})

    write_csv(output, rows)
    usable = sum(r['scope'] == 'all' and r['units_available'] for r in rows)
    print(f'{len(weeks)} completed weeks, {usable} with resolved catalog requests, '
          f'{len(responded)} valid payloads, {len(not_found)} HTTP 404s. Saved {output}.', flush=True)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--responses', type=Path, required=True, help='Directory of saved numeric product ID JSON files')
    parser.add_argument('--requests', type=Path, help='Collection CSV with product_id and status columns')
    parser.add_argument('--as-of', type=date.fromisoformat, required=True, help='Local collection date for completed weeks')
    parser.add_argument('--catalog', type=Path, default=ROOT / 'data' / 'catalog_keys.csv')
    parser.add_argument('--cpi', type=Path, default=ROOT / 'data' / 'cpi_monthly.csv')
    parser.add_argument('--scratch', type=Path, default=ROOT.parent / '.scratch')
    parser.add_argument('--output', type=Path, default=ROOT / 'data' / 'tcgplayer_annual_weekly.csv')
    parser.add_argument('--workbook', type=Path, help='Use saved study-week mean prices and compare overlap quantities')
    parser.add_argument('--weekly-quotes', type=Path, help='Optional archive weekly price matrix, by catalog column order')
    args = parser.parse_args()
    run(args.responses, args.requests, args.as_of, args.catalog, args.cpi, args.scratch, args.output,
        args.workbook, args.weekly_quotes)


if __name__ == '__main__':
    main()
