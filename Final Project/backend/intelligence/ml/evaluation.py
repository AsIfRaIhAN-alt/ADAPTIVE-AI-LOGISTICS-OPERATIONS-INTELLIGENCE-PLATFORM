"""Model comparison for the central research question (FR19, NFR7).

Can the system learn an organization's buying habit? Three ways of predicting
what the organization will actually order are compared on simulated
organizations whose habit is known in advance:

* generic       - the plain recommendation (forecast + safety - stock);
* org_history   - only the organization's own past orders (average of the last 3);
* personalized  - the generic recommendation x the learned Organizational Memory factor.

The first 12 months of each simulation are history, months 12-23 are used for
learning and months 24-35 are the held-out test period. MAE is the mean
absolute difference between predicted and actual order quantities.
"""
from __future__ import annotations

import numpy as np

from . import synthetic
from .personalization import is_applied, update_factor

ORGS = [
    {"name": "Org A - orders 25% below the suggestion", "habit": 0.75, "noise": 0.06},
    {"name": "Org B - orders 20% above for safety", "habit": 1.20, "noise": 0.08},
    {"name": "Org C - follows the suggestion", "habit": 1.00, "noise": 0.10},
]
N_MONTHS = 36
HISTORY = 12
TEST_FROM = 24


def compare_models(forecaster, n_items: int = 25, seed: int = 11) -> dict:
    rng = np.random.default_rng(seed)
    results = []
    for org in ORGS:
        series = [synthetic.random_demand_series(rng, N_MONTHS) for _ in range(n_items)]
        stock = np.array([s[0][:HISTORY].mean() * 0.5 for s in series])
        factor = np.ones(n_items)
        count = np.zeros(n_items, dtype=int)
        orders: list[list[float]] = [[] for _ in range(n_items)]
        err = {"generic": [], "org_history": [], "personalized": []}
        for t in range(HISTORY, N_MONTHS):
            batch = [{"history": list(s[0][:t]), "last_month": (s[1] - 1 + t - 1) % 12 + 1} for s in series]
            fc = forecaster.forecast_many(batch)
            for i, (values, _) in enumerate(series):
                m1 = fc[i]["months"][0]
                safety = 1.28 * max((m1["high"] - m1["low"]) / 2.56, 0.1 * m1["point"])
                rec = max(0.0, m1["point"] + safety - stock[i])
                actual = max(0.0, round(rec * org["habit"] * rng.lognormal(0, org["noise"])))
                if t >= TEST_FROM:
                    hist_pred = float(np.mean(orders[i][-3:])) if orders[i] else rec
                    pers_pred = rec * factor[i] if is_applied(count[i]) else rec
                    err["generic"].append(abs(rec - actual))
                    err["org_history"].append(abs(hist_pred - actual))
                    err["personalized"].append(abs(pers_pred - actual))
                factor[i], count[i] = update_factor(factor[i], count[i], rec, actual)
                orders[i].append(actual)
                stock[i] = max(0.0, stock[i] + actual - values[t])
        mae = {k: round(float(np.mean(v)), 2) for k, v in err.items()}
        best = min(mae, key=mae.get)
        results.append({
            "organization": org["name"],
            "true_habit": org["habit"],
            "learned_factor": round(float(np.median(factor)), 3),
            "mae": mae,
            "best": best,
            "personalization_gain_pct": round((1 - mae["personalized"] / mae["generic"]) * 100, 1)
            if mae["generic"] else 0.0,
        })
    wins = sum(r["best"] == "personalized" for r in results)
    return {
        "method": "Simulated organizations with known buying habits; months 24-35 held out.",
        "organizations": results,
        "summary": (f"Personalized model had the lowest MAE in {wins} of {len(results)} simulated organizations. "
                    "For an organization that follows the suggestion, the generic and personalized "
                    "models should be about equal."),
    }
