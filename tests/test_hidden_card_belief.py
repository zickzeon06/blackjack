from copy import deepcopy
from dataclasses import replace

import pytest

from ai.inference.hidden_card_belief import RuleHiddenBelief
from core.engine.game_engine import GameEngine
from core.models.action import GameAction
from services.game_service import GameService


def observation(copies=1):
    return {"match_id": "test", "rules": {"number_decks": copies},
            "viewer": {"id": "clancy", "hand": [2], "hidden_card": 1},
            "opponent": {"open_hand": [3], "has_hidden_card": True, "hidden_known": False, "hidden_revision": 1},
            "round": {"index": 1}}


def test_single_deck_excludes_only_visible_and_self_hidden():
    result = RuleHiddenBelief().update(observation())
    assert result.status == "estimated"
    assert result.probabilities[:3] == (0, 0, 0)
    assert result.probabilities[3:] == (0.125,) * 8


def test_returned_card_stays_excluded_and_repeated_stand_adds_no_evidence():
    tracker = RuleHiddenBelief()
    obs = observation()
    obs["viewer"]["hand"].append(4)
    before = tracker.update(obs)
    obs["viewer"]["hand"].remove(4)
    obs["viewer"]["stood"] = True
    for _ in range(10):
        assert tracker.update(obs) == before


def test_multi_deck_observation_is_rejected_as_unsupported():
    tracker = RuleHiddenBelief()
    obs = observation(copies=2)
    result = tracker.update(obs)
    assert result.status == "unavailable"
    assert not any(result.probabilities)


@pytest.mark.parametrize("change", ["match", "round", "revision"])
def test_epoch_resets_historical_exclusions(change):
    tracker = RuleHiddenBelief()
    obs = observation()
    obs["viewer"]["hand"].append(4)
    tracker.update(obs)
    obs["viewer"]["hand"].remove(4)
    if change == "match":
        obs["match_id"] = "next"
    elif change == "round":
        obs["round"]["index"] += 1
    else:
        obs["opponent"]["hidden_revision"] += 1
    assert tracker.update(obs).probabilities[3] == 0.125


def test_reveal_no_hidden_missing_metadata_and_inconsistent_counts():
    obs = observation()
    obs["opponent"].update(hidden_known=True, hidden_value=5)
    assert RuleHiddenBelief().update(obs).probabilities[4] == 1
    obs["opponent"]["has_hidden_card"] = False
    assert RuleHiddenBelief().update(obs).status == "no_hidden"
    obs = observation()
    del obs["rules"]
    assert RuleHiddenBelief().update(obs).status == "unavailable"
    obs = observation()
    obs["opponent"]["open_hand"] = [1]
    assert RuleHiddenBelief().update(obs).status == "unavailable"


def test_private_state_and_answers_cannot_affect_unknown_belief(temp_project):
    game = GameService(temp_project, seed=2)
    before = game.observation("clancy")
    game.engine.state.hoffman.hidden_card = replace(game.engine.state.hoffman.hidden_card, value=11)
    game.engine.state.hoffman.trump_hand.clear()
    game.engine.state.deck.reverse()
    after = game.observation("clancy")
    assert RuleHiddenBelief().update(before) == RuleHiddenBelief().update(after)
    poisoned = deepcopy(before)
    poisoned["opponent"]["hidden_value"] = 11  # not legitimately known
    poisoned["settlement"] = {"answer": 11}
    assert RuleHiddenBelief().update(before) == RuleHiddenBelief().update(poisoned)


def test_replace_hidden_does_not_leak_a_draw_and_invalidates_reveal(temp_project):
    engine = GameService(temp_project, seed=3).engine
    engine.reveal_hidden_card("clancy", "hoffman")
    assert engine.get_observation("clancy")["opponent"]["hidden_known"]
    offset = len(engine.state.round_logs)
    revision = engine.state.hoffman.hidden_revision
    hand = list(engine.state.hoffman.hand)
    engine.replace_hidden_card("hoffman")
    assert engine.state.hoffman.hand == hand
    assert engine.state.hoffman.hidden_revision == revision + 1
    assert not engine.get_observation("clancy")["opponent"]["hidden_known"]
    assert not any(e["type"] == "draw" for e in engine.state.round_logs[offset:])
    event = engine.get_observation("clancy")["round"]["logs"][-1]
    assert event["type"] == "replace_hidden" and "value" not in event
    assert "value" in engine.state.round_logs[-1]  # replay still has the truth


def test_settlement_and_final_hp_death_reveal_both_roles(temp_project):
    engine = GameService(temp_project, seed=4).engine
    for player in (engine.state.clancy, engine.state.hoffman):
        player.hp = 1
    if engine.state.clancy.total_score == engine.state.hoffman.total_score:
        engine.draw_card("hoffman")
    engine.apply_action("clancy", GameAction("stand"))
    engine.apply_action("hoffman", GameAction("stand"))
    for pid in ("clancy", "hoffman"):
        assert engine.get_observation(pid)["opponent"]["hidden_known"]
    engine.confirm_settlement("clancy")
    engine.confirm_settlement("hoffman")
    assert engine.state.match_over
    assert engine.get_observation("clancy")["opponent"]["hidden_known"]


def test_no_hidden_engine(temp_project):
    service = GameService(temp_project)
    engine = GameEngine(replace(service.engine.config, enable_hidden_card=False), service.engine.trump_library)
    assert RuleHiddenBelief().update(engine.get_observation("clancy")).status == "no_hidden"
