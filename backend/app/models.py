"""Domain models for CareGuard.

Kept as light dataclasses (mutable, fast, framework-free) so the intelligence,
optimization and simulation services can be unit-tested with zero web/DB deps.
The field set mirrors the target relational schema (see README) so it ports
cleanly to SQLAlchemy/PostgreSQL later. `to_dict()` gives clean JSON for the API.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field, asdict
from typing import List, Optional, Dict, Any


def now_ts() -> float:
    return round(time.time(), 3)


# --------------------------------------------------------------------------- #
# Hospital
# --------------------------------------------------------------------------- #
@dataclass
class Hospital:
    id: str
    name: str
    latitude: float
    longitude: float
    level: str                       # "tertiary" | "secondary" | "primary"
    er_capacity: int
    er_occupied: int
    icu_capacity: int
    icu_occupied: int
    bed_capacity: int
    beds_occupied: int
    ct_available: bool
    ct_units: int
    ct_in_use: int
    diagnostic_capacity: int         # 0-100 breadth-of-diagnostics score
    staff_available: int
    staff_required: int
    capabilities: List[str] = field(default_factory=list)   # e.g. cardiac, stroke, trauma, respiratory
    accessibility_features: List[str] = field(default_factory=list)
    discharge_rate_per_hr: float = 2.0     # ICU discharges/hr, feeds capacity model
    base_demand_per_hr: float = 6.0        # baseline ER arrivals/hr for this catchment

    # ----- derived helpers -----
    def icu_available(self) -> int:
        return max(self.icu_capacity - self.icu_occupied, 0)

    def er_available(self) -> int:
        return max(self.er_capacity - self.er_occupied, 0)

    def beds_available(self) -> int:
        return max(self.bed_capacity - self.beds_occupied, 0)

    def ct_free(self) -> int:
        return max(self.ct_units - self.ct_in_use, 0)

    def er_load_pct(self) -> float:
        return round(100 * self.er_occupied / max(self.er_capacity, 1), 1)

    def icu_load_pct(self) -> float:
        return round(100 * self.icu_occupied / max(self.icu_capacity, 1), 1)

    def staff_ratio(self) -> float:
        return round(self.staff_available / max(self.staff_required, 1), 2)

    def has_accessibility(self, required: List[str]) -> bool:
        return all(r in self.accessibility_features for r in required)

    def readiness(self) -> str:
        """Coarse readiness label used across the UI."""
        icu = self.icu_load_pct()
        er = self.er_load_pct()
        if icu >= 92 or er >= 95 or self.staff_ratio() < 0.6:
            return "STRAINED"
        if icu >= 80 or er >= 85 or self.staff_ratio() < 0.8:
            return "LIMITED"
        return "READY"

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d.update(
            icu_available=self.icu_available(),
            er_available=self.er_available(),
            beds_available=self.beds_available(),
            ct_free=self.ct_free(),
            er_load_pct=self.er_load_pct(),
            icu_load_pct=self.icu_load_pct(),
            staff_ratio=self.staff_ratio(),
            readiness=self.readiness(),
        )
        return d


# --------------------------------------------------------------------------- #
# Patient / Incident
# --------------------------------------------------------------------------- #
@dataclass
class Patient:
    id: str
    name: str
    age: int
    sex: str
    symptoms: List[str]
    severity: str = "UNSCORED"          # CRITICAL | SERIOUS | MODERATE | MINOR
    severity_score: int = 0             # 0-100
    urgency: str = "ROUTINE"            # IMMEDIATE | URGENT | ROUTINE
    emergency_type: str = "general"     # cardiac | stroke | respiratory | trauma | general
    diagnostic_requirements: List[str] = field(default_factory=list)  # CT, ECG, ...
    icu_required: bool = False
    respiratory_support: bool = False
    accessibility_required: List[str] = field(default_factory=list)   # wheelchair, ramp, ...
    reasoning: List[str] = field(default_factory=list)                # explainable notes
    location: Optional[List[float]] = None    # [lat, lon]
    status: str = "reported"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class Incident:
    id: str
    patient_id: str
    location: List[float]                # [lat, lon]
    severity: str
    type: str
    environmental_risk: float = 0.0      # 0-100
    timestamp: float = field(default_factory=now_ts)
    assigned_ambulance: Optional[str] = None
    status: str = "open"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# --------------------------------------------------------------------------- #
# Ambulance
# --------------------------------------------------------------------------- #
@dataclass
class Ambulance:
    id: str
    latitude: float
    longitude: float
    status: str = "available"            # available | dispatched | en_route | at_hospital
    patient_id: Optional[str] = None
    destination_hospital_id: Optional[str] = None
    eta: Optional[float] = None
    unit_type: str = "ALS"               # ALS (advanced) | BLS (basic)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# --------------------------------------------------------------------------- #
# Resource reservation
# --------------------------------------------------------------------------- #
@dataclass
class Reservation:
    id: str
    hospital_id: str
    patient_id: str
    resources: List[str]                 # ICU_BED, CT, ER_TEAM, RESPIRATORY_TEAM, ...
    status: str = "reserved"             # reserved | consumed | released
    timestamp: float = field(default_factory=now_ts)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


# --------------------------------------------------------------------------- #
# Environment snapshot
# --------------------------------------------------------------------------- #
@dataclass
class Environment:
    aqi: int = 96                        # air quality index
    weather: str = "clear"               # clear | rain | storm | fog | heat
    temperature_c: float = 33.0
    hazard: str = "none"                 # none | fire | flood | chemical
    demand_index: float = 1.0            # multiplier on baseline emergency demand

    def risk_score(self) -> float:
        """0-100 environmental risk feeding demand + route models."""
        s = 0.0
        s += min(self.aqi, 400) / 400 * 45
        s += {"clear": 0, "rain": 12, "fog": 16, "heat": 20, "storm": 30}.get(self.weather, 8)
        s += {"none": 0, "fire": 25, "flood": 22, "chemical": 30}.get(self.hazard, 0)
        s += max(self.demand_index - 1.0, 0) * 20
        return round(min(s, 100), 1)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["risk_score"] = self.risk_score()
        return d
