"""Orchestration workflow — ties services + store + event bus into the end-to-end
CareGuard loop: report → analyze → forecast → evaluate → dispatch → reserve →
pre-arrival alert → arrival → capacity update. Every stage emits real-time events.
"""
from __future__ import annotations

from typing import Dict, List, Optional

from .store import Store
from .models import Incident
from .geo import haversine_km
from .services import patient_intelligence as pi
from .services import optimizer, resources, forecasting


def report_incident(store: Store, name: str, age: int, sex: str, symptoms: List[str],
                    accessibility: Optional[List[str]] = None,
                    location: Optional[List[float]] = None) -> Dict:
    from .seed import CITY_CENTER
    loc = location or CITY_CENTER
    patient = pi.analyze(name, age, sex, symptoms, accessibility or [])
    patient.id = store.new_patient_id()
    patient.location = loc
    patient.status = "reported"
    store.patients[patient.id] = patient

    inc = Incident(
        id=store.new_incident_id(), patient_id=patient.id, location=loc,
        severity=patient.severity, type=patient.emergency_type,
        environmental_risk=store.environment.risk_score(),
    )
    store.incidents[inc.id] = inc

    store.bus.emit("incident_reported", {"incident": inc.to_dict(), "patient": patient.to_dict()})
    return {"patient": patient.to_dict(), "incident": inc.to_dict()}


def optimize_for_patient(store: Store, patient_id: str, origin: Optional[List[float]] = None) -> Dict:
    patient = store.patients.get(patient_id)
    if not patient:
        raise KeyError("patient not found")
    inc = next((i for i in store.incidents.values() if i.patient_id == patient_id), None)
    o = origin or (inc.location if inc else patient.location) or [13.0604, 80.2496]
    result = optimizer.evaluate(patient, o, store.list_hospitals(), store.environment)
    store.bus.emit("optimization_complete", {
        "patient_id": patient_id,
        "recommended_hospital_id": result["recommended_hospital_id"],
        "score": result["recommended"]["score"] if result["recommended"] else None,
    })
    return result


def dispatch(store: Store, patient_id: str, hospital_id: str,
             ambulance_id: Optional[str] = None, origin: Optional[List[float]] = None) -> Dict:
    """Assign ambulance, route to hospital, reserve resources, fire pre-arrival alert."""
    patient = store.patients.get(patient_id)
    hospital = store.get_hospital(hospital_id)
    if not patient or not hospital:
        raise KeyError("patient or hospital not found")

    inc = next((i for i in store.incidents.values() if i.patient_id == patient_id), None)
    loc = origin or (inc.location if inc else patient.location)

    amb = store.ambulances.get(ambulance_id) if ambulance_id else store.nearest_available_ambulance(loc)
    route = optimizer.route_for(hospital, loc, store.environment)

    amb.status = "en_route"
    amb.patient_id = patient_id
    amb.destination_hospital_id = hospital_id
    amb.eta = route["eta_min"]
    patient.status = "in_transit"
    if inc:
        inc.assigned_ambulance = amb.id
        inc.status = "dispatched"

    store.bus.emit("ambulance_dispatched", {
        "ambulance": amb.to_dict(), "patient_id": patient_id,
        "hospital_id": hospital_id, "route": route,
    })

    rsv = resources.reserve(store, hospital, patient)

    store.bus.emit("prearrival_alert", {
        "hospital_id": hospital_id,
        "hospital_name": hospital.name,
        "patient_id": patient_id,
        "severity": patient.severity,
        "eta_min": route["eta_min"],
        "resources": rsv.resources,
        "icu_required": patient.icu_required,
        "ct_required": "CT" in patient.diagnostic_requirements,
        "accessibility_required": bool(patient.accessibility_required),
    })

    return {
        "ambulance": amb.to_dict(), "route": route,
        "reservation": rsv.to_dict(), "hospital": hospital.to_dict(),
        "patient": patient.to_dict(),
    }


def change_destination(store: Store, patient_id: str, new_hospital_id: str,
                       reason: str = "conditions changed") -> Dict:
    patient = store.patients.get(patient_id)
    amb = next((a for a in store.ambulances.values() if a.patient_id == patient_id), None)
    if not patient or not amb:
        raise KeyError("no active transport for patient")
    # release existing reservations for this patient
    for r in store.active_reservations():
        if r.patient_id == patient_id:
            resources.release(store, r.id)
    inc = next((i for i in store.incidents.values() if i.patient_id == patient_id), None)
    loc = (inc.location if inc else patient.location)
    result = dispatch(store, patient_id, new_hospital_id, amb.id, loc)
    store.bus.emit("destination_changed", {
        "patient_id": patient_id, "new_hospital_id": new_hospital_id, "reason": reason,
    })
    return result


def arrive(store: Store, patient_id: str) -> Dict:
    patient = store.patients.get(patient_id)
    amb = next((a for a in store.ambulances.values() if a.patient_id == patient_id), None)
    if patient:
        patient.status = "arrived"
    if amb:
        amb.status = "at_hospital"
        amb.eta = 0
    for r in store.active_reservations():
        if r.patient_id == patient_id:
            resources.consume(store, r.id)
    inc = next((i for i in store.incidents.values() if i.patient_id == patient_id), None)
    if inc:
        inc.status = "closed"
    store.bus.emit("patient_arrived", {"patient_id": patient_id})
    return {"patient": patient.to_dict() if patient else None}


# --------------------------------------------------------------------------- #
DEMO_CASE = {
    "name": "Ravi Kumar", "age": 67, "sex": "M",
    "symptoms": ["chest_pain", "low_oxygen", "respiratory_distress"],
    "accessibility": ["wheelchair", "ramp"],
    "location": [13.0455, 80.2380],  # near central Chennai
}


def run_demo(store: Store) -> Dict:
    """Scripted 'wow' scenario. Performs the real end-to-end loop, returns a
    structured narrative the client animates step-by-step (events also stream live)."""
    steps: List[Dict] = []

    rep = report_incident(store, DEMO_CASE["name"], DEMO_CASE["age"], DEMO_CASE["sex"],
                          DEMO_CASE["symptoms"], DEMO_CASE["accessibility"], DEMO_CASE["location"])
    patient = rep["patient"]
    steps.append({"stage": "incident", "title": "Emergency reported",
                  "detail": f"{patient['name']}, {patient['age']} — {', '.join(s.replace('_',' ') for s in patient['symptoms'])}"})
    steps.append({"stage": "analysis", "title": "Patient intelligence",
                  "detail": f"{patient['severity']} · score {patient['severity_score']} · {patient['emergency_type']} · ICU {'required' if patient['icu_required'] else 'no'}"})

    sf = forecasting.system_forecast(store.list_hospitals(), store.environment)
    steps.append({"stage": "forecast", "title": "Demand forecast",
                  "detail": f"{sf['current_per_hour']}/hr now → {sf['predicted_per_hour']}/hr predicted (+{sf['surge_pct']}%)"})

    ev = optimize_for_patient(store, patient["id"], DEMO_CASE["location"])
    rec = ev["recommended"]
    steps.append({"stage": "evaluate", "title": "Hospitals evaluated",
                  "detail": f"{len(ev['options'])} hospitals scored across 7 objectives"})
    steps.append({"stage": "optimize", "title": "CareGuard recommends",
                  "detail": f"{rec['hospital']['name']} — score {rec['score']}/100"})

    disp = dispatch(store, patient["id"], rec["hospital_id"], None, DEMO_CASE["location"])
    steps.append({"stage": "dispatch", "title": "Ambulance routed",
                  "detail": f"{disp['ambulance']['id']} en route · ETA {disp['route']['eta_min']} min"})
    steps.append({"stage": "alert", "title": "Hospital pre-alerted",
                  "detail": f"{rec['hospital']['name']} preparing: {', '.join(disp['reservation']['resources'])}"})

    return {
        "patient": patient,
        "incident": rep["incident"],
        "forecast": sf,
        "evaluation": ev,
        "dispatch": disp,
        "steps": steps,
    }


def simulate_diversion(store: Store, patient_id: Optional[str] = None) -> Dict:
    """Simulate a sudden ICU capacity saturation at the current destination,
    prompting CareGuard's dynamic re-routing recommendation engine."""
    p = None
    if patient_id:
        p = store.patients.get(patient_id)
    if not p:
        p = next((pt for pt in store.patients.values() if pt.status == "in_transit"), None)
    if not p and store.patients:
        p = list(store.patients.values())[-1]
    if not p:
        raise KeyError("no active patient found for diversion")

    h1 = store.get_hospital("H1")
    if h1:
        h1.icu_occupied = h1.icu_capacity  # saturated
        store.bus.emit("hospital_capacity_changed", {
            "hospital_id": "H1",
            "hospital_name": h1.name,
            "icu_available": 0,
            "reason": "ICU capacity reached 100% saturation",
        })

    # Re-evaluate
    inc = next((i for i in store.incidents.values() if i.patient_id == p.id), None)
    loc = (inc.location if inc else p.location) or [13.0455, 80.2380]
    ev = optimizer.evaluate(p, loc, store.list_hospitals(), store.environment)
    new_rec = ev["recommended"]
    new_hospital = new_rec["hospital"] if new_rec else store.get_hospital("H2")
    new_hid = new_hospital["id"] if isinstance(new_hospital, dict) else new_hospital.id
    new_hname = new_hospital["name"] if isinstance(new_hospital, dict) else new_hospital.name
    eta = new_rec["route"]["eta_min"] if new_rec else 13

    payload = {
        "patient_id": p.id,
        "current_hospital_id": "H1",
        "current_hospital_name": h1.name if h1 else "CareGuard Medical Center",
        "new_hospital_id": new_hid,
        "new_hospital_name": new_hname,
        "eta_min": eta,
        "reason": "ICU availability changed at CareGuard Medical Center",
        "route": new_rec["route"] if new_rec else None,
        "evaluation": ev,
    }
    store.bus.emit("destination_change_recommended", payload)
    return payload

