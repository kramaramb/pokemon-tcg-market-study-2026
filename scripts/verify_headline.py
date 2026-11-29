#!/usr/bin/env python3
"""Recompute the study headline from data/weekly_indexes.csv and data/dashboard_headline.csv.

Default selection: full catalog (scope=All, release_year=All,
membership_mode=include_launches). Comparison is the average of the first
four completed weeks (June 1–28, 2026) versus the last four completed weeks
(October 26–November 22, 2026).
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

EXPECTED = {
    "price_change": -0.01429224941440932,
    "spend_change": 0.3049577260798488,
    "units_change": 0.03355047086788487,
    "opening_usd_per_week": 2937799.762636896,
    "closing_usd_per_week": 3833704.497928563,
}
# Published rounded figures from the study dashboard.
PUBLISHED = {
    "price": "-1.4%",
    "spend": "+30.5%",
    "units": "+3.4%",
    "gap_pts": "31.9",
}

FIRST_WEEKS = ["2026-06-07", "2026-06-14", "2026-06-21", "2026-06-28"]
LAST_WEEKS = ["2026-11-01", "2026-11-08", "2026-11-15", "2026-11-22"]


def mean(xs: list[float]) -> float:
    return sum(xs) / len(xs)


def pct_change(last: float, first: float) -> float:
    return last / first - 1.0


def close(a: float, b: float, tol: float = 1e-10) -> bool:
    return abs(a - b) <= tol * max(1.0, abs(a), abs(b))


def signed_pct(x: float, digits: int = 1) -> str:
    pct = round(x * 100, digits)
    # Avoid "-0.0%"
    if pct == 0:
        return "0.0%"
    return f"{pct:+.{digits}f}%"


def load_indexes() -> list[dict[str, str]]:
    path = DATA / "weekly_indexes.csv"
    rows = []
    with path.open(encoding="utf-8") as f:
        for rec in csv.DictReader(f):
            if (
                rec["scope"] == "All"
                and rec["release_year"] == "All"
                and rec["membership_mode"] == "include_launches"
            ):
                rows.append(rec)
    rows.sort(key=lambda r: r["week_ending"])
    return rows


def load_dashboard_row() -> dict[str, str]:
    with (DATA / "dashboard_headline.csv").open(encoding="utf-8") as f:
        for rec in csv.DictReader(f):
            if rec["scope"] == "All products":
                return rec
    raise SystemExit("All products row missing from dashboard_headline.csv")


def main() -> int:
    rows = load_indexes()
    by_week = {r["week_ending"]: r for r in rows}
    missing = [w for w in FIRST_WEEKS + LAST_WEEKS if w not in by_week]
    if missing:
        print("Missing weeks:", missing, file=sys.stderr)
        return 1

    def col_mean(weeks: list[str], col: str) -> float:
        return mean([float(by_week[w][col]) for w in weeks])

    price = pct_change(col_mean(LAST_WEEKS, "price_index"), col_mean(FIRST_WEEKS, "price_index"))
    spend_idx = pct_change(col_mean(LAST_WEEKS, "spend_index"), col_mean(FIRST_WEEKS, "spend_index"))
    units_idx = pct_change(col_mean(LAST_WEEKS, "units_index"), col_mean(FIRST_WEEKS, "units_index"))
    spend_usd = pct_change(
        col_mean(LAST_WEEKS, "estimated_spend"), col_mean(FIRST_WEEKS, "estimated_spend")
    )
    units_lvl = pct_change(col_mean(LAST_WEEKS, "units_sold"), col_mean(FIRST_WEEKS, "units_sold"))
    opening = col_mean(FIRST_WEEKS, "estimated_spend")
    closing = col_mean(LAST_WEEKS, "estimated_spend")
    gap_pts = (spend_usd - price) * 100

    dash = load_dashboard_row()
    dash_price = float(dash["market_price"])
    dash_spend = float(dash["estimated_spend"])
    dash_units = float(dash["units"])
    dash_open = float(dash["opening_usd_wk"])
    dash_close = float(dash["closing_usd_wk"])

    print("Pokémon TCG market study headline")
    print("Scope: All  |  Release year: All  |  Membership: include_launches")
    print("Windows: June 1–28 vs October 26–November 22, 2026")
    print()
    print(f"  Price index change:           {price:.12%}    rounded {signed_pct(price)}")
    print(f"  Spend index change:           {spend_idx:.12%}    rounded {signed_pct(spend_idx)}")
    print(f"  Units index change:           {units_idx:.12%}    rounded {signed_pct(units_idx)}")
    print(f"  Spend from weekly dollars:    {spend_usd:.12%}    rounded {signed_pct(spend_usd)}")
    print(f"  Units from weekly counts:     {units_lvl:.12%}    rounded {signed_pct(units_lvl)}")
    print(f"  Opening estimated spend / wk: ${opening:,.2f}")
    print(f"  Closing estimated spend / wk: ${closing:,.2f}")
    print(f"  Spend minus price:            {gap_pts:.1f} pts   (exact {gap_pts:.10f})")
    print()
    print(
        f"Published headline: spend {PUBLISHED['spend']}, "
        f"prices {PUBLISHED['price']}, units {PUBLISHED['units']}; "
        f"spend outpaced prices by {PUBLISHED['gap_pts']} pts."
    )

    checks = [
        ("price vs expected", price, EXPECTED["price_change"]),
        ("spend index vs expected", spend_idx, EXPECTED["spend_change"]),
        ("units index vs expected", units_idx, EXPECTED["units_change"]),
        ("spend dollars vs expected", spend_usd, EXPECTED["spend_change"]),
        ("units counts vs expected", units_lvl, EXPECTED["units_change"]),
        ("price vs dashboard_headline", price, dash_price),
        ("spend vs dashboard_headline", spend_usd, dash_spend),
        ("units vs dashboard_headline", units_lvl, dash_units),
        ("opening $ vs dashboard_headline", opening, dash_open),
        ("closing $ vs dashboard_headline", closing, dash_close),
    ]
    failed = False
    for name, got, exp in checks:
        ok = close(got, exp)
        if not ok:
            failed = True
            print(f"FAIL {name}: got {got:.16f} expected {exp:.16f}", file=sys.stderr)
    rounded_ok = (
        signed_pct(price) == PUBLISHED["price"]
        and signed_pct(spend_usd) == PUBLISHED["spend"]
        and signed_pct(units_lvl) == PUBLISHED["units"]
        and f"{gap_pts:.1f}" == PUBLISHED["gap_pts"]
    )
    if not rounded_ok:
        failed = True
        print("FAIL rounded published figures did not match.", file=sys.stderr)

    if failed:
        print("Verification failed.")
        return 1
    print("Verification passed: exact values and published rounded figures match.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
