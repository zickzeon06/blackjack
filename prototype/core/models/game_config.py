from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from typing import ClassVar


@dataclass(slots=True)
class GameRuleConfig:
    """Configurable match rules for the game."""

    NUMBER_RULES_VERSION: ClassVar[str] = "single_shared_round_v1"

    seed: int = 42
    randomize_first_seed: bool = True
    starting_hp: int = 20
    base_damage: int = 1
    decks: int = 1
    target_score: int = 21
    bust_limit: int = 21
    draw_trump_per_round: int = 1
    initial_trump_cards: int = 2
    max_trump_in_hand: int = 6
    shared_deck: bool = True
    enable_hidden_card: bool = True
    enable_special_rules: bool = True
    damage_growth_mode: str = "linear"
    allow_zero_damage: bool = True
    sound_enabled: bool = True
    # Trump deck composition by rarity: how many copies of each card go into
    # the trump draw deck for one match.
    trump_copies_common: int = 3
    trump_copies_powerful: int = 2
    trump_copies_rare: int = 1

    def __post_init__(self) -> None:
        self.validate_number_rules()

    def validate_number_rules(self) -> None:
        if type(self.decks) is not int or self.decks != 1 or self.shared_deck is not True:
            raise ValueError("数字牌固定为双方共享的单副 1–11、不重复：decks 必须为 1，shared_deck 必须为 true")

    def trump_copies(self, rarity: str) -> int:
        if rarity == "rare":
            return self.trump_copies_rare
        if rarity == "powerful":
            return self.trump_copies_powerful
        return self.trump_copies_common

    def build_rule_version(self, trump_hash: str) -> str:
        raw = (
            f"{self.NUMBER_RULES_VERSION}:alternating_opener_v1:"
            f"{self.seed}:{self.randomize_first_seed}:{self.starting_hp}:{self.base_damage}:"
            f"{self.decks}:{self.target_score}:{self.bust_limit}:{self.draw_trump_per_round}:"
            f"{self.initial_trump_cards}:{self.max_trump_in_hand}:{self.shared_deck}:"
            f"{self.enable_hidden_card}:{self.enable_special_rules}:{self.damage_growth_mode}:"
            f"{self.allow_zero_damage}:{self.sound_enabled}:"
            f"{self.trump_copies_common}:{self.trump_copies_powerful}:{self.trump_copies_rare}:"
            f"{trump_hash}"
        )
        return sha256(raw.encode("utf-8")).hexdigest()[:16]
