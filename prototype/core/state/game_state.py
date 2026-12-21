from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from core.models.game_config import GameRuleConfig
from core.models.player import PlayerState


@dataclass(slots=True)
class RoundState:
    """Round state and flow markers."""

    round_index: int = 0
    current_player_id: str = "P1"
    current_damage: int = 1
    target_score: int = 21
    settlement_ready: bool = False
    settlement_pending: bool = False
    settlement_confirmed_by: set[str] = field(default_factory=set)
    pending_winner_player_id: str | None = None
    pending_damage: int = 0
    last_action_was_stand: bool = False
    last_actor_id: str | None = None
    winner_player_id: str | None = None

    @property
    def opening_player_id(self) -> str:
        """Seats persist for the match. Only the opening move alternates."""
        return "P1" if self.round_index % 2 else "P2"


@dataclass(slots=True)
class GameState:
    """Complete runtime state for one match."""

    config: GameRuleConfig
    p1: PlayerState
    p2: PlayerState
    round_state: RoundState = field(default_factory=RoundState)
    deck: list[int] = field(default_factory=list)
    round_logs: list[dict[str, Any]] = field(default_factory=list)
    match_over: bool = False
    rule_version: str = ""
    match_id: str = field(default_factory=lambda: uuid4().hex)

    def get_player(self, player_id: str) -> PlayerState:
        if player_id == "P1":
            return self.p1
        if player_id == "P2":
            return self.p2
        raise KeyError(player_id)

    def get_opponent(self, player_id: str) -> PlayerState:
        return self.p2 if player_id == "P1" else self.p1

    def as_public_view(self, viewer_id: str) -> dict[str, Any]:
        viewer = self.get_player(viewer_id)
        opponent = self.get_opponent(viewer_id)
        view = {
            "viewer": {
                "id": viewer.player_id,
                "name": viewer.name,
                "hp": viewer.hp,
                "wins": viewer.wins,
                "hand": [c.value for c in viewer.hand],
                "hidden_card": viewer.hidden_card.value if viewer.hidden_card else None,
                "trumps": [t.id for t in viewer.trump_hand],
                "active_trumps": [a.card_id for a in viewer.active_trumps],
                "active_trump_details": [{"card_id": a.card_id, "payload": dict(a.payload)} for a in viewer.active_trumps],
                "used_trumps": list(viewer.used_trumps),
                "stood": viewer.stood,
                "score": viewer.total_score,
            },
            "opponent": {
                "id": opponent.player_id,
                "name": opponent.name,
                "hp": opponent.hp,
                "wins": opponent.wins,
                "open_hand": [c.value for c in opponent.hand],
                "hidden_known": False,
                "has_hidden_card": opponent.hidden_card is not None,
                "hidden_revision": opponent.hidden_revision,
                "trump_count": len(opponent.trump_hand),
                "active_trumps": [a.card_id for a in opponent.active_trumps],
                "active_trump_details": [{"card_id": a.card_id, "payload": dict(a.payload)} for a in opponent.active_trumps],
                "used_trumps": list(opponent.used_trumps),
                "stood": opponent.stood,
                "score_open": opponent.visible_score,
            },
            "round": {
                "index": self.round_state.round_index,
                "opening_player": self.round_state.opening_player_id,
                "current_player": self.round_state.current_player_id,
                "last_action_was_stand": self.round_state.last_action_was_stand,
                "last_actor_id": self.round_state.last_actor_id,
                "damage": self.round_state.current_damage,
                "target": self.round_state.target_score,
                "winner": self.round_state.winner_player_id,
                "settlement_pending": self.round_state.settlement_pending,
                "settlement_confirmed_by": sorted(self.round_state.settlement_confirmed_by),
                "pending_winner": self.round_state.pending_winner_player_id,
                "pending_damage": self.round_state.pending_damage,
                "logs": [
                    {k: v for k, v in event.items() if not (event.get("type") == "replace_hidden" and k == "value")}
                    for event in self.round_logs[-10:]
                ],
            },
            "deck_remaining": len(self.deck),
            "match_over": self.match_over,
            "rule_version": self.rule_version,
            "match_id": self.match_id,
            "observation_sequence": len(self.round_logs),
            "rules": {
                "number_decks": 1,
                "number_card_rules": self.config.NUMBER_RULES_VERSION,
                "max_trump_in_hand": self.config.max_trump_in_hand,
            },
        }
        if opponent.hidden_card and (self.round_state.settlement_pending or self.match_over):
            view["opponent"]["hidden_known"] = True
            view["opponent"]["hidden_value"] = opponent.hidden_card.value
        if self.round_state.settlement_pending:
            view["settlement"] = {
                "P1": {
                    "cards": ([self.p1.hidden_card.value] if self.p1.hidden_card else [])
                    + [c.value for c in self.p1.hand],
                    "score": self.p1.total_score,
                },
                "P2": {
                    "cards": ([self.p2.hidden_card.value] if self.p2.hidden_card else [])
                    + [c.value for c in self.p2.hand],
                    "score": self.p2.total_score,
                },
            }
        return view
