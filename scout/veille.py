from __future__ import annotations
import os
from datetime import datetime
from typing import Any
from sqlalchemy import select

from .db import SessionLocal, Listing, Source, get_settings


def count_active_sources() -> int:
    with SessionLocal() as db:
        sources = list(db.scalars(select(Source).where(Source.enabled.is_(True), Source.kind == "rss")).all())
    return len(sources)


def build_run_summary(results: list[dict[str, Any]], configured_count: int, start: datetime, end: datetime) -> dict[str, Any]:
    executed_count = len(results)
    success_count = sum(1 for result in results if "erreur" not in result)
    error_count = executed_count - success_count
    created_total = sum(int(result.get("créées", 0)) for result in results)
    updated_total = sum(int(result.get("mises à jour", 0)) for result in results)
    return {
        "configured_sources": configured_count,
        "executed_sources": executed_count,
        "success_count": success_count,
        "error_count": error_count,
        "created_total": created_total,
        "updated_total": updated_total,
        "start": start,
        "end": end,
        "duration_seconds": round((end - start).total_seconds(), 1),
    }


def build_source_rows(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for result in results:
        rows.append({
            "source": result.get("source", ""),
            "type": result.get("type", "rss"),
            "statut": "Erreur" if "erreur" in result else "Réussie",
            "créées": int(result.get("créées", 0)),
            "mises à jour": int(result.get("mises à jour", 0)),
            "message": result.get("erreur") or "OK",
        })
    return rows


def get_alert_threshold() -> float:
    settings = get_settings()
    try:
        return float(settings.get("alert_threshold", "80"))
    except ValueError:
        return 80.0


def get_priority_opportunities(threshold: float) -> list[Listing]:
    with SessionLocal() as db:
        return list(db.scalars(select(Listing).where(Listing.score >= threshold).order_by(Listing.score.desc())).all())


def format_priority_rows(listings: list[Listing]) -> list[dict[str, Any]]:
    return [
        {
            "titre": item.title,
            "prix": item.price,
            "localisation": item.location,
            "score": item.score,
            "recommandation": item.recommendation,
            "url": item.url,
        }
        for item in listings
    ]


def is_email_alert_enabled() -> bool:
    return os.getenv("SCOUT_EMAIL_ENABLED", "false").lower() == "true"
