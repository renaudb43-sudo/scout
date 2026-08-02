import importlib
from datetime import datetime, timezone, timedelta
from sqlalchemy import select, text
import feedparser
import requests


def setup_db(tmp_path, monkeypatch):
    db_file = tmp_path / "test_scout.db"
    monkeypatch.setenv("SCOUT_DB_URL", f"sqlite:///{db_file.as_posix()}")
    import scout.db as sdb
    if hasattr(sdb, "engine"):
        try:
            sdb.engine.dispose()
        except Exception:
            pass
    import scout.ingest as ingest
    import scout.alerts as alerts
    importlib.reload(sdb); importlib.reload(ingest); importlib.reload(alerts)
    sdb.init_db()
    return sdb, ingest, alerts


def test_upsert_detects_duplicates(tmp_path, monkeypatch):
    sdb, ingest, _ = setup_db(tmp_path, monkeypatch)
    data = {"title": "T", "url": "http://example.invalid/1", "price": 1000, "external_id": "EID-1"}
    obj1, created1 = ingest.upsert_listing(data)
    obj2, created2 = ingest.upsert_listing(data)
    assert created1 is True
    assert created2 is False
    with sdb.SessionLocal() as db:
        rows = list(db.scalars(select(sdb.Listing)).all())
        assert len(rows) == 1


def test_upsert_logging_uses_non_reserved_extra_fields(tmp_path, monkeypatch, caplog):
    sdb, ingest, _ = setup_db(tmp_path, monkeypatch)
    data = {"title": "Log test", "url": "http://example.invalid/log", "price": 1000, "external_id": "EID-LOG"}
    with caplog.at_level("INFO", logger="scout.ingest"):
        ingest.upsert_listing(data)
    assert any("Upsert listing" in record.message for record in caplog.records)
    record = next(record for record in caplog.records if record.message == "Upsert listing")
    assert hasattr(record, "external_id")
    assert hasattr(record, "created_listing")
    assert record.created_listing is True or record.created_listing is False
    assert record.external_id == "EID-LOG"


def test_price_history_is_recorded_on_change(tmp_path, monkeypatch):
    sdb, ingest, _ = setup_db(tmp_path, monkeypatch)
    data = {"title": "T", "url": "http://example.invalid/2", "price": 2000, "external_id": "EID-2"}
    obj, created = ingest.upsert_listing(data)
    assert created
    # update price
    data2 = data.copy(); data2["price"] = 1500
    obj2, created2 = ingest.upsert_listing(data2)
    assert not created2
    with sdb.SessionLocal() as db:
        ph = list(db.scalars(select(sdb.PriceHistory).where(sdb.PriceHistory.listing_id == obj.id)).all())
        assert len(ph) >= 1


def test_get_alert_candidates_respects_threshold(tmp_path, monkeypatch):
    sdb, _, alerts = setup_db(tmp_path, monkeypatch)
    with sdb.SessionLocal() as db:
        db.add(sdb.Listing(external_id="A", title="A", score=85, alerted=False))
        db.add(sdb.Listing(external_id="B", title="B", score=75, alerted=False))
        db.commit()
    candidates = alerts.get_alert_candidates(threshold=80)
    assert len(candidates) == 1
    assert candidates[0].score >= 80


def test_utc_timestamps_are_timezone_aware(tmp_path, monkeypatch):
    sdb, ingest, _ = setup_db(tmp_path, monkeypatch)
    data = {"title": "UTC test", "url": "http://example.invalid/utc", "price": 100}
    obj, created = ingest.upsert_listing(data)
    assert created is True
    assert obj.created_at.tzinfo == timezone.utc
    assert obj.updated_at.tzinfo == timezone.utc
    with sdb.SessionLocal() as db:
        ph = list(db.scalars(select(sdb.PriceHistory).where(sdb.PriceHistory.listing_id == obj.id)).all())
        assert ph and ph[0].recorded_at.tzinfo == timezone.utc


def test_visit_date_is_read_as_utc_for_legacy_naive_values(tmp_path, monkeypatch):
    sdb, ingest, _ = setup_db(tmp_path, monkeypatch)
    data = {"title": "Legacy visit", "url": "http://example.invalid/legacy"}
    obj, _ = ingest.upsert_listing(data)
    naive = datetime(2020, 1, 1, 12, 0, 0)
    with sdb.SessionLocal() as db:
        db.execute(text(
            "INSERT INTO visits (listing_id, visit_date, mechanical_score, body_score, interior_score, corrosion, documents_ok, test_drive_ok, notes, estimated_repairs) "
            "VALUES (:listing_id, :visit_date, 0, 0, 0, 'inconnue', 0, 0, '', 0)"
        ), {"listing_id": obj.id, "visit_date": naive})
        db.commit()
        visit = db.scalars(select(sdb.Visit).where(sdb.Visit.listing_id == obj.id)).first()
        assert visit is not None
        assert visit.visit_date.tzinfo == timezone.utc
        assert visit.visit_date.hour == 12


def test_run_enabled_sources_with_rss_source_creates_listings_and_updates_source_timestamps(tmp_path, monkeypatch):
    sdb, ingest, _ = setup_db(tmp_path, monkeypatch)
    with sdb.SessionLocal() as db:
        db.add(sdb.Source(name="rss1", kind="rss", endpoint="http://example.invalid/rss", enabled=True, category="fourgon"))
        db.commit()

    class Parsed:
        def __init__(self, entries):
            self.entries = entries

    monkeypatch.setattr(feedparser, "parse", lambda endpoint: Parsed([{"title": "Item 1", "link": "http://example.invalid/1", "summary": "Desc"}]))
    results = ingest.run_enabled_sources()
    assert len(results) == 1
    assert results[0]["source"] == "rss1"
    assert results[0]["créées"] == 1
    with sdb.SessionLocal() as db:
        src = db.scalar(select(sdb.Source).where(sdb.Source.name == "rss1"))
        assert src is not None
        assert src.last_run_at is not None
        assert src.last_run_at.tzinfo == timezone.utc
        listings = list(db.scalars(select(sdb.Listing).where(sdb.Listing.source == "rss1")))
        assert len(listings) == 1


def test_run_enabled_sources_handles_duplicate_rss_entries(tmp_path, monkeypatch):
    sdb, ingest, _ = setup_db(tmp_path, monkeypatch)
    with sdb.SessionLocal() as db:
        db.add(sdb.Source(name="rss2", kind="rss", endpoint="http://example.invalid/rss2", enabled=True, category="vehicule"))
        db.commit()

    class Parsed:
        def __init__(self, entries):
            self.entries = entries

    monkeypatch.setattr(feedparser, "parse", lambda endpoint: Parsed([{"title": "Same item", "link": "http://example.invalid/dup", "summary": "Desc"}]))
    first = ingest.run_enabled_sources()[0]
    assert first["créées"] == 1
    second = ingest.run_enabled_sources()[0]
    assert second["mises à jour"] == 1
    with sdb.SessionLocal() as db:
        listings = list(db.scalars(select(sdb.Listing).where(sdb.Listing.source == "rss2")))
        assert len(listings) == 1


def test_run_enabled_sources_network_error_records_source_result(tmp_path, monkeypatch):
    sdb, ingest, _ = setup_db(tmp_path, monkeypatch)
    with sdb.SessionLocal() as db:
        db.add(sdb.Source(name="rss3", kind="rss", endpoint="http://example.invalid/rss3", enabled=True, category="vehicule"))
        db.commit()

    def bad_parse(endpoint):
        raise requests.RequestException("network failure")

    monkeypatch.setattr(feedparser, "parse", bad_parse)
    results = ingest.run_enabled_sources()
    assert len(results) == 1
    assert "erreur" in results[0]
    assert "network failure" in results[0]["erreur"]
    with sdb.SessionLocal() as db:
        src = db.scalar(select(sdb.Source).where(sdb.Source.name == "rss3"))
        assert src.last_run_at is not None
        assert src.last_run_at.tzinfo == timezone.utc


def test_run_enabled_sources_skips_disabled_sources(tmp_path, monkeypatch):
    sdb, ingest, _ = setup_db(tmp_path, monkeypatch)
    with sdb.SessionLocal() as db:
        db.add(sdb.Source(name="rss4", kind="rss", endpoint="http://example.invalid/rss4", enabled=False, category="vehicule"))
        db.commit()

    monkeypatch.setattr(feedparser, "parse", lambda endpoint: (_ for _ in ()).throw(RuntimeError("should not be called")))
    results = ingest.run_enabled_sources()
    assert results == []
