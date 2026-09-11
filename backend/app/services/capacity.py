"""Hospital Capacity Prediction.

The differentiator: not just "ICU: 3 available" but where capacity is *heading*.
Projects ICU / ER availability at +30, +60, +120 min from current occupancy,
predicted inbound demand, ICU-admission share, discharge rate and staffing, then
produces an explainable 0-100 capacity-risk score.
"""
from __future__ import annotations

from typing import Dict, List

from ..models import Hospital, Environment
from . import forecasting

# Share of ER arrivals that end up needing an ICU bed.
ICU_ADMIT_SHARE = 0.22


def _project(occupied: int, capacity: int, inflow: float, outflow: float) -> float:
    """Project occupancy forward one window, clamped to [0, capacity]."""
    return max(0.0, min(capacity, occupied + inflow - outflow))


def predict(h: Hospital, env: Environment) -> Dict:
    dem = forecasting.hospital_demand(h, env)
    arr60 = dem["predicted_arrivals_60min"]
    arr30 = arr60 * 0.5
    arr120 = arr60 * 2.15

    icu_in = lambda a: a * ICU_ADMIT_SHARE
    icu_out = lambda mins: h.discharge_rate_per_hr * (mins / 60.0)

    icu_now = h.icu_occupied
    icu_30 = _project(icu_now, h.icu_capacity, icu_in(arr30), icu_out(30))
    icu_60 = _project(icu_now, h.icu_capacity, icu_in(arr60), icu_out(60))
    icu_120 = _project(icu_now, h.icu_capacity, icu_in(arr120), icu_out(120))

    er_now = h.er_occupied
    er_out = lambda mins: (h.discharge_rate_per_hr * 2.2) * (mins / 60.0)
    er_30 = _project(er_now, h.er_capacity, arr30, er_out(30))
    er_60 = _project(er_now, h.er_capacity, arr60, er_out(60))

    def avail(cap, occ):
        return round(max(cap - occ, 0), 1)

    icu_pct_60 = 100 * icu_60 / max(h.icu_capacity, 1)
    er_pct_60 = 100 * er_60 / max(h.er_capacity, 1)

    # ---- explainable capacity-risk score (0-100, higher = worse) ----
    risk = 0.0
    factors: List[str] = []
    if icu_pct_60 >= 90:
        risk += 42; factors.append(f"ICU projected {icu_pct_60:.0f}% in 60m")
    elif icu_pct_60 >= 75:
        risk += 24; factors.append(f"ICU tightening → {icu_pct_60:.0f}% in 60m")
    if er_pct_60 >= 90:
        risk += 30; factors.append(f"ER projected {er_pct_60:.0f}% in 60m")
    elif er_pct_60 >= 80:
        risk += 16; factors.append(f"ER load rising → {er_pct_60:.0f}% in 60m")
    if h.staff_ratio() < 0.7:
        risk += 18; factors.append(f"Staffing at {h.staff_ratio():.0%} of requirement")
    if h.ct_available and h.ct_free() == 0:
        risk += 10; factors.append("All CT units in use")
    if not factors:
        factors.append("Comfortable headroom across ICU/ER/CT")

    risk = round(min(risk, 100), 1)
    level = "HIGH" if risk >= 60 else "MODERATE" if risk >= 30 else "LOW"

    return {
        "hospital_id": h.id,
        "icu": {
            "current": h.icu_available(),
            "predicted_30": avail(h.icu_capacity, icu_30),
            "predicted_60": avail(h.icu_capacity, icu_60),
            "predicted_120": avail(h.icu_capacity, icu_120),
            "occupancy_pct_60": round(icu_pct_60, 1),
        },
        "er": {
            "current": h.er_available(),
            "predicted_30": avail(h.er_capacity, er_30),
            "predicted_60": avail(h.er_capacity, er_60),
            "occupancy_pct_60": round(er_pct_60, 1),
        },
        "predicted_arrivals": {"m30": round(arr30, 1), "m60": round(arr60, 1), "m120": round(arr120, 1)},
        "risk_score": risk,
        "risk_level": level,
        "factors": factors,
    }


def predict_all(hospitals: List[Hospital], env: Environment) -> Dict[str, Dict]:
    return {h.id: predict(h, env) for h in hospitals}
