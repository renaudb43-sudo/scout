import importlib
import os
from datetime import datetime, timezone
from sqlalchemy import select


def setup_db(tmp_path, monkeypatch):
    db_file = tmp_path / "test_scout.db"
    monkeypatch.setenv("SCOUT_DB_URL", f"sqlite:///{db_file.as_posix()}")
    import scout.db as sdb
    import scout.veille as veille
    if hasattr(sdb, "engine"):
        try:
            sdb.engine.dispose()
        except Exception:
            pass
    importlib.reload(sdb)
    importlib.reload(veille)
    sdb.init_db()
    return sdb, veille


def test_build_run_summary_success_and_error(tmp_path, monkeypatch):
    _, veille = setup_db(tmp_path, monkeypatch)
    now = datetime.now(timezone.utc)
    results = [
        {"source": "rss1", "créées": 1, "mises à jour": 0},
        {"source": "rss2", "erreur": "failed"},
    ]
    summary = veille.build_run_summary(results, configured_count=2, start=now, end=now)
    assert summary["configured_sources"] == 2
    assert summary["executed_sources"] == 2
    assert summary["success_count"] == 1
    assert summary["error_count"] == 1
    assert summary["created_total"] == 1
    assert summary["updated_total"] == 0
    assert summary["duration_seconds"] == 0.0


def test_build_source_rows_success_and_error(tmp_path, monkeypatch):
    _, veille = setup_db(tmp_path, monkeypatch)
    results = [
        {"source": "rss1", "créées": 2, "mises à jour": 1},
        {"source": "rss2", "erreur": "timeout"},
    ]
    rows = veille.build_source_rows(results)
    assert rows[0]["statut"] == "Réussie"
    assert rows[0]["créées"] == 2
    assert rows[0]["mises à jour"] == 1
    assert rows[0]["message"] == "OK"
    assert rows[1]["statut"] == "Erreur"
    assert rows[1]["message"] == "timeout"


def test_count_active_sources_and_no_active_source(tmp_path, monkeypatch):
    sdb, veille = setup_db(tmp_path, monkeypatch)
    with sdb.SessionLocal() as db:
        db.add(sdb.Source(name="rss1", kind="rss", endpoint="http://example.invalid", enabled=False, category="vehicule"))
        db.add(sdb.Source(name="rss2", kind="rss", endpoint="http://example.invalid/2", enabled=True, category="vehicule"))
        db.commit()
    assert veille.count_active_sources() == 1
    with sdb.SessionLocal() as db:
        db.get(sdb.Source, 2).enabled = False
        db.commit()
    assert veille.count_active_sources() == 0


def test_priority_opportunities_and_none(tmp_path, monkeypatch):
    sdb, veille = setup_db(tmp_path, monkeypatch)
    with sdb.SessionLocal() as db:
        db.add(sdb.Listing(external_id="A", title="A", score=75, alerted=False, source="manual"))
        db.add(sdb.Listing(external_id="B", title="B", score=85, alerted=False, source="manual"))
        db.commit()
    listings = veille.get_priority_opportunities(80.0)
    assert len(listings) == 1
    assert listings[0].score == 85
    rows = veille.format_priority_rows(listings)
    assert rows[0]["titre"] == "B"
    assert rows[0]["score"] == 85
    no_listings = veille.get_priority_opportunities(90.0)
    assert no_listings == []


def test_is_email_alert_enabled_false_by_default(tmp_path, monkeypatch):
    _, veille = setup_db(tmp_path, monkeypatch)
    monkeypatch.delenv("SCOUT_EMAIL_ENABLED", raising=False)
    assert veille.is_email_alert_enabled() is False
    monkeypatch.setenv("SCOUT_EMAIL_ENABLED", "true")
    assert veille.is_email_alert_enabled() is True
