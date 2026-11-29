"""Paired spending, volume and price trends for the correction hypothesis."""

from datetime import timedelta
from math import sqrt
from statistics import mean, NormalDist

from metrics import PROTOCOL, SCOPES, WINDOW, day, fit_weekly, number


Z = NormalDist().inv_cdf((1 + PROTOCOL["confidence_level"]) / 2)
PRICE_FIELDS = ("price_index", "sales_weighted_fisher", "median_quote", "sold_weighted_quote")
DEMAND_FIELDS = ("real_spend", "real_spend_carry", "units", "nominal_spend")
FITS = ("all_weeks", "without_launch_weeks")


def growth(fit):
    dt = fit["span_weeks"]
    keys = ("ols_per_week", "nw_low_per_week", "nw_high_per_week",
            "theil_sen_per_week", "nw_se_per_week")
    return tuple(fit[key] * dt for key in keys)


def fieller(price, demand, price_se, demand_se, difference_se):
    """Return the finite interval when the price slope is separated from zero."""
    cov = (price_se ** 2 + demand_se ** 2 - difference_se ** 2) / 2
    a = price ** 2 - Z ** 2 * price_se ** 2
    b = -2 * (price * demand - Z ** 2 * cov)
    c = demand ** 2 - Z ** 2 * demand_se ** 2
    if a <= 0:
        return None, None, "unbounded: price confidence interval includes zero"
    disc = max(0.0, b * b - 4 * a * c)
    return (-b - sqrt(disc)) / (2 * a), (-b + sqrt(disc)) / (2 * a), "bounded"


def verdict(metric, price, demand, delta):
    price_point, price_low, price_high, price_sen, _ = price
    if price_high >= 0 or price_sen >= 0:
        return ("Inconclusive",
                "Price increased with a positive 95% lower bound."
                if price_low > 0 else "The price decline is not confirmed by its interval and Theil–Sen.")
    _, low, high, sen, _ = demand if metric == "units" else delta
    if low > 0 and sen > 0:
        return ("Supports correction",
                "Units increased as prices fell." if metric == "units" else "Spending outperformed falling prices.")
    if high <= 0 and sen < 0:
        return ("Supports collapse",
                "Units declined as prices fell." if metric == "units" else "Spending fell faster than prices.")
    return ("Inconclusive",
            "Units and prices do not show a confirmed opposing or joint decline."
            if metric == "units" else "The relative change is not resolved by the paired interval and Theil–Sen.")


def paired_test(scope, rows, demand_metric, price_metric, fit_name):
    common = []
    for r in rows:
        if fit_name == "without_launch_weeks" and str(r["launch_week"]) == "1":
            continue
        demand, price = number(r[demand_metric]), number(r[price_metric])
        if demand is not None and price is not None:
            common.append((day(r["week_start"]), demand, price))
    if len(common) < WINDOW:
        return None
    demand_base = mean(x[1] for x in common[:WINDOW])
    price_base = mean(x[2] for x in common[:WINDOW])
    demand = [(d, 100 * v / demand_base) for d, v, p in common]
    price = [(d, 100 * p / price_base) for d, v, p in common]
    spread = [(d, v - p) for (d, v), (_, p) in zip(demand, price)]
    pr, dm, dif = (growth(fit_weekly(values)) for values in (price, demand, spread))
    p, pl, ph, ps, pe = pr
    a, al, ah, demand_sen, ae = dm
    gap, gl, gh, gs, ge = dif
    low, high, ratio_status = fieller(p, a, pe, ae, ge)
    status, why = verdict(demand_metric, pr, dm, dif)
    return {
        "scope": scope, "demand_measure": demand_metric, "price_measure": price_metric, "fit": fit_name,
        "weeks": len(common), "from_date": common[0][0], "through_date": common[-1][0] + timedelta(days=6),
        "demand_change_pct": a, "demand_ci_low_pct": al, "demand_ci_high_pct": ah, "demand_sen_pct": demand_sen,
        "price_change_pct": p, "price_ci_low_pct": pl, "price_ci_high_pct": ph, "price_sen_pct": ps,
        "difference_pp": gap, "difference_ci_low_pp": gl, "difference_ci_high_pp": gh, "difference_sen_pp": gs,
        "ratio": a / p if p != 0 else None, "ratio_ci_low": low, "ratio_ci_high": high,
        "ratio_interval_status": ratio_status,
        "relative_point_direction": "outperformed" if gap > 0 else "lagged" if gap < 0 else "equal",
        "verdict": status, "evidence": why,
    }


def paired_tests(weekly):
    grouped = {scope: sorted((r for r in weekly if r["scope"] == scope), key=lambda r: r["week_start"])
               for scope in SCOPES}
    for scope, rows in grouped.items():
        for demand in DEMAND_FIELDS:
            for price in PRICE_FIELDS:
                for fit in FITS:
                    result = paired_test(scope, rows, demand, price, fit)
                    if result:
                        yield result
