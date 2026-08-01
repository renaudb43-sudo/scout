from __future__ import annotations

from dataclasses import dataclass, field
import logging

from .models import AcquisitionProfile, VehicleCandidate

logger = logging.getLogger(__name__)


VEHICLE_CATEGORIES = {"vehicule", "camion-labo", "fourgon", "food-truck", "camion-frigo"}


@dataclass(frozen=True, slots=True)
class ScoreFactor:
    label: str
    points: float
    reason: str


@dataclass(frozen=True, slots=True)
class ScoreBreakdown:
    score: float
    confidence: float
    recommendation: str
    negotiation_ceiling: float
    factors: tuple[ScoreFactor, ...] = field(default_factory=tuple)
    missing_information: tuple[str, ...] = field(default_factory=tuple)

    @property
    def explanations(self) -> list[str]:
        return [f"{factor.label}: {factor.points:+.0f} — {factor.reason}" for factor in self.factors]


def _clamp(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(maximum, value))


def score_vehicle(candidate: VehicleCandidate, profile: AcquisitionProfile) -> ScoreBreakdown:
    logger.debug("Scoring candidate=%s profile=%s", candidate, profile)
    factors: list[ScoreFactor] = []
    missing: list[str] = []
    score = 40.0

    def add(label: str, points: float, reason: str) -> None:
        nonlocal score
        score += points
        factors.append(ScoreFactor(label, points, reason))

    category = candidate.category.strip().lower()
    if category in VEHICLE_CATEGORIES:
        if profile.budget_min <= candidate.price <= profile.budget_max:
            add("Prix", 18, "dans le budget cible")
        elif 0 < candidate.price < profile.budget_min:
            add("Prix", 6, "très bas ; risque mécanique ou administratif à contrôler")
        elif profile.budget_max < candidate.price <= profile.exceptional_max:
            add("Prix", 2, "hors budget cible mais encore analysable")
        elif candidate.price > profile.exceptional_max:
            add("Prix", -12, "très supérieur au budget exceptionnel")
        else:
            missing.append("prix")

        if candidate.mileage <= 0:
            missing.append("kilométrage")
        elif candidate.mileage <= 140_000:
            add("Kilométrage", 10, "favorable")
        elif candidate.mileage <= profile.max_mileage:
            add("Kilométrage", 3, "acceptable")
        else:
            add("Kilométrage", -14, "supérieur au maximum du profil")

        if candidate.year <= 0:
            missing.append("année")
        elif candidate.year >= 2016:
            add("Âge", 8, "véhicule relativement récent")
        elif candidate.year >= profile.min_year:
            add("Âge", 2, "année acceptable")
        else:
            add("Âge", -10, "véhicule ancien")

        if candidate.volume_m3 <= 0:
            missing.append("volume utile")
        elif profile.preferred_volume_min <= candidate.volume_m3 <= profile.preferred_volume_max:
            add("Volume", 10, "dans la plage privilégiée")
        elif candidate.volume_m3 > profile.preferred_volume_max:
            add("Volume", 5, "grand volume ; vérifier le poids et la maniabilité")
        elif candidate.volume_m3 < 10:
            add("Volume", -9, "probablement trop limité pour un laboratoire")

        if candidate.payload_kg <= 0:
            missing.append("charge utile")
        elif candidate.payload_kg >= profile.preferred_payload_min:
            add("Charge utile", 12, "compatible avec un aménagement raisonnable")
        elif candidate.payload_kg >= 650:
            add("Charge utile", 0, "très juste ; bilan de masse indispensable")
        else:
            add("Charge utile", -16, "insuffisante pour un camion-laboratoire")

        if candidate.ptac_kg <= 0:
            missing.append("PTAC")
        elif candidate.ptac_kg <= 3_500:
            add("PTAC", 3, "compatible permis B sous réserve de la carte grise")
        else:
            add("PTAC", -4, "permis et contraintes d'exploitation à vérifier")

        if candidate.critair.strip() in {"0", "1", "2"}:
            add("Crit'Air", 3, "plus favorable pour les zones à faibles émissions")
        elif not candidate.critair.strip():
            missing.append("Crit'Air")

    elif category in {"materiel", "equipement"}:
        if 100 <= candidate.price <= 8_000:
            add("Prix matériel", 18, "dans une plage cohérente")
        elif candidate.price > 20_000:
            add("Prix matériel", -12, "investissement élevé")
    elif category in {"local", "atelier"}:
        add("Priorité", -4, "catégorie secondaire dans le profil actuel")

    total_cost = candidate.total_estimated_cost or candidate.price
    if candidate.market_value > 0 and total_cost > 0:
        discount = (candidate.market_value - total_cost) / candidate.market_value
        if discount >= 0.30:
            add("Décote", 20, "coût complet au moins 30 % sous la valeur de marché")
        elif discount >= 0.15:
            add("Décote", 11, "coût complet sensiblement sous le marché")
        elif discount < 0:
            add("Décote", -14, "coût complet supérieur à la valeur de marché")
    else:
        missing.append("valeur de marché ou coût complet")

    if candidate.visit_quality:
        visit_points = _clamp(candidate.visit_quality, -8, 8)
        add("Visite", visit_points, "retour de visite intégré")

    if candidate.has_url:
        add("Traçabilité", 2, "lien source disponible")
    else:
        missing.append("lien source")

    if candidate.description_length >= 180:
        add("Qualité annonce", 5, "description suffisamment détaillée")
    elif candidate.description_length < 40:
        add("Qualité annonce", -7, "description très incomplète")

    score = round(_clamp(score, 0, 100), 1)
    known_fields = 8 - len({x for x in missing if x in {"prix", "kilométrage", "année", "volume utile", "charge utile", "PTAC", "Crit'Air", "valeur de marché ou coût complet"}})
    confidence = round(_clamp(35 + known_fields * 8 + min(candidate.description_length / 20, 10), 25, 100), 0)

    if score >= 88 and confidence >= 70:
        recommendation = "contacter rapidement"
    elif score >= 80:
        recommendation = "compléter les contrôles puis contacter"
    elif score >= 68:
        recommendation = "surveiller ou négocier"
    elif score >= 50:
        recommendation = "compléter les informations"
    else:
        recommendation = "éviter"

    ceiling = 0.0
    if candidate.market_value > 0:
        safety = 0.78 if score >= 88 else 0.72 if score >= 80 else 0.65
        ceiling = max(
            0,
            round(
                candidate.market_value * safety
                - profile.estimated_transport
                - profile.estimated_repairs
                - profile.estimated_admin,
                -2,
            ),
        )
    elif candidate.price > 0 and score >= 80:
        ceiling = round(candidate.price * 0.94, -2)

    result = ScoreBreakdown(
        score=score,
        confidence=confidence,
        recommendation=recommendation,
        negotiation_ceiling=ceiling,
        factors=tuple(factors),
        missing_information=tuple(dict.fromkeys(missing)),
    )
    logger.info("Score computed", extra={"score": result.score, "confidence": result.confidence, "recommendation": result.recommendation})
    return result
