"""Patient / Incident Intelligence.

CareGuard does NOT diagnose. It converts reported emergency information into
operational requirements the orchestration engine can act on:
severity, urgency, required diagnostics, ICU need, respiratory support and
accessibility — always with an explainable reasoning trail.

Hybrid design: deterministic clinical-triage RULES (transparent, auditable) are
blended with a lightweight ML severity model trained on synthetic vectors. If
scikit-learn is unavailable the rules alone drive the score, so the module never
hard-fails.
"""
from __future__ import annotations

from typing import Dict, List, Tuple

from ..models import Patient

# --------------------------------------------------------------------------- #
# Symptom knowledge base. Each symptom carries an acuity weight (0-1), the
# emergency type it points to, diagnostics it implies, and flags.
# --------------------------------------------------------------------------- #
SYMPTOMS: Dict[str, dict] = {
    "chest_pain":            {"w": 0.80, "type": "cardiac",     "dx": ["ECG", "Troponin", "CT"], "icu": True},
    "cardiac_arrest":        {"w": 1.00, "type": "cardiac",     "dx": ["ECG", "CT"],             "icu": True},
    "palpitations":          {"w": 0.45, "type": "cardiac",     "dx": ["ECG"]},
    "low_oxygen":            {"w": 0.85, "type": "respiratory", "dx": ["ABG", "CXR", "CT"], "icu": True, "resp": True},
    "respiratory_distress":  {"w": 0.90, "type": "respiratory", "dx": ["ABG", "CXR", "CT"], "icu": True, "resp": True},
    "breathlessness":        {"w": 0.55, "type": "respiratory", "dx": ["CXR"], "resp": True},
    "slurred_speech":        {"w": 0.82, "type": "stroke",      "dx": ["CT", "CT-Angio"], "icu": True},
    "facial_droop":          {"w": 0.80, "type": "stroke",      "dx": ["CT", "CT-Angio"], "icu": True},
    "weakness_one_side":     {"w": 0.78, "type": "stroke",      "dx": ["CT"], "icu": True},
    "severe_bleeding":       {"w": 0.88, "type": "trauma",      "dx": ["CT", "FAST"], "icu": True},
    "head_injury":           {"w": 0.75, "type": "trauma",      "dx": ["CT"], "icu": True},
    "fracture":              {"w": 0.40, "type": "trauma",      "dx": ["XRay"]},
    "unconscious":           {"w": 0.95, "type": "general",     "dx": ["CT"], "icu": True},
    "seizure":               {"w": 0.70, "type": "general",     "dx": ["CT"], "icu": True},
    "high_fever":            {"w": 0.35, "type": "general",     "dx": ["Bloodwork"]},
    "abdominal_pain":        {"w": 0.40, "type": "general",     "dx": ["USG", "CT"]},
    "allergic_reaction":     {"w": 0.60, "type": "respiratory", "dx": [], "resp": True},
    "burns":                 {"w": 0.65, "type": "trauma",      "dx": [], "icu": True},
}

AGE_RISK = [(75, 0.18), (65, 0.12), (50, 0.06), (2, 0.10), (0, 0.14)]


def _age_modifier(age: int) -> Tuple[float, str]:
    for threshold, bump in AGE_RISK:
        if age >= threshold:
            return bump, f"Age {age}: +{int(bump*100)}% acuity (higher-risk cohort)"
    return 0.0, ""


# --------------------------------------------------------------------------- #
# Optional ML severity model (trained once on synthetic data).
# --------------------------------------------------------------------------- #
_VOCAB = list(SYMPTOMS.keys())
_MODEL = None
_ML_OK = False


def _vectorize(symptoms: List[str], age: int) -> List[float]:
    vec = [1.0 if s in symptoms else 0.0 for s in _VOCAB]
    vec.append(min(age, 100) / 100.0)
    return vec


def _train_model():
    """Train a small gradient-boosted severity regressor on synthetic cases.

    Labels come from the same rule weights + noise, so the ML head learns to
    generalise symptom combinations while staying consistent with clinical rules.
    """
    global _MODEL, _ML_OK
    try:
        import numpy as np
        from sklearn.ensemble import GradientBoostingRegressor
    except Exception:
        _ML_OK = False
        return

    rng = np.random.default_rng(42)
    X, y = [], []
    for _ in range(1500):
        k = int(rng.integers(1, 4))
        picked = list(rng.choice(_VOCAB, size=k, replace=False))
        age = int(rng.integers(1, 95))
        base = max(SYMPTOMS[s]["w"] for s in picked)
        combo = min(sum(SYMPTOMS[s]["w"] for s in picked) * 0.18, 0.25)
        amod, _ = _age_modifier(age)
        score = min(base + combo + amod, 1.0) * 100
        score += rng.normal(0, 4)
        X.append(_vectorize(picked, age))
        y.append(max(0, min(100, score)))
    try:
        m = GradientBoostingRegressor(n_estimators=120, max_depth=3, learning_rate=0.08)
        m.fit(np.array(X), np.array(y))
        _MODEL = m
        _ML_OK = True
    except Exception:
        _ML_OK = False


_train_model()


# --------------------------------------------------------------------------- #
def _rule_score(symptoms: List[str], age: int) -> Tuple[float, List[str]]:
    notes: List[str] = []
    if not symptoms:
        return 10.0, ["No symptoms reported — baseline low acuity"]
    base = max(SYMPTOMS.get(s, {"w": 0.3})["w"] for s in symptoms)
    top = max(symptoms, key=lambda s: SYMPTOMS.get(s, {"w": 0.3})["w"])
    notes.append(f"Primary driver: '{top.replace('_',' ')}' (acuity {base:.2f})")
    combo = min(sum(SYMPTOMS.get(s, {"w": 0.3})["w"] for s in symptoms) * 0.18, 0.25)
    if len(symptoms) > 1:
        notes.append(f"{len(symptoms)} concurrent findings: +{int(combo*100)}% compounded acuity")
    amod, amsg = _age_modifier(age)
    if amsg:
        notes.append(amsg)
    score = min(base + combo + amod, 1.0) * 100
    return score, notes


def analyze(name: str, age: int, sex: str, symptoms: List[str],
            accessibility_required: List[str] | None = None) -> Patient:
    """Produce a fully-scored Patient with an explainable reasoning trail."""
    symptoms = [s.strip().lower().replace(" ", "_") for s in symptoms if s.strip()]
    accessibility_required = accessibility_required or []

    rule_s, notes = _rule_score(symptoms, age)

    if _ML_OK and _MODEL is not None and symptoms:
        try:
            import numpy as np
            ml_s = float(_MODEL.predict(np.array([_vectorize(symptoms, age)]))[0])
            score = round(min(0.6 * rule_s + 0.4 * ml_s, 100.0), 1)
            notes.append(f"ML severity head: {min(ml_s,100):.0f}/100 (blended 60% rules / 40% ML → {score:.0f})")
        except Exception:
            score = round(min(rule_s, 100.0), 1)
            notes.append("ML head unavailable — using clinical rules only")
    else:
        score = round(min(rule_s, 100.0), 1)
        if symptoms:
            notes.append("Prototype rules-only severity (ML head not loaded)")

    # severity band
    if score >= 78:
        severity, urgency = "CRITICAL", "IMMEDIATE"
    elif score >= 55:
        severity, urgency = "SERIOUS", "URGENT"
    elif score >= 32:
        severity, urgency = "MODERATE", "URGENT"
    else:
        severity, urgency = "MINOR", "ROUTINE"

    # requirements from rules
    dx: List[str] = []
    icu = False
    resp = False
    types: Dict[str, float] = {}
    for s in symptoms:
        meta = SYMPTOMS.get(s)
        if not meta:
            continue
        for d in meta.get("dx", []):
            if d not in dx:
                dx.append(d)
        icu = icu or bool(meta.get("icu"))
        resp = resp or bool(meta.get("resp"))
        types[meta["type"]] = types.get(meta["type"], 0) + meta["w"]

    emergency_type = max(types, key=types.get) if types else "general"
    # ICU also implied by very high severity
    if score >= 78:
        icu = True

    if icu:
        notes.append("ICU flagged: acuity/condition requires critical-care capability")
    if "CT" in dx:
        notes.append("CT required for definitive assessment")
    if resp:
        notes.append("Respiratory support anticipated")
    if accessibility_required:
        notes.append(f"Accessibility needs: {', '.join(accessibility_required)} → constrain destination")

    return Patient(
        id="",  # assigned by caller
        name=name, age=age, sex=sex, symptoms=symptoms,
        severity=severity, severity_score=score, urgency=urgency,
        emergency_type=emergency_type, diagnostic_requirements=dx,
        icu_required=icu, respiratory_support=resp,
        accessibility_required=accessibility_required,
        reasoning=notes, status="analyzed",
    )
