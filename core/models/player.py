from __future__ import annotations

from dataclasses import dataclass, field

from core.models.card import NumberCard
from core.models.trump import ActiveTrumpEffect, TrumpCardDefinition


@dataclass(slots=True)
class PlayerState:
    """Runtime mutable player data."""

    player_id: str
    name: str
    hp: int
    wins: int = 0
    stood: bool = False
    hand: list[NumberCard] = field(default_factory=list)
    hidden_card: NumberCard | None = None
    trump_hand: list[TrumpCardDefinition] = field(default_factory=list)
    active_trumps: list[ActiveTrumpEffect] = field(default_factory=list)
    used_trumps: list[str] = field(default_factory=list)
    # Match history survives round resets. Discard identities are private.
    played_counts: dict[str, int] = field(default_factory=dict)
    discarded_counts: dict[str, int] = field(default_factory=dict)
    hidden_revision: int = 0

    @property
    def visible_score(self) -> int:
        return sum(c.value for c in self.hand)

    @property
    def total_score(self) -> int:
        hidden = self.hidden_card.value if self.hidden_card else 0
        return self.visible_score + hidden

    def clear_round_cards(self) -> None:
        self.hand.clear()
        self.hidden_card = None
        self.stood = False
        self.active_trumps.clear()
        self.used_trumps.clear()
