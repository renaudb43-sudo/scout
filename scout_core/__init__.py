"""Noyau métier indépendant de l'interface Scout."""

from .models import AcquisitionProfile, VehicleCandidate
from .scoring import ScoreBreakdown, score_vehicle

__all__ = ["AcquisitionProfile", "VehicleCandidate", "ScoreBreakdown", "score_vehicle"]
