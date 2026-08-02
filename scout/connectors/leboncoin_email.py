from __future__ import annotations
import re
import shutil
from email import policy
from email.parser import BytesParser
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .base import Connector, ConnectorConfig

URL_REGEX = re.compile(r"https?://[^\s\"'<>]+", re.IGNORECASE)
PRICE_REGEX = re.compile(r"(\d{1,3}(?:[ \u00A0]\d{3})*)(?:\s*€|\s*euros?)", re.IGNORECASE)
LOCATION_REGEX = re.compile(r"(?:lieu|localisation|localité|ville)\s*[:\-]\s*([^\n\r]+)", re.IGNORECASE)
ID_PATH_REGEX = re.compile(r"/(\d+)(?:[/?#.]|$)")
TAG_REGEX = re.compile(r"<[^>]+>")


class LeboncoinEmailConnector(Connector):
    def __init__(self, config: ConnectorConfig) -> None:
        super().__init__(config)

    def validate(self) -> None:
        if not self.endpoint:
            raise ValueError(f"Leboncoin email connector '{self.name}' requires an endpoint directory")
        inbox = Path(self.endpoint)
        if not inbox.exists() or not inbox.is_dir():
            raise ValueError(f"Leboncoin email endpoint must be an existing directory: {self.endpoint}")

    def fetch(self) -> list[dict[str, Any]]:
        self.validate()
        inbox = Path(self.endpoint)
        processed_dir = inbox / "processed"
        errors_dir = inbox / "errors"
        processed_dir.mkdir(parents=True, exist_ok=True)
        errors_dir.mkdir(parents=True, exist_ok=True)

        items: list[dict[str, Any]] = []
        for path in sorted(inbox.iterdir()):
            if not path.is_file() or path.suffix.lower() != ".eml":
                continue
            try:
                message = BytesParser(policy=policy.default).parsebytes(path.read_bytes())
            except Exception:
                self._move_file(path, errors_dir)
                continue

            text = self._extract_text(message)
            urls = self._extract_listing_urls(text)
            if not urls:
                self._move_file(path, errors_dir)
                continue

            title = self._extract_title(message) or "Annonce Leboncoin"
            price = self._extract_price(text)
            location = self._extract_location(text)
            date = self._extract_date(message)
            description = self._build_description(text)

            for url in urls:
                item: dict[str, Any] = {
                    "source": self.name,
                    "title": title,
                    "url": url,
                    "description": description,
                    "category": self.category,
                }
                if price is not None:
                    item["price"] = price
                if location:
                    item["location"] = location
                if date:
                    item["date"] = date
                items.append(item)

            self._move_file(path, processed_dir)

        return items

    def _move_file(self, path: Path, target_dir: Path) -> None:
        destination = target_dir / path.name
        if destination.exists():
            destination = target_dir / f"{path.stem}_{path.stat().st_mtime_ns}{path.suffix}"
        shutil.move(str(path), str(destination))

    def _extract_text(self, message) -> str:
        parts: list[str] = []
        if message.is_multipart():
            for part in message.walk():
                if part.get_content_maintype() == "multipart":
                    continue
                if part.get_content_disposition() == "attachment":
                    continue
                content_type = part.get_content_type()
                if content_type == "text/plain":
                    parts.append(str(part.get_content() or ""))
                elif content_type == "text/html":
                    parts.append(self._html_to_text(str(part.get_content() or "")))
        else:
            content_type = message.get_content_type()
            if content_type == "text/plain":
                parts.append(str(message.get_content() or ""))
            elif content_type == "text/html":
                parts.append(self._html_to_text(str(message.get_content() or "")))

        text = "\n".join(p.strip() for p in parts if p)
        if text:
            return text
        body = message.get_body(preferencelist=("plain", "html"))
        if body is not None:
            content = body.get_content() or ""
            return self._html_to_text(content) if body.get_content_type() == "text/html" else str(content)
        return self._html_to_text(message.as_string())

    def _html_to_text(self, html: str) -> str:
        return TAG_REGEX.sub(" ", html)

    def _extract_listing_urls(self, text: str) -> list[str]:
        urls: list[str] = []
        seen: set[str] = set()
        for match in URL_REGEX.finditer(text):
            url = match.group(0).rstrip(".,;:!?")
            if self._is_valid_listing_url(url) and url not in seen:
                seen.add(url)
                urls.append(url)
        return urls

    def _is_valid_listing_url(self, url: str) -> bool:
        parsed = urlparse(url)
        if not parsed.netloc.lower().endswith("leboncoin.fr"):
            return False
        return bool(ID_PATH_REGEX.search(parsed.path))

    def _extract_title(self, message) -> str | None:
        subject = message.get("subject")
        if subject:
            return subject.strip()
        return None

    def _extract_price(self, text: str) -> float | None:
        match = PRICE_REGEX.search(text)
        if not match:
            return None
        value = match.group(1).replace("\u00A0", " ").replace(" ", "")
        try:
            return float(value)
        except ValueError:
            return None

    def _extract_location(self, text: str) -> str | None:
        match = LOCATION_REGEX.search(text)
        if match:
            return match.group(1).strip()
        return None

    def _extract_date(self, message) -> str | None:
        date_header = message.get("date")
        if not date_header:
            return None
        try:
            parsed = parsedate_to_datetime(date_header)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=None)
            return parsed.isoformat()
        except Exception:
            return None

    def _build_description(self, text: str) -> str:
        return " | ".join(line.strip() for line in text.splitlines() if line.strip() and "@" not in line and "06" not in line and "07" not in line)[:1000]
