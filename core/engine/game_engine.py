from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Callable
import random
from typing import Any

from core.models.action import GameAction
from core.models.card import NumberCard
from core.models.game_config import GameRuleConfig
from core.models.player import PlayerState
from core.models.trump import ActiveTrumpEffect, TrumpCardDefinition
from core.state.game_state import GameState
from core.trump.effects import EffectContext, execute_effect
from core.trump.loader import TrumpLibrary


@dataclass(slots=True)
class ActionResult:
    ok: bool
    message: str
    round_over: bool = False
    match_over: bool = False


class GameEngine:
    """Pure core rules engine without UI/network dependencies."""

    def __init__(self, config: GameRuleConfig, trump_library: TrumpLibrary, seed: int | None = None) -> None:
        config.validate_number_rules()
        self.config = config
        self.trump_library = trump_library
        self.seed = config.seed if seed is None else seed
        self.rng = random.Random(self.seed)
        self.state = GameState(
            config=config,
            clancy=PlayerState("clancy", "克兰西", hp=config.starting_hp),
            hoffman=PlayerState("hoffman", "霍夫曼", hp=config.starting_hp),
        )
        self.state.rule_version = config.build_rule_version(trump_library.hash())
        self._reveal_overrides: dict[str, int] = {}
        self._active_seq = 0
        self._trump_deck: list[TrumpCardDefinition] = []
        self.trumps_drawn = 0
        self._hidden_evidence: dict[str, dict] = {}
        self._initialize_match()

    def _initialize_match(self) -> None:
        self.start_round(first_round=True)

    def _reset_deck(self) -> None:
        self.config.validate_number_rules()
        self.state.deck = list(range(1, 12))
        self.rng.shuffle(self.state.deck)

    def _reset_trump_deck(self) -> None:
        """Build the trump draw deck from card rarities and copy counts.

        Each enabled card contributes `config.trump_copies(rarity)` copies to
        the deck (e.g. common x3, powerful x2, rare x1). The deck is a
        match-level finite pool: drawing trumps pops from it; when exhausted
        it is rebuilt from the same composition so long matches with heavy
        trump cycling (换弹/丰收) never stall.
        """
        deck: list[TrumpCardDefinition] = []
        for card in self.trump_library.enabled_cards:
            copies = max(0, self.config.trump_copies(card.rarity))
            deck.extend([card] * copies)
        self.rng.shuffle(deck)
        self._trump_deck = deck

    def _shuffle_deck(self) -> None:
        self.rng.shuffle(self.state.deck)

    def _draw_value(self) -> int:
        if not self.state.deck:
            # With unique 1..11 cards, we must not rebuild a new shoe mid-round,
            # otherwise duplicate values can appear on table.
            raise RuntimeError("Number deck exhausted")
        return self.state.deck.pop()

    def draw_card(self, player_id: str) -> NumberCard | None:
        try:
            value = self._draw_value()
        except RuntimeError:
            self.log_event("draw_failed_no_card", actor=player_id)
            return None
        card = NumberCard(value)
        self.state.get_player(player_id).hand.append(card)
        self.log_event("draw", actor=player_id, value=card.value)
        return card

    def draw_specific_card_if_exists(self, player_id: str, value: int) -> NumberCard | None:
        if value not in self.state.deck:
            self.log_event("draw_specific_failed", actor=player_id, value=value)
            return None
        idx = self.state.deck.index(value)
        picked = self.state.deck.pop(idx)
        card = NumberCard(picked)
        self.state.get_player(player_id).hand.append(card)
        self.log_event("draw_specific", actor=player_id, value=card.value)
        return card

    def draw_perfect_card(self, player_id: str, target: int) -> NumberCard | None:
        if not self.state.deck:
            return None
        player = self.state.get_player(player_id)
        base = target - player.total_score
        scores = [base - x for x in self.state.deck]

        positive_idx = [i for i, v in enumerate(scores) if v >= 0]
        if positive_idx:
            draw_i = min(positive_idx, key=lambda i: scores[i])
        else:
            draw_i = max(range(len(scores)), key=lambda i: scores[i])

        value = self.state.deck.pop(draw_i)
        card = NumberCard(value)
        player.hand.append(card)
        self.log_event("draw_perfect", actor=player_id, value=value, target=target)
        return card

    def remove_last_number_card(self, player_id: str) -> int | None:
        player = self.state.get_player(player_id)
        if not player.hand:
            self.log_event("remove_last_card_failed", actor=player_id)
            return None
        removed = player.hand.pop().value
        self.state.deck.append(removed)
        self._shuffle_deck()
        self.log_event("remove_last_card", actor=player_id, value=removed)
        return removed

    def exchange_last_number_cards(self, player1_id: str, player2_id: str) -> bool:
        p1 = self.state.get_player(player1_id)
        p2 = self.state.get_player(player2_id)
        if not p1.hand or not p2.hand:
            self.log_event("exchange_failed", p1=player1_id, p2=player2_id)
            return False
        p1.hand[-1], p2.hand[-1] = p2.hand[-1], p1.hand[-1]
        self.log_event("exchange_last_card", p1=player1_id, p2=player2_id)
        return True

    def modify_current_damage(self, delta: int) -> None:
        new_damage = self.state.round_state.current_damage + delta
        if not self.config.allow_zero_damage:
            new_damage = max(1, new_damage)
        else:
            new_damage = max(0, new_damage)
        self.state.round_state.current_damage = new_damage
        self.log_event("modify_damage", delta=delta, damage=new_damage)

    def set_target_score(self, target: int) -> None:
        self.state.round_state.target_score = target
        self.log_event("set_target", target=target)

    def modify_target_score(self, delta: int) -> None:
        self.state.round_state.target_score += delta
        self.log_event("modify_target", delta=delta, target=self.state.round_state.target_score)

    def reveal_hidden_card(self, actor_id: str, target_id: str) -> None:
        target = self.state.get_player(target_id)
        if target.hidden_card:
            self._reveal_overrides[actor_id] = target.hidden_card.value
        self.log_event("reveal_hidden", actor=actor_id, target=target_id)

    def replace_hidden_card(self, player_id: str) -> None:
        player = self.state.get_player(player_id)
        if player.hidden_card:
            self.state.deck.append(player.hidden_card.value)
            player.hidden_card = None
            self._shuffle_deck()
        try:
            card = NumberCard(self._draw_value())
        except RuntimeError:
            self.log_event("replace_hidden_failed_no_card", actor=player_id)
            return
        player.hidden_card = card
        player.hidden_revision += 1
        self._reveal_overrides.pop(self.state.get_opponent(player_id).player_id, None)
        self.log_event("replace_hidden", actor=player_id, value=player.hidden_card.value)

    def _draw_trump_cards(self, player: PlayerState, count: int) -> None:
        if not self._trump_deck:
            self._reset_trump_deck()
        if not self._trump_deck:
            return  # no enabled cards at all
        while count > 0 and len(player.trump_hand) < self.config.max_trump_in_hand:
            if not self._trump_deck:
                self._reset_trump_deck()
            if not self._trump_deck:
                return
            player.trump_hand.append(self._trump_deck.pop())
            self.trumps_drawn += 1
            count -= 1

    def draw_trumps_to_player(self, player_id: str, count: int) -> None:
        player = self.state.get_player(player_id)
        before = len(player.trump_hand)
        self._draw_trump_cards(player, count)
        self.log_event("draw_trump", actor=player_id, count=max(0, len(player.trump_hand) - before))

    def discard_trumps_from_hand(self, player_id: str, count: int) -> int:
        player = self.state.get_player(player_id)
        discard_count = min(count, len(player.trump_hand))
        for _ in range(discard_count):
            cid = player.trump_hand.pop().id
            player.discarded_counts[cid] = player.discarded_counts.get(cid, 0) + 1
        self.log_event("discard_trump", actor=player_id, count=discard_count)
        return discard_count

    def add_active_effect(self, owner_id: str, card_id: str, effect_type: str, payload: dict[str, Any]) -> None:
        owner = self.state.get_player(owner_id)
        self._active_seq += 1
        merged_payload = dict(payload)
        merged_payload["__seq"] = self._active_seq
        owner.active_trumps.append(
            ActiveTrumpEffect(owner_id=owner_id, card_id=card_id, effect_type=effect_type, payload=merged_payload)
        )
        self.log_event("active_add", owner=owner_id, card_id=card_id, effect_type=effect_type)
        self.refresh_target_from_table()

    def remove_last_active_effect(self, player_id: str) -> ActiveTrumpEffect | None:
        player = self.state.get_player(player_id)
        if not player.active_trumps:
            self.log_event("active_remove_failed", owner=player_id)
            return None
        removed = player.active_trumps.pop()
        self.log_event("active_remove", owner=player_id, card_id=removed.card_id, effect_type=removed.effect_type)
        self.refresh_target_from_table()
        return removed

    def clear_active_effects(self, player_id: str) -> int:
        player = self.state.get_player(player_id)
        n = len(player.active_trumps)
        player.active_trumps.clear()
        self.log_event("active_clear", owner=player_id, count=n)
        self.refresh_target_from_table()
        return n

    def clear_go_for_effects(self) -> None:
        for pid in ("clancy", "hoffman"):
            player = self.state.get_player(pid)
            player.active_trumps = [a for a in player.active_trumps if a.effect_type != "go_for"]
        self.log_event("clear_go_for")
        self.refresh_target_from_table()

    def refresh_target_from_table(self) -> None:
        go_for_cards: list[tuple[int, int]] = []
        for pid in ("clancy", "hoffman"):
            for a in self.state.get_player(pid).active_trumps:
                if a.effect_type != "go_for":
                    continue
                target = int(a.payload.get("target", self.config.target_score))
                seq = int(a.payload.get("__seq", 0))
                go_for_cards.append((seq, target))
        if go_for_cards:
            go_for_cards.sort(key=lambda x: x[0])
            target = go_for_cards[-1][1]
        else:
            target = self.config.target_score
        self.state.round_state.target_score = target

    def has_active_effect(self, player_id: str, effect_type: str) -> bool:
        return any(a.effect_type == effect_type for a in self.state.get_player(player_id).active_trumps)

    def _advance_harvest(self, player: PlayerState) -> None:
        harvests = [a for a in player.active_trumps if a.effect_type == "harvest"]
        if not harvests:
            return
        # Copies share one counter. Keeping it on the cards clears it when
        # the last copy leaves play and preserves it in public search states.
        counter = harvests[0].payload
        progress = (counter["progress"] + 1) % counter["trigger_every"]
        for effect in harvests:
            effect.payload["progress"] = progress
        if progress == 0:
            self.draw_trumps_to_player(player.player_id, 1)

    def is_trump_blocked(self, actor_id: str) -> bool:
        opponent = self.state.get_opponent(actor_id)
        return any(a.payload.get("block_opponent_trump") for a in opponent.active_trumps)

    def start_round(self, first_round: bool = False) -> None:
        s = self.state.round_state
        s.round_index = s.round_index + 1 if not first_round else 1
        s.current_player_id = "clancy"
        s.current_damage = self.config.base_damage
        s.target_score = self.config.target_score
        s.settlement_ready = False
        s.settlement_pending = False
        s.settlement_confirmed_by.clear()
        s.pending_winner_player_id = None
        s.pending_damage = 0
        s.last_action_was_stand = False
        s.last_actor_id = None
        s.winner_player_id = None
        self._reveal_overrides.clear()

        # Every round starts with exactly the same eleven physical number
        # values. Clear BOTH players before re-dealing; there is no discard pile.
        for p in (self.state.clancy, self.state.hoffman):
            p.clear_round_cards()
            p.hidden_revision += 1
        self._reset_deck()
        if first_round:
            self._reset_trump_deck()
        for p in (self.state.clancy, self.state.hoffman):
            if self.config.enable_hidden_card:
                p.hidden_card = NumberCard(self._draw_value())
            self.draw_card(p.player_id)
            self._draw_trump_cards(p, self.config.initial_trump_cards if first_round else self.config.draw_trump_per_round)

        self.log_event("round_start", round=s.round_index, current=s.current_player_id)

    def log_event(self, event_type: str, **kwargs: Any) -> None:
        payload = {"type": event_type, **kwargs}
        self.state.round_logs.append(payload)
        # Capture knowledge at the time of the event, not from the future
        # position of returned cards. No opponent private value is read here.
        for pid in ("clancy", "hoffman"):
            me, op = self.state.get_player(pid), self.state.get_opponent(pid)
            epoch = (self.state.round_state.round_index, op.hidden_revision)
            evidence = self._hidden_evidence.get(pid)
            if evidence is None or evidence["epoch"] != epoch:
                evidence = {"epoch": epoch, "seen": set(), "deduced": set()}
                self._hidden_evidence[pid] = evidence
            visible = {c.value for c in me.hand + op.hand}
            if me.hidden_card:
                visible.add(me.hidden_card.value)
            evidence["seen"].update(visible)
            if event_type == "draw_specific_failed" and kwargs.get("value") not in visible:
                evidence["deduced"].add(kwargs["value"])

    def get_available_actions(self, player_id: str) -> dict[str, Any]:
        current = self.state.round_state.current_player_id == player_id
        if self.state.round_state.settlement_pending:
            return {"hit": False, "stand": False, "usable_trumps": []}
        if not current or self.state.match_over:
            return {"hit": False, "stand": False, "usable_trumps": []}
        p = self.state.get_player(player_id)
        can_hit = p.visible_score <= self.state.round_state.target_score and bool(self.state.deck)
        trumps = [] if self.is_trump_blocked(player_id) else list(range(len(p.trump_hand)))
        return {
            "hit": can_hit,
            "stand": True,
            "usable_trumps": trumps,
        }

    def apply_action(self, player_id: str, action: GameAction) -> ActionResult:
        if self.state.match_over:
            return ActionResult(False, "Match already over", match_over=True)
        if self.state.round_state.settlement_pending:
            return ActionResult(False, "Settlement pending confirmation")
        if self.state.round_state.current_player_id != player_id:
            return ActionResult(False, "Not your turn")

        player = self.state.get_player(player_id)

        if action.action_type == "use_trump":
            if self.is_trump_blocked(player_id):
                return ActionResult(False, "Trump is blocked by opponent effect")
            if action.trump_index is None or action.trump_index < 0 or action.trump_index >= len(player.trump_hand):
                return ActionResult(False, "Invalid trump index")
            card = player.trump_hand.pop(action.trump_index)
            player.used_trumps.append(card.id)
            player.played_counts[card.id] = player.played_counts.get(card.id, 0) + 1
            # Any trump play breaks the "both stand consecutively" settlement condition.
            self.state.round_state.last_action_was_stand = False
            self.state.round_state.last_actor_id = player_id
            ctx = EffectContext(
                engine=self,
                actor_id=player_id,
                target_id=action.target_player_id,
                card=card,
            )
            execute_effect(ctx)
            self._advance_harvest(player)

            self.log_event("use_trump", actor=player_id, card_id=card.id)
            return ActionResult(True, f"Trump used: {card.name}")

        if action.action_type == "hit":
            if player.visible_score > self.state.round_state.target_score:
                return ActionResult(False, "Hit unavailable: open cards already exceed target")
            card = self.draw_card(player_id)
            if card is None:
                return ActionResult(False, "Hit unavailable: no number cards left in deck")
            player.stood = False
            self.state.round_state.last_action_was_stand = False
            self.state.round_state.last_actor_id = player_id
            self._switch_turn()
            return ActionResult(True, "Hit")

        if action.action_type == "stand":
            player.stood = True
            if self.state.round_state.last_action_was_stand and self.state.round_state.last_actor_id != player_id:
                self.state.round_state.settlement_ready = True
                self.resolve_round()
                return ActionResult(True, "Stand and settlement pending confirmation", round_over=True, match_over=self.state.match_over)

            self.state.round_state.last_action_was_stand = True
            self.state.round_state.last_actor_id = player_id
            self.log_event("stand", actor=player_id)
            self._switch_turn()
            return ActionResult(True, "Stand")

        return ActionResult(False, f"Unsupported action: {action.action_type}")

    def _switch_turn(self) -> None:
        current = self.state.round_state.current_player_id
        self.state.round_state.current_player_id = "hoffman" if current == "clancy" else "clancy"

    def resolve_round(self, forced: bool = False) -> None:
        s = self.state.round_state
        p1 = self.state.clancy
        p2 = self.state.hoffman

        if s.winner_player_id is None:
            t = s.target_score
            score1, score2 = p1.total_score, p2.total_score
            bust1 = score1 > t
            bust2 = score2 > t

            # Rule set:
            # 1) Same score => draw.
            # 2) One bust, one not => non-bust wins.
            # 3) Both non-bust => closer to target wins.
            # 4) Both bust => closer to target wins.
            if score1 == score2:
                winner = None
            elif bust1 and not bust2:
                winner = p2.player_id
            elif bust2 and not bust1:
                winner = p1.player_id
            else:
                d1 = abs(t - score1)
                d2 = abs(t - score2)
                if d1 == d2:
                    winner = None
                else:
                    winner = p1.player_id if d1 < d2 else p2.player_id
            s.pending_winner_player_id = winner
        else:
            s.pending_winner_player_id = s.winner_player_id
        s.pending_damage = s.current_damage if s.pending_winner_player_id else 0
        s.settlement_pending = True
        s.settlement_confirmed_by.clear()
        self.log_event(
            "settlement_pending",
            winner=s.pending_winner_player_id,
            damage=s.pending_damage,
            forced=forced,
        )

    def confirm_settlement(self, player_id: str, *, before_deal: Callable[["GameEngine"], None] | None = None) -> bool:
        s = self.state.round_state
        if not s.settlement_pending:
            return False
        if player_id not in ("clancy", "hoffman"):
            return False
        s.settlement_confirmed_by.add(player_id)
        self.log_event("settlement_confirm", actor=player_id, confirmed=sorted(s.settlement_confirmed_by))
        if len(s.settlement_confirmed_by) < 2:
            return False

        winner_id = s.pending_winner_player_id
        s.winner_player_id = winner_id
        if winner_id:
            winner = self.state.get_player(winner_id)
            loser = self.state.get_opponent(winner_id)
            winner.wins += 1
            # Compute effective damage: shield trumps only protect their owner
            # (the loser), reducing the damage they take. They do NOT reduce
            # global current_damage, so if the shield owner wins the round the
            # opponent takes full damage -- shield is not a double-edged buff.
            effective_damage = s.pending_damage
            for a in loser.active_trumps:
                if "shield_delta" in a.payload:
                    effective_damage += int(a.payload["shield_delta"])
            effective_damage = max(0, effective_damage)
            loser.hp = max(0, loser.hp - effective_damage)
            self.log_event("round_result", winner=winner.player_id, damage=effective_damage, forced=False)
        else:
            self.log_event("round_result", winner=None, damage=0, forced=False)

        if self.state.clancy.hp <= 0 or self.state.hoffman.hp <= 0:
            self.state.match_over = True
            s.settlement_pending = False
            return True

        # HP and retained hands are final here. No new cards have been dealt.
        if before_deal is not None:
            before_deal(self)
        self.start_round(first_round=False)
        return True

    def resource_view(self, viewer_id: str) -> dict:
        """Match resources known to this seat, independent of the next deal."""
        me = self.state.get_player(viewer_id)
        op = self.state.get_opponent(viewer_id)
        return dict(role=viewer_id, round=self.state.round_state.round_index,
                    hp=me.hp, opponent_hp=op.hp, hand=[c.id for c in me.trump_hand],
                    opponent_count=len(op.trump_hand), played=dict(me.played_counts),
                    opponent_played=dict(op.played_counts), discarded=dict(me.discarded_counts),
                    drawn=self.trumps_drawn)

    def get_observation(self, viewer_id: str) -> dict[str, Any]:
        obs = self.state.as_public_view(viewer_id)
        obs["resources"] = self.resource_view(viewer_id)
        if viewer_id in self._reveal_overrides:
            obs["opponent"]["hidden_known"] = True
            obs["opponent"]["hidden_value"] = self._reveal_overrides[viewer_id]
        # Expose legal actions for UI/network clients to avoid sending invalid commands.
        obs["available_actions"] = self.get_available_actions(viewer_id)
        op = self.state.get_opponent(viewer_id)
        epoch = (self.state.round_state.round_index, op.hidden_revision)
        evidence = self._hidden_evidence.get(viewer_id, {})
        if evidence.get("epoch") == epoch:
            obs["hidden_evidence"] = {"round_index": epoch[0], "hidden_revision": epoch[1],
                                      "seen_values": sorted(evidence["seen"]),
                                      "deduced_values": sorted(evidence["deduced"])}
        return obs
