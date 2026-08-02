import importlib
from pathlib import Path
from email.message import EmailMessage
from sqlalchemy import select


def setup_db(tmp_path, monkeypatch):
    db_file = tmp_path / "test_scout.db"
    monkeypatch.setenv("SCOUT_DB_URL", f"sqlite:///{db_file.as_posix()}")
    import scout.db as sdb
    import scout.ingest as ingest
    import scout.connectors as connectors
    if hasattr(sdb, "engine"):
        try:
            sdb.engine.dispose()
        except Exception:
            pass
    importlib.reload(sdb)
    importlib.reload(ingest)
    importlib.reload(connectors)
    sdb.init_db()
    return sdb, ingest, connectors


def _write_eml(path: Path, subject: str, body: str) -> None:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = "alerts@leboncoin.fr"
    msg["To"] = "user@example.invalid"
    msg.set_content(body)
    path.write_bytes(msg.as_bytes())


def test_leboncoin_email_connector_valid_message(tmp_path, monkeypatch):
    sdb, ingest, connectors = setup_db(tmp_path, monkeypatch)
    inbox = tmp_path / "data" / "inbox" / "leboncoin"
    inbox.mkdir(parents=True)
    _write_eml(inbox / "msg1.eml", "Nouvelle annonce Leboncoin", "Voici une annonce: https://www.leboncoin.fr/voitures/1234567890.htm\nPrix: 12 000 €\nLocalisation: Paris")

    connector = connectors.LeboncoinEmailConnector(connectors.ConnectorConfig(name="leboncoin", kind="leboncoin_email", endpoint=str(inbox), category="vehicule"))
    items = connector.fetch()

    assert len(items) == 1
    assert items[0]["url"] == "https://www.leboncoin.fr/voitures/1234567890.htm"
    assert items[0]["price"] == 12000.0
    assert items[0]["location"] == "Paris"
    assert items[0]["source"] == "leboncoin"
    assert (inbox / "processed" / "msg1.eml").exists()


def test_leboncoin_email_connector_multiple_annonces(tmp_path, monkeypatch):
    sdb, ingest, connectors = setup_db(tmp_path, monkeypatch)
    inbox = tmp_path / "data" / "inbox" / "leboncoin"
    inbox.mkdir(parents=True)
    _write_eml(inbox / "msg2.eml", "Alertes Leboncoin", "Annonce 1: https://www.leboncoin.fr/voitures/1111111111.htm\nAnnonce 2: https://www.leboncoin.fr/voitures/2222222222.htm\nPrix: 8 000 €\nLocalisation: Lyon")

    connector = connectors.LeboncoinEmailConnector(connectors.ConnectorConfig(name="leboncoin", kind="leboncoin_email", endpoint=str(inbox), category="vehicule"))
    items = connector.fetch()

    assert len(items) == 2
    urls = {item["url"] for item in items}
    assert "https://www.leboncoin.fr/voitures/1111111111.htm" in urls
    assert "https://www.leboncoin.fr/voitures/2222222222.htm" in urls
    assert (inbox / "processed" / "msg2.eml").exists()


def test_leboncoin_email_connector_dedupes_links(tmp_path, monkeypatch):
    sdb, ingest, connectors = setup_db(tmp_path, monkeypatch)
    inbox = tmp_path / "data" / "inbox" / "leboncoin"
    inbox.mkdir(parents=True)
    _write_eml(inbox / "msg3.eml", "Doublons", "https://www.leboncoin.fr/voitures/3333333333.htm\nhttps://www.leboncoin.fr/voitures/3333333333.htm\nPrix: 10 000 €")

    connector = connectors.LeboncoinEmailConnector(connectors.ConnectorConfig(name="leboncoin", kind="leboncoin_email", endpoint=str(inbox), category="vehicule"))
    items = connector.fetch()

    assert len(items) == 1
    assert (inbox / "processed" / "msg3.eml").exists()


def test_leboncoin_email_connector_no_advertisement_moves_to_errors(tmp_path, monkeypatch):
    sdb, ingest, connectors = setup_db(tmp_path, monkeypatch)
    inbox = tmp_path / "data" / "inbox" / "leboncoin"
    inbox.mkdir(parents=True)
    _write_eml(inbox / "msg4.eml", "Notification", "Ceci est une notification sans annonce Leboncoin.")

    connector = connectors.LeboncoinEmailConnector(connectors.ConnectorConfig(name="leboncoin", kind="leboncoin_email", endpoint=str(inbox), category="vehicule"))
    items = connector.fetch()

    assert items == []
    assert (inbox / "errors" / "msg4.eml").exists()


def test_leboncoin_email_connector_invalid_link_is_ignored(tmp_path, monkeypatch):
    sdb, ingest, connectors = setup_db(tmp_path, monkeypatch)
    inbox = tmp_path / "data" / "inbox" / "leboncoin"
    inbox.mkdir(parents=True)
    _write_eml(inbox / "msg5.eml", "Annonce invalide", "https://www.leboncoin.fr/compte/monprofil\nPrix: 5 000 €")

    connector = connectors.LeboncoinEmailConnector(connectors.ConnectorConfig(name="leboncoin", kind="leboncoin_email", endpoint=str(inbox), category="vehicule"))
    items = connector.fetch()

    assert items == []
    assert (inbox / "errors" / "msg5.eml").exists()


def test_leboncoin_email_connector_does_not_store_personal_data(tmp_path, monkeypatch):
    sdb, ingest, connectors = setup_db(tmp_path, monkeypatch)
    inbox = tmp_path / "data" / "inbox" / "leboncoin"
    inbox.mkdir(parents=True)
    _write_eml(inbox / "msg6.eml", "Annonce Leboncoin", "https://www.leboncoin.fr/voitures/4444444444.htm\nPrix: 14 000 €\nLocalisation: Nantes\nContactez-moi sur 06 12 34 56 78 ou email@example.com")

    connector = connectors.LeboncoinEmailConnector(connectors.ConnectorConfig(name="leboncoin", kind="leboncoin_email", endpoint=str(inbox), category="vehicule"))
    items = connector.fetch()

    assert len(items) == 1
    assert "06" not in items[0].get("description", "")
    assert "@" not in items[0].get("description", "")
    assert (inbox / "processed" / "msg6.eml").exists()
