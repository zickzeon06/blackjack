from copy import deepcopy
from dataclasses import replace
import random

import pytest

from ai.inference.hidden_card_belief import RuleHiddenBelief
from core.engine.game_engine import GameEngine
from core.models.action import GameAction
from core.models.game_config import GameRuleConfig
from services.game_service import GameService


def assert_one_set(engine):
    values = list(engine.state.deck)
    for p in (engine.state.clancy, engine.state.hoffman):
        values.extend(c.value for c in p.hand)
        if p.hidden_card:
            values.append(p.hidden_card.value)
    assert sorted(values) == list(range(1, 12))
    assert len(set(values)) == 11
    assert not hasattr(engine.state, "discard")


@pytest.mark.parametrize("decks", [0, 2, -1, 1.0, True])
def test_multiple_number_decks_cannot_be_configured(decks):
    with pytest.raises(ValueError, match="decks"):
        GameRuleConfig(decks=decks)


def test_separate_number_decks_cannot_be_configured():
    with pytest.raises(ValueError, match="shared_deck"):
        GameRuleConfig(shared_deck=False)


def test_engine_revalidates_mutated_config(temp_project):
    game = GameService(temp_project)
    config = replace(game.engine.config)
    config.decks = 2
    with pytest.raises(ValueError, match="decks"):
        GameEngine(config, game.engine.trump_library)


def test_each_round_resets_all_eleven_and_preserves_match_progress(temp_project):
    engine = GameService(temp_project, seed=23).engine
    engine.state.clancy.hp = 7
    engine.state.clancy.wins = 4
    for _ in range(30):
        assert_one_set(engine)
        assert len(engine.state.deck) == 7  # two hidden + two visible
        trumps_before = len(engine.state.clancy.trump_hand)
        for _ in range(3):
            engine.draw_card("clancy")
        index = engine.state.round_state.round_index
        engine.start_round()
        assert engine.state.round_state.round_index == index + 1
        assert len(engine.state.clancy.trump_hand) == min(
            engine.config.max_trump_in_hand, trumps_before + engine.config.draw_trump_per_round)
        assert (engine.state.clancy.hp, engine.state.clancy.wins) == (7, 4)
    assert_one_set(engine)


@pytest.mark.parametrize("draw", ["ordinary", "specific", "perfect"])
def test_empty_number_deck_never_refills_mid_round(temp_project, draw):
    engine = GameService(temp_project, seed=11).engine
    while engine.state.deck:
        engine.draw_card("clancy")
    hidden = engine.state.hoffman.hidden_card.value
    if draw == "ordinary":
        card = engine.draw_card("clancy")
    elif draw == "specific":
        card = engine.draw_specific_card_if_exists("clancy", hidden)
    else:
        card = engine.draw_perfect_card("clancy", 21)
    assert card is None
    assert not engine.get_available_actions("clancy")["hit"]
    assert_one_set(engine)


def test_return_shuffles_and_can_redraw_same_or_different(temp_project, monkeypatch):
    template = GameService(temp_project, seed=7).engine
    outcomes = set()
    for seed in range(100):
        engine = deepcopy(template)
        returned = engine.state.clancy.hand[-1].value
        remaining_before = set(engine.state.deck)
        engine.rng.seed(seed)
        calls = []
        shuffle = engine._shuffle_deck
        def spy():
            calls.append(True)
            shuffle()
        monkeypatch.setattr(engine, "_shuffle_deck", spy)
        assert engine.remove_last_number_card("clancy") == returned
        assert calls == [True]
        assert set(engine.state.deck) == remaining_before | {returned}
        picked = engine.draw_card("clancy").value
        outcomes.add(picked == returned)
        assert_one_set(engine)
    assert outcomes == {True, False}


def test_only_returned_card_in_deck_can_be_drawn_again(temp_project):
    engine = GameService(temp_project, seed=13).engine
    while engine.state.deck:
        engine.draw_card("clancy")
    value = engine.remove_last_number_card("clancy")
    assert engine.state.deck == [value]
    assert engine.draw_card("clancy").value == value
    assert_one_set(engine)


def test_returned_value_is_drawable_but_not_opponents_unchanged_hidden(temp_project):
    engine = GameService(temp_project, seed=7).engine
    belief = RuleHiddenBelief()
    belief.update(engine.get_observation("clancy"))
    value = engine.remove_last_number_card("clancy")
    assert value in engine.state.deck
    assert belief.update(engine.get_observation("clancy")).probabilities[value - 1] == 0
    assert engine.draw_specific_card_if_exists("clancy", value).value == value
    assert_one_set(engine)


def test_failed_specific_draw_of_unseen_value_identifies_hidden_each_round(temp_project):
    engine = GameService(temp_project, seed=1).engine
    for _ in range(20):
        for pid in ("clancy", "hoffman"):
            obs = engine.get_observation(pid)
            seen = set(obs["viewer"]["hand"] + obs["opponent"]["open_hand"] + [obs["viewer"]["hidden_card"]])
            for x in set(range(1, 12)) - seen:
                scenario = deepcopy(engine)
                result = scenario.draw_specific_card_if_exists(pid, x)
                assert (result is None) == (scenario.state.get_opponent(pid).hidden_card.value == x)
                assert_one_set(scenario)
        engine.start_round()


def test_hidden_replacement_returns_old_card_and_keeps_all_values(temp_project):
    template = GameService(temp_project, seed=17).engine
    outcomes = set()
    for seed in range(60):
        engine = deepcopy(template)
        old = engine.state.hoffman.hidden_card.value
        engine.rng.seed(seed)
        engine.replace_hidden_card("hoffman")
        new = engine.state.hoffman.hidden_card.value
        outcomes.add(new == old)
        assert new == old or old in engine.state.deck
        assert_one_set(engine)
    assert outcomes == {True, False}


def test_many_legal_matches_conserve_unique_cards_after_every_action(temp_project):
    game = GameService(temp_project, seed=29)
    rng = random.Random(19)
    for _ in range(700):
        engine = game.engine
        assert_one_set(engine)
        if engine.state.match_over:
            game = GameService(temp_project, seed=rng.randrange(100000))
            continue
        pid = engine.state.round_state.current_player_id
        available = engine.get_available_actions(pid)
        actions = [GameAction("stand")]
        if available["hit"]:
            actions.append(GameAction("hit"))
        actions.extend(GameAction("use_trump", trump_index=i) for i in available["usable_trumps"])
        assert game.act(pid, rng.choice(actions)).ok
        assert_one_set(engine)
        if engine.state.round_state.settlement_pending:
            game.confirm_settlement("clancy")
            assert_one_set(engine)
            game.confirm_settlement("hoffman")
            assert_one_set(engine)


def test_rule_version_marks_new_number_card_semantics(temp_project):
    game = GameService(temp_project)
    assert game.engine.state.rule_version != "2844d23aa776b57c"
    assert game.observation("clancy")["rules"]["number_card_rules"] == "single_shared_round_v1"
