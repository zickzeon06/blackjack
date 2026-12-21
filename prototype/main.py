from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from ai.agents.brt import BRTPolicy
from core import __version__
from core.models.action import GameAction
from network.client import ClientCallbacks, GameClient
from network.server import run_server
from services.game_service import GameService


def _parse_trump_index(cmd: str) -> int:
    parts = cmd.strip().split()
    if len(parts) >= 2 and parts[1].isdigit():
        return int(parts[1])
    return 0


def run_cli(project_root: Path) -> None:
    game = GameService(project_root)
    opponent = BRTPolicy(game.engine.config)
    print(f"=== 21 Trump {__version__} · BRT ===")
    while not game.engine.state.match_over:
        obs = game.observation("P1")
        rd = obs["round"]
        me = obs["viewer"]
        op = obs["opponent"]
        print(f"\nRound {rd['index']} opener={rd['opening_player']} current={rd['current_player']} damage={rd['damage']} target={rd['target']}")
        print(f"P1 (you): score={me['score']} hand={me['hand']} hidden={me['hidden_card']} trumps={me['trumps']}")
        print(f"P2: open={op['open_hand']} score_open={op['score_open']} trumps={op['trump_count']}")

        if rd["settlement_pending"]:
            scores = obs["settlement"]
            print(f"Settlement: {scores['P1']['score']} vs {scores['P2']['score']}")
            game.confirm_settlement("P1")
            game.confirm_settlement("P2")
            continue

        if rd["current_player"] == "P1":
            cmd = input("Action [h=hit,s=stand,t or t <idx>=use trump,q=quit]: ").strip().lower()
            if cmd == "q":
                break
            if cmd == "h":
                res = game.act("P1", GameAction("hit"))
            elif cmd == "s":
                res = game.act("P1", GameAction("stand"))
            elif cmd.startswith("t"):
                res = game.act("P1", GameAction("use_trump", trump_index=_parse_trump_index(cmd)))
            else:
                print("Invalid action")
                continue
            print(res.message)
        else:
            ai_obs = game.observation("P2")
            action = opponent.act_public(ai_obs)
            res = game.act("P2", action)
            print(f"P2: {res.message}")

    replay = game.save_current_replay(ai_opponent="BRT")
    print(f"Match ended, replay saved: {replay}")


async def run_client(uri: str) -> None:
    last_state: dict = {}

    def on_state(payload: dict) -> None:
        nonlocal last_state
        last_state = payload
        print(
            f"[state] seat={payload['viewer']['id']} round={payload['round']['index']} "
            f"opener={payload['round']['opening_player']} "
            f"current={payload['round']['current_player']} your_score={payload['viewer']['score']}"
        )

    def on_message(msg: str) -> None:
        print(msg)

    client = GameClient(uri, ClientCallbacks(on_state=on_state, on_message=on_message))
    await client.connect()

    while True:
        cmd = await asyncio.get_event_loop().run_in_executor(None, input, "[h/s/t or t <idx>/c=confirm/q]: ")
        cmd = cmd.strip().lower()
        if cmd == "q":
            await client.close()
            return
        avail = last_state.get("available_actions", {})
        if cmd == "c":
            await client.confirm_settlement()
        elif cmd == "h":
            if not avail.get("hit", False):
                print("[client] hit unavailable")
                continue
            await client.send_action(GameAction("hit"))
        elif cmd == "s":
            if not avail.get("stand", False):
                print("[client] stand unavailable")
                continue
            await client.send_action(GameAction("stand"))
        elif cmd.startswith("t"):
            idx = _parse_trump_index(cmd)
            if idx not in set(avail.get("usable_trumps", [])):
                print("[client] trump unavailable or blocked")
                continue
            await client.send_action(GameAction("use_trump", trump_index=idx))


def main() -> None:
    parser = argparse.ArgumentParser(description="21 Trump")
    parser.add_argument("--mode", choices=["gui", "cli", "server", "client"], default="gui")
    parser.add_argument("--uri", default="ws://127.0.0.1:11111", help="WebSocket address for client mode")
    parser.add_argument("--version", action="version", version=f"21 Trump {__version__}")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent

    if args.mode == "gui":
        from ui.pygame_app import run_gui
        run_gui(root)
    elif args.mode == "cli":
        run_cli(root)
    elif args.mode == "server":
        asyncio.run(run_server(root))
    elif args.mode == "client":
        asyncio.run(run_client(args.uri))


if __name__ == "__main__":
    main()
