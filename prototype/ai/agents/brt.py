"""BRT (Belief- and Risk-based Tactics) for 21 Trump."""

from ai.inference.hidden_card_belief import RuleHiddenBelief
from core.models.action import GameAction

NUMBERS = dict(two_card=2, three_card=3, four_card=4, five_card=5, six_card=6, seven_card=7)
TARGETS = dict(go_for_17=17, go_for_24=24, go_for_27=27)
CARD_COST_WEIGHT = 0.95
RISK_WEIGHT = 0.65

# Relative cost of giving up a card that could reverse a later round.
COST = {
    'exchange': 1.35,
    'return': 1.1,
    'perfect_draw': 1.1,
    'perfect_draw_plus': 1.3,
    'love_your_enemy': 1.2,
    'two_up_plus': 1.15,
    'destroy_plus': 1.1,
    'shield': 0.65,
    'shield_plus': 0.9,
    'trump_switch': 0.4,
    'harvest': 0.8,
}
DAMAGE = {'one_up': 1, 'two_up': 2, 'two_up_plus': 2, 'perfect_draw_plus': 5}
DRAW = {'one_up': 1, 'two_up': 1, 'ultimate_draw': 2, 'trump_switch': 3, 'trump_switch_plus': 4}
PERFECT = {'perfect_draw', 'perfect_draw_plus', 'ultimate_draw', 'love_your_enemy'}


def reserve(cid):
    return COST.get(cid, 0.45 if cid in NUMBERS else 0.85)


def protection(effects):
    return -sum(e['payload'].get('shield_delta', 0) for e in effects)


def worlds(obs):
    """Condition on hard evidence first. A previous stand is only a soft clue."""
    me, op, rd = obs['viewer'], obs['opponent'], obs['round']
    used = set(me['hand'] + op['open_hand'] + [me.get('hidden_card')])
    free = set(range(1, 12)) - used
    belief = RuleHiddenBelief().update(obs).probabilities
    possible = [(i + 1, p) for i, p in enumerate(belief) if p]
    if not op.get('has_hidden_card'):
        possible = [(0, 1.0)]
    elif not possible:
        possible = [(i, 1.0) for i in sorted(free)]
    result = []
    for hidden, p in possible:
        other = sum(op['open_hand']) + hidden
        gap = rd['target'] - other
        if rd['last_action_was_stand']:
            p *= 2.5 if 0 <= gap <= 1 else 1.5 if 2 <= gap <= 3 else 0.55
        result.append((other, sorted(free - {hidden}), p))
    total = sum(w for _, _, w in result)
    return [(b, deck, w / total) for b, deck, w in result]


SHIELD = {'shield': 1, 'shield_plus': 2}
DISCARD = {'trump_switch': 2, 'trump_switch_plus': 1}
# Redraw and destruction require special bookkeeping. Evaluate these as single
# moves and replan once their actual result is visible.
SINGLE = {*DISCARD, 'harvest', 'destroy', 'destroy_plus'}


def rank(score, target):
    return score if score <= target else -score


def project(cards, mine, rival, own, other, deck, target):
    """Play a fixed trump sequence. Returned numbers re-enter the shared deck."""
    own, other, deck = list(own), list(other), list(deck)
    for card in cards:
        target = TARGETS.get(card, target)
        if card in NUMBERS and NUMBERS[card] in deck:
            n = NUMBERS[card]
            deck.remove(n)
            own.append(n)
            mine += n
        elif card == 'return' and own:
            n = own.pop()
            deck.append(n)
            mine -= n
        elif card in ('remove', 'two_up_plus') and other:
            n = other.pop()
            deck.append(n)
            rival -= n
        elif card == 'exchange' and own and other:
            delta = other[-1] - own[-1]
            mine += delta
            rival -= delta
            own[-1], other[-1] = other[-1], own[-1]
        elif card in PERFECT and deck:
            enemy = card == 'love_your_enemy'
            gap = target - (rival if enemy else mine)
            n = max((n for n in deck if n <= gap), default=min(deck))
            deck.remove(n)
            if enemy:
                other.append(n)
                rival += n
            else:
                own.append(n)
                mine += n
    return mine, rival


def plans(valid, hand):
    """Compare fixed plans before seeing the hidden card. Only commit the first move."""
    yield 1, ('stand',)
    if valid['hit']:
        yield 0, ('hit',)
    seen = set()
    for i in valid['usable_trumps']:
        card = hand[i]
        # The slot can matter when discarding from the end of the hand.
        if card in seen and card not in DISCARD:
            continue
        seen.add(card)
        yield i + 2, (card,)
        if card not in SINGLE:
            for second in dict.fromkeys(hand[j] for j in valid['usable_trumps'] if j != i):
                if second not in SINGLE:
                    yield i + 2, (card, second)


class BRTPolicy:
    """Score public actions across plausible hidden cards, including the risk of a reply."""

    def __init__(self, config):
        self.base_target = config.target_score
        self.cap = config.max_trump_in_hand

    def resources(self, hand, index, cards, harvest):
        cost = sum(reserve(c) for c in cards)
        size = len(hand)
        if cards[0] in DISCARD:
            rest = hand[:index] + hand[index + 1 :]
            dropped = rest[-DISCARD[cards[0]] :]
            cost += sum(reserve(c) for c in dropped)
            size -= len(dropped)
        progress = harvest['progress'] if harvest else 0
        for card in cards:
            progress += 1
            extra = int(bool(harvest and progress % harvest['trigger_every'] == 0))
            drawn = min(self.cap - size + 1, DRAW.get(card, 0) + extra)
            size += drawn - 1
            cost -= 0.88 * drawn
        if cards[0] == 'harvest' and not harvest:
            cost -= min(2.0, 0.36 * (len(hand) - 1))
        return cost

    def scores(self, obs):
        me, op, rd = obs['viewer'], obs['opponent'], obs['round']
        hand = me['trumps']
        own, other = me['active_trump_details'], op['active_trump_details']
        scenarios = worlds(obs)
        hp, enemy = me['hp'], op['hp']
        guard = protection(own)
        last = rd['last_action_was_stand']
        if (
            last
            and rd['damage'] - protection(other) >= enemy
            and all(rank(me['score'], rd['target']) > rank(b, rd['target']) for b, _, _ in scenarios)
        ):
            return {1: float('inf')}
        certain_loss = (
            last
            and rd['damage'] - guard >= hp
            and all(rank(me['score'], rd['target']) < rank(b, rd['target']) for b, _, _ in scenarios)
        )
        harvest = next((e['payload'] for e in own if e['card_id'] == 'harvest'), None)
        replies = min(0.82, op['trump_count'] * 0.14)
        # A reversal costs more when protecting a lead. Even an empty hand can hit.
        danger = min(0.62, RISK_WEIGHT * (0.055 + 0.54 * replies) * (1 + 0.035 * (hp - enemy)))
        scores = {}
        for action, cards in plans(obs['available_actions'], hand):
            card = cards[0]
            close = card == 'stand' and last
            if close and certain_loss:
                scores[action] = float('-inf')
                continue
            kept = other[:-1] if card == 'destroy' else [] if card == 'destroy_plus' else other
            start = rd['target']
            if any(e['card_id'] in TARGETS for e in other[len(kept) :]):
                start = self.base_target
            target = start
            for c in cards:
                target = TARGETS.get(c, target)
            added = sum(DAMAGE.get(c, 0) for c in cards)
            damage = rd['damage'] + added
            take = max(0, damage - guard - sum(SHIELD.get(c, 0) for c in cards))
            deal = max(0, damage - protection(kept))
            win = min(deal, enemy) + (3 if deal >= enemy else 0)
            loss = min(take, hp) + (4 if take >= hp else 0)
            value = 0.0
            for b, deck, weight in scenarios:
                if card == 'hit':
                    outcomes = [(me['score'] + n, b) for n in deck] or [(me['score'], b)]
                else:
                    outcomes = [project(cards, me['score'], b, me['hand'], op['open_hand'], deck, start)]
                for x, y in outcomes:
                    mine, theirs = rank(x, target), rank(y, target)
                    v = win if mine > theirs else -loss if mine < theirs else 0.0
                    if not close:
                        pressure = danger + (0.23 if y < target - 4 else 0)
                        if y > target:
                            pressure *= 0.5
                        v = (1 - pressure) * v - pressure * loss * 0.68
                        quality = max(-1, 1 - (target - x) / 6) if x <= target else -1.5
                        v += quality * 0.7
                        if x < target - 5 and card == 'hit':
                            v += 0.25
                    value += weight * v / len(outcomes)
            if action >= 2:
                # Don't save a potential escape for a round we may never reach.
                urgent = rd['damage'] - guard >= hp
                value -= (
                    CARD_COST_WEIGHT
                    * (0.45 if urgent else 1.0)
                    * self.resources(hand, action - 2, cards, harvest)
                )
                if len(cards) > 1 and not urgent:
                    value -= 0.32
                if not last:
                    value -= (0.33 * len(cards) + 0.32 * added) * replies
                if card == 'return' and me['score'] > target and me['hand']:
                    value += 0.65
            scores[action] = max(scores.get(action, float('-inf')), value)
        return scores

    def act_public(self, obs):
        scores = self.scores(obs)
        action = max(scores, key=scores.get)
        if action < 2:
            return GameAction('hit' if action == 0 else 'stand')
        return GameAction('use_trump', trump_index=action - 2)
