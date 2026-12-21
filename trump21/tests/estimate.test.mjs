import test from 'node:test'
import assert from 'node:assert/strict'
import { Game, worlds } from '../shared/game.ts'
import { choose } from '../shared/brt.ts'
import { topHint } from '../shared/estimate.ts'
import { restore, snapshot } from '../client/storage.ts'
const estimate = (g) => g.estimate.predict(g.view('P1')).values
test('table hint requires one unique maximum and uses one-based numbers', () => {
  assert.equal(topHint([0, 0.5, 0.5]), '')
  assert.equal(topHint([0.1, 0.45, 0.45]), '')
  assert.equal(topHint([0, 0, 1]), '(3|100%)')
  assert.equal(topHint([0.125, 0.7, 0.175]), '(2|70%)')
  assert.equal(topHint([1 / 3, 2 / 3]), '(2|66.7%)')
})

test('equal prior, distinct odds after a hit, reproducible on resume and reset next round', () => {
  const g = new Game(13)
  assert.equal(new Set(estimate(g).filter(Boolean)).size, 1)
  g.step(0)
  g.step('hit')
  g.step('hit')
  const odds = estimate(g)
  assert.ok(odds[0] > odds[9])
  assert.deepEqual(estimate(restore(snapshot(g))), odds)
  g.step('stand')
  g.step('stand')
  g.step('next')
  assert.equal(new Set(estimate(g).filter(Boolean)).size, 1)
})
test('a stand carries forward after a trump without using the actual hidden value', () => {
  const g = new Game(13)
  g.step('hit')
  g.step('stand')
  const odds = estimate(g)
  assert.ok(odds[9] > odds[0])
  g.step(0)
  assert.deepEqual(estimate(g), odds)
  ;[g.P2.hidden, g.deck[0]] = [g.deck[0], g.P2.hidden]
  assert.deepEqual(estimate(g), odds)
})
test('public optimal draw eliminates incompatible candidates only', () => {
  const g = new Game(13)
  g.P1.hand = ['love_your_enemy']
  const prior = estimate(g)
  g.step(0)
  const odds = estimate(g)
  assert.ok(odds[g.P2.hidden - 1] > 0)
  assert.ok(odds.filter(Boolean).length < prior.filter(Boolean).length - 1)
})
test('180 matches: compare multiclass Brier scores at all P1 decisions', () => {
  let count = 0,
    total = 0,
    base = 0,
    old = 0,
    changed = 0
  for (let seed = 0; seed < 180; seed++) {
    const g = new Game(seed)
    while (!g.result?.over) {
      if (g.result) {
        g.step('next')
        continue
      }
      if (g.turn === 'P1') {
        const v = g.view('P1'),
          values = estimate(g),
          previous = worlds(v)
        const score = (p) => p.reduce((s, w, i) => s + (w - Number(i === g.P2.hidden - 1)) ** 2, 0)
        const baseline = score(
          values.map((_, i) => (v.possible.includes(i + 1) ? 1 / v.possible.length : 0)),
        )
        assert.ok(values[g.P2.hidden - 1] > 0)
        assert.ok(Math.abs(values.reduce((a, b) => a + b) - 1) < 1e-9)
        const s = score(values)
        if (Math.abs(s - baseline) > 1e-6) changed++
        total += s
        base += baseline
        old += score(values.map((_, i) => previous.find((o) => o.hidden === i + 1)?.weight ?? 0))
        count++
      }
      g.step(choose(g.view(g.turn)))
    }
  }
  console.log({ count, changed, current: total / count, uniform: base / count, previous: old / count })
  assert.ok(total < old && total < base)
})
