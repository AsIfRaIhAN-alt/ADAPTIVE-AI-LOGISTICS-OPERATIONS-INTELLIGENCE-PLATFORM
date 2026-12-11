"""Demand and price forecasting with gradient boosting.

Model: scikit-learn HistGradientBoostingRegressor, the histogram-based gradient
boosting algorithm used by LightGBM. Three models are trained for each task:

* a point model (squared error) for the expected value;
* a 10% and a 90% quantile model, which give an 80% prediction range.

The models are global: one model learns from hundreds of synthetic series and
is then applied to every item of every organization. Items with fewer than six
months of history use a simple fallback (cold start, FR14 / NFR10).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor

from . import synthetic
from .features import (
    DEMAND_FEATURES, HORIZONS, MIN_HISTORY, PRICE_FEATURES,
    demand_row, demand_scale, price_row, training_rows_demand, training_rows_price,
)

PRICE_ALERT_PCT = 5.0       # expected change (%) that raises a price alert
PRICE_STABLE_PCT = 3.0      # smaller expected changes are called "stable"


def _gbm(loss: str, seed: int, quantile: float | None = None) -> HistGradientBoostingRegressor:
    kwargs = dict(
        loss=loss, max_iter=250, learning_rate=0.06, max_leaf_nodes=31,
        min_samples_leaf=40, l2_regularization=0.1, random_state=seed,
    )
    if quantile is not None:
        kwargs["quantile"] = quantile
    return HistGradientBoostingRegressor(**kwargs)


@dataclass
class QuantileGBM:
    """Point + 10% + 90% gradient-boosting models trained on the same rows."""

    seed: int = 42
    point: HistGradientBoostingRegressor | None = None
    low: HistGradientBoostingRegressor | None = None
    high: HistGradientBoostingRegressor | None = None

    def fit(self, X: np.ndarray, y: np.ndarray) -> "QuantileGBM":
        self.point = _gbm("squared_error", self.seed).fit(X, y)
        self.low = _gbm("quantile", self.seed, 0.10).fit(X, y)
        self.high = _gbm("quantile", self.seed, 0.90).fit(X, y)
        return self

    def predict(self, X: np.ndarray):
        p = self.point.predict(X)
        lo = np.minimum(self.low.predict(X), p)
        hi = np.maximum(self.high.predict(X), p)
        return p, lo, hi


# --------------------------------------------------------------------------- #
# Demand
# --------------------------------------------------------------------------- #
@dataclass
class DemandForecaster:
    model: QuantileGBM
    metrics: dict = field(default_factory=dict)
    feature_names: list = field(default_factory=lambda: list(DEMAND_FEATURES))

    @classmethod
    def train(cls, series_list, seed: int = 42) -> "DemandForecaster":
        X, y = training_rows_demand(series_list)
        return cls(model=QuantileGBM(seed=seed).fit(X, y))

    def _raw(self, histories, last_months, horizons):
        rows = [demand_row(h, m, hz) for h, m, hz in zip(histories, last_months, horizons)]
        p, lo, hi = self.model.predict(np.array(rows, dtype=float))
        scales = np.array([demand_scale(h) for h in histories])
        return np.maximum(p * scales, 0), np.maximum(lo * scales, 0), np.maximum(hi * scales, 0)

    def forecast_many(self, items: list[dict]) -> list[dict]:
        """Forecast the next three months for many items at once.

        items: [{"history": [monthly totals, oldest first], "last_month": 1..12}, ...]
        The current, incomplete month must not be part of the history.
        """
        results: list[dict | None] = [None] * len(items)
        model_idx = []
        for i, item in enumerate(items):
            hist = [float(v) for v in item["history"]]
            if len(hist) >= MIN_HISTORY:
                model_idx.append(i)
            else:
                results[i] = _cold_start_demand(hist)

        if model_idx:
            # Forward forecasts for h = 1..3
            hs, ms, hz = [], [], []
            for i in model_idx:
                for h in HORIZONS:
                    hs.append(items[i]["history"]); ms.append(items[i]["last_month"]); hz.append(h)
            p, lo, hi = self._raw(hs, ms, hz)

            # One-step backtest over the last (up to) 6 months of each item
            bt_h, bt_m, bt_owner, bt_actual, bt_ma = [], [], [], [], []
            for i in model_idx:
                hist = np.asarray(items[i]["history"], dtype=float)
                n = len(hist)
                for k in range(1, min(6, n - MIN_HISTORY) + 1):
                    past = hist[: n - k]
                    last_m = (items[i]["last_month"] - 1 - k) % 12 + 1
                    bt_h.append(past); bt_m.append(last_m); bt_owner.append(i)
                    bt_actual.append(hist[n - k]); bt_ma.append(past[-3:].mean())
            bt_pred = self._raw(bt_h, bt_m, [1] * len(bt_h))[0] if bt_h else np.array([])

            for j, i in enumerate(model_idx):
                hist = np.asarray(items[i]["history"], dtype=float)
                sl = slice(j * 3, j * 3 + 3)
                owner = [k for k, o in enumerate(bt_owner) if o == i]
                actual = np.array([bt_actual[k] for k in owner])
                mae_model = float(np.mean(np.abs(bt_pred[owner] - actual))) if owner else None
                mae_ma = float(np.mean(np.abs(np.array([bt_ma[k] for k in owner]) - actual))) if owner else None
                use_ma = len(owner) >= 4 and mae_ma < 0.85 * mae_model
                if use_ma:
                    level = float(hist[-3:].mean())
                    resid = float(np.std([bt_ma[k] - bt_actual[k] for k in owner])) if len(owner) > 1 else 0.2 * level
                    months = [_month(h, level, max(0, level - 1.28 * resid), level + 1.28 * resid) for h in HORIZONS]
                    method = "moving_average"
                else:
                    months = [_month(h, p[sl][h - 1], lo[sl][h - 1], hi[sl][h - 1]) for h in HORIZONS]
                    method = "gradient_boosting"
                denom = float(actual.sum()) if owner else 0.0
                chosen_mae = (mae_ma if use_ma else mae_model)
                wape = (chosen_mae * len(owner) / denom) if owner and denom > 0 else None
                confidence = "high" if len(hist) >= 12 and wape is not None and wape <= 0.25 else "medium"
                results[i] = {
                    "method": method,
                    "confidence": confidence,
                    "history_months": len(hist),
                    "months": months,
                    "backtest": {
                        "points": len(owner),
                        "mae_model": _r(mae_model),
                        "mae_moving_average": _r(mae_ma),
                        "wape": _r(wape, 3),
                    },
                    "explanation": _demand_explanation(method, len(hist), wape),
                }
        return results  # type: ignore[return-value]


def _month(h: int, point: float, low: float, high: float) -> dict:
    return {"h": h, "point": round(float(point), 1), "low": round(float(low), 1), "high": round(float(high), 1)}


def _r(v, digits: int = 2):
    return None if v is None else round(float(v), digits)


def _cold_start_demand(hist: list[float]) -> dict:
    if not hist:
        return {
            "method": "no_data", "confidence": "none", "history_months": 0,
            "months": [_month(h, 0, 0, 0) for h in HORIZONS], "backtest": None,
            "explanation": "No consumption or sales history yet. Record or import data first.",
        }
    level = float(np.mean(hist[-3:]))
    spread = max(0.35 * level, float(np.std(hist)) * 1.28 if len(hist) > 1 else 0.0)
    return {
        "method": "moving_average",
        "confidence": "low",
        "history_months": len(hist),
        "months": [_month(h, level, max(0.0, level - spread), level + spread) for h in HORIZONS],
        "backtest": None,
        "explanation": (
            f"Cold start: only {len(hist)} month(s) of history, so a simple average of recent months "
            f"is used. Results are low confidence until {MIN_HISTORY} months exist."
        ),
    }


def _demand_explanation(method: str, n: int, wape) -> str:
    acc = f" Recent backtest error: {wape * 100:.0f}% of actual demand." if wape is not None else ""
    if method == "moving_average":
        return f"Moving average of the last 3 months was more accurate for this item in the backtest.{acc}"
    return (f"Gradient-boosting model using {n} months of history (recent level, trend, "
            f"same month last year and calendar season).{acc}")


# --------------------------------------------------------------------------- #
# Price
# --------------------------------------------------------------------------- #
@dataclass
class PriceForecaster:
    model: QuantileGBM
    metrics: dict = field(default_factory=dict)
    feature_names: list = field(default_factory=lambda: list(PRICE_FEATURES))

    @classmethod
    def train(cls, series_list, seed: int = 7) -> "PriceForecaster":
        X, y = training_rows_price(series_list)
        return cls(model=QuantileGBM(seed=seed).fit(X, y))

    def _raw(self, histories, last_months, horizons):
        rows = [price_row(h, m, hz) for h, m, hz in zip(histories, last_months, horizons)]
        return self.model.predict(np.array(rows, dtype=float))

    def forecast_many(self, items: list[dict]) -> list[dict]:
        """items: [{"history": [monthly prices, oldest first], "last_month": 1..12}, ...]"""
        results: list[dict | None] = [None] * len(items)
        model_idx = []
        for i, item in enumerate(items):
            if len(item["history"]) >= MIN_HISTORY:
                model_idx.append(i)
            else:
                results[i] = _cold_start_price([float(v) for v in item["history"]])
        if model_idx:
            hs, ms, hz = [], [], []
            for i in model_idx:
                for h in HORIZONS:
                    hs.append(items[i]["history"]); ms.append(items[i]["last_month"]); hz.append(h)
            p, lo, hi = self._raw(hs, ms, hz)
            for j, i in enumerate(model_idx):
                current = float(items[i]["history"][-1])
                months = []
                for h in HORIZONS:
                    k = j * 3 + h - 1
                    months.append(_price_month(h, current, p[k], lo[k], hi[k]))
                results[i] = _price_result(current, months, "gradient_boosting",
                                           "high" if len(items[i]["history"]) >= 12 else "medium",
                                           len(items[i]["history"]))
        return results  # type: ignore[return-value]


def _price_month(h: int, current: float, log_p: float, log_lo: float, log_hi: float) -> dict:
    price = current * math.exp(log_p)
    return {
        "h": h,
        "price": round(price, 2),
        "low": round(current * math.exp(log_lo), 2),
        "high": round(current * math.exp(log_hi), 2),
        "pct": round((price / current - 1) * 100, 1) if current else 0.0,
    }


def _price_result(current: float, months: list[dict], method: str, confidence: str, n: int) -> dict:
    biggest = max(months, key=lambda m: abs(m["pct"]))
    pct = biggest["pct"]
    if pct >= PRICE_STABLE_PCT:
        direction = "increase"
    elif pct <= -PRICE_STABLE_PCT:
        direction = "decrease"
    else:
        direction = "stable"
    alert = abs(pct) >= PRICE_ALERT_PCT
    when = {1: "next month", 2: "in 2 months", 3: "in 3 months"}[biggest["h"]]
    if direction == "stable":
        text = "Price is expected to stay about the same over the next 3 months."
    else:
        text = f"Price is expected to {direction} by about {abs(pct):.1f}% {when}."
    return {
        "method": method, "confidence": confidence, "history_months": n,
        "current": round(current, 2), "months": months, "direction": direction,
        "peak_pct": pct, "peak_h": biggest["h"], "alert": alert, "explanation": text,
    }


def _cold_start_price(hist: list[float]) -> dict | None:
    if not hist:
        return None
    current = hist[-1]
    slope = 0.0
    if len(hist) >= 3:
        logs = np.log(np.maximum(hist, 1e-6))
        slope = float(np.polyfit(np.arange(len(logs)), logs, 1)[0]) * 0.5  # damped trend
    months = []
    for h in HORIZONS:
        lp = slope * h
        months.append(_price_month(h, current, lp, lp - 0.05 * math.sqrt(h), lp + 0.05 * math.sqrt(h)))
    res = _price_result(current, months, "trend_fallback", "low", len(hist))
    res["alert"] = False  # never alert on so little data
    return res


# --------------------------------------------------------------------------- #
# Training with an honest hold-out evaluation
# --------------------------------------------------------------------------- #
def _wape(pred, actual) -> float:
    actual = np.asarray(actual, dtype=float)
    return float(np.abs(np.asarray(pred) - actual).sum() / max(actual.sum(), 1e-9))


def train_models(n_series: int = 500, seed: int = 42, holdout_months: int = 6):
    """Generate synthetic data, evaluate on held-out series, then fit final models.

    Returns (demand_forecaster, price_forecaster, model_card).
    """
    rng = np.random.default_rng(seed)
    demand_all = [synthetic.random_demand_series(rng, 36) for _ in range(n_series)]
    price_all = [synthetic.random_price_series(rng, 36) for _ in range(n_series)]
    cut = int(n_series * 0.8)

    # ---- Demand evaluation: train on 80% of series, test last months of the other 20%
    demand_eval = DemandForecaster.train(demand_all[:cut], seed=seed)
    hs, ms, hz, actual, ma, snaive, naive = [], [], [], [], [], [], []
    for values, start in demand_all[cut:]:
        n = len(values)
        for t in range(n - 1 - holdout_months, n - 1):
            hist = values[: t + 1]
            cal = (start - 1 + t) % 12 + 1
            for h in (1, 3):
                if t + h >= n:
                    continue
                hs.append(hist); ms.append(cal); hz.append(h); actual.append(values[t + h])
                ma.append(hist[-3:].mean()); naive.append(hist[-1])
                snaive.append(values[t + h - 12] if t + h - 12 >= 0 else hist[-1])
    p, lo, hi = demand_eval._raw(hs, ms, hz)
    hz, actual = np.array(hz), np.array(actual)
    ma, snaive, naive = np.array(ma), np.array(snaive), np.array(naive)
    one, three = hz == 1, hz == 3
    demand_metrics = {
        "test_points": int(one.sum()),
        "wape_gradient_boosting": round(_wape(p[one], actual[one]), 4),
        "wape_moving_average_3": round(_wape(ma[one], actual[one]), 4),
        "wape_seasonal_naive": round(_wape(snaive[one], actual[one]), 4),
        "wape_last_value": round(_wape(naive[one], actual[one]), 4),
        "wape_gradient_boosting_h3": round(_wape(p[three], actual[three]), 4),
        "wape_moving_average_h3": round(_wape(ma[three], actual[three]), 4),
        "interval_80_coverage": round(float(np.mean((lo[one] <= actual[one]) & (actual[one] <= hi[one]))), 3),
    }
    demand_metrics["improvement_vs_moving_average_pct"] = round(
        (1 - demand_metrics["wape_gradient_boosting"] / demand_metrics["wape_moving_average_3"]) * 100, 1)

    # ---- Price evaluation (errors in percentage points of price change)
    price_eval = PriceForecaster.train(price_all[:cut], seed=seed + 1)
    hs, ms, hz, true, drift = [], [], [], [], []
    for values, start in price_all[cut:]:
        n = len(values)
        for t in range(n - 1 - holdout_months, n - 1):
            hist = values[: t + 1]
            cal = (start - 1 + t) % 12 + 1
            for h in (1, 3):
                if t + h >= n:
                    continue
                hs.append(hist); ms.append(cal); hz.append(h)
                true.append(math.log(values[t + h] / values[t]) * 100)
                drift.append(float(np.mean(np.diff(np.log(hist[-7:])))) * 100 * h)
    pred = price_eval._raw(hs, ms, hz)[0] * 100
    hz, true, drift = np.array(hz), np.array(true), np.array(drift)
    one, three = hz == 1, hz == 3
    moves = three & (np.abs(true) >= 3)
    price_metrics = {
        "test_points": int(one.sum()),
        "mae_pct_points_gradient_boosting_h1": round(float(np.mean(np.abs(pred[one] - true[one]))), 3),
        "mae_pct_points_no_change_h1": round(float(np.mean(np.abs(true[one]))), 3),
        "mae_pct_points_recent_drift_h1": round(float(np.mean(np.abs(drift[one] - true[one]))), 3),
        "mae_pct_points_gradient_boosting_h3": round(float(np.mean(np.abs(pred[three] - true[three]))), 3),
        "mae_pct_points_no_change_h3": round(float(np.mean(np.abs(true[three]))), 3),
        "direction_accuracy_h3_moves_over_3pct": (
            round(float(np.mean(np.sign(pred[moves]) == np.sign(true[moves]))), 3) if moves.any() else None),
    }

    # ---- Final models use every synthetic series
    demand = DemandForecaster.train(demand_all, seed=seed)
    price = PriceForecaster.train(price_all, seed=seed + 1)
    card = {
        "algorithm": "HistGradientBoostingRegressor (point + 10%/90% quantile models)",
        "training_data": f"{n_series} synthetic demand series and {n_series} synthetic price series, 36 months each",
        "evaluation": f"trained on 80% of series; tested on the last {holdout_months} months of the other 20%",
        "seed": seed,
        "demand": demand_metrics,
        "price": price_metrics,
        "demand_features": DEMAND_FEATURES,
        "price_features": PRICE_FEATURES,
    }
    demand.metrics = demand_metrics
    price.metrics = price_metrics
    return demand, price, card
