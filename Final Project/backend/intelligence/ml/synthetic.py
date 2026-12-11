"""Synthetic data generators.

The project has no large real dataset, so the machine-learning models are
trained on simulated monthly series that copy the patterns found during
requirement elicitation:

* demand that follows the academic calendar, festivals (Eid / Ramadan),
  summer heat or winter, with a slow trend, random promotions and noise;
* supplier prices that drift upward with inflation, move with the season
  (for example eggs and vegetables) and sometimes jump after a supply shock.

Everything here is pure NumPy so it can be tested without Django.
"""
from __future__ import annotations

import numpy as np

# Multipliers for calendar months January..December (index 0..11).
SEASON_PROFILES: dict[str, list[float]] = {
    "flat": [1.0] * 12,
    # Two semesters: busy at the start and exam time, quiet in breaks.
    "academic": [1.12, 1.05, 0.95, 1.10, 1.06, 0.80, 0.82, 1.15, 1.10, 1.04, 1.06, 0.75],
    # Festival peaks (Ramadan / Eid) plus a winter wedding season.
    "festive": [0.92, 0.95, 1.28, 1.30, 0.95, 1.18, 0.98, 0.94, 0.90, 0.98, 1.02, 1.12],
    # Hot months: soft drinks, water, ice cream.
    "summer": [0.78, 0.84, 1.00, 1.22, 1.36, 1.30, 1.18, 1.10, 1.02, 0.92, 0.80, 0.74],
    # Cold months: lotion, eggs, tea.
    "winter": [1.32, 1.16, 0.96, 0.86, 0.80, 0.80, 0.84, 0.90, 0.96, 1.06, 1.20, 1.36],
}

# Price seasonality: food prices rise before festivals and in the lean season.
PRICE_PROFILES: dict[str, list[float]] = {
    "flat": [1.0] * 12,
    "festive": [0.97, 0.99, 1.06, 1.07, 0.99, 1.04, 1.00, 0.98, 0.97, 0.98, 0.99, 1.01],
    "lean": [0.98, 0.97, 0.98, 1.00, 1.02, 1.05, 1.07, 1.05, 1.02, 0.98, 0.95, 0.96],
    "winter": [0.94, 0.96, 1.00, 1.03, 1.05, 1.06, 1.05, 1.03, 1.00, 0.98, 0.95, 0.94],
    # Fresh produce: dear before the new season, cheap in the glut that follows.
    "harvest": [0.92, 0.90, 0.93, 0.97, 1.00, 1.03, 1.05, 1.06, 1.06, 1.05, 1.02, 0.98],
}


def _profile_value(profile: list[float], calendar_month: int, amplitude: float) -> float:
    """Seasonal multiplier for a calendar month (1..12) scaled by amplitude."""
    return 1.0 + amplitude * (profile[(calendar_month - 1) % 12] - 1.0)


def calendar_month(start_month: int, index: int) -> int:
    """Calendar month (1..12) of the index-th point of a series starting in start_month."""
    return (start_month - 1 + index) % 12 + 1


def demand_series(
    rng: np.random.Generator,
    n_months: int,
    start_month: int,
    base: float,
    trend: float = 0.0,
    profile: str = "flat",
    amplitude: float = 1.0,
    noise_cv: float = 0.08,
    promo_prob: float = 0.0,
) -> np.ndarray:
    """Monthly demand: base x trend x season x noise x occasional promotion."""
    prof = SEASON_PROFILES[profile]
    values = np.empty(n_months)
    for t in range(n_months):
        season = _profile_value(prof, calendar_month(start_month, t), amplitude)
        level = base * (1.0 + trend) ** t * season
        noise = rng.lognormal(mean=-0.5 * noise_cv**2, sigma=noise_cv)
        promo = 1.0 + rng.uniform(0.25, 0.6) if rng.random() < promo_prob else 1.0
        values[t] = max(0.0, level * noise * promo)
    return np.round(values)


def price_series(
    rng: np.random.Generator,
    n_months: int,
    start_month: int,
    base: float,
    drift: float = 0.006,
    profile: str = "flat",
    amplitude: float = 1.0,
    volatility: float = 0.015,
    shock_prob: float = 0.03,
) -> np.ndarray:
    """Monthly unit price: inflation drift + seasonality + AR(1) noise + supply shocks."""
    prof = PRICE_PROFILES[profile]
    log_base = np.log(base)
    ar = 0.0
    shocks = 0.0
    prices = np.empty(n_months)
    for t in range(n_months):
        ar = 0.6 * ar + rng.normal(0.0, volatility)
        if rng.random() < shock_prob:
            shocks += rng.choice([-1.0, 1.0], p=[0.3, 0.7]) * rng.uniform(0.04, 0.12)
        season = np.log(_profile_value(prof, calendar_month(start_month, t), amplitude))
        prices[t] = np.exp(log_base + drift * t + season + ar + shocks)
    return np.round(prices, 2)


def random_demand_series(rng: np.random.Generator, n_months: int | None = None):
    """A random but realistic demand series for training the generic model."""
    n = n_months or int(rng.integers(24, 49))
    start = int(rng.integers(1, 13))
    series = demand_series(
        rng,
        n,
        start,
        base=float(rng.lognormal(mean=4.5, sigma=1.1)),
        trend=float(rng.uniform(-0.015, 0.03)),
        profile=str(rng.choice(list(SEASON_PROFILES))),
        amplitude=float(rng.uniform(0.3, 1.4)),
        noise_cv=float(rng.uniform(0.04, 0.25)),
        promo_prob=float(rng.choice([0.0, 0.0, 0.05, 0.1])),
    )
    return series, start


def random_price_series(rng: np.random.Generator, n_months: int | None = None):
    """A random but realistic price series for training the generic price model."""
    n = n_months or int(rng.integers(24, 49))
    start = int(rng.integers(1, 13))
    series = price_series(
        rng,
        n,
        start,
        base=float(rng.lognormal(mean=4.0, sigma=1.2)),
        drift=float(rng.choice([rng.uniform(-0.01, 0.012), rng.uniform(0.012, 0.035)], p=[0.75, 0.25])),
        profile=str(rng.choice(list(PRICE_PROFILES))),
        amplitude=float(rng.uniform(0.0, 1.6)),
        volatility=float(rng.uniform(0.005, 0.03)),
        shock_prob=float(rng.uniform(0.0, 0.06)),
    )
    return series, start
