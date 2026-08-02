from __future__ import annotations
from typing import Any
import feedparser
from .base import Connector, ConnectorConfig


class RSSConnector(Connector):
    def __init__(self, config: ConnectorConfig) -> None:
        super().__init__(config)

    def validate(self) -> None:
        if not self.endpoint:
            raise ValueError(f"RSS connector '{self.name}' requires an endpoint")

    def fetch(self) -> list[dict[str, Any]]:
        self.validate()
        parsed = feedparser.parse(self.endpoint)
        entries: list[dict[str, Any]] = []
        for entry in parsed.entries:
            entries.append({
                "source": self.name,
                "title": entry.get("title", "Sans titre"),
                "url": entry.get("link", ""),
                "description": entry.get("summary", ""),
                "category": self.category,
            })
        return entries
