from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AcquisitionProfile:
    budget_min: float = 5_000
    budget_max: float = 15_000
    exceptional_max: float = 35_000
    preferred_volume_min: float = 12
    preferred_volume_max: float = 17
    preferred_payload_min: int = 900
    max_mileage: int = 250_000
    min_year: int = 2008
    estimated_transport: float = 500
    estimated_repairs: float = 1_500
    estimated_admin: float = 600


@dataclass(frozen=True, slots=True)
class VehicleCandidate:
    category: str
    price: float
    mileage: int = 0
    year: int = 0
    volume_m3: float = 0
    payload_kg: int = 0
    ptac_kg: int = 0
    critair: str = ""
    market_value: float = 0
    total_estimated_cost: float = 0
    description_length: int = 0
    has_url: bool = True
    visit_quality: float = 0
    fuel: str = ""
    length_mm: int = 0
    width_mm: int = 0
    height_mm: int = 0
