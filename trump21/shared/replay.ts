import { Game, type Step } from './game.ts'
export type Pending = 'action' | 'finalStand'
export type Record21 = {
  seed: number
  steps: Step[]
  date: number
  pending?: Pending
}
export function snapshot(g: Game, pending?: Pending): Record21 {
  return {
    seed: g.seed,
    steps: [...g.history],
    date: Date.now(),
    pending,
  }
}
export function restore(r: Record21, n = r.steps.length) {
  const g = new Game(r.seed)
  for (const step of r.steps.slice(0, n)) g.step(step)
  return g
}
