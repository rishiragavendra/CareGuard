"""Emergency Orchestration Engine — the core of CareGuard.

Combines PATIENT need + HOSPITAL capability/capacity (current & predicted) +
ROUTE conditions + SYSTEM risk into a MULTI-OBJECTIVE score and recommends the
most *suitable* destination — not merely the closest. Every recommendation is
fully explainable: per-objective sub-scores, weighted contributions, hard
feasibility flags, and a resource-match checklist. No black box.

(OR-Tools is specified in the target stack; here we implement the equivalent
weighted multi-objective evaluation directly — transparent, dependency-free and
identical in intent for single-patient destination selection.)
"""
from __future__ import annotations

import hashlib
from typing import Dict, List, Tuple

from ..models import Hospital, Patient, Environment
from ..geo import haversine_km, eta_minutes, synth_route, traffic_multiplier
from . import capacity as capacity_svc

# Objective weights (sum = 1.0). Surfaced in the UI so judges see the tradeoff.
WEIGHTS = {
    "clinical": 0.24,
    "current_capacity": 0.14,
    "predicted_capacity": 0.18,
    "travel_time": 0.18,
    "route_safety": 0.10,
    "accessibility": 0.08,
    "diagnostics": 0.08,
}

TRAFFIC_LEVELS = ["light", "moderate", "heavy", "severe"]


def _det(seed: str, n: int) -> int:
    return int(hashlib.md5(seed.encode()).hexdigest(), 16) % n


def route_for(h: Hospital, origin: List[float], env: Environment) -> Dict:
    """Synthesize believable route conditions (no external routing API)."""
    dist = haversine_km((origin[0], origin[1]), (h.latitude, h.longitude))
    idx = _det(f"{h.id}-{env.weather}", 4)
    # bad weather/hazard nudges traffic worse
    if env.risk_score() > 60:
        idx = min(idx + 1, 3)
    traffic = TRAFFIC_LEVELS[idx]
    disrupted = env.hazard in ("flood", "fire") and _det(f"{h.id}-dis", 3) == 0
    eta = eta_minutes(dist, traffic, disrupted)
    route_risk = round(min(
        (traffic_multiplier(traffic) - 1) * 30 + (env.risk_score() * 0.25) + (25 if disrupted else 0), 100), 1)
    accessible_route = "accessible_path" in h.accessibility_features
    return {
        "hospital_id": h.id,
        "distance_km": round(dist, 2),
        "eta_min": eta,
        "traffic": traffic,
        "disrupted": disrupted,
        "route_risk": route_risk,
        "accessible_route": accessible_route,
        "polyline": synth_route((origin[0], origin[1]), (h.latitude, h.longitude)),
        "environmental_risk": env.risk_score(),
    }


def _clinical_score(p: Patient, h: Hospital) -> Tuple[float, bool, str]:
    feasible = True
    reason = ""
    score = 55.0
    if p.emergency_type in h.capabilities:
        score = 92.0
        reason = f"{p.emergency_type} capability present"
    elif "general" in h.capabilities:
        score = 62.0
        reason = f"no dedicated {p.emergency_type} unit — general care only"
    else:
        score = 40.0
        reason = f"limited match for {p.emergency_type}"
    if p.icu_required:
        if h.icu_capacity == 0:
            feasible = False
            score = min(score, 15.0)
            reason = "ICU required but hospital has no ICU"
        elif h.icu_available() <= 0:
            score -= 22
            reason += "; ICU currently full"
    if p.respiratory_support and "respiratory" in h.capabilities:
        score = min(score + 4, 100)
    return max(0.0, min(score, 100.0)), feasible, reason


def _diag_score(p: Patient, h: Hospital) -> Tuple[float, List[str], List[str]]:
    have, missing = [], []
    needs_ct = "CT" in p.diagnostic_requirements or any("CT" in d for d in p.diagnostic_requirements)
    for d in p.diagnostic_requirements:
        if d in ("CT", "CT-Angio"):
            (have if h.ct_available else missing).append(d)
        else:
            # breadth score approximates availability of other diagnostics
            (have if h.diagnostic_capacity >= 55 else missing).append(d)
    if not p.diagnostic_requirements:
        return 85.0, have, missing
    frac = len(have) / max(len(p.diagnostic_requirements), 1)
    score = frac * 100
    if needs_ct and not h.ct_available:
        score = min(score, 25)
    elif needs_ct and h.ct_free() == 0:
        score = min(score, 60)
    return round(score, 1), have, missing


def _accessibility_score(p: Patient, h: Hospital) -> Tuple[float, bool]:
    if not p.accessibility_required:
        base = 70 + min(len(h.accessibility_features) * 6, 30)
        return float(min(base, 100)), True
    met = h.has_accessibility(p.accessibility_required)
    if met:
        return 100.0, True
    have = sum(1 for r in p.accessibility_required if r in h.accessibility_features)
    return round(have / len(p.accessibility_required) * 55, 1), False


def evaluate(p: Patient, origin: List[float], hospitals: List[Hospital], env: Environment) -> Dict:
    """Score every hospital; return ranked candidates + the recommendation."""
    routes = {h.id: route_for(h, origin, env) for h in hospitals}
    caps = {h.id: capacity_svc.predict(h, env) for h in hospitals}
    etas = [routes[h.id]["eta_min"] for h in hospitals]
    best_eta, worst_eta = min(etas), max(etas)
    span = max(worst_eta - best_eta, 1e-6)

    options: List[Dict] = []
    for h in hospitals:
        r = routes[h.id]
        cap = caps[h.id]
        clinical, feasible, clin_reason = _clinical_score(p, h)
        cur_cap = round(min(
            (h.icu_available() / max(h.icu_capacity, 1)) * 60 +
            (h.er_available() / max(h.er_capacity, 1)) * 40, 100), 1)
        pred_cap = round(100 - cap["risk_score"], 1)
        travel = round(100 - (r["eta_min"] - best_eta) / span * 100, 1)
        route_safety = round(100 - r["route_risk"], 1)
        access, access_met = _accessibility_score(p, h)
        diag, dx_have, dx_missing = _diag_score(p, h)

        subs = {
            "clinical": clinical,
            "current_capacity": cur_cap,
            "predicted_capacity": pred_cap,
            "travel_time": travel,
            "route_safety": route_safety,
            "accessibility": access,
            "diagnostics": diag,
        }
        total = round(sum(subs[k] * WEIGHTS[k] for k in WEIGHTS), 1)
        if not feasible:
            total = round(total * 0.35, 1)  # heavy penalty, stays visible but ranked low

        # resource-match checklist
        match = {
            "ICU": (not p.icu_required) or h.icu_available() > 0,
            "CT": ("CT" not in p.diagnostic_requirements) or h.ct_available,
            "ER": h.er_available() > 0,
            "RESPIRATORY": (not p.respiratory_support) or ("respiratory" in h.capabilities),
            "ACCESSIBILITY": access_met,
        }

        reasons = _reasons(p, h, subs, r, cap, feasible, clin_reason, dx_missing)
        options.append({
            "hospital_id": h.id,
            "hospital": h.to_dict(),
            "score": total,
            "feasible": feasible,
            "subscores": subs,
            "weights": WEIGHTS,
            "contributions": {k: round(subs[k] * WEIGHTS[k], 1) for k in WEIGHTS},
            "route": r,
            "capacity": cap,
            "resource_match": match,
            "reasons": reasons,
            "diagnostics_have": dx_have,
            "diagnostics_missing": dx_missing,
        })

    options.sort(key=lambda o: o["score"], reverse=True)
    recommended = options[0] if options else None
    return {
        "patient_id": p.id,
        "recommended_hospital_id": recommended["hospital_id"] if recommended else None,
        "recommended": recommended,
        "alternatives": options[1:],
        "options": options,
        "weights": WEIGHTS,
    }


def _reasons(p, h, subs, r, cap, feasible, clin_reason, dx_missing) -> List[str]:
    out: List[str] = []
    if not feasible:
        out.append(f"⚠ Not clinically feasible: {clin_reason}")
    if subs["clinical"] >= 85:
        out.append(f"✓ Clinical fit: {clin_reason}")
    if p.icu_required and h.icu_available() > 0:
        out.append(f"✓ ICU available now ({h.icu_available()}), projected {cap['icu']['predicted_60']} in 60m")
    if cap["risk_level"] == "LOW":
        out.append("✓ Low projected congestion")
    elif cap["risk_level"] == "HIGH":
        out.append(f"⚠ High projected congestion ({', '.join(cap['factors'][:1])})")
    if "CT" in p.diagnostic_requirements:
        out.append("✓ CT available" if h.ct_available else "⚠ CT not available on-site")
    if dx_missing:
        out.append(f"⚠ Missing diagnostics: {', '.join(dx_missing)}")
    if subs["accessibility"] >= 95 and p.accessibility_required:
        out.append("✓ Accessible entrance/route confirmed")
    out.append(f"• ETA {r['eta_min']} min · {r['distance_km']} km · {r['traffic']} traffic")
    return out
