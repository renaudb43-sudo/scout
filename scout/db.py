from __future__ import annotations

import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from sqlalchemy import create_engine, String, Float, Integer, DateTime, Text, Boolean, inspect, text
from sqlalchemy.types import TypeDecorator
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


class UTCDateTime(TypeDecorator):
    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if isinstance(value, datetime):
            if value.tzinfo is None:
                value = value.replace(tzinfo=timezone.utc)
            else:
                value = value.astimezone(timezone.utc)
        return value

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        if isinstance(value, datetime):
            if value.tzinfo is None:
                return value.replace(tzinfo=timezone.utc)
            return value.astimezone(timezone.utc)
        return value


def utcnow() -> datetime:
    return datetime.now(timezone.utc)

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
BACKUP_DIR = DATA_DIR / "backups"
DATA_DIR.mkdir(exist_ok=True)
BACKUP_DIR.mkdir(exist_ok=True)
DB_PATH = DATA_DIR / "scout.db"
DB_URL = os.getenv("SCOUT_DB_URL", f"sqlite:///{DB_PATH.as_posix()}")
engine = create_engine(DB_URL, future=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

class Base(DeclarativeBase):
    pass

class Listing(Base):
    __tablename__ = "listings"
    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(120), default="manual")
    external_id: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(500))
    url: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(100), default="vehicule")
    location: Mapped[str] = mapped_column(String(255), default="")
    price: Mapped[float] = mapped_column(Float, default=0)
    mileage: Mapped[int] = mapped_column(Integer, default=0)
    year: Mapped[int] = mapped_column(Integer, default=0)
    volume_m3: Mapped[float] = mapped_column(Float, default=0)
    payload_kg: Mapped[int] = mapped_column(Integer, default=0)
    total_estimated_cost: Mapped[float] = mapped_column(Float, default=0)
    market_value: Mapped[float] = mapped_column(Float, default=0)
    description: Mapped[str] = mapped_column(Text, default="")
    score: Mapped[float] = mapped_column(Float, default=0)
    score_details: Mapped[str] = mapped_column(Text, default="")
    recommendation: Mapped[str] = mapped_column(String(100), default="à analyser")
    status: Mapped[str] = mapped_column(String(50), default="nouveau")
    favorite: Mapped[bool] = mapped_column(Boolean, default=False)
    alerted: Mapped[bool] = mapped_column(Boolean, default=False)
    make: Mapped[str] = mapped_column(String(100), default="")
    model: Mapped[str] = mapped_column(String(150), default="")
    engine_name: Mapped[str] = mapped_column(String(150), default="")
    fuel: Mapped[str] = mapped_column(String(50), default="")
    gearbox: Mapped[str] = mapped_column(String(50), default="")
    critair: Mapped[str] = mapped_column(String(30), default="")
    ptac_kg: Mapped[int] = mapped_column(Integer, default=0)
    length_mm: Mapped[int] = mapped_column(Integer, default=0)
    width_mm: Mapped[int] = mapped_column(Integer, default=0)
    height_mm: Mapped[int] = mapped_column(Integer, default=0)
    seller: Mapped[str] = mapped_column(String(200), default="")
    phone: Mapped[str] = mapped_column(String(80), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    negotiation_ceiling: Mapped[float] = mapped_column(Float, default=0)
    first_seen_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)

class PriceHistory(Base):
    __tablename__ = "price_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    listing_id: Mapped[int] = mapped_column(Integer, index=True)
    price: Mapped[float] = mapped_column(Float, default=0)
    recorded_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    note: Mapped[str] = mapped_column(String(255), default="")

class Visit(Base):
    __tablename__ = "visits"
    id: Mapped[int] = mapped_column(primary_key=True)
    listing_id: Mapped[int] = mapped_column(Integer, index=True)
    visit_date: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    mechanical_score: Mapped[int] = mapped_column(Integer, default=0)
    body_score: Mapped[int] = mapped_column(Integer, default=0)
    interior_score: Mapped[int] = mapped_column(Integer, default=0)
    corrosion: Mapped[str] = mapped_column(String(100), default="inconnue")
    documents_ok: Mapped[bool] = mapped_column(Boolean, default=False)
    test_drive_ok: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str] = mapped_column(Text, default="")
    estimated_repairs: Mapped[float] = mapped_column(Float, default=0)

class Source(Base):
    __tablename__ = "sources"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    kind: Mapped[str] = mapped_column(String(30), default="rss")
    endpoint: Mapped[str] = mapped_column(Text)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    category: Mapped[str] = mapped_column(String(100), default="vehicule")
    last_run_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    last_result: Mapped[str] = mapped_column(Text, default="")

class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(120), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")

DEFAULTS = {
    "budget_target_min": "5000", "budget_target_max": "15000", "budget_exceptional_max": "35000",
    "preferred_volume_min": "12", "preferred_volume_max": "17", "preferred_payload_min": "900",
    "max_mileage": "250000", "min_year": "2008", "alert_threshold": "80",
    "estimated_transport": "500", "estimated_repairs": "1500", "estimated_admin": "600",
    "estimated_basic_fitout": "12000",
}

MIGRATION_COLUMNS = {
    "make": "VARCHAR(100) DEFAULT ''", "model": "VARCHAR(150) DEFAULT ''", "engine_name": "VARCHAR(150) DEFAULT ''",
    "fuel": "VARCHAR(50) DEFAULT ''", "gearbox": "VARCHAR(50) DEFAULT ''", "critair": "VARCHAR(30) DEFAULT ''",
    "ptac_kg": "INTEGER DEFAULT 0", "length_mm": "INTEGER DEFAULT 0", "width_mm": "INTEGER DEFAULT 0",
    "height_mm": "INTEGER DEFAULT 0", "seller": "VARCHAR(200) DEFAULT ''", "phone": "VARCHAR(80) DEFAULT ''",
    "notes": "TEXT DEFAULT ''", "negotiation_ceiling": "FLOAT DEFAULT 0",
}

def _migrate() -> None:
    if not DB_PATH.exists(): return
    inspector = inspect(engine)
    if "listings" not in inspector.get_table_names(): return
    existing = {c["name"] for c in inspector.get_columns("listings")}
    with engine.begin() as conn:
        for name, sql_type in MIGRATION_COLUMNS.items():
            if name not in existing:
                conn.execute(text(f"ALTER TABLE listings ADD COLUMN {name} {sql_type}"))

def init_db() -> None:
    _migrate()
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        for key, value in DEFAULTS.items():
            if db.get(Setting, key) is None: db.add(Setting(key=key, value=value))
        db.commit()

def get_settings() -> dict[str, str]:
    with SessionLocal() as db: return {x.key: x.value for x in db.query(Setting).all()}

def save_settings(values: dict[str, object]) -> None:
    with SessionLocal() as db:
        for key, value in values.items():
            obj = db.get(Setting, key) or Setting(key=key); obj.value = str(value); db.add(obj)
        db.commit()

def backup_database() -> Path:
    if not DB_PATH.exists(): init_db()
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target = BACKUP_DIR / f"scout_{stamp}.db"
    shutil.copy2(DB_PATH, target)
    backups = sorted(BACKUP_DIR.glob("scout_*.db"), reverse=True)
    for old in backups[20:]: old.unlink(missing_ok=True)
    return target
