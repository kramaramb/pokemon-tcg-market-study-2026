"""Describe downloaded, transcribed, inherited and unavailable evidence."""

import hashlib
import json
from datetime import timedelta
from pathlib import Path

from metrics import END, PROTOCOL, SCRIPT_DIR, START, day, monday, read_csv, write_csv


SNAPSHOT = json.loads((SCRIPT_DIR / 'source_snapshot.json').read_text(encoding='utf-8'))
ANNUAL_CHART = 'https://infinite-api.tcgplayer.com/price/history/{product_id}/detailed?range=annual'


def sha256(path):
    with Path(path).open('rb') as file:
        return hashlib.file_digest(file, 'sha256').hexdigest()


def normalized_digest(fields):
    text = json.dumps(fields, ensure_ascii=False, separators=(',', ':'), sort_keys=True)
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def cpi_rows(references=None):
    references = references or {}
    observed = references.get("cpi_months", {})
    for year, row in SNAPSHOT['cpi_rows'].items():
        for month, value in enumerate(row, 1):
            period = f'{year}-{month:02}'
            value = observed.get(period, value)
            yield {'month': period, 'series': PROTOCOL['cpi_series'], 'cpi_u': value,
                   'status': 'observed' if value else ('not published as of study date' if year == '2026' else 'unavailable'),
                   'source_url': references.get('cpi_source', SNAPSHOT['cpi_table'])}


def release_rows(book_groups, references=None):
    references = references or {}
    for release, title, group in references.get('release_dates', SNAPSHOT['expansion_dates']):
        if day(release) != book_groups[group]:
            raise ValueError(f'Publisher date and workbook group date disagree for {title}')
        yield {'release_date': release, 'expansion': title, 'tcgplayer_group_id': group,
               'monday_bucket': monday(day(release)), 'drop_in_study': int(START <= day(release) <= END),
               'source_url': references.get('release_source', SNAPSHOT['release_schedule'])}


def audit_rows(history=None, references=None):
    terms = references or {}
    observed = history or []
    baseline = [r for r in observed if r['part'] == 'baseline']
    count = sum(int(r['usable_archive']) for r in baseline)
    source = (f'Recovered {count}/{len(baseline)} scheduled Friday archives from TCGCSV.'
              if baseline else 'Run the cached or public archive rebuild for the historical price baseline.')
    official = len(terms.get("release_dates", SNAPSHOT["expansion_dates"]))
    return [
        {'rank': 1, 'gap': 'Matched baseline price history and same-window prior-year sales',
         'result': 'Price history added, sales unavailable' if count else 'Historical rebuild pending',
         'reason': source + ' The sales provider bars bulk and systematic extraction under its public terms.',
         'effect': 'Weekly quote peaks and earlier release quote weights are measurable. The September 2025 workbook dates are markers. No prior-year weekly spend or units were retained.'},
        {'rank': 2, 'gap': 'Wider random validation of weekly sold quantities',
         'result': 'Unavailable',
         'reason': 'TCGplayer requires express permission for automated collection of its product charts. Its official API requires developer credentials. The workbook preserves four official-chart spot checks.',
         'effect': 'The spot checks do not establish catalog-wide accuracy or selection quality.'},
        {'rank': 3, 'gap': 'English expansion launch calendar, 2024?2026',
         'result': 'Added and checked',
         'reason': f'Matched {official} dates in the publisher schedule to the workbook group IDs.',
         'effect': 'Three completed study weeks contain expansion launches.'},
        {'rank': 4, 'gap': 'Observed BLS CPI-U for inflation adjustment',
         'result': 'June through October verified',
         'reason': 'The BLS historical table supplied observed monthly CPI. The public API robots policy excludes automated access. October 2025 CPI is missing. November 2026 was scheduled for December 10.',
         'effect': 'Observed-CPI fits end October 25. A November carry-forward sensitivity covers all 25 weeks.'},
        {'rank': 5, 'gap': 'Comparable realized dollars and independent marketplace coverage',
         'result': 'Unavailable',
         'reason': 'The curated sealed sample represents the same marketplace. The multi-venue ledger has a changing raw/graded mix. Public monthly seller reports lack comparable in-window dollar totals.',
         'effect': 'Evidence is limited to estimated spend on the observed TCGplayer catalog.'},
    ]


def add_requests(entries, scratch, references):
    for filename in ('historical-archive-requests.csv','study-friday-requests.csv','chart-price-requests.csv',
                     'archive-refresh-requests.csv','reference-requests.csv'):
        path = scratch / filename
        if not path.exists():
            continue
        for r in read_csv(path):
            entries.append({'url_or_input':r['url'],'observation_date':r['observation_date'],
                            'access_date':r['access_date_utc'],'status':r['status'],'sha256':r['sha256'],
                            'digest_scope':'HTTP response bytes' if r['sha256'] else '',
                            'detail':r['detail'] or ('Direct cached public archive' if r['observation_date'] else 'Public source policy check')})
    if not references.get('cpi_months') and (scratch / 'reference-requests.csv').exists():
        rows = [(r['month'],r['cpi_u']) for r in cpi_rows() if r['cpi_u'] is not None]
        later = [r['access_date_utc'] for r in read_csv(scratch / 'reference-requests.csv') if r['access_date_utc']]
        entries.append({'url_or_input':SNAPSHOT['cpi_table'],'observation_date':'2026-10',
                        'access_date':max(later, default=SNAPSHOT['access_date']),
                        'status':'public table, selected fields','sha256':normalized_digest(rows),
                        'digest_scope':'normalized monthly CPI-U observations',
                        'detail':'Official BLS historical table values independently checked in the browser. The HTTP payload is not retained.'})
    unique = {tuple(str(val) for val in row.values()): row for row in entries}
    return sorted(unique.values(),key=lambda r:(r['url_or_input'],str(r['observation_date']),r['status'],r['access_date']))


def update_annual_audit(data, annual, scratch):
    weeks = sorted((r for r in read_csv(annual) if r['scope'] == 'all'), key=lambda r: r['week_start'])
    if not weeks:
        return
    latest = weeks[-1]
    span = f"{weeks[0]['week_start']} through {latest['week_end']}"
    responses = f"{int(latest['response_products']):,} of {int(latest['eligible_products']):,} eligible products returned histories"
    added = sum(r['units_available'] == '1' for r in weeks if r['week_end'] < PROTOCOL['period_start'])
    exact = sum(int(r['overlap_exact_printings'] or 0) for r in weeks)
    compared = sum(int(r['overlap_printings'] or 0) for r in weeks)
    manifest = data/'source_manifest.csv'
    rows = [r for r in read_csv(manifest) if r['url_or_input'] != ANNUAL_CHART]
    rows.append({
        'url_or_input': ANNUAL_CHART, 'observation_date': span, 'access_date': latest.get('capture_date', ''),
        'status': 'headed Chromium capture, derived weekly aggregates',
        'sha256': sha256(annual), 'digest_scope': 'published annual-weekly CSV bytes',
        'detail': f"{responses}. The weekly CSV reports completeness, price matching and workbook overlap.",
    })
    price_receipts = scratch/'tcgplayer-annual'/'price-archive-requests.csv'
    if price_receipts.is_file():
        priced_dates = {
            (day(r['week_start']) + timedelta(days=offset)).isoformat()
            for r in weeks if r['week_end'] < PROTOCOL['period_start'] and r['price_method'] == 'weekly_mean'
            for offset in range(7)
        }
        known_sources = {(r['url_or_input'], r['observation_date'], r['sha256']) for r in rows}
        for receipt in read_csv(price_receipts):
            url, observed, digest = receipt['url'], receipt['observation_date'], receipt['sha256']
            if observed in priced_dates and digest and (url, observed, digest) not in known_sources:
                rows.append({
                    'url_or_input': url, 'observation_date': observed, 'access_date': receipt['access_date_utc'],
                    'status': receipt['status'], 'sha256': digest, 'digest_scope': 'archive response bytes',
                    'detail': 'Daily Pokémon price archive for the annual backfill weekly mean.',
                })
                known_sources.add((url, observed, digest))
    rows.sort(key=lambda r: (r['url_or_input'], r['observation_date'], r['status'], r['access_date']))
    write_csv(manifest, rows)

    audit = data/'missing_data_audit.csv'
    rows = read_csv(audit)
    for row in rows:
        if row['rank'] == '1':
            row.update(
                result=f'{added} earlier catalog sales weeks added' if added else 'Partial product sales histories collected',
                reason=f"The annual TCGplayer chart capture spans {span}. {responses}.",
                effect='The chart uses eligible catalog totals where available. The annual CSV includes sample coverage by week.',
            )
        if row['rank'] == '2' and compared:
            row.update(
                result='Direct product-chart overlap measured',
                reason=f'{exact:,} of {compared:,} comparable printing-weeks have identical unit counts.',
                effect='Overlap is measured on matched printing-weeks. The original tests use the workbook counts.',
            )
    write_csv(audit, rows)

def source_manifest(workbook_hash, snapshot_rows, workbook_links):
    as_of = SNAPSHOT['access_date']

    def entry(url, status, digest='', scope='', detail='', observation='', access=as_of):
        return {'url_or_input': url, 'observation_date': observation, 'access_date': access,
                'status': status, 'sha256': digest, 'digest_scope': scope, 'detail': detail}

    rows = [entry('local:study.xlsx', 'read-only input', workbook_hash, 'original workbook bytes',
                  'Fingerprint before and after the native spreadsheet rebuild.')]
    for url, payload, note in (
        (SNAPSHOT['cpi_table'], SNAPSHOT['cpi_rows'], 'US city average CPI-U all items, not seasonally adjusted.'),
        (SNAPSHOT['cpi_release'], ['2026-09', '336.940', '2026-10', '337.511'], 'September and October cross-checked in the October release.'),
        (SNAPSHOT['cpi_calendar'], SNAPSHOT['november_cpi_release_date'], 'November CPI was scheduled for December 10.'),
        (SNAPSHOT['release_schedule'], [row[:2] for row in SNAPSHOT['expansion_dates']], 'Publisher dates and titles, normalized to expansion names.'),
    ):
        rows.append(entry(url, 'browser transcription', normalized_digest(payload), 'normalized selected fields', note))
    for url, status, summary in SNAPSHOT['web_checks']:
        rows.append(entry(url, f'inherited browser {status}', normalized_digest(summary) if status == 'reviewed' else '',
                          'local observation note' if status == 'reviewed' else '', summary))
    for date_value, url, digest, groups, price_rows, orphan_ids in snapshot_rows:
        rows.append(entry(url, 'inherited archive fingerprint', digest, 'archive hash recorded in workbook',
                          f'Workbook recorded {groups} groups, {price_rows} quote rows and {orphan_ids} unmatched IDs. The workbook records this fingerprint. A separate manifest row identifies new downloads.',
                          observation=day(date_value), access=''))
    known = {r['url_or_input'] for r in rows}
    rows.extend(entry(url, 'documented in workbook', detail='Source link inherited from original study. No new raw response.', access='')
                for url in workbook_links if url not in known)
    return rows
