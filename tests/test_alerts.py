import importlib
import os
import smtplib
from sqlalchemy import select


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
    return sdb, alerts


def test_send_email_alerts_disabled(tmp_path, monkeypatch):
    sdb, alerts = setup_db(tmp_path, monkeypatch)
    monkeypatch.setenv("SCOUT_EMAIL_ENABLED", "false")
    result = alerts.send_email_alerts()
    assert result == 0


def test_send_email_alerts_success(monkeypatch, tmp_path):
    sdb, alerts = setup_db(tmp_path, monkeypatch)
    monkeypatch.setenv("SCOUT_EMAIL_ENABLED", "true")
    monkeypatch.setenv("SCOUT_EMAIL_FROM", "from@example.invalid")
    monkeypatch.setenv("SCOUT_EMAIL_TO", "to@example.invalid")
    monkeypatch.setenv("SCOUT_SMTP_HOST", "smtp.example.invalid")
    monkeypatch.setenv("SCOUT_SMTP_PORT", "587")
    monkeypatch.setenv("SCOUT_SMTP_USER", "user")
    monkeypatch.setenv("SCOUT_SMTP_PASSWORD", "secret")
    with sdb.SessionLocal() as db:
        db.add(sdb.Listing(external_id="A", title="A", score=85, alerted=False, source="manual"))
        db.commit()

    class FakeSMTP:
        def __enter__(self):
            return self
        def __exit__(self, exc_type, exc, tb):
            return False
        def starttls(self):
            pass
        def login(self, user, password):
            assert user == "user"
            assert password == "secret"
        def send_message(self, msg):
            assert "Scout : 1 opportunité(s) prioritaire(s)" in msg["Subject"]

    monkeypatch.setattr(smtplib, "SMTP", lambda host, port: FakeSMTP())
    count = alerts.send_email_alerts()
    assert count == 1
    with sdb.SessionLocal() as db:
        obj = db.scalar(select(sdb.Listing).where(sdb.Listing.external_id == "A"))
        assert obj.alerted is True


def test_send_email_alerts_smtp_failure(monkeypatch, tmp_path):
    sdb, alerts = setup_db(tmp_path, monkeypatch)
    monkeypatch.setenv("SCOUT_EMAIL_ENABLED", "true")
    monkeypatch.setenv("SCOUT_EMAIL_FROM", "from@example.invalid")
    monkeypatch.setenv("SCOUT_EMAIL_TO", "to@example.invalid")
    monkeypatch.setenv("SCOUT_SMTP_HOST", "smtp.example.invalid")
    monkeypatch.setenv("SCOUT_SMTP_PORT", "587")
    monkeypatch.setenv("SCOUT_SMTP_USER", "user")
    monkeypatch.setenv("SCOUT_SMTP_PASSWORD", "secret")
    with sdb.SessionLocal() as db:
        db.add(sdb.Listing(external_id="A", title="A", score=85, alerted=False, source="manual"))
        db.commit()

    class FailingSMTP:
        def __enter__(self):
            return self
        def __exit__(self, exc_type, exc, tb):
            return False
        def starttls(self):
            pass
        def login(self, user, password):
            raise smtplib.SMTPException("login failed")

    monkeypatch.setattr(smtplib, "SMTP", lambda host, port: FailingSMTP())
    count = alerts.send_email_alerts()
    assert count == 0
    with sdb.SessionLocal() as db:
        obj = db.scalar(select(sdb.Listing).where(sdb.Listing.external_id == "A"))
        assert obj.alerted is False
