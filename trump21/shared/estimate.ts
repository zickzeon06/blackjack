import { best, numbers, sum } from './cards.ts'
import type { View } from './game.ts'

export function topHint(values: number[]) {
  const high = Math.max(...values)
  if (!(high > 0) || values.filter((p) => high - p < 1e-12).length !== 1) return ''
  return '(' + (values.indexOf(high) + 1) + '|' + +(high * 100).toFixed(1) + '%)'
}

// Player-facing belief only. The BRT policy keeps the prototype's independent weights.
export class Estimate {
  private weights = numbers.map(() => 1)
  private observations = new Set<string>()
  private improved = false
  reset() {
    this.weights.fill(1)
    this.observations.clear()
    this.improved = false
  }
  observe(view: View, action: 'hit' | 'stand' | 'perfectSelf' | 'perfectOther', drawn?: number) {
    const { me, op, target } = view
    const visible = [me.hidden, ...me.open, ...op.open]
    const perfect = action === 'perfectSelf' || action === 'perfectOther'
    const key = JSON.stringify([action, target, visible, drawn])
    if (this.observations.has(key)) return
    this.observations.add(key)
    for (const n of view.possible) {
      const deck = numbers.filter((x) => !visible.includes(x) && x !== n)
      const gap = target - sum(op.open) - n
      if (perfect) {
        // Only the publicly drawn value and the optimal-draw rule constrain this hypothesis.
        const space = action === 'perfectSelf' ? target - me.hidden - sum(me.open) : gap
        if (deck.length && best(deck, space) !== drawn) {
          this.weights[n - 1] = 0
          this.improved = true
        }
      } else if (deck.length && sum(op.open) <= target) {
        // Smooth the chance of drawing safely to allow for bluffs and later trump plays.
        const safe = deck.filter((x) => x <= gap).length / deck.length
        const chance = 0.1 + 0.8 * safe
        this.weights[n - 1] *= action === 'hit' ? chance : 1 - chance
      }
    }
  }
  predict(view: { possible: number[] }) {
    const possible = numbers.map((n) => (view.possible.includes(n) ? this.weights[n - 1] : 0))
    const norm = sum(possible)
    const values = possible.map((w, i) =>
      norm ? w / norm : Number(view.possible.includes(i + 1)) / view.possible.length,
    )
    const alive = values.filter((p) => p > 0)
    const weighted = Math.max(...alive) - Math.min(...alive) > 0.00001
    const label =
      alive.length === 1
        ? '已推定'
        : weighted
          ? '按抽牌和停牌倾向估计'
          : this.improved
            ? '完美抽牌排除后等概率'
            : '暂无更多线索，候选等概率'
    return { values, label }
  }
}
