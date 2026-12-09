from pathlib import Path

from core.models.action import GameAction
from network.messages import Message
from network.protocol import decode_action, encode_action
from services.game_service import GameService


def test_message_serialize_roundtrip() -> None:
    msg = Message("hello", {"x": 1})
    raw = msg.to_json()
    parsed = Message.from_json(raw)
    assert parsed.type == "hello"
    assert parsed.payload["x"] == 1


def test_action_protocol_roundtrip() -> None:
    src = encode_action("clancy", GameAction("use_trump", trump_index=1))
    pid, action = decode_action(src)
    assert pid == "clancy"
    assert action.action_type == "use_trump"
    assert action.trump_index == 1


def test_settlement_observation_reveals_scores_for_lan() -> None:
    svc = GameService(Path(__file__).resolve().parents[1], randomize_seed=False)
    svc.act("clancy", GameAction("stand"))
    svc.act("hoffman", GameAction("stand"))
    obs = svc.observation("clancy")
    assert obs["round"]["settlement_pending"] is True
    assert "settlement" in obs
    assert isinstance(obs["settlement"]["clancy"]["cards"], list)
    assert isinstance(obs["settlement"]["hoffman"]["score"], int)


def test_double_confirm_advances_to_new_round() -> None:
    """Both players must confirm settlement before a new round starts."""
    svc = GameService(Path(__file__).resolve().parents[1], randomize_seed=False)
    svc.act("clancy", GameAction("stand"))
    svc.act("hoffman", GameAction("stand"))
    assert svc.engine.state.round_state.settlement_pending is True
    round_before = svc.engine.state.round_state.round_index

    # First confirm: should not advance (returns False).
    ok1 = svc.confirm_settlement("clancy")
    assert ok1 is False
    assert svc.engine.state.round_state.settlement_pending is True
    assert svc.engine.state.round_state.round_index == round_before

    # Second confirm: advances to new round (returns True).
    ok2 = svc.confirm_settlement("hoffman")
    assert ok2 is True
    assert svc.engine.state.round_state.settlement_pending is False
    assert svc.engine.state.round_state.round_index == round_before + 1
    # New round: clancy goes first, fresh cards dealt.
    assert svc.engine.state.round_state.current_player_id == "clancy"
    assert len(svc.engine.state.clancy.hand) > 0


def test_settlement_confirm_idempotent() -> None:
    """Confirming twice as the same player should not double-count."""
    svc = GameService(Path(__file__).resolve().parents[1], randomize_seed=False)
    svc.act("clancy", GameAction("stand"))
    svc.act("hoffman", GameAction("stand"))
    svc.confirm_settlement("clancy")
    svc.confirm_settlement("clancy")  # duplicate
    # Still only 1 confirmation recorded.
    assert len(svc.engine.state.round_state.settlement_confirmed_by) == 1
    assert svc.engine.state.round_state.settlement_pending is True
