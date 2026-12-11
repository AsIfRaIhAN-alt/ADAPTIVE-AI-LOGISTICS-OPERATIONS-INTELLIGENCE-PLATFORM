"""Inventory risk and procurement recommendations (FR6, FR11, FR18, NFR6).

Turns a demand forecast, a price forecast, current stock and supplier offers
into one explainable recommendation per item:

* risk level: understock, overstock, expiry risk or ok;
* quantity: demand until the next review + safety stock - current stock,
  adjusted for expected price changes, shelf life, storage limit and the
  organization's learned buying habit (Organizational Memory);
* timing: the date by which the order must be placed;
* supplier: best balance of price, delivery time and quality.

Every adjustment adds a plain-language reason so users can judge the result.
"""
from __future__ import annotations

import math
from datetime import date, timedelta

from .personalization import MIN_DECISIONS

REVIEW_DAYS = 30          # the plan is reviewed monthly
SERVICE_Z = 1.28          # about 90% cycle service level
OVERSTOCK_MONTHS = 3      # more than 3 months of demand on hand is overstock


def demand_over(days: float, monthly: list[float]) -> float:
    """Expected demand over the next `days` days using monthly forecasts (30-day months)."""
    total, remaining = 0.0, days
    for i, m in enumerate(monthly):
        if remaining <= 0:
            break
        part = min(30.0, remaining)
        total += m * part / 30.0
        remaining -= part
    if remaining > 0 and monthly:
        total += monthly[-1] * remaining / 30.0
    return total


def choose_supplier(options: list[dict]) -> tuple[dict | None, list[dict]]:
    """Rank supplier offers. options: [{id, name, price, delivery_days, quality, kind}]."""
    if not options:
        return None, []
    min_price = min(o["price"] for o in options) or 1.0
    max_days = max(o.get("delivery_days") or 1 for o in options) or 1
    ranked = []
    for o in options:
        price_part = (o["price"] / min_price - 1.0) * 4  # 5% dearer costs 0.2
        delivery_part = (o.get("delivery_days") or 1) / max_days
        quality_part = (5 - (o.get("quality") or 3)) / 4
        score = 0.65 * price_part + 0.2 * delivery_part + 0.15 * quality_part
        ranked.append({**o, "score": round(score, 3), "cheapest": o["price"] == min_price})
    ranked.sort(key=lambda o: (o["score"], o["price"]))
    return ranked[0], ranked


def plan_item(
    item: dict,
    stock: float,
    demand: dict,
    price: dict | None,
    suppliers: list[dict],
    profile: dict | None = None,
    today: date | None = None,
    on_order: float = 0.0,
) -> dict:
    """Build the recommendation for one item.

    item: {id, name, unit, shelf_life_days, max_stock}
    demand: result of DemandForecaster.forecast_many for this item
    price: result of PriceForecaster.forecast_many (or None without price data)
    profile: {"factor": float, "decisions": int} learned from past decisions
    on_order: quantity already ordered from suppliers but not yet received
    """
    today = today or date.today()
    profile = profile or {"factor": 1.0, "decisions": 0}
    reasons: list[str] = []
    monthly = [m["point"] for m in demand["months"]]
    f1 = monthly[0] if monthly else 0.0
    m1 = demand["months"][0] if demand["months"] else {"low": 0, "high": 0}
    sigma = max((m1["high"] - m1["low"]) / 2.56, 0.1 * f1)

    best, ranked = choose_supplier(suppliers)
    lead = float(best["delivery_days"]) if best and best.get("delivery_days") else 3.0
    unit_price = float(best["price"]) if best else None

    daily = f1 / 30.0
    cover_days = stock / daily if daily > 0 else None
    safety = SERVICE_Z * sigma * math.sqrt((lead + REVIEW_DAYS) / 30.0)
    reorder_point = daily * lead + safety
    shelf = item.get("shelf_life_days") or None
    max_stock = item.get("max_stock") or None

    # ---------------- risk ----------------
    if demand["method"] == "no_data":
        risk = {"level": "no_data", "severity": "low",
                "text": "No demand history yet, so risk cannot be assessed."}
    elif daily <= 0:
        risk = ({"level": "overstock", "severity": "low",
                 "text": "Stock is held but no demand is expected."} if stock > 0 else
                {"level": "ok", "severity": "low", "text": "No stock and no expected demand."})
    elif stock < daily * lead:
        risk = {"level": "understock", "severity": "high",
                "text": f"Stock covers {cover_days:.0f} days but delivery takes {lead:.0f} days: "
                        f"a shortage is likely before new stock arrives."}
    elif stock < reorder_point:
        risk = {"level": "understock", "severity": "medium",
                "text": f"Stock ({stock:.0f}) is below the reorder point ({reorder_point:.0f})."}
    elif shelf and stock > daily * shelf:
        risk = {"level": "expiry", "severity": "high",
                "text": f"About {stock - daily * shelf:.0f} units may expire: stock lasts "
                        f"{cover_days:.0f} days but shelf life is {shelf} days."}
    elif stock > demand_over(OVERSTOCK_MONTHS * 30, monthly) or (max_stock and stock > max_stock):
        sev = "high" if cover_days and cover_days > 180 else "medium"
        risk = {"level": "overstock", "severity": sev,
                "text": f"Stock covers {cover_days:.0f} days, more than {OVERSTOCK_MONTHS} months of demand."}
    else:
        risk = {"level": "ok", "severity": "low",
                "text": f"Stock covers {cover_days:.0f} days, enough until the next review."}

    # ---------------- quantity ----------------
    horizon = lead + REVIEW_DAYS
    need = demand_over(horizon, monthly)
    base_qty = max(0.0, need + safety - stock)
    qty = base_qty
    reasons.append(
        f"Forecast demand is {f1:.0f} {item.get('unit') or 'units'} next month "
        f"({demand['method'].replace('_', ' ')}, {demand['confidence']} confidence)."
    )
    reasons.append(
        f"Demand over the next {horizon:.0f} days (delivery {lead:.0f} + review {REVIEW_DAYS}) is about "
        f"{need:.0f}; with safety stock {safety:.0f} and current stock {stock:.0f}, the base need is {base_qty:.0f}."
    )

    price_signal = None
    savings = 0.0
    if price and price.get("direction") in ("increase", "decrease"):
        price_signal = {"direction": price["direction"], "pct": price["peak_pct"], "in_months": price["peak_h"],
                        "alert": price["alert"]}
        reasons.append(price["explanation"])
        if price["direction"] == "increase" and price["alert"] and risk["level"] not in ("overstock", "expiry"):
            extra = demand_over(horizon + 30, monthly) - need
            if shelf:
                extra = min(extra, max(0.0, daily * shelf * 0.8 - (stock + qty)))
            if extra > 0:
                qty += extra
                if unit_price:
                    savings = extra * unit_price * price["peak_pct"] / 100
                reasons.append(
                    f"Buying about {extra:.0f} extra (one more month of demand) before the price rises"
                    + (f" could save about {savings:,.0f}." if savings else ".")
                )
        elif price["direction"] == "decrease" and price["alert"] and not (
                risk["level"] == "understock" and risk["severity"] == "high"):
            minimum = max(0.0, demand_over(lead + 7, monthly) + safety - stock)
            if minimum < qty:
                qty = minimum
                reasons.append("Price is expected to fall, so only the amount needed until the next "
                               "delivery plus one week is recommended now; buy the rest later.")

    personalization = {"factor": round(profile.get("factor", 1.0), 3),
                       "decisions": int(profile.get("decisions", 0)), "applied": False}
    if qty > 0 and personalization["decisions"] >= MIN_DECISIONS and abs(personalization["factor"] - 1) >= 0.02:
        qty *= personalization["factor"]
        personalization["applied"] = True
        reasons.append(
            f"Organizational Memory: your team usually orders {personalization['factor'] * 100:.0f}% of the "
            f"suggested amount for this item ({personalization['decisions']} confirmed decisions), so the "
            f"quantity was adjusted."
        )
    elif 0 < personalization["decisions"] < MIN_DECISIONS:
        reasons.append(f"Learning your buying habit: {personalization['decisions']}/{MIN_DECISIONS} confirmed "
                       f"decisions recorded; the generic recommendation is used until then.")

    if on_order > 0 and qty > 0:
        covered = min(qty, on_order)
        qty -= covered
        reasons.append(f"{on_order:.0f} {item.get('unit') or 'units'} are already on order and were subtracted.")

    if max_stock and stock + on_order + qty > max_stock:
        qty = max(0.0, max_stock - stock - on_order)
        reasons.append(f"Limited by the storage capacity of {max_stock:.0f}.")
    if shelf and daily > 0 and stock + qty > daily * shelf and risk["level"] != "expiry":
        qty = max(0.0, daily * shelf - stock)
        reasons.append(f"Limited so stock can be used within the {shelf}-day shelf life.")

    quantity = int(math.ceil(qty - 1e-9)) if qty > 0.5 else 0
    if risk["level"] in ("overstock", "expiry"):
        reasons.append("No purchase is recommended; use existing stock first.")
        quantity = 0

    # ---------------- timing ----------------
    if quantity == 0:
        urgency, order_by = "none", None
    else:
        safety_days = safety / daily if daily > 0 else 0
        slack = (cover_days if cover_days is not None else 0) - lead - safety_days
        if price_signal and price_signal["direction"] == "increase" and price_signal["alert"]:
            slack = min(slack, 7)
        slack = max(0.0, slack)
        order_by = today + timedelta(days=int(slack))
        urgency = "now" if slack < 1 else ("soon" if slack <= 7 else "later")
        reasons.append(
            "Order today." if urgency == "now" else f"Place the order by {order_by.isoformat()}."
        )
    if best:
        cheaper = [o for o in ranked if o["cheapest"]]
        why = "lowest price" if best["cheapest"] else "best balance of price, delivery and quality"
        reasons.append(f"Supplier: {best['name']} ({why}, {lead:.0f}-day delivery)"
                       + ("" if best["cheapest"] or not cheaper else
                          f"; {cheaper[0]['name']} is cheaper but slower or lower quality") + ".")

    priority = {"high": 3, "medium": 2, "low": 1}[risk["severity"]] if risk["level"] == "understock" else 0
    if price_signal and price_signal["direction"] == "increase" and price_signal["alert"]:
        priority += 1
    return {
        "item_id": item.get("id"),
        "item": item.get("name"),
        "unit": item.get("unit"),
        "stock": round(stock, 1),
        "on_order": round(on_order, 1),
        "forecast_next_month": round(f1, 1),
        "daily_demand": round(daily, 2),
        "cover_days": None if cover_days is None else round(cover_days, 1),
        "safety_stock": round(safety, 1),
        "reorder_point": round(reorder_point, 1),
        "risk": risk,
        "base_quantity": int(math.ceil(base_qty)) if base_qty > 0.5 else 0,
        "quantity": quantity,
        "urgency": urgency,
        "order_by": order_by.isoformat() if order_by else None,
        "supplier": best,
        "suppliers": ranked,
        "unit_price": unit_price,
        "estimated_cost": round(quantity * unit_price, 2) if unit_price else None,
        "estimated_savings": round(savings, 2) if savings else 0.0,
        "price_signal": price_signal,
        "personalization": personalization,
        "demand_method": demand["method"],
        "confidence": demand["confidence"],
        "priority": priority,
        "reasons": reasons,
    }


def apply_budget(plans: list[dict], budget_remaining: float | None) -> dict:
    """Mark which recommendations fit in the remaining budget, most urgent first."""
    total = sum(p["estimated_cost"] or 0 for p in plans if p["quantity"] > 0)
    if budget_remaining is None:
        for p in plans:
            p["within_budget"] = None
        return {"total_cost": round(total, 2), "budget_remaining": None, "over_budget": False}
    running = 0.0
    order = sorted([p for p in plans if p["quantity"] > 0],
                   key=lambda p: (-p["priority"], p["cover_days"] if p["cover_days"] is not None else 1e9))
    for p in plans:
        p["within_budget"] = None
    for p in order:  # most urgent first; an item that does not fit is skipped, smaller ones may still fit
        cost = p["estimated_cost"] or 0
        p["within_budget"] = running + cost <= budget_remaining
        if p["within_budget"]:
            running += cost
        else:
            p["reasons"].append("This purchase does not fit in what is left of the monthly budget after "
                                "more urgent items; consider splitting it or postponing it.")
    return {"total_cost": round(total, 2), "budget_remaining": round(budget_remaining, 2),
            "over_budget": total > budget_remaining}
