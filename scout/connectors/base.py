from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass
class ConnectorConfig:
    name: str
    kind: str
    enabled: bool = True
    endpoint: str = ""
    category: str = "vehicule"


class Connector(ABC):
    def __init__(self, config: ConnectorConfig) -> None:
        self.config = config

    @property
    def name(self) -> str:
        return self.config.name

    @property
    def kind(self) -> str:
        return self.config.kind

    @property
    def enabled(self) -> bool:
        return self.config.enabled

    @property
    def endpoint(self) -> str:
        return self.config.endpoint

    @property
    def category(self) -> str:
        return self.config.category

    @abstractmethod
    def validate(self) -> None:
        raise NotImplementedError

    @abstractmethod
    def fetch(self) -> list[dict[str, Any]]:
        raise NotImplementedError
