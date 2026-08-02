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
    max_points: float = 0.0
    status: str = "inconnu"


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

    @property
    def detail_items(self) -> list[dict[str, object]]:
        return [
            {
                "label": factor.label,
                "points": factor.points,
                "max_points": factor.max_points,
                "reason": factor.reason,
                "status": factor.status,
            }
            for factor in self.factors
        ]

    @property
    def summary_lines(self) -> list[str]:
        lines = []
        for factor in self.factors:
            if factor.max_points:
                lines.append(f"{factor.label} : {factor.points:+.0f}/{int(factor.max_points)} — {factor.reason}")
            else:
                lines.append(f"{factor.label} : {factor.points:+.0f} — {factor.reason}")
        return lines


def _clamp(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(maximum, value))


def score_vehicle(candidate: VehicleCandidate, profile: AcquisitionProfile) -> ScoreBreakdown:
    logger.debug("Scoring candidate=%s profile=%s", candidate, profile)
    factors: list[ScoreFactor] = []
    missing: list[str] = []
    score = 40.0

    def add(label: str, points: float, reason: str, max_points: float = 0.0, status: str | None = None) -> None:
        nonlocal score
        score += points
        if status is None:
            status = "positif" if points > 0 else "négatif" if points < 0 else "neutre"
        factors.append(ScoreFactor(label, points, reason, max_points=max_points, status=status))

    def unknown(label: str, reason: str) -> None:
        factors.append(ScoreFactor(label, 0.0, reason, max_points=0.0, status="inconnu"))

    category = candidate.category.strip().lower()
    if category in VEHICLE_CATEGORIES:
        if profile.budget_min <= candidate.price <= profile.budget_max:
            add("Prix", 18, "compatible avec le budget cible", max_points=18.0)
        elif 0 < candidate.price < profile.budget_min:
            add("Prix", 6, "très bas ; risque mécanique ou administratif à contrôler", max_points=18.0, status="neutre")
        elif profile.budget_max < candidate.price <= profile.exceptional_max:
            add("Prix", 2, "hors budget cible mais encore analysable", max_points=18.0, status="neutre")
        elif candidate.price > profile.exceptional_max:
            add("Prix", -12, "très supérieur au budget exceptionnel", max_points=18.0)
        else:
            unknown("Prix", "prix non renseigné")
            missing.append("prix")

        if candidate.mileage <= 0:
            unknown("Kilométrage", "kilométrage non renseigné")
            missing.append("kilométrage")
        elif candidate.mileage <= 140_000:
            add("Kilométrage", 10, "favorable", max_points=10.0)
        elif candidate.mileage <= profile.max_mileage:
            add("Kilométrage", 3, "acceptable", max_points=10.0, status="neutre")
        else:
            add("Kilométrage", -14, "supérieur au maximum du profil", max_points=10.0)

        if candidate.year <= 0:
            unknown("Âge", "année non renseignée")
            missing.append("année")
        elif candidate.year >= 2016:
            add("Âge", 8, "véhicule relativement récent", max_points=8.0)
        elif candidate.year >= profile.min_year:
            add("Âge", 2, "année acceptable", max_points=8.0, status="neutre")
        else:
            add("Âge", -10, "véhicule ancien", max_points=8.0)

        if candidate.volume_m3 > 0:
            if profile.preferred_volume_min <= candidate.volume_m3 <= profile.preferred_volume_max:
                add("Volume", 10, "volume dans la plage privilégiée", max_points=10.0)
            elif candidate.volume_m3 > profile.preferred_volume_max:
                add("Volume", 5, "grand volume ; vérifier le poids et la maniabilité", max_points=10.0, status="neutre")
            elif candidate.volume_m3 < 10:
                add("Volume", -9, "probablement trop limité pour un laboratoire", max_points=10.0)
        elif candidate.length_mm > 0 and candidate.width_mm > 0 and candidate.height_mm > 0:
            unknown("Dimensions utiles", "volume absent, dimensions utiles renseignées")
        else:
            unknown("Volume", "volume utile non renseigné")
            missing.append("volume utile")

        if candidate.payload_kg <= 0:
            unknown("Charge utile", "charge utile non renseignée")
            missing.append("charge utile")
        elif candidate.payload_kg >= profile.preferred_payload_min:
            add("Charge utile", 12, "compatible avec un aménagement raisonnable", max_points=12.0)
        elif candidate.payload_kg >= 650:
            add("Charge utile", 0, "très juste ; bilan de masse indispensable", max_points=12.0, status="neutre")
        else:
            add("Charge utile", -16, "insuffisante pour un camion-laboratoire", max_points=12.0)

        if candidate.ptac_kg <= 0:
            unknown("PTAC", "PTAC non renseigné")
            missing.append("PTAC")
        elif candidate.ptac_kg <= 3_500:
            add("PTAC", 3, "compatible permis B sous réserve de la carte grise", max_points=3.0)
        else:
            add("PTAC", -4, "permis et contraintes d'exploitation à vérifier", max_points=3.0)

        if candidate.critair.strip() in {"0", "1", "2"}:
            add("Crit'Air", 3, "plus favorable pour les zones à faibles émissions", max_points=3.0)
        elif not candidate.critair.strip():
            unknown("Crit'Air", "Crit'Air non renseigné")
            missing.append("Crit'Air")
        else:
            add("Crit'Air", 0, "Crit'Air renseigné mais peu favorable", max_points=3.0, status="neutre")

        if candidate.fuel.strip():
            fuel_lower = candidate.fuel.strip().lower()
            if "triphas" in fuel_lower:
                add("Énergie", 0, "énergie triphasée mentionnée ; vérifier l'alimentation", status="négatif")
            elif any(keyword in fuel_lower for keyword in ["mono", "230", "220", "élect", "elect"]):
                add("Énergie", 0, "énergie renseignée compatible monophasé probable", status="positif")
            else:
                add("Énergie", 0, "énergie renseignée ; compatibilité monophasée à confirmer", status="neutre")
        else:
            unknown("Énergie", "énergie non renseignée")
            missing.append("énergie")

    elif category in {"materiel", "equipement"}:
        if 100 <= candidate.price <= 8_000:
            add("Prix matériel", 18, "dans une plage cohérente", max_points=18.0)
        elif candidate.price > 20_000:
            add("Prix matériel", -12, "investissement élevé", max_points=18.0)
    elif category in {"local", "atelier"}:
        add("Priorité", -4, "catégorie secondaire dans le profil actuel", max_points=0.0)

    total_cost = candidate.total_estimated_cost or candidate.price
    if candidate.market_value > 0 and total_cost > 0:
        discount = (candidate.market_value - total_cost) / candidate.market_value
        if discount >= 0.30:
            add("Décote", 20, "coût complet au moins 30 % sous la valeur de marché", max_points=20.0)
        elif discount >= 0.15:
            add("Décote", 11, "coût complet sensiblement sous le marché", max_points=20.0)
        elif discount < 0:
            add("Décote", -14, "coût complet supérieur à la valeur de marché", max_points=20.0)
    else:
        unknown("Décote", "valeur de marché ou coût complet manquante")
        missing.append("valeur de marché ou coût complet")

    if candidate.visit_quality:
        visit_points = _clamp(candidate.visit_quality, -8, 8)
        add("Visite", visit_points, "retour de visite intégré", max_points=8.0)
    else:
        unknown("Visite", "qualité de visite non renseignée")

    if candidate.has_url:
        add("Traçabilité", 2, "lien source disponible", max_points=2.0)
    else:
        unknown("Traçabilité", "lien source non disponible")
        missing.append("lien source")

    if candidate.description_length >= 180:
        add("Qualité annonce", 5, "description suffisamment détaillée", max_points=5.0)
    elif candidate.description_length < 40:
        add("Qualité annonce", -7, "description très incomplète", max_points=5.0)
    else:
        add("Qualité annonce", 0, "description renseignée mais peu détaillée", max_points=5.0, status="neutre")

    score = round(_clamp(score, 0, 100), 1)
    known_fields = 8 - len({
        x
        for x in missing
        if x
        in {"prix", "kilométrage", "année", "volume utile", "charge utile", "PTAC", "Crit'Air", "valeur de marché ou coût complet", "énergie"}
    })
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
