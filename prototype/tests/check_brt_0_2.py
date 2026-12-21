"""Check BRT against v0.1 with only the opening turn alternated and seats renamed."""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ai.agents.brt import BRTPolicy  # noqa: E402
from core.engine.game_engine import GameEngine  # noqa: E402
from services.config_service import ConfigService  # noqa: E402

EXPECTED = "ef85fd04f86d2df840e021952b7a066c32b3470962ef49acc13f0a929d09a10d"


def main():
    cfg = ConfigService(ROOT)
    rules, library = cfg.load_game_rules(), cfg.load_trumps()
    policy = BRTPolicy(rules)
    trace = []
    wins = {"P1": 0, "P2": 0}
    rounds = 0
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
                for role in ("P1", "P2"):
                    game.confirm_settlement(role)
            trace.append((seed, seat, action.action_type, action.trump_index, state.p1.hp, state.p2.hp))
            if state.match_over:
                wins["P1" if state.p1.hp > 0 else "P2"] += 1
                rounds += state.round_state.round_index
                break
        else:
            raise RuntimeError(f"Match exceeded action limit at seed {seed}")

    digest = hashlib.sha256(json.dumps(trace).encode("ascii")).hexdigest()
    print(f"100 matches, {rounds} rounds, {len(trace)} actions, wins {wins}, SHA-256 {digest}")
    if len(trace) != 9132 or digest != EXPECTED:
        raise SystemExit("Trace differs from v0.2. Check Python version, rules, cards and policy.")


if __name__ == "__main__":
    main()
