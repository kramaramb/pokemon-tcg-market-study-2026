"""Fetch public reference evidence and parse dated CPI and expansion releases."""
import argparse
import csv
import hashlib
import io
import json
import re
import sys
from datetime import date, datetime
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit

sys.dont_write_bytecode = True

from archive_prices import ArchiveCache
from metrics import END, PROTOCOL, write_csv
from provenance import SNAPSHOT, sha256
from weekly_archives import FIELDS

PRESS = "https://press.pokemon.com/en/Items/Schedule/Pokemon-Trading-Card-Game?types=3"
BLS_SERIES = "https://api.bls.gov/publicAPI/v2/timeseries/data/CUUR0000SA0?startyear=2024&endyear=2026"
BLS_FILE = "https://download.bls.gov/pub/time.series/cu/cu.data.1.AllItems"
FRED_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=CPIAUCNS&cosd=2024-01-01&coed=2026-10-31"
FRED_DATA = "https://fred.stlouisfed.org/data/CPIAUCNS"
CPI_THROUGH = "2026-10"


class References(ArchiveCache):
    def fetch(self, url, label):
        path = self.folder / (hashlib.sha256(url.encode()).hexdigest()[:24] + ".download")
        receipt = path.with_suffix(".json")
        if path.exists() and receipt.exists():
            note = json.loads(receipt.read_text(encoding="utf-8"))
            if note["url"] != url or note["sha256"] != sha256(path):
                raise ValueError(f"Reference cache failed fingerprint verification at {url}")
            self.record(url, "cache verified", digest=note["sha256"], detail=label, when=note["access_date_utc"])
            return path.read_bytes()
        if not self.online:
            return None
        delay = self.allowed(url)
        if delay is None:
            if not any(row["url"] == url for row in self.log):
                self.record(url,"not requested",detail=label + " | no readable affirmative robots policy")
            return None
        try:
            body = self.request(url, delay)
        except (HTTPError, URLError, TimeoutError, ValueError) as error:
            status = getattr(error, "code", None)
            self.record(url, f"HTTP {status}" if status else "unavailable", detail=f"{label} | {error}")
            return None
        self.record(url, "downloaded", digest=hashlib.sha256(body).hexdigest(), detail=label)
        self.folder.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
        receipt.write_text(json.dumps(self.log[-1], sort_keys=True)+"\n",encoding="utf-8")
        return body


class ReleaseTable(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.in_cell = False
        self.cells = None
        self.rows = []

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.cells = []
        if tag in ("td","th") and self.cells is not None:
            self.cells.append([])
            self.in_cell = True

    def handle_endtag(self, tag):
        if tag in ("td","th"):
            self.in_cell = False
        if tag == "tr" and self.cells is not None:
            self.rows.append([" ".join("".join(x).split()) for x in self.cells])
            self.cells = None

    def handle_data(self, data):
        if self.in_cell and self.cells:
            self.cells[-1].append(data)


def official_releases(page):
    parser=ReleaseTable()
    parser.feed(page.decode("utf-8-sig"))
    index={}
    for cells in parser.rows:
        if len(cells) < 2:
            continue
        try:
            d=datetime.strptime(cells[-1],"%B %d, %Y").date().isoformat()
        except ValueError:
            continue
        index.setdefault(d,[]).append(cells[0])
    release_dates=[]
    for d,title,gid in SNAPSHOT["expansion_dates"]:
        def title_key(value):
            return re.sub(r"[^a-z0-9]+"," ",value.casefold()).strip()
        text=title_key(title)
        allowed = [row for row in index.get(d,[]) if
                   bool(re.search(rf"\b{re.escape(text)}\b",title_key(row)))]
        if not allowed:
            raise ValueError(f"Publisher schedule did not confirm {title} on {d}")
        release_dates.append([d,title,gid])
    return release_dates


def cpi_values(raw, source):
    text=raw.decode("utf-8-sig")
    if source==BLS_FILE:
        pairs={f"{int(year)}-{period[1:]}":value for sid,year,period,value,*_ in
               (line.strip().split() for line in text.splitlines() if line.strip().startswith(PROTOCOL["cpi_series"]))
               if period.startswith("M") and 1<=int(period[1:])<=12}
    elif source==BLS_SERIES:
        payload=json.loads(text)
        series=payload["Results"]["series"][0]
        pairs={f"{r['year']}-{r['period'][1:]}":r["value"] for r in series["data"] if r["period"]!="M13"}
    elif source==FRED_CSV:
        pairs={row.get("observation_date",row.get("DATE"))[:7]:row["CPIAUCNS"] for row in csv.DictReader(io.StringIO(text))}
    else:
        plain=unescape(re.sub("<[^>]+>"," ",text))
        pairs={d[:7]:value for d,value in re.findall(r"(\d{4}-\d{2}-\d{2})[|\s]+([0-9]+(?:\.[0-9]+)?)",plain)}
    values={m:f"{float(v):.3f}" for m,v in pairs.items()
            if "2024-01"<=m<=CPI_THROUGH and re.fullmatch(r"\d+(?:\.\d+)?",v)}
    if not all(f"2026-{i:02d}" in values for i in range(6,11)):
        raise ValueError("Public CPI response lacked the five required observed study months")
    for month,value in values.items():
        year, i = month.split("-")
        frozen = SNAPSHOT["cpi_rows"][year][int(i)-1]
        if frozen is not None and abs(float(value)-float(frozen))>0.001:
            raise ValueError(f"Public CPI reading differs from the study-date BLS record at {month}")
    return values


def refresh(folder, manifest):
    refs=References(folder, True)
    result = {}
    try:
        for url, label in (
            ("https://tcgcsv.com/faq","Publisher archive guidance and availability"),
            ("https://tcgcsv.com/docs","Publisher archive request guidance"),
            ("https://thelabtcg.com/terms","Bulk acquisition and republication policy"),
            ("https://help.tcgplayer.com/hc/en-us/articles/205004918-Terms-of-Service","Market chart automated access policy")
        ):
            refs.fetch(url,label)
        page=refs.fetch(PRESS,"English release dates from the publisher")
        if page:
            try:
                result.update(release_source=PRESS, release_dates=official_releases(page))
            except ValueError as error:
                refs.record(PRESS,"parse incomplete",detail=str(error))
        for url in (BLS_SERIES,BLS_FILE,FRED_CSV,FRED_DATA):
            raw=refs.fetch(url,"CPI-U all items, US city average, published by BLS")
            if raw is None:
                continue
            try:
                result.update(cpi_source=url,cpi_months=cpi_values(raw,url))
                break
            except (KeyError,IndexError,ValueError) as error:
                refs.record(url,"CPI not verified",detail=str(error))
    finally:
        write_csv(manifest,refs.log,FIELDS)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache",type=Path,required=True)
    parser.add_argument("--manifest",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    out=refresh(args.cache,args.manifest)
    args.output.write_text(json.dumps(out,ensure_ascii=False,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    print("Official expansion dates",len(out.get("release_dates",[])))
    print("Verified CPI months",len(out.get("cpi_months",{})),out.get("cpi_source","using frozen table"))


if __name__=="__main__":
    main()
