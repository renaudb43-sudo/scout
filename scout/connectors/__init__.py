from __future__ import annotations
from typing import Any, Type

from .base import Connector, ConnectorConfig
from .leboncoin_email import LeboncoinEmailConnector
from .rss import RSSConnector


_CONNECTOR_REGISTRY: dict[str, Type[Connector]] = {
    "rss": RSSConnector,
    "leboncoin_email": LeboncoinEmailConnector,
}


def register_connector(kind: str, connector: Type[Connector]) -> None:
    _CONNECTOR_REGISTRY[kind] = connector


def create_connector(source: Any) -> Connector | None:
    kind = getattr(source, "kind", None)
    if kind is None and isinstance(source, dict):
        kind = source.get("kind")
    if kind is None:
        return None
    kind = str(kind).lower()
    connector_cls = _CONNECTOR_REGISTRY.get(kind)
    if connector_cls is None:
        return None

    name = getattr(source, "name", None) or (source.get("name") if isinstance(source, dict) else "")
    endpoint = getattr(source, "endpoint", None) or (source.get("endpoint") if isinstance(source, dict) else "")
    enabled = getattr(source, "enabled", True) if not isinstance(source, dict) else source.get("enabled", True)
    category = getattr(source, "category", None) or (source.get("category") if isinstance(source, dict) else "vehicule")

    config = ConnectorConfig(name=str(name or ""), kind=kind, enabled=bool(enabled), endpoint=str(endpoint or ""), category=str(category or "vehicule"))
    return connector_cls(config)
