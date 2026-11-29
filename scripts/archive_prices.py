"""Cache public TCGCSV archives and read selected category members."""

import hashlib
import json
import sys
import tarfile
import time
from datetime import date, datetime, timezone
from pathlib import Path, PurePosixPath
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.robotparser import RobotFileParser

sys.dont_write_bytecode = True

from provenance import sha256


FIRST_ARCHIVE = date(2024, 2, 8)
ORIGINAL = 'https://tcgcsv.com/archive/tcgplayer/prices-{}.ppmd.7z'
MIRROR = 'https://raw.githubusercontent.com/landonrroy/pokefolio-data/main/data/{}/prices-{}.tar.gz'
AGENT = 'PokemonTCGMarketStudy/1.0'


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # A new host needs its own policy check.
        return None


class ArchiveCache:
    def __init__(self, folder, online):
        self.folder = folder
        self.online = online
        self.opener = build_opener(NoRedirect())
        self.robots = {}
        self.last_request = {}
        self.stopped_hosts = set()
        self.log = []

    def record(self, url, status, *, digest='', detail='', observed='', when=None):
        self.log.append({'url': url, 'observation_date': observed,
                         'access_date_utc': when or datetime.now(timezone.utc).date().isoformat(),
                         'status': status, 'sha256': digest, 'detail': detail})

    def request(self, url, delay):
        host = urlsplit(url).netloc
        wait = delay - (time.monotonic() - self.last_request.get(host, -delay))
        if wait > 0:
            time.sleep(wait)
        self.last_request[host] = time.monotonic()
        with self.opener.open(Request(url, headers={'User-Agent': AGENT}), timeout=25) as response:
            payload = response.read(64 * 1024 * 1024 + 1)
            if len(payload) > 64 * 1024 * 1024:
                raise ValueError('Source response exceeds the 64 MiB snapshot limit')
        return payload

    def allowed(self, url):
        host = urlsplit(url).netloc
        if host in self.stopped_hosts:
            return None
        if host not in self.robots:
            rules_url = f'https://{host}/robots.txt'
            parser = RobotFileParser(rules_url)
            try:
                body = self.request(rules_url, 1.0)
                parser.parse(body.decode('utf-8-sig').splitlines())
                self.record(rules_url, 'downloaded', digest=hashlib.sha256(body).hexdigest())
                # urllib implements prefix rules. Defer ambiguous wildcard or
                # end-anchored rules to a manual check of the site's policy.
                for line in body.decode('utf-8-sig').splitlines():
                    key, _, rule = line.split('#', 1)[0].partition(':')
                    rule = rule.strip()
                    if key.strip().lower() == 'disallow' and ('*' in rule or '$' in rule):
                        if rule == '*' or urlsplit(url).path.startswith(rule.split('*')[0].split('$')[0]):
                            raise ValueError('Matching wildcard or anchored robots exclusion')
            except HTTPError as error:
                self.record(rules_url, f'HTTP {error.code}', detail='robots.txt request')
                if error.code not in (404, 410):
                    self.stopped_hosts.add(host)
                    return None
                parser.allow_all = True
            except (URLError, TimeoutError, ValueError) as error:
                self.record(rules_url, 'unavailable', detail=str(error))
                self.stopped_hosts.add(host)
                return None
            self.robots[host] = parser
        rules = self.robots[host]
        if not rules.can_fetch(AGENT, url):
            self.record(url, 'robots exclusion')
            return None
        rate = rules.request_rate(AGENT)
        return max(1.0, rules.crawl_delay(AGENT) or 0, rate.seconds / rate.requests if rate and rate.requests else 0)

    def get(self, url, observed, expected=None):
        host = urlsplit(url).netloc
        name = urlsplit(url).path.rsplit('/', 1)[-1]
        target = self.folder / host / name
        note = target.with_suffix(target.suffix + '.json')
        if target.is_file() and note.is_file():
            info = json.loads(note.read_text(encoding='utf-8'))
            digest = sha256(target)
            if info['url'] != url or info['sha256'] != digest or (expected and expected != digest):
                raise ValueError(f'Archive cache fingerprint or source mismatch at {target.name}')
            self.record(url, 'cache verified', digest=digest, observed=observed, when=info['access_date_utc'])
            return target
        delay = self.allowed(url) if self.online else None
        if delay is None:
            return None
        try:
            body = self.request(url, delay)
        except (HTTPError, URLError, TimeoutError, ValueError) as error:
            code = getattr(error, 'code', None)
            self.record(url, f'HTTP {code}' if code else 'unavailable', detail=str(error), observed=observed)
            if code not in (404, 410):
                self.stopped_hosts.add(host)
            return None
        signature = b'7z\xbc\xaf\x27\x1c' if name.endswith('.7z') else b'\x1f\x8b'
        digest = hashlib.sha256(body).hexdigest()
        if not body.startswith(signature) or (expected and expected != digest):
            self.record(url, 'unexpected format or fingerprint', digest=digest, observed=observed)
            self.stopped_hosts.add(host)
            return None
        self.record(url, 'downloaded', digest=digest, observed=observed)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(target.suffix + '.part')
        temporary.write_bytes(body)
        temporary.replace(target)
        note.write_text(json.dumps(self.log[-1], sort_keys=True) + '\n', encoding='utf-8')
        return target


def group_file(name, groups):
    levels = PurePosixPath(name.replace('\\', '/')).parts
    return (len(levels) >= 3 and levels[-3] == '3' and levels[-2] in groups
            and levels[-1].lower() in ('prices', 'prices.json', 'prices.csv'))


def price_members(path, groups):
    if path.name.endswith('.tar.gz'):
        with tarfile.open(path, 'r:gz') as archive:
            for member in archive:
                if member.isfile() and group_file(member.name, groups):
                    if member.size > 32 * 1024 * 1024:
                        raise ValueError('Unexpected archive member size')
                    with archive.extractfile(member) as file:
                        yield member.name, file.read()
    else:
        import py7zr
        from py7zr.io import BytesIOFactory

        with py7zr.SevenZipFile(path) as archive:
            targets = [name for name in archive.getnames() if group_file(name, groups)]
            factory = BytesIOFactory(limit=32 * 1024 * 1024)
            archive.extract(targets=targets, factory=factory)
            for name in targets:
                member = factory.get(name)
                member.seek(0)
                yield name, member.read()
