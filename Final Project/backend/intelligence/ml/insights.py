"""Business insights built on top of the forecasts (pure functions, no Django).

* buy_calendar      - which calendar months an item is usually cheapest / dearest
* price_advice      - selling price that keeps the target margin after cost changes
* classify_profit   - star / volume / niche / slow / loss labels for items
* project_cash      - week-by-week cash balance from expected in- and outflows
* accuracy_summary  - how close past forecasts were to what really happened
"""
from __future__ import annotations

import calendar
import math

import numpy as np

MONTH_NAMES = [calendar.month_abbr[m] for m in range(1, 13)]


# --------------------------------------------------------------------------- #
# Best time to buy
# --------------------------------------------------------------------------- #
def buy_calendar(labels: list[str], values: list[float]) -> dict | None:
    """Seasonal price index per calendar month (needs 12+ months of prices).

    The long-term trend (inflation) is removed first, so the index shows only the
    seasonal part: -4% means that month is usually 4% cheaper than the trend.
    """
    if len(values) < 12 or len(labels) != len(values):
        return None
    p = np.log(np.maximum(np.asarray(values, dtype=float), 1e-6))
    x = np.arange(len(p), dtype=float)
    slope, intercept = np.polyfit(x, p, 1)
    resid = p - (intercept + slope * x)
    months = [int(lab[5:7]) for lab in labels]
    by_month: dict[int, list[float]] = {}
    for m, r in zip(months, resid):
        by_month.setdefault(m, []).append(float(r))
    index = {m: (math.exp(float(np.mean(v))) - 1) * 100 for m, v in by_month.items()}
    mean_idx = float(np.mean(list(index.values())))
    index = {m: round(v - mean_idx, 1) for m, v in index.items()}  # centre on 0
    ordered = sorted(index.items(), key=lambda kv: kv[1])
    cheapest = [m for m, _ in ordered[:2]]
    dearest = [m for m, _ in ordered[-2:]][::-1]
    spread = ordered[-1][1] - ordered[0][1]
    yearly_trend = (math.exp(slope * 12) - 1) * 100
    if spread < 3:
        advice = "The price does not follow a clear season. Buy when you need it."
    else:
        advice = (f"Usually cheapest in {' and '.join(MONTH_NAMES[m - 1] for m in cheapest)} and dearest in "
                  f"{' and '.join(MONTH_NAMES[m - 1] for m in dearest)} - about {spread:.0f}% difference. "
                  f"Stock up before the dear months if shelf life and storage allow.")
    return {
        "months": [{"month": m, "name": MONTH_NAMES[m - 1], "pct": index.get(m)} for m in range(1, 13)],
        "cheapest": [MONTH_NAMES[m - 1] for m in cheapest],
        "dearest": [MONTH_NAMES[m - 1] for m in dearest],
        "spread_pct": round(spread, 1),
        "trend_pct_per_year": round(yearly_trend, 1),
        "seasonal": spread >= 3,
        "advice": advice,
    }


# --------------------------------------------------------------------------- #
# Price advisor
# --------------------------------------------------------------------------- #
def round_price(p: float) -> float:
    if p >= 100:
        return float(math.ceil(p / 5) * 5)
    if p >= 20:
        return float(math.ceil(p))
    return float(math.ceil(p * 2) / 2)


def price_advice(cost_now: float, cost_future: float, sell_price: float, target_margin_pct: float) -> dict:
    """Compare today's selling price with the cost now and the forecast cost.

    margin = (selling price - cost) / selling price
    """
    target = target_margin_pct / 100
    margin_now = (sell_price - cost_now) / sell_price * 100 if sell_price > 0 else None
    margin_future = (sell_price - cost_future) / sell_price * 100 if sell_price > 0 else None
    suggested = round_price(cost_future / (1 - target)) if target < 1 else sell_price
    if sell_price <= 0:
        status, text = "no_price", "No selling price is set for this item."
    elif margin_future is not None and margin_future < target_margin_pct - 2:
        status = "raise"
        text = (f"At the expected cost of {cost_future:,.2f} the margin falls to {margin_future:.0f}%. "
                f"Selling at {suggested:,.0f} keeps your {target_margin_pct:.0f}% target.")
    elif margin_now is not None and margin_now > target_margin_pct + 12:
        status = "room"
        text = (f"Margin is {margin_now:.0f}%, well above your {target_margin_pct:.0f}% target. "
                f"You could lower the price to {suggested:,.0f} to sell more, or keep it.")
    else:
        status, text = "ok", f"Margin stays close to your {target_margin_pct:.0f}% target."
    return {
        "cost_now": round(cost_now, 2), "cost_future": round(cost_future, 2), "sell_price": round(sell_price, 2),
        "margin_now_pct": None if margin_now is None else round(margin_now, 1),
        "margin_future_pct": None if margin_future is None else round(margin_future, 1),
        "suggested_price": suggested, "status": status, "advice": text,
    }


# --------------------------------------------------------------------------- #
# Profit per item
# --------------------------------------------------------------------------- #
def classify_profit(rows: list[dict]) -> list[dict]:
    """rows need gross_profit, margin_pct and turnover (times sold per stock level)."""
    if not rows:
        return rows
    profits = [r["gross_profit"] for r in rows]
    median_profit = float(np.median(profits))
    for r in rows:
        if r["gross_profit"] < 0:
            label, tip = "loss", "Sold below cost. Check the price or the supplier."
        elif r["turnover"] is not None and r["turnover"] < 0.5 and r["gross_profit"] <= median_profit:
            label, tip = "slow", "Moves slowly and ties up cash. Order less or run an offer."
        elif r["gross_profit"] > median_profit and r["margin_pct"] >= 15:
            label, tip = "star", "Earns well and sells well. Never let it run out."
        elif r["gross_profit"] > median_profit:
            label, tip = "volume", "Brings in a lot of money at a thin margin. Watch supplier prices closely."
        else:
            label, tip = "niche", "Good margin but small sales. Promote it to the right customers."
        r["class"], r["tip"] = label, tip
    return rows


# --------------------------------------------------------------------------- #
# Cash flow
# --------------------------------------------------------------------------- #
def project_cash(opening: float, weeks: list[dict]) -> dict:
    """weeks: [{"label", "inflow": {name: amount}, "outflow": {name: amount}}]"""
    balance = opening
    out, lowest = [], (opening, None)
    for w in weeks:
        cin = sum(w["inflow"].values())
        cout = sum(w["outflow"].values())
        balance += cin - cout
        row = {**w, "total_in": round(cin, 2), "total_out": round(cout, 2), "net": round(cin - cout, 2),
               "balance": round(balance, 2)}
        out.append(row)
        if balance < lowest[0]:
            lowest = (balance, w["label"])
    return {"opening": round(opening, 2), "weeks": out, "closing": round(balance, 2),
            "lowest_balance": round(lowest[0], 2), "lowest_week": lowest[1],
            "goes_negative": any(r["balance"] < 0 for r in out)}


# --------------------------------------------------------------------------- #
# Forecast accuracy
# --------------------------------------------------------------------------- #
def accuracy_pct(predicted: list[float], actual: list[float]) -> float | None:
    """100% minus the weighted absolute percentage error, floored at 0."""
    total = float(np.sum(actual))
    if total <= 0 or not predicted:
        return None
    wape = float(np.sum(np.abs(np.asarray(predicted) - np.asarray(actual)))) / total
    return round(max(0.0, 100 * (1 - wape)), 1)


def accuracy_summary(items: list[dict]) -> dict:
    """items: [{"item", "points": [{"month", "predicted", "actual", "low", "high"}]}]"""
    all_p, all_a, inside, n = [], [], 0, 0
    for it in items:
        pts = it["points"]
        it["accuracy_pct"] = accuracy_pct([p["predicted"] for p in pts], [p["actual"] for p in pts])
        for p in pts:
            all_p.append(p["predicted"])
            all_a.append(p["actual"])
            if p.get("low") is not None and p.get("high") is not None:
                n += 1
                inside += int(p["low"] <= p["actual"] <= p["high"])
    scored = [i for i in items if i["accuracy_pct"] is not None]
    scored.sort(key=lambda i: -i["accuracy_pct"])
    return {
        "overall_pct": accuracy_pct(all_p, all_a),
        "within_range_pct": round(inside / n * 100, 1) if n else None,
        "items": scored,
        "best": [i["item"] for i in scored[:3]],
        "worst": [i["item"] for i in scored[-3:]][::-1] if len(scored) > 3 else [],
    }
