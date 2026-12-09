from __future__ import annotations

from pathlib import Path
from dataclasses import asdict

from core import __version__
from core.engine.game_engine import ActionResult, GameEngine
from core.models.action import GameAction
from services.config_service import ConfigService
from services.replay_service import ReplayService
from ai.inference.hidden_card_belief import RuleHiddenBelief


class GameService:
    """Application service coordinating game engine and persistence."""

    def __init__(self, project_root: Path, randomize_seed: bool = True, seed: int | None = None,
                 *, track_hidden: bool = False) -> None:
        self.project_root = project_root
        self.config_service = ConfigService(project_root)
        self.replay_service = ReplayService(project_root / "data" / "replays")
        config = self.config_service.load_game_rules()
        if seed is None and randomize_seed and config.randomize_first_seed:
            import random

            seed = random.SystemRandom().randint(1, 2**31 - 1)
        trumps = self.config_service.load_trumps()
        self.engine = GameEngine(config=config, trump_library=trumps, seed=seed)
        self.hidden_trackers = {pid: RuleHiddenBelief() for pid in ("clancy", "hoffman")} if track_hidden else {}
        self.hidden_beliefs = {}
        self._observe_hidden()

    def _observe_hidden(self) -> None:
        for pid, tracker in self.hidden_trackers.items():
            self.hidden_beliefs[pid] = tracker.update(self.observation(pid))

    def observation(self, viewer_id: str) -> dict:
        return self.engine.get_observation(viewer_id)

    def act(self, player_id: str, action: GameAction) -> ActionResult:
        result = self.engine.apply_action(player_id, action)
        if result.ok:
            self._observe_hidden()
        return result

    def confirm_settlement(self, player_id: str) -> bool:
        result = self.engine.confirm_settlement(player_id)
        self._observe_hidden()
        return result

    def save_current_replay(self, *, ai_opponent: str | None = None) -> Path:
        payload = {
            "app_version": __version__,
            "ai_opponent": ai_opponent,
            "rule_version": self.engine.state.rule_version,
            "config": asdict(self.engine.state.config),
            "seed": self.engine.seed,
            "logs": self.engine.state.round_logs,
            "final": {
                "clancy": {
                    "hp": self.engine.state.clancy.hp,
                    "wins": self.engine.state.clancy.wins,
                },
                "hoffman": {
                    "hp": self.engine.state.hoffman.hp,
                    "wins": self.engine.state.hoffman.wins,
                },
            },
        }
        return self.replay_service.save_replay(payload)
