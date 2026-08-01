import importlib
from sqlalchemy import select


def setup_db(tmp_path, monkeypatch):
    db_file = tmp_path / "test_scout.db"
    monkeypatch.setenv("SCOUT_DB_URL", f"sqlite:///{db_file.as_posix()}")
    import scout.db as sdb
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
