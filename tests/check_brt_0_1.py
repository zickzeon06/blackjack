"""Check default-rule BRT decisions against the pre-release 100-match trace."""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ai.agents.brt import BRTPolicy  # noqa: E402
from core.engine.game_engine import GameEngine  # noqa: E402
from services.config_service import ConfigService  # noqa: E402

EXPECTED = "13d6126cc8769bf1d8b77879615c36a9696093040857e04bb4b7e85f9d164601"


def main():
    cfg = ConfigService(ROOT)
    rules, library = cfg.load_game_rules(), cfg.load_trumps()
    policy = BRTPolicy(rules)
    trace = []
    for seed in range(100):
        game = GameEngine(rules, library, seed=seed)
        state = game.state
        for _ in range(2000):
            seat = state.round_state.current_player_id
            action = policy.act_public(game.get_observation(seat))
            result = game.apply_action(seat, action)
            if not result.ok:
                raise RuntimeError(f"Illegal action at seed {seed}: {result.message}")
            if state.round_state.settlement_pending:
                for role in ("clancy", "hoffman"):
                    game.confirm_settlement(role)
            trace.append((seed, seat, action.action_type, action.trump_index, state.clancy.hp, state.hoffman.hp))
            if state.match_over:
                break
        else:
            raise RuntimeError(f"Match exceeded action limit at seed {seed}")

    digest = hashlib.sha256(json.dumps(trace).encode("ascii")).hexdigest()
    print(f"100 matches, {len(trace)} actions, SHA-256 {digest}")
    if len(trace) != 9547 or digest != EXPECTED:
        raise SystemExit("Trace differs from v0.1. Check Python version, rules, cards and policy.")


if __name__ == "__main__":
    main()
