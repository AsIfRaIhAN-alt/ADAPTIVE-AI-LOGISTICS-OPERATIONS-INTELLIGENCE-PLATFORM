"""Feature engineering shared by training and prediction.

Both models are *global* models: one model is trained on many series at once.
To make series of very different sizes comparable, demand is divided by the
item's recent average and prices are expressed as log changes. The model
therefore learns shapes (trend, season, momentum) rather than absolute sizes.
"""
from __future__ import annotations

import math

import numpy as np

HORIZONS = (1, 2, 3)
MIN_HISTORY = 6  # months needed before the gradient-boosting model is used

DEMAND_FEATURES = [
    "lag1", "lag2", "lag3", "lag4", "lag5", "lag6", "lag12",
    "ma3", "ma6", "same_month_last_year", "growth_last_year",
    "slope6", "cv6", "month_sin", "month_cos", "horizon", "history_len",
]

PRICE_FEATURES = [
    "ret1", "ret2", "ret3", "ret6", "ret12", "vol6",
    "seasonal_change_last_year", "dev_from_mean12", "slope6",
    "month_sin", "month_cos", "horizon", "history_len",
]


def month_of(last_calendar_month: int, horizon: int) -> int:
    """Calendar month (1..12) that is `horizon` months after last_calendar_month."""
    return (last_calendar_month - 1 + horizon) % 12 + 1


def _month_cycle(month: int) -> tuple[float, float]:
    angle = 2 * math.pi * (month - 1) / 12
    return math.sin(angle), math.cos(angle)


def _slope(values: np.ndarray) -> float:
    """Least-squares slope per month of the given values."""
    if len(values) < 2:
        return 0.0
    x = np.arange(len(values), dtype=float)
    x -= x.mean()
    denom = float((x**2).sum())
    return float((x * (values - values.mean())).sum() / denom) if denom else 0.0


def demand_scale(history) -> float:
    recent = np.asarray(history, dtype=float)[-12:]
    scale = float(recent.mean()) if len(recent) else 0.0
    return scale if scale > 0 else 1.0


def demand_row(history, last_calendar_month: int, horizon: int) -> list[float]:
    """Features describing a demand history, used to predict month t+horizon.

    history: monthly totals, oldest first, ending at month t.
    """
    h = np.asarray(history, dtype=float)
    n = len(h)
    scale = demand_scale(h)
    norm = h / scale

    def lag(k: int) -> float:
        return float(norm[-k]) if n >= k else np.nan

    target_idx = n - 1 + horizon
    ly = target_idx - 12  # same calendar month one year earlier
    same_month_ly = float(norm[ly]) if 0 <= ly < n else np.nan
    growth_ly = np.nan
    if 0 <= ly < n and n - 1 - 12 >= 0:
        base_ly = norm[max(0, n - 1 - 12 - 2): n - 1 - 12 + 1].mean()
        if base_ly > 0:
            growth_ly = float(norm[ly] / base_ly)
    last6 = norm[-6:]
    cv6 = float(last6.std() / last6.mean()) if last6.mean() > 0 else 0.0
    s, c = _month_cycle(month_of(last_calendar_month, horizon))
    return [
        lag(1), lag(2), lag(3), lag(4), lag(5), lag(6), lag(12),
        float(norm[-3:].mean()), float(norm[-6:].mean()), same_month_ly, growth_ly,
        _slope(last6), cv6, s, c, float(horizon), float(min(n, 36)) / 36.0,
    ]


def price_row(history, last_calendar_month: int, horizon: int) -> list[float]:
    """Features describing a price history, used to predict log(p[t+h] / p[t])."""
    p = np.log(np.maximum(np.asarray(history, dtype=float), 1e-6))
    n = len(p)

    def ret(k: int) -> float:
        return float(p[-1] - p[-1 - k]) if n > k else np.nan

    diffs = np.diff(p[-7:]) if n >= 2 else np.array([0.0])
    seasonal = np.nan
    a, b = n - 1 - 12, n - 1 + horizon - 12  # last year's same-period change
    if a >= 0 and b < n:
        seasonal = float(p[b] - p[a])
    dev = float(p[-1] - p[-12:].mean())
    s, c = _month_cycle(month_of(last_calendar_month, horizon))
    return [
        ret(1), ret(2), ret(3), ret(6), ret(12), float(diffs.std()) if len(diffs) > 1 else 0.0,
        seasonal, dev, _slope(p[-6:]),
        s, c, float(horizon), float(min(n, 36)) / 36.0,
    ]


def training_rows_demand(series_list, min_history: int = MIN_HISTORY, skip_last: int = 0):
    """Build (X, y) for the demand model from [(values, start_month), ...].

    skip_last: number of final months that must not be used as targets
    (they are kept for testing).
    """
    X, y = [], []
    for values, start in series_list:
        values = np.asarray(values, dtype=float)
        last_target = len(values) - 1 - skip_last
        for t in range(min_history - 1, len(values) - 1):
            hist = values[: t + 1]
            scale = demand_scale(hist)
            cal = (start - 1 + t) % 12 + 1
            for hz in HORIZONS:
                if t + hz > last_target:
                    break
                X.append(demand_row(hist, cal, hz))
                y.append(values[t + hz] / scale)
    return np.array(X, dtype=float), np.array(y, dtype=float)


def training_rows_price(series_list, min_history: int = MIN_HISTORY, skip_last: int = 0):
    X, y = [], []
    for values, start in series_list:
        values = np.asarray(values, dtype=float)
        last_target = len(values) - 1 - skip_last
        for t in range(min_history - 1, len(values) - 1):
            hist = values[: t + 1]
            cal = (start - 1 + t) % 12 + 1
            for hz in HORIZONS:
                if t + hz > last_target:
                    break
                X.append(price_row(hist, cal, hz))
                y.append(math.log(values[t + hz] / values[t]))
    return np.array(X, dtype=float), np.array(y, dtype=float)
