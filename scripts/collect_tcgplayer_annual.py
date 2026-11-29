"""Collect annual TCGplayer chart responses using an authorized headed Chromium run."""

import argparse
import asyncio
import csv
import json
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from time import monotonic

from playwright.async_api import Error, async_playwright


ROOT = Path(__file__).resolve().parents[1]
CHART = "https://infinite-api.tcgplayer.com/price/history/{product_id}/detailed?range=annual"
PRODUCT = "https://www.tcgplayer.com/product/502008"
FIELDS = ("product_id", "status", "attempts", "received_at_utc")
FETCH = """async url => {
    const response = await fetch(url, {signal: AbortSignal.timeout(15000)});
    return {
        status: response.status,
        body: response.ok ? await response.text() : "",
    };
}"""


class RequestPacer:
    def __init__(self, rate):
        self.interval = 1 / rate
        self.next_request = 0.0
        self.lock = asyncio.Lock()

    async def wait(self):
        async with self.lock:
            while self.next_request > monotonic():
                await asyncio.sleep(max(0, self.next_request - monotonic()))
            self.next_request = monotonic() + self.interval

    def back_off(self, seconds):
        self.next_request = max(self.next_request, monotonic() + seconds)
        self.interval = max(self.interval, 0.25)


def retry_delay(value, default):
    if not value:
        return default
    if value.isdecimal():
        return max(default, int(value))
    try:
        after = parsedate_to_datetime(value)
        return max(default, (after - datetime.now(timezone.utc)).total_seconds())
    except (TypeError, ValueError):
        return default


def save_response(path, body):
    content = json.loads(body)
    if not isinstance(content, dict) or "result" not in content:
        raise ValueError("The response does not have the chart result array")
    series = content["result"]
    if series is None and content.get("count") == 0:
        series = []
    if not isinstance(series, list) or content.get("count") != len(series):
        raise ValueError("The chart result count does not match the response")
    if any(not isinstance(row, dict) or not isinstance(row.get("buckets"), list) for row in series):
        raise ValueError("A chart result does not have its weekly buckets")
    temporary = path.with_suffix(".json.part")
    temporary.write_text(body, encoding="utf-8")
    temporary.replace(path)


async def read_chart(page, product_id, raw, pacer, stop, rejected):
    for attempt in range(1, 4):
        await pacer.wait()
        if stop.is_set():
            return None, attempt - 1
        url = CHART.format(product_id=product_id)
        try:
            response = await page.evaluate(FETCH, url)
        except Error as error:
            status = rejected.pop(url, "network_error")
            if status == "network_error":
                if attempt == 1:
                    message = str(error).splitlines()[0]
                    print(f"Chart request for {product_id} failed: {message}", flush=True)
        else:
            rejected.pop(url, None)
            status = response["status"]
            if status == 200:
                try:
                    save_response(raw / f"{product_id}.json", response["body"])
                except ValueError:
                    return "invalid_payload", attempt
                return status, attempt
        if status in (401, 403):
            stop.set()
            return status, attempt
        if status not in (408, 425, 429, 500, 502, 503, 504, "network_error"):
            return status, attempt
        if attempt < 3:
            await asyncio.sleep(attempt)
    if status == 429:
        stop.set()
    return status, attempt


async def collect(args):
    with args.catalog.open(encoding="utf-8", newline="") as source:
        product_ids = sorted({int(row["product_id"]) for row in csv.DictReader(source)})
    output = args.output.resolve()
    raw = output / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    today = date.today()
    monday = (today - timedelta(days=today.weekday())).isoformat()
    capture = output / "capture.json"
    if capture.is_file():
        metadata = json.loads(capture.read_text(encoding="utf-8"))
        if metadata["current_week_start"] != monday:
            raise ValueError("Choose an output directory for this week's rolling capture")
    else:
        metadata = {"as_of": today.isoformat(), "current_week_start": monday, "chart_url": CHART}
        capture.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")

    receipts = output / "requests.csv"
    previous = {}
    if receipts.is_file():
        with receipts.open(encoding="utf-8", newline="") as source:
            previous = {int(row["product_id"]): row["status"] for row in csv.DictReader(source)}
    cached = sum((raw / f"{product_id}.json").is_file() for product_id in product_ids)
    pending = [product_id for product_id in product_ids
               if not (raw / f"{product_id}.json").is_file() and previous.get(product_id) != "404"]
    print(f"{len(product_ids):,} catalog IDs, {cached:,} cached, {len(pending):,} to request.", flush=True)
    if not pending:
        return
    if args.limit:
        pending = pending[:args.limit]
    remaining = iter(pending)
    statuses = Counter()
    pacer = RequestPacer(args.requests_per_second)
    stop = asyncio.Event()
    rejected = {}
    consecutive_failures = 0

    with receipts.open("a", encoding="utf-8", newline="") as receipt:
        rows = csv.writer(receipt, lineterminator="\n")
        if receipts.stat().st_size == 0:
            rows.writerow(FIELDS)

        async with async_playwright() as playwright:
            launch = {"headless": False}
            if args.chromium:
                launch["executable_path"] = str(args.chromium.resolve())
            browser = await playwright.chromium.launch(**launch)
            try:
                page = await browser.new_page()
                await page.goto(PRODUCT, wait_until="domcontentloaded", timeout=25000)
                async with page.expect_response(lambda response: response.url == CHART.format(product_id=502008)) as annual:
                    await page.get_by_role("button", name="1Y", exact=True).first.click(timeout=15000)
                sample = await annual.value
                if not sample.ok:
                    raise RuntimeError(f"The visible 1Y chart returned HTTP {sample.status}")
                print(f"Confirmed the annual chart in headed Chromium {browser.version}.", flush=True)

                def record_rejection(response):
                    if not response.url.startswith(CHART.partition("{")[0]):
                        return
                    status = response.status
                    if status in (401, 403):
                        print(f"Chart access returned HTTP {status}. Pausing collection.", flush=True)
                        stop.set()
                    if status in (401, 403, 429, 503):
                        rejected[response.url] = status
                    if status in (429, 503):
                        pause = retry_delay(response.headers.get("retry-after"), 60)
                        print(f"HTTP {status}. Pausing chart requests for {pause:.0f} seconds.", flush=True)
                        pacer.back_off(pause)

                page.on("response", record_rejection)

                async def worker():
                    nonlocal consecutive_failures
                    for product_id in remaining:
                        if stop.is_set():
                            return
                        status, attempts = await read_chart(page, product_id, raw, pacer, stop, rejected)
                        if status is None:
                            return
                        rows.writerow((product_id, status, attempts, datetime.now(timezone.utc).isoformat()))
                        receipt.flush()
                        statuses[str(status)] += 1
                        checked = statuses.total()
                        if checked <= 5 or checked % 100 == 0 or checked == len(pending):
                            print(f"{checked:,}/{len(pending):,} requests finished. Status totals {dict(statuses)}", flush=True)
                        consecutive_failures = 0 if status in (200, 404) else consecutive_failures + 1
                        if consecutive_failures >= 8:
                            print("Eight consecutive products returned no usable response. Pausing collection.", flush=True)
                            stop.set()

                await asyncio.gather(*(worker() for _ in range(4)))
            finally:
                await browser.close()

    print(f"Collection receipts saved to {receipts}", flush=True)
    if stop.is_set():
        raise SystemExit("Collection paused by the chart host's responses.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=ROOT / "data" / "catalog_keys.csv")
    parser.add_argument("--output", type=Path, default=ROOT.parent / ".scratch" / "tcgplayer-annual")
    parser.add_argument("--chromium", type=Path, help="Path to a headed Chromium executable")
    parser.add_argument("--requests-per-second", type=float, default=4)
    parser.add_argument("--limit", type=int, help="Number of pending products to request")
    args = parser.parse_args()
    if args.requests_per_second <= 0 or (args.limit is not None and args.limit < 1):
        parser.error("Request rate and product limit must be positive")
    asyncio.run(collect(args))


if __name__ == "__main__":
    main()
