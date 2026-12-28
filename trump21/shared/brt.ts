import {
  type Card,
  bonus,
  draws,
  discard,
  shield,
  targets,
  perfect,
  specified,
  cap,
  sum,
  protection,
  rank,
  best,
  maxHp,
} from './cards.ts'
import { type View, type Move, total, worlds } from './game.ts'
// 权重按「满血 10 点」标定。生命上限提高后，血量相关的量按 maxHp / 10 折算，保持原有比例。
const unit = maxHp / 10
// 系数与并列顺序沿用原型 v0.2 的调参结果。计划只提交第一步动作。
const cost: Partial<Record<Card, number>> = {
  exchange: 1.35,
  return: 1.1,
  perfect_draw: 1.1,
  perfect_draw_plus: 1.3,
  love_your_enemy: 1.2,
  two_up_plus: 1.15,
  destroy_plus: 1.1,
  shield: 0.65,
  shield_plus: 0.9,
  trump_switch: 0.4,
  harvest: 0.8,
}
const reserve = (c: Card) => cost[c] ?? (specified(c) ? 0.45 : 0.85)
const single = (c: Card) => !!discard[c] || ['harvest', 'destroy', 'destroy_plus'].includes(c)
function* plans(v: View): Generator<[Move, Card[]]> {
  yield ['stand', []]
  if (v.hit) yield ['hit', []]
  const hand = v.me.hand
  for (const [i, c] of hand.entries()) {
    if (hand.indexOf(c) !== i && !discard[c]) continue
    yield [i, [c]]
    if (!single(c))
      for (const b of new Set(hand.filter((_, j) => i !== j))) if (!single(b)) yield [i, [c, b]]
  }
}
function resources(v: View, i: number, plan: Card[]) {
  const hand = v.me.hand,
    harvest = v.me.active.includes('harvest')
  const dropped = discard[plan[0]] ? hand.filter((_, j) => i !== j).slice(-discard[plan[0]]!) : []
  let value = sum(plan.map(reserve)) + sum(dropped.map(reserve)),
    size = hand.length - dropped.length,
    progress = v.me.progress
  for (const c of plan) {
    progress++
    const n = Math.min(cap - size + 1, (draws[c] ?? 0) + Number(harvest && progress % 2 === 0))
    size += n - 1
    value -= 0.88 * n
  }
  if (plan[0] === 'harvest' && !harvest) value -= Math.min(2, 0.36 * (hand.length - 1))
  return value
}
function project(v: View, plan: Card[], rival: number, remaining: number[], target: number) {
  const a = [...v.me.open],
    b = [...v.op.open],
    deck = [...remaining]
  let mine = total(v.me)
  for (const c of plan) {
    target = targets[c] ?? target
    const n = specified(c)
    if (n && deck.includes(n)) {
      deck.splice(deck.indexOf(n), 1)
      a.push(n)
      mine += n
    } else if (c === 'return' && a.length) {
      const x = a.pop()!
      deck.push(x)
      mine -= x
    } else if ((c === 'remove' || c === 'two_up_plus') && b.length) {
      const x = b.pop()!
      deck.push(x)
      rival -= x
    } else if (c === 'exchange' && a.length && b.length) {
      const x = a.pop()!,
        y = b.pop()!
      a.push(y)
      b.push(x)
      mine += y - x
      rival -= y - x
    } else if (perfect.has(c) && deck.length) {
      const enemy = c === 'love_your_enemy',
        x = best(deck, target - (enemy ? rival : mine))
      deck.splice(deck.indexOf(x), 1)
      if (enemy) {
        b.push(x)
        rival += x
      } else {
        a.push(x)
        mine += x
      }
    }
  }
  return [mine, rival]
}
export function choose(v: View): Move {
  const { me, op, last } = v,
    options = worlds(v),
    guard = protection(me.active),
    mine = total(me)
  const diff = (s: number) => rank(mine, v.target) - rank(s, v.target)
  if (last && v.damage - protection(op.active) >= op.hp && options.every((o) => diff(o.score) > 0))
    return 'stand'
  const doomed = last && v.damage - guard >= me.hp && options.every((o) => diff(o.score) < 0)
  const replies = Math.min(0.82, op.count * 0.14)
  const danger = Math.min(
    0.62,
    0.65 * (0.055 + 0.54 * replies) * (1 + (0.035 * (me.hp - op.hp)) / unit),
  )
  let move: Move = 'stand',
    high = -Infinity
  for (const [action, plan] of plans(v)) {
    const c = plan[0],
      close = last && action === 'stand'
    if (close && doomed) continue
    const kept = c === 'destroy' ? op.active.slice(0, -1) : c === 'destroy_plus' ? [] : op.active
    const removed = op.active.slice(kept.length)
    const start = removed.some((x) => targets[x]) ? 21 : v.target
    const target = plan.reduce((t, x) => targets[x] ?? t, start)
    const harm = v.damage + bonus(plan) - bonus(removed)
    const take = Math.max(0, harm - guard - sum(plan.map((x) => shield[x] ?? 0))),
      deal = Math.max(0, harm - protection(kept))
    const win = Math.min(deal, op.hp) / unit + (deal >= op.hp ? 3 : 0),
      loss = Math.min(take, me.hp) / unit + (take >= me.hp ? 4 : 0)
    let value = 0
    let certainTarget = plan.length === 2 && last && me.hp <= 2 * unit
    for (const { score, deck, weight } of options) {
      const outcomes =
        action === 'hit' ? deck.map((n) => [mine + n, score]) : [project(v, plan, score, deck, start)]
      for (const [x, y] of outcomes) {
        if (x !== target) certainTarget = false
        const d = rank(x, target) - rank(y, target)
        let z = d > 0 ? win : d < 0 ? -loss : 0
        if (!close) {
          let pressure = danger + (y < target - 4 ? 0.23 : 0)
          if (y > target) pressure *= 0.5
          z = (1 - pressure) * z - pressure * loss * 0.68
          z += (x <= target ? Math.max(-1, 1 - (target - x) / 6) : -1.5) * 0.7
          if (x < target - 5 && action === 'hit') z += 0.25
          // A stand would close the round. Account for turning a safe result
          // into a loss by giving a stopped opponent their best draw.
          if (last && c === 'love_your_enemy' && diff(score) >= 0 && d < 0)
            z -= loss * 0.35
        }
        value += (weight * z) / outcomes.length
      }
    }
    if (typeof action === 'number') {
      const urgent = v.damage - guard >= me.hp
      const rescue = certainTarget && options.some((o) => diff(o.score) < 0) && take > 0
      value -= 0.95 * (urgent || rescue ? 0.45 : 1) * resources(v, action, plan)
      if (plan.length > 1 && !urgent && !rescue) value -= 0.32
      if (!last) value -= (0.33 * plan.length + 0.32 * bonus(plan)) * replies
      if (c === 'return' && mine > target && me.open.length) value += 0.65
    }
    if (value > high) {
      high = value
      move = action
    }
  }
  return move
}
