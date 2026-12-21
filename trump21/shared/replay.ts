import { Game, type Step } from './game.ts'
export type Pending = 'action' | 'finalStand'
export type Record21 = {
  version: 1 | 2
  seed: number
  steps: Step[]
  date: number
  legacyRounds?: number
  pending?: Pending
}
export function snapshot(g: Game, pending?: Pending): Record21 {
  return {
    version: 2,
    seed: g.seed,
    steps: [...g.history],
    date: Date.now(),
    legacyRounds: g.legacyRounds,
    pending,
  }
}
export function restore(r: Record21, n = r.steps.length) {
  if (r.version !== 1 && r.version !== 2) throw Error('不支持的回放版本')
  const g = new Game(r.seed)
  if (r.version === 1) {
    const final = r.steps.slice(-2)
    g.legacyRounds =
      r.steps.filter((s) => s === 'next').length +
      Number(final.length === 2 && final.every((s) => s === 'stand'))
  } else g.legacyRounds = r.legacyRounds ?? 0
  for (const step of r.steps.slice(0, n)) g.step(step)
  return g
}
