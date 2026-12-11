"""Loads trained models from disk, training them on synthetic data if missing.

Models are stored with joblib in MODEL_DIR (default: backend/ml_store/).
Retrain with:  python manage.py train_models
"""
from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

import joblib

from .evaluation import compare_models
from .forecasting import DemandForecaster, PriceForecaster, train_models

MODEL_DIR = Path(os.environ.get("ACE_MODEL_DIR", Path(__file__).resolve().parents[2] / "ml_store"))
_lock = threading.Lock()
_cache: dict = {}


def _paths(model_dir: Path):
    return model_dir / "demand.joblib", model_dir / "price.joblib", model_dir / "model_card.json"


def train_and_save(n_series: int = 500, seed: int = 42, model_dir: Path | None = None,
                   evaluate_personalization: bool = True) -> dict:
    model_dir = Path(model_dir or MODEL_DIR)
    model_dir.mkdir(parents=True, exist_ok=True)
    demand, price, card = train_models(n_series=n_series, seed=seed)
    if evaluate_personalization:
        card["personalization"] = compare_models(demand)
    card["trained_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    d_path, p_path, c_path = _paths(model_dir)
    joblib.dump(demand, d_path)
    joblib.dump(price, p_path)
    c_path.write_text(json.dumps(card, indent=2))
    with _lock:
        _cache[str(model_dir)] = (demand, price, card)
    return card


def get_models(model_dir: Path | None = None) -> tuple[DemandForecaster, PriceForecaster, dict]:
    """Return (demand, price, model_card), training once if nothing is saved yet."""
    model_dir = Path(model_dir or MODEL_DIR)
    key = str(model_dir)
    with _lock:
        if key in _cache:
            return _cache[key]
    d_path, p_path, c_path = _paths(model_dir)
    if d_path.exists() and p_path.exists() and c_path.exists():
        try:
            loaded = (joblib.load(d_path), joblib.load(p_path), json.loads(c_path.read_text()))
            with _lock:
                _cache[key] = loaded
            return loaded
        except Exception:  # saved with another library version: retrain below
            pass
    train_and_save(model_dir=model_dir)
    with _lock:
        return _cache[key]
