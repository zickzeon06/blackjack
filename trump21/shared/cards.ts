export const cards = {
  one_up: ['加一摸牌', '普通', '摸 1 张王牌。留场期间双方伤害 +1。', 'sword', '+1'],
  two_up: ['加二摸牌', '强力', '摸 1 张王牌。留场期间双方伤害 +2。', 'sword', '+2'],
  two_up_plus: ['加二破牌', '强力', '退回对手最后一张明牌。留场期间双方伤害 +2。', 'sword', 'Ⅱ'],
  one_card: ['抽一', '强力', '抽取数字 1。在牌堆中则抽出，在自己明牌中则洗回牌堆，否则无效。', 'number', '1'],
  two_card: ['抽二', '强力', '抽取数字 2。在牌堆中则抽出，在自己明牌中则洗回牌堆，否则无效。', 'number', '2'],
  three_card: ['抽三', '强力', '抽取数字 3。在牌堆中则抽出，在自己明牌中则洗回牌堆，否则无效。', 'number', '3'],
  four_card: ['抽四', '强力', '抽取数字 4。在牌堆中则抽出，在自己明牌中则洗回牌堆，否则无效。', 'number', '4'],
  five_card: ['抽五', '强力', '抽取数字 5。在牌堆中则抽出，在自己明牌中则洗回牌堆，否则无效。', 'number', '5'],
  six_card: ['抽六', '强力', '抽取数字 6。在牌堆中则抽出，在自己明牌中则洗回牌堆，否则无效。', 'number', '6'],
  seven_card: ['抽七', '强力', '抽取数字 7。在牌堆中则抽出，在自己明牌中则洗回牌堆，否则无效。', 'number', '7'],
  eight_card: ['抽八', '强力', '抽取数字 8。在牌堆中则抽出，在自己明牌中则洗回牌堆，否则无效。', 'number', '8'],
  nine_card: ['抽九', '强力', '抽取数字 9。在牌堆中则抽出，在自己明牌中则洗回牌堆，否则无效。', 'number', '9'],
  ten_card: ['抽十', '强力', '抽取数字 10。在牌堆中则抽出，在自己明牌中则洗回牌堆，否则无效。', 'number', '10'],
  eleven_card: ['抽十一', '强力', '抽取数字 11。在牌堆中则抽出，在自己明牌中则洗回牌堆，否则无效。', 'number', '11'],
  remove: ['拆牌', '普通', '将对手最后一张明牌洗回牌堆。', 'minus', ''],
  return: ['回牌', '普通', '将自己最后一张明牌洗回牌堆。', 'undo', ''],
  exchange: ['交换', '普通', '交换双方最后一张明牌。任意一方没有明牌时无效。', 'swap', ''],
  trump_switch: ['换弹', '强力', '从手牌末尾弃 2 张王牌，摸 3 张。不足时弃掉剩余手牌。', 'cycle', '3'],
  trump_switch_plus: [
    '补充弹药',
    '稀有',
    '从手牌末尾弃 1 张王牌，摸 4 张。没有其他手牌时也可使用。',
    'cycle',
    '4',
  ],
  shield: ['护盾一', '普通', '自己落败时少受 1 点伤害。', 'shield', 'Ⅰ'],
  shield_plus: ['护盾二', '强力', '自己落败时少受 2 点伤害。', 'shield', 'Ⅱ'],
  destroy: ['破坏', '普通', '移除对手最后一张留场王牌。', 'break', ''],
  destroy_plus: ['全破坏', '稀有', '移除对手全部留场王牌。', 'burst', ''],
  perfect_draw: ['完美抽牌', '强力', '从剩余牌堆抽取最有利的数字牌。', 'star', ''],
  love_your_enemy: ['助敌抽牌', '稀有', '让对手抽取对其最有利的数字牌。', 'heart', ''],
  perfect_draw_plus: ['完美加伤', '稀有', '抽取最有利的数字牌。留场期间双方伤害 +5。', 'star', '+5'],
  ultimate_draw: ['终极抽牌', '稀有', '抽取最有利的数字牌，再摸 2 张王牌。', 'crown', ''],
  go_for_17: ['目标十七', '强力', '将本局目标改为 17，替换此前的目标牌。', 'target', '17'],
  go_for_24: ['目标二四', '强力', '将本局目标改为 24，替换此前的目标牌。', 'target', '24'],
  go_for_27: ['目标二七', '强力', '将本局目标改为 27，替换此前的目标牌。', 'target', '27'],
  swap_hidden: ['换暗牌', '强力', '把自己的暗牌洗回牌堆，重新抽一张。牌堆为空时无效。', 'shuffle', ''],
} as const
export type Card = keyof typeof cards
export const ids = Object.keys(cards) as Card[]
export const numbers = Array.from({ length: 11 }, (_, i) => i + 1)
export const cap = 25
export const maxHp = 20
export const damage: Partial<Record<Card, number>> = {
  one_up: 1,
  two_up: 2,
  two_up_plus: 2,
  perfect_draw_plus: 5,
}
export const draws: Partial<Record<Card, number>> = {
  one_up: 1,
  two_up: 1,
  ultimate_draw: 2,
  trump_switch: 3,
  trump_switch_plus: 4,
}
export const discard: Partial<Record<Card, number>> = { trump_switch: 2, trump_switch_plus: 1 }
export const shield: Partial<Record<Card, number>> = { shield: 1, shield_plus: 2 }
export const targets: Partial<Record<Card, number>> = { go_for_17: 17, go_for_24: 24, go_for_27: 27 }
export const perfect = new Set<Card>([
  'perfect_draw',
  'perfect_draw_plus',
  'ultimate_draw',
  'love_your_enemy',
])
export const specified = (id: Card) => (cards[id][3] === 'number' ? Number(cards[id][4]) : 0)
export const stays = (id: Card) => !!(damage[id] || targets[id] || shield[id])
export const sum = (ns: number[]) => ns.reduce((a, b) => a + b, 0)
export const protection = (list: Card[]) => sum(list.map((c) => shield[c] ?? 0))
export const bonus = (list: Card[]) => sum(list.map((c) => damage[c] ?? 0))
export const rank = (score: number, target: number) => (score <= target ? score : -score)
export function best(deck: number[], gap: number) {
  const safe = deck.filter((n) => n <= gap)
  return safe.length ? Math.max(...safe) : Math.min(...deck)
}
export const pack = () =>
  ids.flatMap((id) => Array<Card>({ 普通: 3, 强力: 2, 稀有: 1 }[cards[id][1]]).fill(id))
