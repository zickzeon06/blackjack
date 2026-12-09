from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

ActionType = Literal["hit", "stand", "use_trump", "noop"]


@dataclass(slots=True)
class GameAction:
    """One action command from human/AI/network player."""

    action_type: ActionType
    trump_index: int | None = None
    target_player_id: str | None = None
    metadata: dict[str, str | int | float | bool] | None = None
