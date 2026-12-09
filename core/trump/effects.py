from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from core.models.trump import ActiveTrumpEffect, TrumpCardDefinition


@dataclass(slots=True)
class EffectContext:
    engine: "GameEngine"
    actor_id: str
    target_id: str | None
    card: TrumpCardDefinition


EffectHandler = Callable[[EffectContext], None]
_EFFECT_REGISTRY: dict[str, EffectHandler] = {}


def _keep_on_table(ctx: EffectContext, effect_type: str, payload: dict) -> None:
    if not ctx.card.stay_on_table:
        return
    ctx.engine.add_active_effect(ctx.actor_id, ctx.card.id, effect_type, payload)


def register_effect(effect_type: str) -> Callable[[EffectHandler], EffectHandler]:
    def decorator(func: EffectHandler) -> EffectHandler:
        _EFFECT_REGISTRY[effect_type] = func
        return func

    return decorator


def execute_effect(ctx: EffectContext) -> None:
    handler = _EFFECT_REGISTRY.get(ctx.card.effect_type)
    if handler is None:
        raise ValueError(f"Unknown effect_type: {ctx.card.effect_type}")
    handler(ctx)


@register_effect("one_up")
def effect_one_up(ctx: EffectContext) -> None:
    ctx.engine.modify_current_damage(1)
    ctx.engine.draw_trumps_to_player(ctx.actor_id, 1)
    _keep_on_table(ctx, "one_up", {"damage_delta": 1})


@register_effect("two_up")
def effect_two_up(ctx: EffectContext) -> None:
    ctx.engine.modify_current_damage(2)
    ctx.engine.draw_trumps_to_player(ctx.actor_id, 1)
    _keep_on_table(ctx, "two_up", {"damage_delta": 2})


@register_effect("two_up_plus")
def effect_two_up_plus(ctx: EffectContext) -> None:
    opponent_id = ctx.engine.state.get_opponent(ctx.actor_id).player_id
    ctx.engine.modify_current_damage(2)
    ctx.engine.remove_last_number_card(opponent_id)
    _keep_on_table(ctx, "two_up_plus", {"damage_delta": 2})


@register_effect("draw_value")
def effect_draw_value(ctx: EffectContext) -> None:
    value = int(ctx.card.parameters.get("value", 1))
    ctx.engine.draw_specific_card_if_exists(ctx.actor_id, value)


@register_effect("remove_opponent_last_card")
def effect_remove_opponent_last_card(ctx: EffectContext) -> None:
    opponent_id = ctx.engine.state.get_opponent(ctx.actor_id).player_id
    ctx.engine.remove_last_number_card(opponent_id)


@register_effect("return_self_last_card")
def effect_return_self_last_card(ctx: EffectContext) -> None:
    ctx.engine.remove_last_number_card(ctx.actor_id)


@register_effect("exchange_last_card")
def effect_exchange_last_card(ctx: EffectContext) -> None:
    opponent_id = ctx.engine.state.get_opponent(ctx.actor_id).player_id
    ctx.engine.exchange_last_number_cards(ctx.actor_id, opponent_id)


@register_effect("trump_switch")
def effect_trump_switch(ctx: EffectContext) -> None:
    ctx.engine.discard_trumps_from_hand(ctx.actor_id, 2)
    ctx.engine.draw_trumps_to_player(ctx.actor_id, 3)


@register_effect("trump_switch_plus")
def effect_trump_switch_plus(ctx: EffectContext) -> None:
    ctx.engine.discard_trumps_from_hand(ctx.actor_id, 1)
    ctx.engine.draw_trumps_to_player(ctx.actor_id, 4)


@register_effect("shield")
def effect_shield(ctx: EffectContext) -> None:
    # Shield does NOT modify global current_damage (it's not a double-edged
    # buff like one_up). Instead it stores a personal shield_delta that only
    # reduces damage when the shield's owner is the loser at settlement.
    _keep_on_table(ctx, "shield", {"shield_delta": -1})


@register_effect("shield_plus")
def effect_shield_plus(ctx: EffectContext) -> None:
    _keep_on_table(ctx, "shield_plus", {"shield_delta": -2})


@register_effect("destroy_last_active_trump")
def effect_destroy_last_active_trump(ctx: EffectContext) -> None:
    opponent_id = ctx.engine.state.get_opponent(ctx.actor_id).player_id
    ctx.engine.remove_last_active_effect(opponent_id)


@register_effect("destroy_all_active_trumps")
def effect_destroy_all_active_trumps(ctx: EffectContext) -> None:
    opponent_id = ctx.engine.state.get_opponent(ctx.actor_id).player_id
    ctx.engine.clear_active_effects(opponent_id)


@register_effect("perfect_draw_self")
def effect_perfect_draw_self(ctx: EffectContext) -> None:
    target = ctx.engine.state.round_state.target_score
    ctx.engine.draw_perfect_card(ctx.actor_id, target)


@register_effect("perfect_draw_enemy")
def effect_perfect_draw_enemy(ctx: EffectContext) -> None:
    target = ctx.engine.state.round_state.target_score
    opponent_id = ctx.engine.state.get_opponent(ctx.actor_id).player_id
    ctx.engine.draw_perfect_card(opponent_id, target)


@register_effect("perfect_draw_plus")
def effect_perfect_draw_plus(ctx: EffectContext) -> None:
    target = ctx.engine.state.round_state.target_score
    ctx.engine.draw_perfect_card(ctx.actor_id, target)
    ctx.engine.modify_current_damage(5)
    _keep_on_table(ctx, "perfect_draw_plus", {"damage_delta": 5})


@register_effect("ultimate_draw")
def effect_ultimate_draw(ctx: EffectContext) -> None:
    target = ctx.engine.state.round_state.target_score
    ctx.engine.draw_perfect_card(ctx.actor_id, target)
    ctx.engine.draw_trumps_to_player(ctx.actor_id, 2)


def _clear_go_for(ctx: EffectContext) -> None:
    ctx.engine.clear_go_for_effects()


@register_effect("go_for_17")
def effect_go_for_17(ctx: EffectContext) -> None:
    _clear_go_for(ctx)
    _keep_on_table(ctx, "go_for", {"target": 17})


@register_effect("go_for_24")
def effect_go_for_24(ctx: EffectContext) -> None:
    _clear_go_for(ctx)
    _keep_on_table(ctx, "go_for", {"target": 24})


@register_effect("go_for_27")
def effect_go_for_27(ctx: EffectContext) -> None:
    _clear_go_for(ctx)
    _keep_on_table(ctx, "go_for", {"target": 27})


@register_effect("harvest")
def effect_harvest(ctx: EffectContext) -> None:
    _keep_on_table(ctx, "harvest", {
        "trigger_every": ctx.card.parameters["trigger_every"],
        "progress": 0,
    })
