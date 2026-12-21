from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

import yaml

from core.models.trump import RARITY_LEVELS, RARITY_NAMES, TrumpCardDefinition


@dataclass(slots=True)
class TrumpLibrary:
    cards: list[TrumpCardDefinition]

    @property
    def enabled_cards(self) -> list[TrumpCardDefinition]:
        return [c for c in self.cards if c.enabled]

    def hash(self) -> str:
        stable = "|".join(
            f"{c.id}:{c.name}:{c.target_type}:{c.effect_type}:{sorted(c.parameters.items())}:{c.enabled}:{c.stay_on_table}:{c.rarity}"
            for c in sorted(self.cards, key=lambda x: x.id)
        )
        return sha256(stable.encode("utf-8")).hexdigest()[:16]


def load_trump_library(path: str | Path) -> TrumpLibrary:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("trump_cards config must be a list")

    cards: list[TrumpCardDefinition] = []
    for item in data:
        required = [
            "id",
            "name",
            "description",
            "card_source",
            "target_type",
            "effect_type",
            "parameters",
            "enabled",
            "stay_on_table",
        ]
        missing = [f for f in required if f not in item]
        if missing:
            raise ValueError(f"Invalid trump card config, missing fields: {missing}")
        # rarity is optional at load time (defaults to common) but an explicit
        # value must be one of the known levels.
        rarity = item.get("rarity", "common")
        if rarity not in RARITY_LEVELS:
            raise ValueError(
                f"Invalid rarity {rarity!r} for card {item['id']!r}: must be one of "
                f"{list(RARITY_LEVELS)} ({', '.join(f'{k}={v}' for k, v in RARITY_NAMES.items())})"
            )
        parameters = dict(item["parameters"] or {})
        if item["effect_type"] == "harvest":
            # Include the interval in the rules hash even for older card files.
            interval = parameters.setdefault("trigger_every", 2)
            if type(interval) is not int or interval < 1:
                raise ValueError("harvest trigger_every must be a positive integer")
        cards.append(
            TrumpCardDefinition(
                id=item["id"],
                name=item["name"],
                description=item["description"],
                card_source=item["card_source"],
                target_type=item["target_type"],
                effect_type=item["effect_type"],
                parameters=parameters,
                enabled=bool(item["enabled"]),
                stay_on_table=bool(item.get("stay_on_table", False)),
                rarity=rarity,
            )
        )
    return TrumpLibrary(cards=cards)
