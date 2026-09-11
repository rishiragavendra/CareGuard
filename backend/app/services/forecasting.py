"""Emergency Demand Forecasting.

Predicts expected emergency arrivals over the next 30 / 60 / 120 minutes, both
system-wide and per hospital catchment. Inputs: baseline demand, time-of-day
curve, environmental risk (AQI/heat/hazard), and current active load.

A lightweight gradient-boosted model is trained on synthetic historical demand
if scikit-learn is available; otherwise a transparent statistical model is used.
All outputs are explicitly labelled "predicted" in the UI.
"""
from __future__ import annotations

import math
from datetime import datetime
from typing import Dict, List

from ..models import Environment, Hospital

_MODEL = None
_ML_OK = False


def _time_of_day_factor(hour: int) -> float:
    """Diurnal ER demand curve — peaks late morning and evening."""
    return 0.75 + 0.45 * (math.sin((hour - 8) / 24 * 2 * math.pi) * 0.5 + 0.5) \
           + (0.2 if hour in (19, 20, 21) else 0.0)


def _train():
    global _MODEL, _ML_OK
    try:
        import numpy as np
        from sklearn.ensemble import GradientBoostingRegressor
    except Exception:
        _ML_OK = False
        return
    rng = np.random.default_rng(7)
    X, y = [], []
    for _ in range(2000):
        hour = int(rng.integers(0, 24))
        base = float(rng.uniform(3, 10))
        risk = float(rng.uniform(0, 100))
        cur = float(rng.uniform(0, 30))
        tod = _time_of_day_factor(hour)
        demand = base * tod * (1 + risk / 250) + cur * 0.05 + rng.normal(0, 0.6)
        X.append([hour / 24, base, risk / 100, cur / 30, tod])
        y.append(max(0, demand))
    try:
        m = GradientBoostingRegressor(n_estimators=140, max_depth=3, learning_rate=0.07)
        m.fit(np.array(X), np.array(y))
        _MODEL = m
        _ML_OK = True
    except Exception:
        _ML_OK = False


_train()


def _hourly_rate(base: float, risk: float, current_load: float, hour: int) -> float:
    tod = _time_of_day_factor(hour)
    if _ML_OK and _MODEL is not None:
        try:
            import numpy as np
            r = float(_MODEL.predict(np.array([[hour / 24, base, risk / 100, current_load / 30, tod]]))[0])
            return max(r, 0.0)
        except Exception:
            pass
    # statistical fallback
    return max(base * tod * (1 + risk / 250) + current_load * 0.05, 0.0)


def system_forecast(hospitals: List[Hospital], env: Environment) -> Dict:
    hour = datetime.now().hour
    risk = env.risk_score()
    # Aggregate per-hospital rates so each ML query stays in-distribution.
    # Baseline = calm conditions (risk 0); predicted = current environmental risk.
    baseline = sum(_hourly_rate(h.base_demand_per_hr, 0.0, h.er_occupied * 0.2, hour) for h in hospitals)
    rate = sum(_hourly_rate(h.base_demand_per_hr, risk, h.er_occupied * 0.2, hour) for h in hospitals)
    rate *= env.demand_index
    current_per_hr = round(baseline, 1)
    return {
        "current_per_hour": current_per_hr,
        "predicted_per_hour": round(rate, 1),
        "next_30_min": round(rate * 0.5, 1),
        "next_60_min": round(rate, 1),
        "next_120_min": round(rate * 2.15, 1),
        "surge_pct": round((rate / max(current_per_hr, 1) - 1) * 100, 1),
        "risk_score": risk,
        "model": "gbm" if _ML_OK else "statistical",
        "label": "Predicted demand (prototype forecast)",
    }


def hospital_demand(h: Hospital, env: Environment) -> Dict:
    hour = datetime.now().hour
    risk = env.risk_score()
    rate = _hourly_rate(h.base_demand_per_hr, risk, h.er_occupied * 0.2, hour)
    return {
        "hospital_id": h.id,
        "predicted_arrivals_60min": round(rate, 1),
        "predicted_arrivals_30min": round(rate * 0.5, 1),
        "model": "gbm" if _ML_OK else "statistical",
    }
