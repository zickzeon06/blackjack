from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field

from core.models.game_config import GameRuleConfig
from core.trump.loader import TrumpLibrary, load_trump_library


class HiddenCardConfig(BaseModel):
    show_probabilities: bool = True


class NetworkConfig(BaseModel):
    host: str = "0.0.0.0"
    port: int = 8765
    discovery_port: int = 11112
    heartbeat_seconds: int = Field(default=3, ge=1)
    timeout_seconds: int = Field(default=12, ge=1)


class ConfigService:
    """Load and persist project configuration files."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.config_dir = root / "configs"

    def _read_yaml(self, file_name: str) -> dict[str, Any]:
        path = self.config_dir / file_name
        return dict(yaml.safe_load(path.read_text(encoding="utf-8")) or {})

    def load_game_rules(self) -> GameRuleConfig:
        return GameRuleConfig(**self._read_yaml("game_rules.yaml"))

    def load_trumps(self) -> TrumpLibrary:
        return load_trump_library(self.config_dir / "trump_cards.yaml")

    def load_network(self) -> NetworkConfig:
        return NetworkConfig(**self._read_yaml("network.yaml"))

    def load_hidden_card(self) -> HiddenCardConfig:
        data = self._read_yaml("hidden_card.yaml") if (self.config_dir / "hidden_card.yaml").exists() else {}
        return HiddenCardConfig(**data)

    def save_trump_cards(self, cards: list[dict[str, Any]]) -> None:
        path = self.config_dir / "trump_cards.yaml"
        path.write_text(yaml.safe_dump(cards, allow_unicode=True, sort_keys=False), encoding="utf-8")

    def save_game_rules(self, payload: dict[str, Any]) -> None:
        path = self.config_dir / "game_rules.yaml"
        path.write_text(yaml.safe_dump(payload, allow_unicode=True, sort_keys=False), encoding="utf-8")
