"""Pydantic request models for API validation."""
from __future__ import annotations

from typing import List, Optional
from pydantic import BaseModel, Field


class IncidentIn(BaseModel):
    name: str = Field(default="Unknown")
    age: int = Field(default=40, ge=0, le=120)
    sex: str = Field(default="U")
    symptoms: List[str] = Field(default_factory=list)
    accessibility: List[str] = Field(default_factory=list)
    location: Optional[List[float]] = None


class OptimizeIn(BaseModel):
    patient_id: str
    origin: Optional[List[float]] = None


class DispatchIn(BaseModel):
    patient_id: str
    hospital_id: str
    ambulance_id: Optional[str] = None
    origin: Optional[List[float]] = None


class ChangeDestIn(BaseModel):
    patient_id: str
    new_hospital_id: str
    reason: str = "conditions changed"


class ArriveIn(BaseModel):
    patient_id: str


class ReserveIn(BaseModel):
    hospital_id: str
    patient_id: str


class SimIn(BaseModel):
    scenario: str = "surge_30"


class LoginIn(BaseModel):
    role: str
    name: Optional[str] = None
