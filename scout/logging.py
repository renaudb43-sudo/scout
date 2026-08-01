from __future__ import annotations
import json
import logging
import os
from datetime import datetime
from logging.handlers import RotatingFileHandler


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.utcfromtimestamp(record.created).isoformat() + "Z",
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        # include extra keys passed via extra={}
        reserved = set(vars(logging.LogRecord("", "", "", 0, "", (), None)).keys())
        for k, v in record.__dict__.items():
            if k in reserved:
                continue
            try:
                json.dumps(v)
                payload[k] = v
            except Exception:
                payload[k] = str(v)
        return json.dumps(payload, ensure_ascii=False)


class HumanFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        created = datetime.utcfromtimestamp(record.created).strftime("%Y-%m-%d %H:%M:%S")
        return f"{created} [{record.levelname}] {record.name}: {record.getMessage()}"


def _get_level_from_env(default: str = "INFO") -> int:
    val = os.getenv("SCOUT_LOG_LEVEL", default).upper()
    return getattr(logging, val, logging.INFO)


def configure_logging() -> None:
    """Configure logging:

    - Console handler (human-readable)
    - Optional JSON console handler when `SCOUT_LOG_JSON` is 'true'
    - Rotating file handler writing to `SCOUT_LOG_FILE` with rotation
    - Level configurable with `SCOUT_LOG_LEVEL`
    """
    root = logging.getLogger()
    if root.handlers:
        return

    level = _get_level_from_env()
    root.setLevel(level)

    # console human handler
    ch = logging.StreamHandler()
    ch.setLevel(level)
    ch.setFormatter(HumanFormatter())
    root.addHandler(ch)

    # optional JSON console handler
    if os.getenv("SCOUT_LOG_JSON", "false").lower() == "true":
        jh = logging.StreamHandler()
        jh.setLevel(level)
        jh.setFormatter(JsonFormatter())
        root.addHandler(jh)

    # rotating file handler
    log_file = os.getenv("SCOUT_LOG_FILE", str((os.path.dirname(__file__) + os.sep + ".." + os.sep + "data" + os.sep + "scout.log")))
    # resolve relative paths
    log_file = os.path.abspath(os.path.expanduser(log_file))
    try:
        fh = RotatingFileHandler(log_file, maxBytes=int(os.getenv("SCOUT_LOG_MAX_BYTES", str(10 * 1024 * 1024))), backupCount=int(os.getenv("SCOUT_LOG_BACKUP_COUNT", "7")), encoding="utf-8")
        fh.setLevel(level)
        fh.setFormatter(JsonFormatter())
        root.addHandler(fh)
    except Exception:
        # if file handler cannot be created, log a warning to console only
        root.warning("Could not create file log handler at %s", log_file)

