from __future__ import annotations

from dataclasses import dataclass
from typing import Any
import json


@dataclass(slots=True)
class Message:
    type: str
    payload: dict[str, Any]

    def to_json(self) -> str:
        return json.dumps({"type": self.type, "payload": self.payload}, ensure_ascii=False)

    @staticmethod
    def from_json(raw: str) -> "Message":
        obj = json.loads(raw)
        if not isinstance(obj, dict) or not isinstance(obj.get("type"), str):
            raise ValueError("Message must contain a string type")
        if not isinstance(obj.get("payload", {}), dict):
            raise ValueError("Message payload must be an object")
        return Message(type=obj["type"], payload=dict(obj.get("payload") or {}))
