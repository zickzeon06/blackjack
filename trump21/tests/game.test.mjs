import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, existsSync } from 'node:fs'
import { Game, worlds, seats } from '../shared/game.ts'
import { ids, pack, numbers, cap } from '../shared/cards.ts'
import { choose } from '../shared/brt.ts'
import { restore, snapshot } from '../client/storage.ts'
test('26 distinct trumps, 63 copies and complete default artwork', () => {
  assert.equal(ids.length, 26)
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
  assert.deepEqual(g.P1.hand.slice(0, 4), hand)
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
  assert.deepEqual(Object.keys(view.op).sort(), ['active', 'count', 'hp', 'open'])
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
  assert.equal(g.damage, 1)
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
    assert.equal(g[loser].hp, loser === 'P1' ? 7 : 8)
  }
})
test('v1 replay keeps settled damage while a resumed unfinished round uses live bonuses', () => {
  let g
  for (let i = 0; i < 10000; i++) {
    g = new Game(i)
    if (g.P1.hand.includes('two_up') && g.P2.hand.includes('destroy')) break
  }
  const steps = [g.P1.hand.indexOf('two_up'), 'stand', g.P2.hand.indexOf('destroy')]
  const old = { seed: g.seed, version: 1, steps }
  assert.equal(restore(old).damage, 1)
  steps.push('stand', 'stand')
  assert.equal(restore(old).damage, 3)
  steps.push('next')
  assert.equal(restore(snapshot(restore(old)), 3).damage, 3)
  assert.equal(restore(old).damage, 1)
})
test('BRT uses destruction to remove a +5 threat only when its bonus can be removed', () => {
  for (const legacy of [false, true]) {
    const g = new Game(1)
    g.legacyRounds = Number(legacy)
    g.P1.hand = ['perfect_draw_plus']
    g.P2.hand = ['destroy']
    g.step(0)
    g.step('stand')
    assert.equal(g.damage, 6)
    const move = choose(g.view('P2'))
    assert.equal(move, legacy ? 'hit' : 0)
    g.step(move)
    assert.equal(g.damage, legacy ? 6 : 1)
  }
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
  Object.assign(v, { last: true, hit: true, damage: 5, target: 17, possible: [1, 5, 7, 9, 10, 11] })
  assert.equal(choose(v), 'stand')
})
test('with low HP, BRT can combine a known returned number and a target card', () => {
  const v = new Game(0).view('P2')
  Object.assign(v.me, { hidden: 9, open: [11], hp: 2, hand: ['seven_card', 'go_for_27'] })
  Object.assign(v.op, { open: [1, 10, 3, 5], count: 4 })
  Object.assign(v, { last: true, hit: true, possible: [2, 4, 6, 8] })
  assert.equal(choose(v), 0)
  v.me.hand.shift()
  v.me.open.push(7)
  v.last = false
  assert.equal(choose(v), 0)
})
test('harvest shares progress, obeys hand cap and resets when removed', () => {
  const g = new Game(6)
  g.P1.hand = ['harvest', 'harvest', ...Array(23).fill('ultimate_draw')]
  g.step(0)
  assert.equal(g.P1.progress, 1)
  g.step(0)
  assert.equal(g.P1.progress, 0)
  assert.equal(g.P1.hand.length, 24)
  g.step(0)
  assert.equal(g.P1.hand.length, cap)
  g.step('stand')
  g.P2.hand = ['destroy_plus']
  g.step(0)
  assert.equal(g.P1.progress, 0)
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
