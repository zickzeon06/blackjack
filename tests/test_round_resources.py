from core.models.action import GameAction
from services.game_service import GameService


def settle(engine, callback):
    for role in ('clancy', 'hoffman'):
        assert engine.apply_action(role, GameAction('stand')).ok
    assert not engine.confirm_settlement('clancy', before_deal=callback)
    assert engine.confirm_settlement('hoffman', before_deal=callback)


def test_boundary_is_after_shields_before_deal_and_skips_terminal(temp_project):
    e = GameService(temp_project, seed=9).engine
    e.add_active_effect('hoffman', 'shield', 'shield', {'shield_delta': -1})
    e.state.round_state.winner_player_id = 'clancy'
    e.state.round_state.current_damage = 3
    before = e.resource_view('hoffman')
    seen = []

    def collect(game):
        seen.append(game.resource_view('hoffman'))

    settle(e, collect)
    assert seen == [dict(before, hp=before['hp']-2)]
    assert e.resource_view('hoffman')['round'] == 2
    assert e.trumps_drawn > before['drawn']
    e.state.hoffman.hp = 1
    e.state.round_state.winner_player_id = 'clancy'
    settle(e, collect)
    assert e.state.match_over and len(seen) == 1


def test_view_history_survives_round_and_hides_opponent_discards(temp_project):
    e = GameService(temp_project, seed=6).engine
    card = e.state.clancy.trump_hand[0]
    assert e.apply_action('clancy', GameAction('use_trump', trump_index=0)).ok
    e.discard_trumps_from_hand('hoffman', 1)
    settle(e, lambda _: None)
    obs = e.get_observation('clancy')
    assert not obs['viewer']['used_trumps']
    assert obs['resources']['played'] == {card.id: 1}
    assert obs['resources']['discarded'] == {}
    assert 'hand' not in obs['opponent']
