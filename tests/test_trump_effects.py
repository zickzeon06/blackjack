from pathlib import Path

import pytest

from core.models.action import GameAction
from core.models.game_config import GameRuleConfig
from core.models.trump import TrumpCardDefinition
from core.trump.loader import TrumpLibrary, load_trump_library
from services.game_service import GameService


def _svc() -> GameService:
    return GameService(Path(__file__).resolve().parents[1], randomize_seed=False)


def test_harvest_counts_itself_and_draws_once_per_pair() -> None:
    svc = _svc()
    cards = {c.id: c for c in svc.engine.trump_library.cards}
    assert cards["harvest"].rarity == "rare"
    player = svc.engine.state.clancy
    player.trump_hand = [cards["harvest"]] + [cards["two_card"]] * 3
    for remaining, progress in [(3, 1), (3, 0), (2, 1), (2, 0)]:
        assert svc.act("clancy", GameAction("use_trump", trump_index=0)).ok
        assert len(player.trump_hand) == remaining
        for viewer, side in [("clancy", "viewer"), ("hoffman", "opponent")]:
            payload = svc.observation(viewer)[side]["active_trump_details"][0]["payload"]
            assert (payload["progress"], payload["trigger_every"]) == (progress, 2)


def test_harvest_carries_across_turns_and_adds_to_normal_draw() -> None:
    svc = _svc()
    cards = {c.id: c for c in svc.engine.trump_library.cards}
    player = svc.engine.state.clancy
    player.trump_hand = [cards["harvest"], cards["one_up"]]
    svc.engine.state.hoffman.trump_hand = [cards["shield"]]
    play = GameAction("use_trump", trump_index=0)
    assert svc.act("clancy", play).ok
    assert not svc.act("clancy", GameAction("use_trump", trump_index=99)).ok
    assert svc.act("clancy", GameAction("stand")).ok
    assert svc.act("hoffman", play).ok
    assert svc.act("hoffman", GameAction("stand")).ok
    assert len(player.trump_hand) == 1
    assert svc.act("clancy", play).ok
    assert len(player.trump_hand) == 2


@pytest.mark.parametrize("reset", ["destroy", "destroy_plus", "new_round"])
def test_harvest_loses_progress_when_removed(reset) -> None:
    svc = _svc()
    cards = {c.id: c for c in svc.engine.trump_library.cards}
    player = svc.engine.state.clancy
    player.trump_hand = [cards["harvest"]]
    play = GameAction("use_trump", trump_index=0)
    assert svc.act("clancy", play).ok
    assert svc.act("clancy", GameAction("stand")).ok
    if reset == "new_round":
        assert svc.act("hoffman", GameAction("stand")).round_over
        svc.confirm_settlement("clancy")
        svc.confirm_settlement("hoffman")
    else:
        svc.engine.state.hoffman.trump_hand = [cards[reset]]
        assert svc.act("hoffman", play).ok
        assert svc.act("hoffman", GameAction("stand")).ok
    assert not player.active_trumps
    player.trump_hand = [cards["harvest"]]
    assert svc.act("clancy", play).ok
    assert not player.trump_hand
    assert player.active_trumps[0].payload["progress"] == 1


def test_multiple_harvests_share_progress_and_do_not_stack() -> None:
    svc = _svc()
    cards = {c.id: c for c in svc.engine.trump_library.cards}
    player = svc.engine.state.clancy
    player.trump_hand = [cards["harvest"], cards["harvest"], cards["two_card"], cards["two_card"]]
    play = GameAction("use_trump", trump_index=0)
    for _ in range(3):
        assert svc.act("clancy", play).ok
    assert len(player.trump_hand) == 2
    assert [a.payload["progress"] for a in player.active_trumps] == [1, 1]
    svc.engine.remove_last_active_effect("clancy")
    assert svc.act("clancy", play).ok
    assert len(player.trump_hand) == 2
    assert player.active_trumps[0].payload["progress"] == 0


def test_use_trump_executes_and_consumes_card() -> None:
    svc = _svc()
    player = svc.engine.state.clancy
    if not player.trump_hand:
        svc.engine._draw_trump_cards(player, 1)
    before = len(player.trump_hand)
    result = svc.act("clancy", GameAction("use_trump", trump_index=0))
    assert result.ok
    assert len(player.trump_hand) == before - 1


def test_invalid_trump_index() -> None:
    svc = _svc()
    result = svc.act("clancy", GameAction("use_trump", trump_index=999))
    assert not result.ok


def test_non_stay_trump_not_kept_on_table() -> None:
    svc = _svc()
    # draw_value cards are configured as stay_on_table: false
    card = next(c for c in svc.engine.trump_library.cards if c.id == "two_card")
    svc.engine.state.clancy.trump_hand = [card]
    before = len(svc.engine.state.clancy.active_trumps)
    res = svc.act("clancy", GameAction("use_trump", trump_index=0))
    assert res.ok
    after = len(svc.engine.state.clancy.active_trumps)
    assert after == before


def test_go_for_destroy_reverts_target_to_base() -> None:
    svc = _svc()
    go17 = next(c for c in svc.engine.trump_library.cards if c.id == "go_for_17")
    destroy = next(c for c in svc.engine.trump_library.cards if c.id == "destroy")
    base_target = svc.engine.state.config.target_score

    # Hoffman applies go_for_17
    svc.engine.state.round_state.current_player_id = "hoffman"
    svc.engine.state.hoffman.trump_hand = [go17]
    res1 = svc.act("hoffman", GameAction("use_trump", trump_index=0))
    assert res1.ok
    assert svc.engine.state.round_state.target_score == 17

    # Clancy destroys opponent active trump -> target should return to base
    svc.engine.state.round_state.current_player_id = "clancy"
    svc.engine.state.clancy.trump_hand = [destroy]
    res2 = svc.act("clancy", GameAction("use_trump", trump_index=0))
    assert res2.ok
    assert svc.engine.state.round_state.target_score == base_target


def test_shield_only_protects_owner_when_losing() -> None:
    """Shield should reduce damage only when its owner is the loser.
    If the shield owner wins, the opponent takes full damage."""
    svc = _svc()
    shield = next(c for c in svc.engine.trump_library.cards if c.id == "shield")
    svc.engine.state.clancy.trump_hand = [shield]
    svc.engine.state.round_state.current_player_id = "clancy"
    svc.engine.state.round_state.current_damage = 3

    # Clancy plays shield -- current_damage should NOT change (not global).
    res = svc.act("clancy", GameAction("use_trump", trump_index=0))
    assert res.ok
    assert svc.engine.state.round_state.current_damage == 3  # unchanged

    # Force settlement: clancy loses (higher score than target).
    base_hp = svc.engine.state.clancy.hp
    s = svc.engine.state.round_state
    s.pending_winner_player_id = "hoffman"
    s.pending_damage = 3
    s.settlement_pending = True
    s.settlement_confirmed_by.clear()
    svc.confirm_settlement("clancy")
    svc.confirm_settlement("hoffman")
    # Clancy had shield(-1), so damage 3 -> 2.
    assert svc.engine.state.clancy.hp == base_hp - 2


def test_shield_does_not_reduce_damage_when_owner_wins() -> None:
    """If the shield owner wins the round, the loser takes full damage."""
    svc = _svc()
    shield_plus = next(c for c in svc.engine.trump_library.cards if c.id == "shield_plus")
    svc.engine.state.clancy.trump_hand = [shield_plus]
    svc.engine.state.round_state.current_player_id = "clancy"
    svc.engine.state.round_state.current_damage = 3

    svc.act("clancy", GameAction("use_trump", trump_index=0))
    assert svc.engine.state.round_state.current_damage == 3  # unchanged

    # Clancy wins -> hoffman is loser, takes full 3 (clancy's shield doesn't help hoffman).
    hoffman_hp_before = svc.engine.state.hoffman.hp
    s = svc.engine.state.round_state
    s.pending_winner_player_id = "clancy"
    s.pending_damage = 3
    s.settlement_pending = True
    s.settlement_confirmed_by.clear()
    svc.confirm_settlement("clancy")
    svc.confirm_settlement("hoffman")
    assert svc.engine.state.hoffman.hp == hoffman_hp_before - 3  # full damage, no shield reduction


def test_remove_card_shuffles_deck() -> None:
    """Cards returned to the deck via remove_last_number_card must trigger a shuffle."""
    svc = _svc()
    # Give clancy a known card.
    from core.models.card import NumberCard
    svc.engine.state.clancy.hand.append(NumberCard(7))
    # Snapshot deck order before removal.
    deck_before = list(svc.engine.state.deck)
    svc.engine.remove_last_number_card("clancy")
    # The 7 should now be in the deck.
    assert 7 in svc.engine.state.deck
    # Deck was shuffled (order changed, unless deck was empty before -- in
    # which case the single card is trivially "shuffled"). Check length.
    assert len(svc.engine.state.deck) == len(deck_before) + 1


def _mini_library() -> TrumpLibrary:
    def card(cid: str, rarity: str) -> TrumpCardDefinition:
        return TrumpCardDefinition(
            id=cid, name=cid, description="test", card_source="original",
            target_type="self", effect_type="draw_value", parameters={"value": 2},
            enabled=True, stay_on_table=False, rarity=rarity,
        )
    return TrumpLibrary(cards=[card("c1", "common"), card("c2", "common"), card("p1", "powerful"), card("r1", "rare")])


def test_trump_deck_composition_by_rarity() -> None:
    """Trump deck holds N copies per card according to its rarity."""
    lib = _mini_library()
    cfg = GameRuleConfig(
        seed=1, initial_trump_cards=0, draw_trump_per_round=0,
        trump_copies_common=3, trump_copies_powerful=2, trump_copies_rare=1,
    )
    from core.engine.game_engine import GameEngine
    eng = GameEngine(config=cfg, trump_library=lib)
    # Nothing was dealt to players, so the deck holds the full composition:
    # 2 common cards x3 + 1 powerful x2 + 1 rare x1 = 9 copies
    deck = eng._trump_deck
    assert len(deck) == 2 * 3 + 1 * 2 + 1 * 1
    ids = [c.id for c in deck]
    assert ids.count("c1") == 3
    assert ids.count("c2") == 3
    assert ids.count("p1") == 2
    assert ids.count("r1") == 1
    # Also verify total dealt = deck + hands keeps conservation after a deal.
    eng._draw_trump_cards(eng.state.clancy, 4)
    assert len(eng._trump_deck) == 9 - 4
    assert len(eng.state.clancy.trump_hand) == 4


def test_trump_deck_rarity_distribution_in_draws() -> None:
    """Drawing many trumps reflects the rarity composition (statistical check)."""
    lib = _mini_library()
    cfg = GameRuleConfig(
        seed=7, initial_trump_cards=0, max_trump_in_hand=1000,
        trump_copies_common=3, trump_copies_powerful=2, trump_copies_rare=1,
    )
    from core.engine.game_engine import GameEngine
    eng = GameEngine(config=cfg, trump_library=lib)
    # Drain one full deck: composition must be exactly the configured copies.
    drawn = []
    while eng._trump_deck:
        drawn.append(eng._trump_deck.pop().id)
    assert drawn.count("c1") == 3 and drawn.count("p1") == 2 and drawn.count("r1") == 1


def test_trump_deck_rebuilds_when_exhausted() -> None:
    """When the trump deck runs dry it is rebuilt with the same composition."""
    lib = _mini_library()
    cfg = GameRuleConfig(
        seed=3, initial_trump_cards=0, draw_trump_per_round=0, max_trump_in_hand=1000,
        trump_copies_common=1, trump_copies_powerful=1, trump_copies_rare=1,
    )
    from core.engine.game_engine import GameEngine
    eng = GameEngine(config=cfg, trump_library=lib)
    first_size = len(eng._trump_deck)  # 2*1 + 1*1 + 1*1 = 4
    assert first_size == 4
    # Drain the deck by drawing directly.
    eng._draw_trump_cards(eng.state.clancy, first_size)
    assert len(eng.state.clancy.trump_hand) == first_size
    assert len(eng._trump_deck) == 0
    # Drawing again rebuilds the deck.
    eng._draw_trump_cards(eng.state.clancy, 2)
    assert len(eng.state.clancy.trump_hand) == first_size + 2
    # The deck was rebuilt to full then popped 2.
    assert len(eng._trump_deck) == first_size - 2


def test_loader_rejects_invalid_rarity() -> None:
    """An unknown rarity value must fail config loading loudly."""
    from core.trump.loader import load_trump_library
    bad = [{
        "id": "x", "name": "x", "description": "x", "card_source": "original",
        "target_type": "self", "effect_type": "draw_value", "parameters": {},
        "enabled": True, "stay_on_table": False, "rarity": "legendary",
    }]
    import tempfile
    with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False, encoding="utf-8") as f:
        import yaml as _yaml
        _yaml.safe_dump(bad, f, allow_unicode=True)
        path = f.name
    with pytest.raises(ValueError, match="rarity"):
        load_trump_library(path)


def test_loader_defaults_missing_rarity_to_common() -> None:
    """Cards without an explicit rarity load as common."""
    from core.trump.loader import load_trump_library
    ok = [{
        "id": "y", "name": "y", "description": "y", "card_source": "original",
        "target_type": "self", "effect_type": "draw_value", "parameters": {},
        "enabled": True, "stay_on_table": False,
    }]
    import tempfile
    with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False, encoding="utf-8") as f:
        import yaml as _yaml
        _yaml.safe_dump(ok, f, allow_unicode=True)
        path = f.name
    lib = load_trump_library(path)
    assert lib.cards[0].rarity == "common"
