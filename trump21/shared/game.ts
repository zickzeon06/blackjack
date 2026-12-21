import { Estimate } from './estimate.ts'
import {
  type Card,
  cards,
  numbers,
  cap,
  damage,
  bonus,
  draws,
  discard,
  targets,
  perfect,
  specified,
  stays,
  sum,
  protection,
  rank,
  best,
  pack,
} from './cards.ts'
export type Seat = 'P1' | 'P2'
export const seats: Seat[] = ['P1', 'P2']
export const other = (p: Seat): Seat => (p === 'P1' ? 'P2' : 'P1')
export type Move = 'hit' | 'stand' | number
export type Step = Move | 'next'
export type Player = {
  hp: number
  hidden: number
  open: number[]
  hand: Card[]
  active: Card[]
  progress: number
}
const player = (): Player => ({ hp: 10, hidden: 0, open: [], hand: [], active: [], progress: 0 })
export const total = (p: Player) => p.hidden + sum(p.open)
export type Result = { winner: Seat | null; loss: number; over: boolean }
export type Shuffle = <T>(values: T[]) => void
// Stable local shuffle makes saved actions replayable without storing snapshots.
export function seeded(seed: number): Shuffle {
  let n = seed >>> 0
  return (a) => {
    for (let i = a.length - 1; i > 0; i--) {
      n = (n + 0x6d2b79f5) >>> 0
      let x = Math.imul(n ^ (n >>> 15), 1 | n)
      x ^= x + Math.imul(x ^ (x >>> 7), 61 | x)
      const j = Math.floor((((x ^ (x >>> 14)) >>> 0) / 4294967296) * (i + 1))
      ;[a[i], a[j]] = [a[j], a[i]]
    }
  }
}
export type Entry = { round: number; seat?: Seat; card?: Card; text: string }
export class Game {
  estimate = new Estimate()
  seed: number
  shuffle: Shuffle
  P1 = player()
  P2 = player()
  round = 0
  turn: Seat = 'P1'
  stood: Seat | null = null
  deck: number[] = []
  trumps: Card[] = []
  seen = new Set<number>()
  failed = new Set<number>()
  result: Result | null = null
  history: Step[] = []
  log: Entry[] = []
  constructor(seed: number, shuffle = seeded(seed)) {
    this.seed = seed
    this.shuffle = shuffle
    this.deal()
  }
  get opener(): Seat {
    return this.round % 2 ? 'P1' : 'P2'
  }
  get target() {
    return [...this.P1.active, ...this.P2.active].map((c) => targets[c]).find(Boolean) ?? 21
  }
  // Only completed rounds from v1 saves use the old cumulative damage rule.
  legacyRounds = 0
  private cumulative = 1
  get damage() {
    return this.round <= this.legacyRounds
      ? this.cumulative
      : 1 + bonus(this.P1.active) + bonus(this.P2.active)
  }
  get canHit() {
    return !this.result && this.deck.length > 0 && sum(this[this.turn].open) <= this.target
  }
  private refill() {
    this.trumps = pack()
    this.shuffle(this.trumps)
  }
  private draw(p: Player, count: number) {
    while (count-- > 0 && p.hand.length < cap) {
      if (!this.trumps.length) this.refill()
      p.hand.push(this.trumps.pop()!)
    }
  }
  private deal() {
    this.estimate.reset()
    this.round++
    this.turn = this.opener
    this.stood = null
    this.result = null
    this.cumulative = 1
    this.deck = [...numbers]
    this.shuffle(this.deck)
    this.seen.clear()
    this.failed.clear()
    if (this.round === 1) this.refill()
    for (const seat of seats) {
      const p = this[seat]
      p.hidden = this.deck.pop()!
      p.open = [this.deck.pop()!]
      this.seen.add(p.open[0])
      p.active = []
      p.progress = 0
      this.draw(p, this.round === 1 ? 4 : 2)
    }
    this.log.push({ round: this.round, text: '第 ' + this.round + ' 小局 · ' + this.opener + ' 先手' })
  }
  private give(p: Player, n: number) {
    const i = this.deck.indexOf(n)
    if (i < 0) return false
    this.deck.splice(i, 1)
    p.open.push(n)
    this.seen.add(n)
    return true
  }
  private play(p: Player, q: Player, index: number) {
    const id = p.hand.splice(index, 1)[0]
    if (this.round <= this.legacyRounds) this.cumulative += damage[id] ?? 0
    let effect = ''
    const n = specified(id)
    if (n) {
      if (this.give(p, n)) effect = '抽到 ' + n
      else {
        if (!this.seen.has(n)) this.failed.add(n)
        effect = '牌堆中没有 ' + n
      }
    }
    if (id === 'return' || id === 'remove' || id === 'two_up_plus') {
      const v = (id === 'return' ? p : q).open.pop()
      if (v) {
        this.deck.push(v)
        this.shuffle(this.deck)
        effect = '退回 ' + v
      } else effect = '没有明牌可退回'
    }
    if (id === 'exchange') {
      const a = p.open.length - 1,
        b = q.open.length - 1
      if (a >= 0 && b >= 0) [p.open[a], q.open[b]] = [q.open[b], p.open[a]]
      else effect = '没有可交换的明牌'
    }
    if (perfect.has(id)) {
      const who = id === 'love_your_enemy' ? q : p
      if (this.deck.length) {
        const v = best(this.deck, this.target - total(who))
        this.estimate.observe(this.view('P1'), who === this.P1 ? 'perfectSelf' : 'perfectOther', v)
        this.give(who, v)
        effect = (who === p ? '抽到 ' : '对手抽到 ') + v
      } else effect = '牌堆已空'
    }
    if (id === 'destroy') q.active.pop()
    if (id === 'destroy_plus') q.active = []
    if (!q.active.includes('harvest')) q.progress = 0
    if (targets[id]) for (const side of [p, q]) side.active = side.active.filter((c) => !targets[c])
    if (stays(id)) p.active.push(id)
    if (discard[id]) p.hand.splice(-discard[id]!)
    this.draw(p, draws[id] ?? 0)
    if (p.active.includes('harvest')) {
      p.progress = 1 - p.progress
      if (!p.progress) this.draw(p, 1)
    }
    return cards[id][0] + (effect ? ' · ' + effect : '')
  }
  private settle() {
    const d = rank(total(this.P1), this.target) - rank(total(this.P2), this.target)
    const winner = d === 0 ? null : d > 0 ? 'P1' : 'P2'
    let loss = 0
    if (winner) {
      const loser = this[other(winner)]
      loss = Math.max(0, this.damage - protection(loser.active))
      loser.hp = Math.max(0, loser.hp - loss)
    }
    this.result = { winner, loss, over: !this.P1.hp || !this.P2.hp }
    this.log.push({ round: this.round, text: winner ? winner + ' 获胜 · 伤害 ' + loss : '平局' })
  }
  step(action: Step) {
    if (action === 'next') {
      if (!this.result || this.result.over) throw Error('当前不能开始下一局')
      this.history.push(action)
      this.deal()
      return
    }
    const seat = this.turn,
      p = this[seat],
      q = this[other(seat)]
    if (
      this.result ||
      !(
        action === 'stand' ||
        (action === 'hit' && this.canHit) ||
        (typeof action === 'number' && Number.isInteger(action) && action >= 0 && action < p.hand.length)
      )
    )
      throw Error('无效操作')
    this.history.push(action)
    if (seat === 'P2' && typeof action === 'string') this.estimate.observe(this.view('P1'), action)
    if (action === 'stand') {
      this.log.push({ round: this.round, seat, text: '停牌' })
      if (this.stood === other(seat)) {
        this.settle()
        return
      }
      this.stood = seat
      this.turn = other(seat)
    } else {
      this.stood = null
      if (action === 'hit') {
        const n = this.deck.at(-1)!
        this.give(p, n)
        this.log.push({ round: this.round, seat, text: '抽到 ' + n })
        this.turn = other(seat)
      } else
        this.log.push({ round: this.round, seat, card: p.hand[action], text: this.play(p, q, action) })
    }
  }
  // Never send the AI the rival's hidden value, hand, deck order or seed.
  view(seat: Seat) {
    const p = this[seat],
      q = this[other(seat)]
    const possible = numbers.filter((n) => n !== p.hidden && !this.seen.has(n))
    const forced = possible.find((n) => this.failed.has(n))
    return {
      me: structuredClone(p),
      op: { open: [...q.open], hp: q.hp, active: [...q.active], count: q.hand.length },
      possible: this.result ? [q.hidden] : forced ? [forced] : possible,
      last: this.stood === other(seat),
      target: this.target,
      damage: this.damage,
      legacyDamage: this.round <= this.legacyRounds,
      hit: this.canHit && this.turn === seat,
    }
  }
}
export type View = ReturnType<Game['view']>
export function worlds(v: View) {
  const free = numbers.filter(
    (n) => n !== v.me.hidden && !v.me.open.includes(n) && !v.op.open.includes(n),
  )
  const options = v.possible.map((hidden) => {
    const score = sum(v.op.open) + hidden,
      gap = v.target - score
    // Keep v0.2's operation order for floating-point ties in BRT.
    const weight =
      (1 / v.possible.length) *
      (!v.last ? 1 : gap >= 0 && gap <= 1 ? 2.5 : gap >= 2 && gap <= 3 ? 1.5 : 0.55)
    return { hidden, score, deck: free.filter((n) => n !== hidden), weight }
  })
  const norm = sum(options.map((x) => x.weight))
  return options.map((x) => ({ ...x, weight: x.weight / norm }))
}
