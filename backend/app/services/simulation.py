"""What-If Simulation / decision-support planning.

Runs a scenario against a *copy* of live state (never mutating reality) and
reports projected utilization, the emerging bottleneck, and a redistribution
recommendation. Deterministic and fast — a SimPy discrete-event model could be
substituted; the intent (stress the network and surface the failure point) is
identical.
"""
from __future__ import annotations

import copy
from dataclasses import replace
from typing import Dict, List

from ..models import Hospital, Environment
from . import capacity as capacity_svc

SCENARIOS = {
    "surge_10": {"label": "+10 emergency arrivals", "arrivals": 10},
    "surge_30": {"label": "+30 emergency arrivals", "arrivals": 30},
    "surge_50": {"label": "+50 emergency arrivals", "arrivals": 50},
    "hospital_closure": {"label": "Nearest tertiary hospital goes offline", "arrivals": 0},
    "icu_shortage": {"label": "ICU capability drops 40%", "arrivals": 12},
    "ct_shortage": {"label": "CT units halved network-wide", "arrivals": 8},
    "staff_shortage": {"label": "Staffing drops 35%", "arrivals": 10},
    "route_disruption": {"label": "Major route disruption", "arrivals": 6},
    "environmental_risk": {"label": "Environmental risk spike (AQI + hazard)", "arrivals": 20},
}

ICU_ADMIT_SHARE = 0.30  # surge cases skew sicker


def _clone(hospitals: List[Hospital]) -> List[Hospital]:
    return [copy.deepcopy(h) for h in hospitals]


def run(hospitals: List[Hospital], env: Environment, scenario: str) -> Dict:
    if scenario not in SCENARIOS:
        scenario = "surge_30"
    meta = SCENARIOS[scenario]
    hs = _clone(hospitals)
    e = copy.deepcopy(env)
    notes: List[str] = []

    if scenario == "hospital_closure":
        # take the largest tertiary offline; its load redistributes
        target = max(hs, key=lambda h: h.icu_capacity)
        notes.append(f"{target.name} taken offline — its inbound demand redistributes")
        displaced_icu = target.icu_occupied
        hs = [h for h in hs if h.id != target.id]
        _distribute(hs, displaced_icu, notes, reason="displaced from closed hospital")
    elif scenario == "icu_shortage":
        for h in hs:
            h.icu_capacity = max(int(h.icu_capacity * 0.6), h.icu_occupied)
        notes.append("ICU capability reduced 40% across the network")
        _distribute(hs, int(meta["arrivals"] * ICU_ADMIT_SHARE), notes)
    elif scenario == "ct_shortage":
        for h in hs:
            h.ct_units = h.ct_units // 2
            h.ct_in_use = min(h.ct_in_use, h.ct_units)
        notes.append("CT units halved — imaging becomes a bottleneck")
        _distribute(hs, int(meta["arrivals"] * ICU_ADMIT_SHARE), notes)
    elif scenario == "staff_shortage":
        for h in hs:
            h.staff_available = int(h.staff_available * 0.65)
        notes.append("Staffing dropped 35% — effective capacity constrained")
        _distribute(hs, int(meta["arrivals"] * ICU_ADMIT_SHARE), notes)
    elif scenario == "route_disruption":
        e.hazard = "flood"
        e.demand_index *= 1.2
        notes.append("Route disruption raises ETAs and environmental risk")
        _distribute(hs, int(meta["arrivals"] * ICU_ADMIT_SHARE), notes)
    elif scenario == "environmental_risk":
        e.aqi = min(e.aqi + 140, 500)
        e.hazard = "fire"
        e.demand_index *= 1.6
        notes.append("AQI spike + hazard → sharply higher predicted demand")
        _distribute(hs, int(meta["arrivals"] * ICU_ADMIT_SHARE), notes)
    else:  # surges
        icu_cases = int(meta["arrivals"] * ICU_ADMIT_SHARE)
        notes.append(f"{meta['arrivals']} arrivals (~{icu_cases} ICU-requiring) distributed by current headroom")
        _distribute(hs, icu_cases, notes)

    # project post-scenario capacity risk
    per_hospital = []
    for h in hs:
        cap = capacity_svc.predict(h, e)
        per_hospital.append({
            "hospital_id": h.id,
            "name": h.name,
            "icu_utilization_pct": round(100 * h.icu_occupied / max(h.icu_capacity, 1), 1),
            "er_utilization_pct": round(h.er_load_pct(), 1),
            "icu_available": h.icu_available(),
            "risk_level": cap["risk_level"],
            "risk_score": cap["risk_score"],
        })

    per_hospital.sort(key=lambda x: x["icu_utilization_pct"], reverse=True)
    bottleneck = per_hospital[0] if per_hospital else None
    # redistribution target: most headroom
    relief = min(per_hospital, key=lambda x: x["icu_utilization_pct"]) if per_hospital else None

    recommendation = None
    if bottleneck and relief and bottleneck["hospital_id"] != relief["hospital_id"] \
            and bottleneck["icu_utilization_pct"] >= 85:
        recommendation = (
            f"Redirect ICU-required patients from {bottleneck['name']} "
            f"({bottleneck['icu_utilization_pct']:.0f}% ICU) to {relief['name']} "
            f"({relief['icu_utilization_pct']:.0f}% ICU, {relief['icu_available']} beds free)."
        )

    return {
        "scenario": scenario,
        "label": meta["label"],
        "notes": notes,
        "per_hospital": per_hospital,
        "bottleneck": bottleneck,
        "relief": relief,
        "recommendation": recommendation,
        "environment": e.to_dict(),
    }


def _distribute(hospitals: List[Hospital], icu_cases: int, notes: List[str], reason: str = "surge") -> None:
    """Greedily assign ICU-requiring cases to hospitals with the most headroom."""
    for _ in range(max(icu_cases, 0)):
        candidates = [h for h in hospitals if h.icu_capacity > 0]
        if not candidates:
            break
        # prefer most available ICU, weighted by staffing
        h = max(candidates, key=lambda x: (x.icu_available() + 0.001) * x.staff_ratio())
        if h.icu_available() > 0:
            h.icu_occupied += 1
        else:
            h.icu_occupied += 1  # overflow → utilization >100% flagged as bottleneck
        h.er_occupied = min(h.er_occupied + 1, h.er_capacity)
