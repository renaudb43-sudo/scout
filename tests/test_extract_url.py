import requests
import importlib


def test_extract_url_parses_jsonld(monkeypatch):
    html = '''<html><head>
    <script type="application/ld+json">{"@context":"http://schema.org","@type":"Product","name":"Titre","offers":{"price":12345}}</script>
    <title>ignored</title>
    </head><body>'''

    class R:
        status_code = 200
        text = html
        def raise_for_status(self):
            return None

    monkeypatch.setattr(requests, "get", lambda url, headers=None, timeout=None: R())
    from scout.ingest import extract_url
    res = extract_url("http://example.invalid/item", category="fourgon")
    assert res["price"] == 12345 or int(res["price"]) == 12345
    assert "Titre" in res["title"]


def test_extract_url_ignores_malformed_jsonld_and_parses_text_price(monkeypatch):
    html = '<html><head><script type="application/ld+json">{ not json }</script></head><body>Prix: 9 999 €</body></html>'

    class R:
        status_code = 200
        text = html
        def raise_for_status(self):
            return None

    monkeypatch.setattr(requests, "get", lambda url, headers=None, timeout=None: R())
    from scout.ingest import extract_url
    res = extract_url("http://example.invalid/item2")
    assert "price" in res
    # allow either string or numeric
    assert any(ch.isdigit() for ch in str(res["price"]))


def test_extract_url_raises_on_network_error(monkeypatch):
    def bad_get(url, headers=None, timeout=None):
        raise requests.RequestException("fail")
    monkeypatch.setattr(requests, "get", bad_get)
    from scout.ingest import extract_url
    try:
        extract_url("http://example.invalid/item3")
        raised = False
    except requests.RequestException:
        raised = True
    assert raised
