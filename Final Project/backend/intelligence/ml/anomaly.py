"""Unusual purchase detection (FR15, secondary feature).

An Isolation Forest looks at two scale-free features per purchase:
* how far the unit cost is from the item's usual (median) cost;
* how far the quantity is from the item's usual quantity.
A purchase is flagged when the forest isolates it and a plain-language reason
can be given, or when the deviation is very large on its own.
"""
from __future__ import annotations

import math
from collections import defaultdict

import numpy as np
from sklearn.ensemble import IsolationForest

MIN_ROWS_PER_ITEM = 5
COST_REASON = 0.25     # 25% away from the usual cost
QTY_REASON = 2.5       # 2.5x more (or 1/2.5 less) than the usual quantity
STRONG_COST = 0.40
STRONG_QTY = 4.0


def detect(purchases: list[dict], contamination: float = 0.04) -> list[dict]:
    """purchases: [{"id", "item_id", "quantity", "unit_cost"}]. Returns flags."""
    by_item = defaultdict(list)
    for p in purchases:
        if p.get("quantity", 0) > 0 and p.get("unit_cost", 0) > 0:
            by_item[p["item_id"]].append(p)

    rows, feats = [], []
    for item_rows in by_item.values():
        if len(item_rows) < MIN_ROWS_PER_ITEM:
            continue
        med_cost = float(np.median([r["unit_cost"] for r in item_rows]))
        med_qty = float(np.median([r["quantity"] for r in item_rows]))
        for r in item_rows:
            cost_dev = r["unit_cost"] / med_cost - 1
            qty_ratio = r["quantity"] / med_qty if med_qty else 1.0
            rows.append((r, cost_dev, qty_ratio, med_cost, med_qty))
            feats.append([math.log(1 + cost_dev) if cost_dev > -1 else -5, math.log(max(qty_ratio, 1e-3))])
    if not rows:
        return []

    isolated = np.zeros(len(rows), dtype=bool)
    scores = np.zeros(len(rows))
    if len(rows) >= 30:
        forest = IsolationForest(n_estimators=200, contamination=contamination, random_state=0)
        X = np.array(feats)
        isolated = forest.fit_predict(X) == -1
        scores = -forest.score_samples(X)

    flags = []
    for i, (r, cost_dev, qty_ratio, med_cost, med_qty) in enumerate(rows):
        reasons = []
        if abs(cost_dev) >= COST_REASON:
            word = "above" if cost_dev > 0 else "below"
            reasons.append(f"Unit cost {r['unit_cost']:,.2f} is {abs(cost_dev) * 100:.0f}% {word} "
                           f"this item's usual {med_cost:,.2f}.")
        if qty_ratio >= QTY_REASON:
            reasons.append(f"Quantity {r['quantity']:,.0f} is {qty_ratio:.1f}x the usual {med_qty:,.0f}.")
        elif qty_ratio <= 1 / QTY_REASON:
            reasons.append(f"Quantity {r['quantity']:,.0f} is much smaller than the usual {med_qty:,.0f}.")
        strong = abs(cost_dev) >= STRONG_COST or qty_ratio >= STRONG_QTY
        if reasons and (isolated[i] or strong):
            flags.append({
                "id": r["id"],
                "item_id": r["item_id"],
                "score": round(float(scores[i]), 3),
                "severity": "high" if strong else "medium",
                "reasons": reasons,
            })
    flags.sort(key=lambda f: (f["severity"] != "high", -f["score"]))
    return flags
