"""RFM customer segmentation (Recency, Frequency, Monetary value).

Each customer receives a 1-5 score for:
* Recency   - days since the last purchase (fewer days = higher score);
* Frequency - number of invoices;
* Monetary  - total amount spent.

Scores are percentile ranks, so they work for any number of customers.
Customers are then placed in a segment using the widely used R x FM grid.
"""
from __future__ import annotations

from datetime import date

import numpy as np

SEGMENTS: dict[str, dict[str, str]] = {
    "Champions": {
        "description": "Bought recently, buy often and spend the most.",
        "action": "Reward them: loyalty points, early access to new stock, thank-you offers.",
        "color": "#1f9d55",
    },
    "Loyal Customers": {
        "description": "Buy regularly and spend well.",
        "action": "Upsell higher-value products and ask for referrals.",
        "color": "#2f855a",
    },
    "Potential Loyalists": {
        "description": "Recent customers with average frequency and spend.",
        "action": "Offer a membership card or bundle deals to make them regulars.",
        "color": "#3182ce",
    },
    "New Customers": {
        "description": "Bought very recently, but only once or twice.",
        "action": "Welcome offer and an easy reason to come back for a second purchase.",
        "color": "#4299e1",
    },
    "Promising": {
        "description": "Recent shoppers who have not spent much yet.",
        "action": "Small discounts on popular items to build the habit.",
        "color": "#63b3ed",
    },
    "Need Attention": {
        "description": "Average recency, frequency and spend; starting to slip.",
        "action": "Limited-time offer based on what they bought before.",
        "color": "#d69e2e",
    },
    "About to Sleep": {
        "description": "Below-average recency and frequency.",
        "action": "Remind them of popular products and current offers.",
        "color": "#dd6b20",
    },
    "At Risk": {
        "description": "Used to buy often and spend well, but not recently.",
        "action": "Personal message or call with a targeted discount.",
        "color": "#e53e3e",
    },
    "Can't Lose Them": {
        "description": "Were among the best customers; a long time since the last visit.",
        "action": "Contact them directly and win them back before they leave for good.",
        "color": "#c53030",
    },
    "Hibernating": {
        "description": "Low spend and frequency, last purchase long ago.",
        "action": "Include in general promotions only; do not spend much on them.",
        "color": "#718096",
    },
    "Lost": {
        "description": "Lowest recency, frequency and spend.",
        "action": "Low priority; try one reactivation campaign, then stop.",
        "color": "#4a5568",
    },
}
SEGMENT_ORDER = list(SEGMENTS)


def percentile_scores(values, higher_is_better: bool = True) -> np.ndarray:
    """1-5 scores from percentile ranks (ties share the average rank)."""
    v = np.asarray(values, dtype=float)
    n = len(v)
    if n == 0:
        return np.array([], dtype=int)
    if n == 1:
        return np.array([3])
    order = v if higher_is_better else -v
    # average rank of ties, 1..n
    sorter = np.argsort(order, kind="mergesort")
    ranks = np.empty(n)
    ranks[sorter] = np.arange(1, n + 1)
    for val in np.unique(order):
        mask = order == val
        ranks[mask] = ranks[mask].mean()
    pct = ranks / n
    return np.clip(np.ceil(pct * 5), 1, 5).astype(int)


def segment_for(r: int, fm: int) -> str:
    if r <= 2:
        if fm == 1:
            return "Lost" if r == 1 else "Hibernating"
        if fm == 2:
            return "Hibernating"
        if fm <= 4:
            return "At Risk"
        return "Can't Lose Them"
    if r == 3:
        if fm <= 2:
            return "About to Sleep"
        if fm == 3:
            return "Need Attention"
        return "Loyal Customers"
    if r == 4:
        if fm == 1:
            return "Promising"
        if fm <= 3:
            return "Potential Loyalists"
        return "Loyal Customers"
    # r == 5
    if fm == 1:
        return "New Customers"
    if fm <= 3:
        return "Potential Loyalists"
    return "Champions"


def compute_rfm(customers: list[dict], as_of: date) -> dict:
    """customers: [{"id", "name", "purchases": [(date, amount), ...], ...extra fields}].

    Customers without purchases are left out. Returns rows, segment summary and
    an R x FM grid of customer counts.
    """
    rows = []
    for c in customers:
        purchases = c.get("purchases") or []
        if not purchases:
            continue
        last = max(d for d, _ in purchases)
        first = min(d for d, _ in purchases)
        extra = {k: v for k, v in c.items() if k != "purchases"}
        rows.append({
            **extra,
            "recency_days": (as_of - last).days,
            "frequency": len(purchases),
            "monetary": round(float(sum(a for _, a in purchases)), 2),
            "last_purchase": last.isoformat(),
            "first_purchase": first.isoformat(),
        })
    if not rows:
        return {"customers": [], "segments": [], "grid": [[0] * 5 for _ in range(5)], "as_of": as_of.isoformat()}

    r = percentile_scores([x["recency_days"] for x in rows], higher_is_better=False)
    f = percentile_scores([x["frequency"] for x in rows])
    m = percentile_scores([x["monetary"] for x in rows])
    grid = [[0] * 5 for _ in range(5)]  # grid[r-1][fm-1]
    for i, row in enumerate(rows):
        fm = int((f[i] + m[i]) // 2)  # rounded down: both must be high for a high FM
        seg = segment_for(int(r[i]), fm)
        row.update({
            "r": int(r[i]), "f": int(f[i]), "m": int(m[i]), "fm": fm,
            "rfm_code": f"{r[i]}{f[i]}{m[i]}", "rfm_score": int(r[i] + f[i] + m[i]),
            "segment": seg, "action": SEGMENTS[seg]["action"],
            "average_order": round(row["monetary"] / row["frequency"], 2),
        })
        grid[int(r[i]) - 1][fm - 1] += 1

    total_rev = sum(x["monetary"] for x in rows) or 1.0
    summary = []
    for seg in SEGMENT_ORDER:
        members = [x for x in rows if x["segment"] == seg]
        if not members:
            continue
        rev = sum(x["monetary"] for x in members)
        summary.append({
            "segment": seg, **SEGMENTS[seg],
            "customers": len(members),
            "share": round(len(members) / len(rows) * 100, 1),
            "revenue": round(rev, 2),
            "revenue_share": round(rev / total_rev * 100, 1),
            "avg_recency_days": round(float(np.mean([x["recency_days"] for x in members])), 1),
            "avg_frequency": round(float(np.mean([x["frequency"] for x in members])), 1),
            "avg_monetary": round(float(np.mean([x["monetary"] for x in members])), 2),
        })
    rows.sort(key=lambda x: (-x["rfm_score"], -x["monetary"]))
    return {"customers": rows, "segments": summary, "grid": grid, "as_of": as_of.isoformat()}
