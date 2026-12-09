from dataclasses import asdict
import json

from core import __version__
from core.engine.game_engine import GameEngine
from core.models.action import GameAction
from core.models.game_config import GameRuleConfig
from services.game_service import GameService


def test_save_replay_serializes_config_and_actual_seed(temp_project) -> None:
    service = GameService(temp_project, seed=12345)
    service.act("clancy", GameAction("hit"))
    saved = service.save_current_replay()
    payload = json.loads(saved.read_text(encoding="utf-8"))
    assert payload["app_version"] == __version__
    assert payload["ai_opponent"] is None
    assert payload["config"] == asdict(service.engine.config)
    assert payload["seed"] == 12345
    assert payload["rule_version"] == service.engine.state.rule_version
    assert payload["logs"] == service.engine.state.round_logs
    assert payload["final"]["clancy"]["hp"] == service.engine.state.clancy.hp
    replayed = GameEngine(
        GameRuleConfig(**payload["config"]), service.engine.trump_library,
        seed=payload["seed"],
    )
    replayed.apply_action("clancy", GameAction("hit"))
    assert replayed.state.round_logs == payload["logs"]


def test_randomized_matches_keep_config_and_rule_version(temp_project, monkeypatch) -> None:
    monkeypatch.setattr("random.SystemRandom.randint", lambda *args: 9876)
    randomized = GameService(temp_project)
    fixed = GameService(temp_project, randomize_seed=False)
    assert randomized.engine.seed == 9876
    assert randomized.engine.config.seed == fixed.engine.config.seed
    assert randomized.engine.state.rule_version == fixed.engine.state.rule_version
