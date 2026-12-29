import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, existsSync } from 'node:fs'
import { Game, worlds, seats } from '../shared/game.ts'
import { ids, pack, numbers, cap } from '../shared/cards.ts'
import { choose } from '../shared/brt.ts'
import { restore, snapshot } from '../client/storage.ts'
test('31 distinct trumps, 63 copies and complete default artwork', () => {
  assert.equal(ids.length, 31)
  assert.equal(pack().length, 63)
  const t = JSON.parse(readFileSync('public/themes.json')).arcana
  for (const id of [...ids, ...numbers, 'back'])
    assert.ok(existsSync('public/themes/' + t.folder + '/' + id + '.svg'))
})
test('alternating openers, retained cards, no action during settlement', () => {
  const g = new Game(10),
    hand = [...g.P1.hand]
  for (const seat of ['P1', 'P2', 'P1']) {
    assert.equal(g.turn, seat)
    g.step('stand')
    g.step('stand')
    assert.throws(() => g.step(0))
    g.step('next')
  }
  assert.deepEqual(g.P1.hand.slice(0, hand.length), hand)
})
test('trump breaks consecutive stands and preserves the actor', () => {
  const g = new Game(0)
  g.step('stand')
  g.P2.hand = ['shield']
  g.step(0)
  assert.equal(g.stood, null)
  assert.equal(g.turn, 'P2')
  g.step('stand')
  assert.equal(g.result, null)
})
test('returned numbers remain excluded, failure on an unseen requested number reveals it', () => {
  const g = new Game(0),
    previous = g.P1.open[0]
  g.P1.hand = ['return']
  g.step(0)
  assert.ok(g.deck.includes(previous))
  assert.ok(!g.view('P1').possible.includes(previous))
  const testGame = Array.from({ length: 40 }, (_, i) => new Game(i)).find((x) => x.P2.hidden === 2)
  testGame.P1.hand = ['two_card']
  testGame.step(0)
  assert.deepEqual(testGame.view('P1').possible, [2])
})
test('BRT receives only visible values and normalized estimates', () => {
  const g = new Game(41)
  g.step('stand')
  const view = g.view('P2')
  assert.deepEqual(Object.keys(view.op).sort(), ['active', 'count', 'hp', 'open', 'spent'])
  assert.ok(!('seed' in view) && !('deck' in view))
  assert.ok(Math.abs(worlds(view).reduce((s, w) => s + w.weight, 0) - 1) < 1e-10)
})
test('destroy removes only the latest bonus or target', () => {
  const g = new Game(5)
  g.P1.hand = ['two_up', 'go_for_27']
  g.P2.hand = ['destroy', 'destroy']
  g.step(0)
  g.step(0)
  assert.equal(g.target, 27)
  g.step('stand')
  g.step(0)
  assert.equal(g.target, 21)
  assert.equal(g.damage, 3)
  g.step(0)
  assert.equal(g.damage, 1)
})
test('all four bonuses stack for both players, destruction leaves the other side intact', () => {
  const g = new Game(8)
  g.P1.hand = ['one_up', 'two_up', 'two_up_plus', 'perfect_draw_plus']
  g.P2.hand = ['two_up', 'destroy', 'destroy_plus']
  for (const amount of [2, 4, 6, 11]) {
    g.step(0)
    for (const seat of seats) assert.equal(g.view(seat).damage, amount)
  }
  const open = [...g.P1.open]
  g.step('stand')
  g.step(0)
  assert.equal(g.damage, 13)
  g.step(0)
  assert.equal(g.damage, 8)
  assert.deepEqual(g.P1.open, open)
  g.step(0)
  assert.equal(g.damage, 3)
  g.step('stand')
  g.step('stand')
  g.step('next')
  assert.equal(g.damage, 2)
})
test('either loser takes shared damage reduced only by their own shield', () => {
  for (const loser of seats) {
    const g = new Game(13)
    g.P1.hand = ['two_up', 'shield']
    g.P2.hand = ['one_up', 'shield_plus']
    for (const step of [0, 0, 'stand', 0, 0]) g.step(step)
    g[loser].open = []
    g[loser === 'P1' ? 'P2' : 'P1'].open = [10]
    g.step('stand')
    g.step('stand')
    assert.equal(g[loser].hp, loser === 'P1' ? 17 : 18)
  }
})
test('BRT uses destruction to remove a +5 threat', () => {
  const g = new Game(1)
  g.P1.hand = ['perfect_draw_plus']
  g.P2.hand = ['destroy']
  g.step(0)
  g.step('stand')
  assert.equal(g.damage, 6)
  const move = choose(g.view('P2'))
  assert.equal(move, 0)
  g.step(move)
  assert.equal(g.damage, 1)
})
test('BRT accounts for the downside of helping a stopped opponent at high damage', () => {
  const v = new Game(0).view('P2')
  Object.assign(v.me, {
    hidden: 8,
    open: [2, 6],
    hand: ['shield', 'seven_card', 'love_your_enemy'],
    active: ['two_up_plus'],
  })
  Object.assign(v.op, { open: [4, 3], count: 1, active: ['go_for_17', 'two_up'] })
  Object.assign(v, {
    last: true,
    hit: true,
    damage: 5,
    target: 17,
    possible: [1, 5, 7, 9, 10, 11],
    belief: [1 / 6, 0, 0, 0, 1 / 6, 0, 1 / 6, 0, 1 / 6, 1 / 6, 1 / 6],
  })
  assert.equal(choose(v), 'stand')
})
test('with low HP, BRT can combine a known returned number and a target card', () => {
  const v = new Game(0).view('P2')
  Object.assign(v.me, { hidden: 9, open: [11], hp: 2, hand: ['seven_card', 'go_for_27'] })
  Object.assign(v.op, { open: [1, 10, 3, 5], count: 4 })
  Object.assign(v, {
    last: true,
    hit: true,
    possible: [2, 4, 6, 8],
    belief: [0, 0.25, 0, 0.25, 0, 0.25, 0, 0.25, 0, 0, 0],
  })
  assert.equal(choose(v), 0)
  v.me.hand.shift()
  v.me.open.push(7)
  v.last = false
  assert.equal(choose(v), 0)
})
test('hand cap stops extra draws', () => {
  const g = new Game(6)
  g.P1.hand = Array(cap).fill('one_up')
  g.step(0)
  assert.equal(g.P1.hand.length, cap)
})
test('a failed draw pins the rival hidden card until that card is swapped', () => {
  const g = new Game(0)
  const taken = [g.P1.open[0], g.P2.open[0], g.P1.hidden]
  const n = [2, 3, 4, 5, 6, 7].find((x) => !taken.includes(x))
  g.P2.hidden = n
  g.deck = g.deck.filter((x) => x !== n)
  g.P1.hand = [{ 2: 'two_card', 3: 'three_card', 4: 'four_card', 5: 'five_card', 6: 'six_card', 7: 'seven_card' }[n]]
  g.step(0)
  assert.deepEqual(g.view('P1').possible, [n])
  g.P2.hand = ['swap_hidden']
  g.step('stand')
  g.step(0)
  assert.ok(g.P2.hidden === n || g.deck.includes(n))
  assert.ok(g.view('P1').possible.length > 1)
})
test('swapping the hidden card is refused when the deck is empty', () => {
  const g = new Game(0)
  g.P2.hand = ['swap_hidden']
  g.deck.length = 0
  g.step('stand')
  const before = g.P2.hidden
  g.step(0)
  assert.equal(g.P2.hidden, before)
})
test('a draw-number trump returns the number from the own open hand', () => {
  const g = new Game(0)
  g.P1.open = [5]
  g.seen.add(5)
  g.deck = g.deck.filter((n) => n !== 5)
  g.P1.hand = ['five_card']
  g.step(0)
  assert.ok(!g.P1.open.includes(5))
  assert.ok(g.deck.includes(5))
  assert.match(g.log.at(-1).text, /退回 5/)
})
test('a draw-number trump stays void when the number sits in the rival open hand', () => {
  const g = new Game(0)
  g.P2.open = [5]
  g.seen.add(5)
  g.deck = g.deck.filter((n) => n !== 5)
  g.P1.hand = ['five_card']
  g.step(0)
  assert.match(g.log.at(-1).text, /牌堆中没有 5/)
})
test('invalid actions leave the saved history intact', () => {
  const g = new Game(99)
  for (const bad of [-1, 5, 1.1, 'next', 'unknown']) assert.throws(() => g.step(bad))
  assert.deepEqual(g.history, [])
})
test('complete seeded matches conserve all numbers and replay exactly', () => {
  for (let seed = 0; seed < 20; seed++) {
    const g = new Game(seed)
    while (!g.result?.over) {
      assert.ok(g.history.length < 2000)
      const all = [...g.deck, ...seats.flatMap((s) => [g[s].hidden, ...g[s].open])]
      assert.deepEqual(
        all.sort((a, b) => a - b),
        numbers,
      )
      if (g.result) g.step('next')
      else g.step(choose(g.view(g.turn)))
    }
    const r = restore(JSON.parse(JSON.stringify(snapshot(g))))
    for (const key of ['P1', 'P2', 'result', 'deck', 'log', 'turn', 'round'])
      assert.deepEqual(r[key], g[key])
  }
})
