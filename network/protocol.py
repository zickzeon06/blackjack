from __future__ import annotations

from core.models.action import GameAction
from network.messages import Message

PROTOCOL_VERSION = 2


def encode_action(player_id: str, action: GameAction) -> Message:
    return Message(
        type="action",
        payload={
            "player_id": player_id,
            "action_type": action.action_type,
            "trump_index": action.trump_index,
            "target_player_id": action.target_player_id,
            "metadata": action.metadata or {},
        },
    )


def decode_action(msg: Message) -> tuple[str, GameAction]:
    p = msg.payload
    if p.get("action_type") not in ("hit", "stand", "use_trump"):
        raise ValueError("Invalid action_type")
    index = p.get("trump_index")
    if p["action_type"] == "use_trump" and (type(index) is not int or index < 0):
        raise ValueError("Invalid trump_index")
    if p.get("target_player_id") not in (None, "clancy", "hoffman"):
        raise ValueError("Invalid target_player_id")
    return p.get("player_id", ""), GameAction(
        action_type=p["action_type"],
        trump_index=p.get("trump_index"),
        target_player_id=p.get("target_player_id"),
        metadata=p.get("metadata"),
    )
