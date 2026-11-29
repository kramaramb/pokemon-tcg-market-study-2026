"""Deterministic statistics for completed Monday–Sunday weeks."""

import csv
import json
from datetime import date, timedelta
from itertools import combinations
from math import fsum, sqrt
from pathlib import Path
from statistics import mean, median


SCRIPT_DIR = Path(__file__).resolve().parent
PROTOCOL = json.loads((SCRIPT_DIR / 'protocol.json').read_text(encoding='utf-8'))
START = date.fromisoformat(PROTOCOL['period_start'])
END = date.fromisoformat(PROTOCOL['period_end'])
WEEKS = tuple(START + timedelta(days=i) for i in range(0, (END - START).days + 1, 7))
EXCLUDED = frozenset(PROTOCOL['excluded_group_ids'])
WINDOW = PROTOCOL['window_weeks']
SCOPES = {
    'all': 'Full catalog',
    'without': 'Two launches excluded',
    'fixed': 'Fixed June catalog',
    'singles': 'Singles',
    'sealed': 'Sealed',
    'fixed_singles': 'Fixed June singles',
    'fixed_sealed': 'Fixed June sealed',
    '2023': '2023 releases',
    '2024': '2024 releases',
    '2025': '2025 releases',
    '2026': '2026 releases',
}
MEASURES = {
    'nominal_spend': 'Nominal estimated spend',
    'real_spend': 'Real estimated spend, observed CPI',
    'real_spend_carry': 'Real estimated spend, October CPI held in November',
    'units': 'Recorded units',
    'price_index': 'Market Price index',
    'sales_weighted_fisher': 'Sales-weighted Fisher price index',
    'sold_weighted_quote': 'Sales-weighted Market Price',
    'median_quote': 'Median printing Market Price',
}


def day(value):
    return date.fromisoformat(str(value)[:10])


def monday(d):
    return d - timedelta(days=d.weekday())


def change_pct(start, end):
    return (end / start - 1) * 100 if start else None


def write_csv(path, rows, fields=None):
    rows = list(rows)
    if fields is None:
        if not rows:
            raise ValueError(f'Explicit columns are required for empty CSV {path.name}')
        fields = tuple(rows[0])
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.csv.tmp')
    with temporary.open('w', encoding='utf-8', newline='') as file:
        writer = csv.DictWriter(file, fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    temporary.replace(path)


def read_csv(path):
    with path.open(encoding='utf-8', newline='') as file:
        return list(csv.DictReader(file))


def number(value):
    return float(value) if value not in (None, '') else None


def weekly_deflators(cpi, weeks=WEEKS):
    base = cpi[START.isoformat()[:7]]
    latest_month = max(month for month, value in cpi.items() if value is not None)
    latest_value = cpi[latest_month]
    for week in weeks:
        months = [(week + timedelta(days=i)).isoformat()[:7] for i in range(7)]
        observed = [cpi.get(month) for month in months]
        carried = [latest_value if month > latest_month else cpi.get(month) for month in months]
        primary = fsum(base / value for value in observed) / 7 if all(observed) else None
        sensitivity = fsum(base / value for value in carried) / 7 if all(carried) else None
        yield week, (primary, sensitivity)


def fit_weekly(pairs, lags=PROTOCOL['newey_west_lags_weeks']):
    # With an intercept, the slope uses centered week positions. HAC below is
    # the slope element of the Newey–West sandwich covariance matrix.
    pairs = sorted((week, y) for week, y in pairs if y is not None)
    if len(pairs) < 4:
        return None
    first, last = pairs[0][0], pairs[-1][0]
    weeks = [(week - first).days // 7 for week, _ in pairs]
    values = [y for _, y in pairs]
    n = len(weeks)
    x_center = [x - mean(weeks) for x in weeks]
    y_mean = mean(values)
    sum_square = fsum(x * x for x in x_center)
    slope = fsum(x * (y - y_mean) for x, y in zip(x_center, values)) / sum_square
    scores = {week: x * (y - y_mean - slope * x)
              for week, x, y in zip(weeks, x_center, values)}
    meat = fsum(score * score for score in scores.values())
    for lag in range(1, lags + 1):
        cross = fsum(score * scores.get(week - lag, 0.0) for week, score in scores.items())
        meat += 2 * (1 - lag / (lags + 1)) * cross
    se = sqrt(max(meat, 0.0) * n / (n - 2)) / sum_square
    lo, hi = slope - 1.959963984540054 * se, slope + 1.959963984540054 * se
    sen = median((values[j] - values[i]) / (weeks[j] - weeks[i])
                 for i, j in combinations(range(n), 2))
    opening = mean(values[:WINDOW])
    span = weeks[-1]
    scale = 100 * span / opening if opening else None
    return {
        'n_weeks': n, 'first_week': first, 'last_week': last, 'span_weeks': span,
        'first_four_mean': opening, 'ols_per_week': slope, 'nw_se_per_week': se,
        'nw_low_per_week': lo, 'nw_high_per_week': hi, 'theil_sen_per_week': sen,
        'ols_pct': slope * scale if scale is not None else None,
        'nw_low_pct': lo * scale if scale is not None else None,
        'nw_high_pct': hi * scale if scale is not None else None,
        'theil_sen_pct': sen * scale if scale is not None else None,
    }


def period_statistics(weekly_rows):
    trends = []
    for scope in SCOPES:
        series = sorted((r for r in weekly_rows if r['scope'] == scope), key=lambda r: r['week_start'])
        if tuple(day(r['week_start']) for r in series) != WEEKS:
            raise ValueError(f'Expected 25 completed weeks for {scope}')
        for measure in MEASURES:
            values = [number(row[measure]) for row in series]
            for fit, mask in (('all_weeks', [True] * len(WEEKS)),
                              ('without_launch_weeks', [str(row['launch_week']) == '0' for row in series])):
                result = fit_weekly((week, y) for week, y, keep in zip(WEEKS, values, mask) if keep)
                if result:
                    trends.append({'scope': scope, 'metric': measure, 'fit': fit, **result})
    return trends
