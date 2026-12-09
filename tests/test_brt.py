from copy import deepcopy

import pytest

from ai.agents.brt import BRTPolicy, project, rank, worlds
from services.config_service import ConfigService
from core.engine.game_engine import GameEngine
from core.models.action import GameAction
from core.models.card import NumberCard


@pytest.fixture
def game(temp_project):
    cfg = ConfigService(temp_project)
    return GameEngine(cfg.load_game_rules(), cfg.load_trumps(), seed=1)


def position(game, hidden, own, rival, cards, *, known=False, last=True, damage=1):
    obs = game.get_observation('clancy')
    obs['viewer'].update(hidden_card=hidden, hand=own, score=hidden + sum(own), trumps=cards)
    obs['opponent'].update(open_hand=rival[1:], hidden_known=known, trump_count=0)
    if known:
        obs['opponent']['hidden_value'] = rival[0]
    obs['round'].update(last_action_was_stand=last, damage=damage)
    obs['hidden_evidence'].update(seen_values=[hidden, *own, *rival[1:]], deduced_values=[])
    obs['available_actions'].update(usable_trumps=list(range(len(cards))))
    return obs


def test_wait_with_21_against_six_trumps(game):
    obs = position(game, 11, [10], [5, 4, 3], ['two_up', 'three_card'], last=False)
    obs['viewer']['hp'] = 9
    obs['opponent'].update(hp=7, trump_count=6)
    assert BRTPolicy(game.config).act_public(obs) == GameAction('stand')


def test_close_certain_match_win_but_account_for_shields(game):
    obs = position(game, 11, [10], [3, 4], ['destroy', 'trump_switch_plus'])
    obs['opponent']['hp'] = 1
    policy = BRTPolicy(game.config)
    assert policy.act_public(obs) == GameAction('stand')
    obs['opponent']['active_trump_details'] = [dict(card_id='shield', payload=dict(shield_delta=-1))]
    assert policy.act_public(obs) == GameAction('use_trump', trump_index=0)


def test_looks_past_first_number_and_replans(game):
    # Neither single draw can beat the revealed 20. Drawing 4 then 5 reaches 21.
    obs = position(game, 11, [1], [9, 8, 3], ['four_card', 'five_card'], known=True, damage=4)
    obs['opponent']['hp'] = 4
    policy = BRTPolicy(game.config)
    assert policy.act_public(obs) == GameAction('use_trump', trump_index=0)
    obs = position(game, 11, [1, 4], [9, 8, 3], ['five_card'], known=True, last=False, damage=4)
    obs['opponent']['hp'] = 4
    assert policy.act_public(obs) == GameAction('use_trump', trump_index=0)


def test_unseen_changes_cannot_change_choice(game):
    policy = BRTPolicy(game.config)
    view = game.get_observation('clancy')
    cached = deepcopy(view)
    before = policy.scores(view)
    assert view == cached
    other = game.state.hoffman
    truth = other.hidden_card.value
    other.hidden_card = NumberCard(game.state.deck.pop())
    game.state.deck.insert(0, truth)
    other.trump_hand.reverse()
    assert policy.scores(game.get_observation('clancy')) == before


def test_returned_card_is_drawable_but_never_hidden(game):
    obs = position(game, 11, [1], [9, 8, 3], [])
    obs['hidden_evidence']['seen_values'].append(5)
    assert all(total != 16 and 5 in deck for total, deck, _ in worlds(obs))
    obs['hidden_evidence']['deduced_values'] = [9]
    assert worlds(obs) == [(20, [2, 4, 5, 6, 7, 10], 1.0)]


@pytest.mark.parametrize(
    'cards',
    [
        ('return', 'perfect_draw'),
        ('remove', 'perfect_draw'),
        ('exchange', 'two_up_plus'),
        ('go_for_27', 'perfect_draw_plus'),
        ('love_your_enemy', 'exchange'),
        ('two_card', 'two_card'),
    ],
)
def test_projection_matches_engine(game, cards):
    defs = {c.id: c for c in game.trump_library.enabled_cards}
    me, op = game.state.clancy, game.state.hoffman
    me.trump_hand = [defs[c] for c in cards]
    expected = project(
        cards,
        me.total_score,
        op.total_score,
        [c.value for c in me.hand],
        [c.value for c in op.hand],
        game.state.deck,
        game.config.target_score,
    )
    for _ in cards:
        assert game.apply_action('clancy', GameAction('use_trump', trump_index=0)).ok
    assert expected == (me.total_score, op.total_score)


def test_double_bust_and_ties():
    assert rank(17, 17) > rank(1, 17) > rank(18, 17) > rank(22, 17)
