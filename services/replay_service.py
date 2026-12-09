from __future__ import annotations

from pathlib import Path
from typing import Any

import json
from datetime import datetime


class ReplayService:
    """Persist match replay logs in JSON format."""

    def __init__(self, replay_dir: Path) -> None:
        self.replay_dir = replay_dir
        self.replay_dir.mkdir(parents=True, exist_ok=True)

    def save_replay(self, payload: dict[str, Any], prefix: str = "match") -> Path:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = self.replay_dir / f"{prefix}_{ts}.json"
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return path
