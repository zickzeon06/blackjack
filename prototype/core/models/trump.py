from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class TrumpCardDefinition:
    """Static trump card definition loaded from config."""

    id: str
    name: str
    description: str
    card_source: str
    target_type: str
    effect_type: str
    parameters: dict[str, Any]
    enabled: bool = True
    stay_on_table: bool = False
    rarity: str = "common"  # common(普通) | powerful(强力) | rare(稀有)


RARITY_LEVELS = ("common", "powerful", "rare")
RARITY_NAMES = {"common": "普通", "powerful": "强力", "rare": "稀有"}


@dataclass(slots=True)
class ActiveTrumpEffect:
    """Persistent trump effect remaining on board."""

    owner_id: str
    card_id: str
    effect_type: str
    payload: dict[str, Any]
