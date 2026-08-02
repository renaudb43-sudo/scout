from __future__ import annotations
import hashlib, json, re
from datetime import datetime, timezone
from urllib.parse import urlparse
import logging
import pandas as pd, requests
from bs4 import BeautifulSoup
from sqlalchemy import select
from .connectors import create_connector
from .db import SessionLocal, Listing, Source, PriceHistory, get_settings, utcnow
from .scoring import ScoreInput, score_listing

logger = logging.getLogger(__name__)

UA = {"User-Agent": "Mozilla/5.0 ScoutAcquisition/1.0"}

def make_external_id(source: str, url: str, title: str) -> str:
    return hashlib.sha256(f"{source}|{url}|{title}".encode("utf-8", "ignore")).hexdigest()

def _num(v, integer=False):
    try:
        if isinstance(v, str): v = v.replace("€", "").replace(" ", "").replace(",", ".")
        return int(float(v or 0)) if integer else float(v or 0)
    except (TypeError, ValueError): return 0

def upsert_listing(data: dict) -> tuple[Listing, bool]:
    settings = get_settings()
    source = str(data.get("source") or "manual")
    title = str(data.get("title") or "Sans titre").strip()
    url = str(data.get("url") or "").strip()
    external_id = str(data.get("external_id") or make_external_id(source, url, title))
    with SessionLocal() as db:
        obj = db.scalar(select(Listing).where(Listing.external_id == external_id))
        created = obj is None
        obj = obj or Listing(external_id=external_id, source=source, title=title, url=url)
        for key in ["category", "location", "description", "status", "make", "model", "engine_name", "fuel", "gearbox", "critair", "seller", "phone", "notes"]:
            if data.get(key) not in (None, ""): setattr(obj, key, str(data[key]))
        old_price = float(obj.price or 0)
        for key in ["price", "volume_m3", "total_estimated_cost", "market_value", "negotiation_ceiling"]:
            if key in data: setattr(obj, key, _num(data.get(key)))
        for key in ["mileage", "year", "payload_kg", "ptac_kg", "length_mm", "width_mm", "height_mm"]:
            if key in data: setattr(obj, key, _num(data.get(key), True))
        if not obj.total_estimated_cost and obj.price:
            extras = sum(float(settings.get(k, 0)) for k in ["estimated_transport", "estimated_repairs", "estimated_admin"])
            obj.total_estimated_cost = obj.price + extras
        # ensure defaults to avoid None values leaking into the scoring engine
        result = score_listing(ScoreInput(
            category=(obj.category or "vehicule"),
            price=float(obj.price or 0),
            mileage=int(obj.mileage or 0),
            year=int(obj.year or 0),
            volume_m3=float(obj.volume_m3 or 0),
            payload_kg=int(obj.payload_kg or 0),
            total_estimated_cost=float(obj.total_estimated_cost or 0),
            market_value=float(obj.market_value or 0),
            has_url=bool(obj.url),
            description_length=len(obj.description or ""),
            ptac_kg=int(obj.ptac_kg or 0),
            critair=obj.critair or "",
            length_mm=int(obj.length_mm or 0),
            width_mm=int(obj.width_mm or 0),
            height_mm=int(obj.height_mm or 0),
        ), settings)
        obj.score, obj.score_details, obj.recommendation = result.score, " • ".join(result.details), result.recommendation
        if not obj.negotiation_ceiling: obj.negotiation_ceiling = result.negotiation_ceiling
        obj.updated_at = utcnow()
        db.add(obj); db.flush()
        if obj.price and (created or abs(old_price-obj.price) > 0.01):
            db.add(PriceHistory(listing_id=obj.id, price=obj.price, note="création" if created else "mise à jour"))
        db.commit(); db.refresh(obj)
        logger.info(
            "Upsert listing",
            extra={"external_id": external_id, "created_listing": created, "price": obj.price},
        )
        return obj, created

def import_csv(file) -> dict:
    df = pd.read_csv(file)
    if not {"title", "url"}.issubset(df.columns): raise ValueError("Colonnes obligatoires : title et url")
    created = updated = 0
    for _, row in df.fillna("").iterrows():
        _, new = upsert_listing(row.to_dict()); created += int(new); updated += int(not new)
    result = {"créées": created, "mises à jour": updated, "total": len(df)}
    logger.info("Imported CSV", extra=result)
    return result

def extract_url(url: str, category="vehicule") -> dict:
    try:
        r = requests.get(url, headers=UA, timeout=20); r.raise_for_status()
    except requests.RequestException as exc:
        logger.exception("Network error while fetching url: %s", url)
        raise
    soup = BeautifulSoup(r.text, "html.parser")
    title = (soup.find("meta", property="og:title") or {}).get("content") or (soup.title.string if soup.title else url)
    desc = (soup.find("meta", property="og:description") or {}).get("content") or ""
    data = {"source": urlparse(url).netloc, "title": title.strip(), "url": url, "description": desc, "category": category}
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            obj = json.loads(script.string or "null")
            candidates = obj if isinstance(obj, list) else [obj]
            for c in candidates:
                if not isinstance(c, dict): continue
                offers = c.get("offers") or {}
                if isinstance(offers, list): offers = offers[0] if offers else {}
                if offers.get("price"): data["price"] = offers["price"]
                data["title"] = c.get("name") or data["title"]
                data["description"] = c.get("description") or data["description"]
        except json.JSONDecodeError:
            # malformed JSON-LD is common on pages; ignore safely and continue
            logger.debug("Ignored malformed JSON-LD on %s", url)
    text = soup.get_text(" ", strip=True)
    if "price" not in data:
        m = re.search(r"(\d[\d\s]{2,8})\s*€", text)
        if m: data["price"] = m.group(1)
    return data

def fetch_source(source: Source) -> dict:
    connector = create_connector(source)
    if connector is None:
        return {"source": source.name, "type": source.kind, "erreur": "type non pris en charge"}

    items = connector.fetch()
    created = updated = 0
    for item in items:
        _, new = upsert_listing(item)
        created += int(new)
        updated += int(not new)

    result = {
        "source": source.name,
        "type": source.kind,
        "créées": created,
        "mises à jour": updated,
        "entrées": len(items),
    }
    logger.info("Fetched source", extra=result)
    return result


def fetch_rss_source(source: Source) -> dict:
    return fetch_source(source)

def run_enabled_sources() -> list[dict]:
    with SessionLocal() as db: sources = list(db.scalars(select(Source).where(Source.enabled.is_(True))).all())
    results=[]
    for s in sources:
        try:
            result = fetch_source(s)
        except Exception as exc:
            logger.exception("Error while fetching source %s", s.name)
            result = {"source": s.name, "erreur": str(exc)}
        results.append(result)
        with SessionLocal() as db:
            obj = db.get(Source, s.id)
            obj.last_run_at = utcnow()
            obj.last_result = json.dumps(result, ensure_ascii=False)
            db.commit()
    return results
