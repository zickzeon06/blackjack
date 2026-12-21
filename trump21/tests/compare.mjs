import { createInterface } from 'node:readline'
import assert from 'node:assert/strict'
import { Game } from '../shared/game.ts'
import { choose } from '../shared/brt.ts'
const side = (p) => [p.hp, p.hidden, p.open, p.hand, p.active, p.progress]
let matches = 0,
  steps = 0,
  rounds = 0
for await (const line of createInterface({ input: process.stdin })) {
  const [seed, decks, expected, hp] = JSON.parse(line)
  const g = new Game(seed, (a) => {
    const d = decks.shift()
    assert.deepEqual([...a].sort(), [...d].sort())
    a.splice(0, a.length, ...d)
  })
  // This oracle models the unchanged Python prototype, as used in v1 replays.
  g.legacyRounds = Infinity
  for (const row of expected) {
    const move = choose(g.view(g.turn))
    assert.deepEqual(
      [g.round, g.turn, g.target, g.damage, side(g.P1), side(g.P2), move],
      row,
      'seed ' + seed + ' step ' + g.history.length,
    )
    g.step(move)
    steps++
    if (g.result && !g.result.over) g.step('next')
  }
  assert.ok(g.result.over)
  assert.deepEqual([g.P1.hp, g.P2.hp], hp)
  assert.equal(decks.length, 0)
  matches++
  rounds += g.round
}
assert.deepEqual([matches, rounds, steps], [100, 849, 9132])
console.log({ matches, rounds, steps })
