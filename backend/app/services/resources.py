"""Resource Orchestration.

Once a destination is selected, derive exactly what the receiving hospital must
prepare, then place simulated reservations that mutate live capacity so the
whole system (dashboards, capacity model, optimizer) reflects the commitment.
"""
from __future__ import annotations

from typing import Dict, List

from ..models import Hospital, Patient, Reservation
from ..store import Store


def derive_plan(p: Patient) -> List[str]:
    """What the receiving hospital needs to prepare for this patient."""
    plan: List[str] = ["ER_TEAM"]
    if p.icu_required:
        plan.append("ICU_BED")
    if "CT" in p.diagnostic_requirements or any("CT" in d for d in p.diagnostic_requirements):
        plan.append("CT")
    if p.respiratory_support:
        plan.append("RESPIRATORY_TEAM")
    if p.emergency_type == "cardiac":
        plan.append("CATH_LAB_STANDBY")
    if p.emergency_type == "stroke":
        plan.append("STROKE_TEAM")
    if p.emergency_type == "trauma":
        plan.append("TRAUMA_BAY")
    if p.accessibility_required:
        plan.append("ACCESSIBILITY_SUPPORT")
    return plan


def reserve(store: Store, hospital: Hospital, patient: Patient) -> Reservation:
    """Reserve resources, mutate live capacity, emit events, return reservation."""
    plan = derive_plan(patient)
    if "ICU_BED" in plan and hospital.icu_available() > 0:
        hospital.icu_occupied += 1
    if "CT" in plan and hospital.ct_free() > 0:
        hospital.ct_in_use += 1
    if hospital.er_available() > 0:
        hospital.er_occupied += 1

    rsv = Reservation(
        id=store.new_reservation_id(),
        hospital_id=hospital.id,
        patient_id=patient.id,
        resources=plan,
    )
    store.reservations[rsv.id] = rsv

    store.bus.emit("resource_reserved", {
        "reservation": rsv.to_dict(),
        "hospital_id": hospital.id,
        "patient_id": patient.id,
        "resources": plan,
    })
    store.bus.emit("hospital_capacity_changed", {"hospital": hospital.to_dict()})
    return rsv


def consume(store: Store, reservation_id: str) -> None:
    """Mark a reservation consumed on patient arrival (capacity already held)."""
    rsv = store.reservations.get(reservation_id)
    if rsv and rsv.status == "reserved":
        rsv.status = "consumed"
        store.bus.emit("resource_consumed", {"reservation": rsv.to_dict()})


def release(store: Store, reservation_id: str) -> None:
    """Release a reservation (e.g. destination changed), returning capacity."""
    rsv = store.reservations.get(reservation_id)
    if not rsv or rsv.status != "reserved":
        return
    h = store.get_hospital(rsv.hospital_id)
    if h:
        if "ICU_BED" in rsv.resources:
            h.icu_occupied = max(h.icu_occupied - 1, 0)
        if "CT" in rsv.resources:
            h.ct_in_use = max(h.ct_in_use - 1, 0)
        h.er_occupied = max(h.er_occupied - 1, 0)
        store.bus.emit("hospital_capacity_changed", {"hospital": h.to_dict()})
    rsv.status = "released"
    store.bus.emit("resource_released", {"reservation": rsv.to_dict()})
