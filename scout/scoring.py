"""Couche de compatibilité avec l'interface actuelle.

Le vrai moteur de score se trouve dans :mod:`scout_core.scoring`.
"""
from __future__ import annotations

from dataclasses import dataclass

from scout_core import AcquisitionProfile, VehicleCandidate, score_vehicle


@dataclass
class ScoreInput:
    category: str
    price: float
    mileage: int = 0
    year: int = 0
    volume_m3: float = 0
    payload_kg: int = 0
    total_estimated_cost: float = 0
    market_value: float = 0
    has_url: bool = True
    description_length: int = 0
    ptac_kg: int = 0
    critair: str = ""
    visit_quality: float = 0
    fuel: str = ""
    length_mm: int = 0
    width_mm: int = 0
    height_mm: int = 0


@dataclass
class ScoreResult:
    score: float
    details: list[str]
    recommendation: str
    negotiation_ceiling: float
    confidence: float = 0
    missing_information: list[str] | None = None
    detail_items: list[dict[str, object]] | None = None
    summary_lines: list[str] | None = None


def _float(settings: dict[str, str], key: str, default: float) -> float:
    try:
        return float(settings.get(key, default))
    except (TypeError, ValueError):
        return default


def score_listing(x: ScoreInput, settings: dict[str, str]) -> ScoreResult:
    profile = AcquisitionProfile(
        budget_min=_float(settings, "budget_target_min", 5_000),
        budget_max=_float(settings, "budget_target_max", 15_000),
        exceptional_max=_float(settings, "budget_exceptional_max", 35_000),
        preferred_volume_min=_float(settings, "preferred_volume_min", 12),
        preferred_volume_max=_float(settings, "preferred_volume_max", 17),
        preferred_payload_min=int(_float(settings, "preferred_payload_min", 900)),
        max_mileage=int(_float(settings, "max_mileage", 250_000)),
        min_year=int(_float(settings, "min_year", 2008)),
        estimated_transport=_float(settings, "estimated_transport", 500),
        estimated_repairs=_float(settings, "estimated_repairs", 1_500),
        estimated_admin=_float(settings, "estimated_admin", 600),
    )
    candidate = VehicleCandidate(
        category=x.category,
        price=x.price,
        mileage=x.mileage,
        year=x.year,
        volume_m3=x.volume_m3,
        payload_kg=x.payload_kg,
        ptac_kg=x.ptac_kg,
        critair=x.critair,
        market_value=x.market_value,
        total_estimated_cost=x.total_estimated_cost,
        description_length=x.description_length,
        has_url=x.has_url,
        visit_quality=x.visit_quality,
        fuel=x.fuel,
        length_mm=x.length_mm,
        width_mm=x.width_mm,
        height_mm=x.height_mm,
    )
    result = score_vehicle(candidate, profile)
    return ScoreResult(
        score=result.score,
        details=result.explanations,
        recommendation=result.recommendation,
        negotiation_ceiling=result.negotiation_ceiling,
        confidence=result.confidence,
        missing_information=list(result.missing_information),
        detail_items=result.detail_items,
        summary_lines=result.summary_lines,
    )
