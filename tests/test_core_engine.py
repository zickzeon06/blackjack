from pathlib import Path

from core.models.action import GameAction
from core.models.card import NumberCard
from services.game_service import GameService


def _svc() -> GameService:
    return GameService(Path(__file__).resolve().parents[1], randomize_seed=False)


def test_deck_logic_draw_reduces_size() -> None:
    svc = _svc()
    before = len(svc.engine.state.deck)
    svc.engine.draw_card("clancy")
    after = len(svc.engine.state.deck)
    assert after == before - 1


def test_bust_judgement() -> None:
    svc = _svc()
    p = svc.engine.state.clancy
    p.hand = [NumberCard(11), NumberCard(11)]
    p.hidden_card = None
    assert p.total_score > svc.engine.state.config.bust_limit


def test_turn_switch_after_hit() -> None:
    svc = _svc()
    current = svc.engine.state.round_state.current_player_id
    svc.act("clancy", GameAction("hit"))
    assert svc.engine.state.round_state.current_player_id != current


def test_settle_after_double_stand() -> None:
    svc = _svc()
    round_before = svc.engine.state.round_state.round_index
    svc.act("clancy", GameAction("stand"))
    result = svc.act("hoffman", GameAction("stand"))
    assert result.round_over is True
    obs = svc.observation("clancy")
    assert obs["round"]["settlement_pending"] is True
    assert obs["round"]["index"] == round_before


def test_trump_between_stands_prevents_settle() -> None:
    svc = _svc()
    svc.act("clancy", GameAction("stand"))
    if not svc.engine.state.hoffman.trump_hand:
        svc.engine.draw_trumps_to_player("hoffman", 1)
    trump_result = svc.act("hoffman", GameAction("use_trump", trump_index=0))
    assert trump_result.ok
    stand_result = svc.act("hoffman", GameAction("stand"))
    assert stand_result.round_over is False


def test_used_trumps_visible_in_public_observation() -> None:
    svc = _svc()
    harvest = next(c for c in svc.engine.trump_library.cards if c.id == "harvest")
    svc.engine.state.clancy.trump_hand = [harvest]
    svc.act("clancy", GameAction("use_trump", trump_index=0))
    obs = svc.observation("hoffman")
    assert isinstance(obs["opponent"]["used_trumps"], list)


def test_bust_does_not_auto_settle_and_hit_becomes_unavailable() -> None:
    svc = _svc()
    clancy = svc.engine.state.clancy
    # Force visible score > target with no hidden impact.
    clancy.hand = [NumberCard(11), NumberCard(11)]
    clancy.hidden_card = None
    svc.engine.state.round_state.current_player_id = "clancy"
    svc.engine.state.round_state.target_score = 21

    obs = svc.observation("clancy")
    assert obs["viewer"]["score"] > obs["round"]["target"]
    avail = svc.engine.get_available_actions("clancy")
    assert avail["hit"] is False

    bad_hit = svc.act("clancy", GameAction("hit"))
    assert not bad_hit.ok
    assert "Hit unavailable" in bad_hit.message


def test_settlement_requires_both_confirmations() -> None:
    svc = _svc()
    round_before = svc.engine.state.round_state.round_index
    hp_before = svc.engine.state.hoffman.hp
    svc.act("clancy", GameAction("stand"))
    svc.act("hoffman", GameAction("stand"))

    # One side confirms, still pending.
    assert svc.confirm_settlement("clancy") is False
    obs_mid = svc.observation("clancy")
    assert obs_mid["round"]["settlement_pending"] is True
    assert svc.engine.state.hoffman.hp == hp_before

    # Both confirmed -> settlement applied and next round begins (unless match over).
    done = svc.confirm_settlement("hoffman")
    assert done is True
    obs_after = svc.observation("clancy")
    assert obs_after["round"]["index"] == round_before + 1 or obs_after["match_over"]


def test_both_bust_closer_to_target_wins() -> None:
    svc = _svc()
    s = svc.engine.state.round_state
    s.target_score = 24
    s.current_player_id = "hoffman"
    svc.engine.state.clancy.hand = [NumberCard(9), NumberCard(1), NumberCard(3), NumberCard(5), NumberCard(4)]
    svc.engine.state.clancy.hidden_card = None  # total 22 (not bust for target=24)
    svc.engine.state.hoffman.hand = [NumberCard(4), NumberCard(6), NumberCard(6), NumberCard(1), NumberCard(2), NumberCard(11)]
    svc.engine.state.hoffman.hidden_card = None  # total 30 (bust)
    svc.engine.state.round_state.last_action_was_stand = True
    svc.engine.state.round_state.last_actor_id = "clancy"
    res = svc.act("hoffman", GameAction("stand"))
    assert res.ok and res.round_over
    obs = svc.observation("clancy")
    assert obs["round"]["pending_winner"] == "clancy"


def test_observation_exposes_available_actions_and_blocked_trumps() -> None:
    svc = _svc()
    # Force turn to Hoffman so availability is computed for him as current actor.
    svc.engine.state.round_state.current_player_id = "hoffman"
    # Simulate Clancy table effect that blocks opponent trump usage.
    svc.engine.add_active_effect(
        owner_id="clancy",
        card_id="trump_block",
        effect_type="lockdown",
        payload={"block_opponent_trump": True},
    )
    obs = svc.observation("hoffman")
    assert "available_actions" in obs
    assert obs["available_actions"]["stand"] is True
    assert obs["available_actions"]["usable_trumps"] == []


def test_unique_number_cards_no_mid_round_rebuild() -> None:
    svc = _svc()
    # Existing round has already dealt hidden+open for both players.
    c = svc.engine.state.clancy
    h = svc.engine.state.hoffman
    seen = []
    if c.hidden_card:
        seen.append(c.hidden_card.value)
    if h.hidden_card:
        seen.append(h.hidden_card.value)
    seen.extend(x.value for x in c.hand)
    seen.extend(x.value for x in h.hand)

    # Draw all remaining numbers from current shared deck.
    while True:
        card = svc.engine.draw_card("clancy")
        if card is None:
            break
        seen.append(card.value)

    # For decks=1, the full set must be exactly 1..11 with no duplicates.
    assert sorted(seen) == list(range(1, 12))
    assert len(seen) == len(set(seen)) == 11


def test_hit_unavailable_when_no_number_cards_left() -> None:
    svc = _svc()
    # Drain the only number deck; it must not be rebuilt during the round.
    svc.engine.state.deck.clear()
    svc.engine.state.round_state.current_player_id = "clancy"
    avail = svc.engine.get_available_actions("clancy")
    assert avail["hit"] is False
    res = svc.act("clancy", GameAction("hit"))
    assert not res.ok
    assert "no number cards left" in res.message.lower()
