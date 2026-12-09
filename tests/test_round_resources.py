from core.models.action import GameAction
from services.game_service import GameService


def settle(engine, callback):
    for _ in range(2):
        assert engine.apply_action(engine.state.round_state.current_player_id, GameAction('stand')).ok
    assert not engine.confirm_settlement('P1', before_deal=callback)
    assert engine.confirm_settlement('P2', before_deal=callback)


def test_boundary_is_after_shields_before_deal_and_skips_terminal(temp_project):
    e = GameService(temp_project, seed=9).engine
    e.add_active_effect('P2', 'shield', 'shield', {'shield_delta': -1})
    e.state.round_state.winner_player_id = 'P1'
    e.state.round_state.current_damage = 3
    before = e.resource_view('P2')
    seen = []

    def collect(game):
        seen.append(game.resource_view('P2'))

    settle(e, collect)
    assert seen == [dict(before, hp=before['hp']-2)]
    assert e.resource_view('P2')['round'] == 2
    assert e.trumps_drawn > before['drawn']
    e.state.p2.hp = 1
    e.state.round_state.winner_player_id = 'P1'
    settle(e, collect)
    assert e.state.match_over and len(seen) == 1


def test_view_history_survives_round_and_hides_opponent_discards(temp_project):
    e = GameService(temp_project, seed=6).engine
    card = e.state.p1.trump_hand[0]
    assert e.apply_action('P1', GameAction('use_trump', trump_index=0)).ok
    e.discard_trumps_from_hand('P2', 1)
    settle(e, lambda _: None)
    obs = e.get_observation('P1')
    assert not obs['viewer']['used_trumps']
    assert obs['resources']['played'] == {card.id: 1}
    assert obs['resources']['discarded'] == {}
    assert 'hand' not in obs['opponent']
