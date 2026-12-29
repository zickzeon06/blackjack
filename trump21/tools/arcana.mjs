import { mkdirSync, writeFileSync } from 'node:fs'
import { ids, cards, numbers } from '../shared/cards.ts'
const folder = process.argv[2]
if (!folder) throw Error('Supply an empty folder')
mkdirSync(folder, { recursive: true })
const repeat = (n, f) => Array.from({ length: n }, (_, i) => f(i)).join('')
const save = (name, h, data) =>
  writeFileSync(
    folder + '/' + name + '.svg',
    '<svg xmlns="http://www.w3.org/2000/svg" width="600" height="' +
      h * 2 +
      '" viewBox="0 0 300 ' +
      h +
      '">' +
      data +
      '</svg>',
    { flag: 'wx' },
  )
const metal =
  '<linearGradient id="gold" x2=".25" y2="1"><stop stop-color="#fff1b6"/><stop offset=".29" stop-color="#b8803b"/><stop offset=".47" stop-color="#fee7a5"/><stop offset=".77" stop-color="#93622e"/><stop offset="1" stop-color="#edc779"/></linearGradient>'
// 强力用银色，普通用黑色。稀有度靠金属类型、粗细和纹饰区分，不占用牌面已有的色相。
const silver =
  '<linearGradient id="silver" x2=".25" y2="1"><stop stop-color="#ffffff"/><stop offset=".29" stop-color="#9aa9bd"/><stop offset=".47" stop-color="#eef3f9"/><stop offset=".77" stop-color="#6b7c92"/><stop offset="1" stop-color="#c6d2e0"/></linearGradient>'
const dark =
  '<linearGradient id="dark" x2=".25" y2="1"><stop stop-color="#4a4756"/><stop offset=".29" stop-color="#1b1922"/><stop offset=".47" stop-color="#35323f"/><stop offset=".77" stop-color="#0e0d13"/><stop offset="1" stop-color="#24222c"/></linearGradient>'
const fiber =
  '<filter id="paper"><feTurbulence type="fractalNoise" baseFrequency=".46 .65" numOctaves="4" stitchTiles="stitch"/><feColorMatrix type="saturate" values="0"/></filter>'
const trim = (h, m = 'gold') =>
  repeat(
    4,
    (i) =>
      '<g transform="translate(' +
      (i % 2 ? 300 : 0) +
      ' ' +
      (i > 1 ? h : 0) +
      ') scale(' +
      (i % 2 ? -1 : 1) +
      ' ' +
      (i > 1 ? -1 : 1) +
      ')" fill="url(#' +
      m +
      ')" stroke="#482c1e" stroke-width=".6"><path d="M9 68V17Q9 9 17 9H68L42 15 24 14Q14 14 14 24L15 42Z"/><path d="M19 19L40 18 27 22 19 40Z M23 29L30 22 28 28Z"/></g>',
  )
const glint = 'M0 -16 Q2 -2 11 0 Q2 2 0 16 Q-2 2 -11 0 Q-2 -2 0 -16Z'
const compass = repeat(
  8,
  (i) =>
    '<g transform="rotate(' +
    45 * i +
    ')"><path d="M0 -105 12 -14 0 0 -12 -14Z" fill="url(#gold)" stroke="#734329"/><path d="M0 -99 0 -5 -10 -14Z" fill="#7c5c37"/></g>',
)
save(
  'back',
  420,
  `<defs>${metal}${fiber}<radialGradient id="base"><stop stop-color="#714381"/><stop offset="1" stop-color="#151329"/></radialGradient><pattern id="p" width="24" height="36" patternUnits="userSpaceOnUse"><path d="M0 18 12 0 24 18 12 36Z" stroke="#c79e64" opacity=".47" fill="none"/><circle cx="12" cy="18" r="1.5" fill="#c79e64"/></pattern></defs>
<rect width="300" height="420" rx="16" fill="#e2d0ae"/><rect x="4" y="4" width="292" height="412" rx="14" fill="url(#base)"/><rect x="14" y="14" width="272" height="392" rx="8" fill="url(#p)" stroke="#c8ac70" stroke-width="2"/>${trim(420)}
<g transform="translate(150 210)" fill="url(#base)" stroke="url(#gold)" stroke-width="3"><path d="M0 -184 124 0 0 184 -124 0Z"/><circle r="124"/><circle r="117" stroke-width="7" stroke-dasharray="1 5"/><circle r="108"/><path d="M0 -98 85 49 -85 49Z M0 98 85 -49 -85 -49Z" fill="none" stroke-width="1.2"/>${compass}<circle r="22"/><path fill="#faf3d7" d="${glint}"/><path transform="translate(0 -148)" d="${glint}"/><path transform="translate(0 148)" d="${glint}"/></g><rect width="300" height="420" rx="16" filter="url(#paper)" opacity=".13"/>`,
)
for (const n of numbers) {
  const corner = `<text x="35" y="59" font-size="43">${n}</text><path transform="translate(35 78) scale(.72)" d="${glint}"/>`
  save(
    n,
    420,
    `<defs>${metal}${fiber}<radialGradient id="stock" cx=".4" cy=".34" r=".8"><stop stop-color="#fffefa"/><stop offset=".75" stop-color="#f7f4ea"/><stop offset="1" stop-color="#d6c9b1"/></radialGradient></defs>
 <rect x="1" y="1" width="298" height="418" rx="16" fill="url(#stock)" stroke="#fdfbf3" stroke-width="2"/><rect x="2" y="2" width="296" height="416" rx="15" opacity=".18" filter="url(#paper)"/>
 <g fill="none" stroke="#a78754"><path d="M68 24H241Q275 24 275 58V318M232 396H59Q25 396 25 362V102"/><path opacity=".5" d="M80 30H244Q269 30 269 55V306M220 390H56Q31 390 31 365V114"/><path d="M254 24Q254 45 275 45 M25 375Q46 375 46 396"/></g>
 <g fill="#161619" text-anchor="middle" font-family="Times New Roman,serif" font-weight="bold">${corner}<g transform="rotate(180 150 210)">${corner}</g>
 <text transform="translate(150 290) scale(${n > 9 ? 0.86 : 1} 1)" font-size="242" letter-spacing="-5">${n}</text>
 ${[6, 9].includes(n) ? '<path d="M115 311H185" stroke="#161619" stroke-width="6"/>' : ''}</g>`,
  )
}
const blade =
  '<path d="M0 -99 16 -60 10 34 -10 34 -16 -60Z M-46 22 -26 30 26 30 46 22 40 46 9 42 7 78 14 87 0 99 -14 87 -7 78 -9 42 -40 46Z"/><path d="M0 -82 9 -55 4 20 0 29Z" fill="#413343" stroke="none"/>'
const star = '<path d="M0 -97 15 -22 75 0 15 22 0 97 -15 22 -75 0 -15 -22Z"/>'
const motifs = {
  sword: (id) =>
    id === 'one_up'
      ? '<g transform="rotate(36)">' + blade + '</g>'
      : [-40, 40].map((a) => '<g transform="rotate(' + a + ')">' + blade + '</g>').join('') +
        (id === 'two_up_plus'
          ? '<path fill="#fc9" d="M-8 -35 18 -36 5 -7 27 -14 -18 47 -7 9 -26 15Z"/>'
          : ''),
  number: (_, n) =>
    '<path d="M-87 -52V36L-61 58V-73Z M87 -52V36L61 58V-73Z" opacity=".7"/>' +
    '<path d="M-48 58L0 77L48 58L0 99Z"/>' +
    '<text y="48" text-anchor="middle" font-family="Times New Roman,serif" font-weight="bold" font-size="166" fill="#fff7db" stroke-width="6" paint-order="stroke">' +
    n +
    '</text>',
  shield: (id) =>
    '<path d="M0 -93Q35 -68 76 -63Q78 47 0 98Q-78 47 -76 -63Q-35 -68 0 -93Z"/><path fill="#193454" d="M0 -72Q24 -56 58 -48Q60 23 0 74Q-60 23 -58 -48Q-24 -56 0 -72Z"/>' +
    (id === 'shield'
      ? '<g transform="scale(.58)">' + star + '</g>'
      : '<path d="M-42 -28 0 -48 42 -28 42 -10 0 -28 -42 -10Z M-33 7 0 -9 33 7 21 24 0 14 -21 24Z"/>'),
  minus: () =>
    '<path d="M-50 -77H50V77H-50Z M-68 -60H-80V92H34V84H-68Z"/><path d="M-35 -10H35V10H-35Z" fill="#472542"/>',
  undo: () => '<path d="M-94 -19 -23 -85V-45Q90 -49 79 28Q70 93 -37 77Q68 39 23 -6Q11 -15 -23 -5V33Z"/>',
  swap: () =>
    '<path d="M-90 -19 -55 -46H27V-82L93 -26 41 -5 46 -19Z M90 19 55 46H-27V82L-93 26 -41 5 -46 19Z"/>',
  cycle: (id) =>
    repeat(
      id === 'trump_switch' ? 3 : 4,
      (i) =>
        '<path transform="rotate(' +
        i * (id === 'trump_switch' ? 120 : 90) +
        ')" d="M-64 -43Q-20 -101 33 -68L32 -90 69 -40 12 -32 26 -51Q-28 -63 -64 -43Z"/>',
    ) +
    '<g transform="scale(.32)">' +
    star +
    '</g>',
  break: () =>
    '<path d="M-8 -86 -64 -75 -69 83 -21 76 9 1 -23 11Z M10 -83 68 -86 63 72 -2 82 38 -20 -1 -8Z"/>',
  burst: () =>
    repeat(9, (i) => '<path transform="rotate(' + 40 * i + ')" d="M-16 -95 11 -80 6 -31 -10 -18Z"/>'),
  star: (id) =>
    star +
    repeat(
      id === 'perfect_draw' ? 4 : 8,
      (i) =>
        '<path transform="rotate(' +
        (45 + (360 * i) / (id === 'perfect_draw' ? 4 : 8)) +
        ') translate(0 -70)" d="' +
        glint +
        '"/>',
    ),
  heart: () =>
    '<path d="M0 84C-173 -29 -46 -127 0 -53C46 -127 173 -29 0 84Z"/><path fill="#852b47" d="' +
    glint +
    '" transform="scale(2.5)"/>',
  crown: () =>
    '<path d="M-89 -56 -39 -12 0 -82 39 -12 89 -56 62 43 -62 43Z M-59 56H59V72H-59Z"/><path d="M0 -33 18 -2 0 28 -18 -2Z" fill="#86255a"/>',
  target: (_, n) =>
    '<circle r="92" stroke="#a9eaff" stroke-width="6" fill="#10254f" fill-opacity=".8"/>' +
    repeat(
      4,
      (i) =>
        '<path transform="rotate(' + i * 90 + ')" d="M0 -66L-12 -102L0 -117L12 -102Z" fill="#9feaff"/>',
    ) +
    '<text y="39" text-anchor="middle" font-family="Arial,sans-serif" font-weight="bold" font-size="111" fill="#f2fcff" stroke="none">' +
    n +
    '</text>',
  shuffle: () =>
    '<path d="M-78 -62h56v124h-56z M22 -62h56v124h-56z"/><path fill="none" d="M-14 -28H14 M4 -42 14 -28 4 -14 M14 28H-14 M-4 14 -14 28 -4 42"/>',
}
// 稀有度只靠边框区分：普通为黑色细框，强力为银色中框，稀有为金色粗框加亮色内环和四角菱形。
const frames = {
  普通: { metal: 'dark', w: 6 },
  强力: { metal: 'silver', w: 12 },
  稀有: { metal: 'gold', w: 16, ring: true, studs: true },
}
for (const id of ids) {
  const [_, rarity, desc, kind, num] = cards[id]
  const hue = {
    sword: 10,
    number: 264,
    shield: 205,
    minus: 335,
    undo: 182,
    swap: 190,
    cycle: 164,
    break: 352,
    burst: 24,
    star: 39,
    heart: 345,
    crown: 38,
    target: 217,
    shuffle: 285,
  }[kind]
  const color = (sat, l) => 'hsl(' + hue + ',' + sat + '%,' + l + '%)'
  const jewels = { 普通: 1, 强力: 2, 稀有: 3 }[rarity]
  const { metal: m, w, ring, studs } = frames[rarity]
  const line = w + 6
  const gemY = 300 - w - 18
  save(
    id,
    300,
    `<defs>${metal}${silver}${dark}${fiber}
 <radialGradient id="bg"><stop stop-color="${color(76, 49)}"/><stop offset=".65" stop-color="${color(66, 23)}"/><stop offset="1" stop-color="#0a0919"/></radialGradient>
 <linearGradient id="light" x2=".3" y2="1"><stop stop-color="#fff"/><stop offset=".5" stop-color="${color(96, 86)}"/><stop offset="1" stop-color="${color(80, 59)}"/></linearGradient>
 </defs>
 <rect width="300" height="300" rx="25" fill="url(#${m})"/><rect x="${w}" y="${w}" width="${300 - 2 * w}" height="${300 - 2 * w}" rx="${25 - w}" fill="url(#bg)" stroke="#231524" stroke-width="6"/>
 <rect x="${line}" y="${line}" width="${300 - 2 * line}" height="${300 - 2 * line}" rx="${Math.max(2, 25 - line)}" fill="none" stroke="${ring ? '#fff6d6' : 'url(#' + m + ')'}" stroke-width="${ring ? 3 : 2}"/>
 <g transform="translate(150 150)" stroke="${color(90, 78)}" fill="none">
 ${repeat(60, (i) => '<path transform="rotate(' + i * 6 + ')" d="M0 -' + (28 + ((i * 17) % 48)) + 'V-' + (99 + ((i * 7) % 33)) + '" opacity=".28"/>')}
 <circle r="107" stroke-dasharray="1 7" stroke-width="4" opacity=".6"/><circle r="117" opacity=".48"/>
 ${repeat(19, (i) => '<path transform="rotate(' + i * 137 + ') translate(0 -' + (63 + ((i * 71) % 64)) + ') scale(' + (0.15 + (i % 4) * 0.08) + ')" d="' + glint + '" fill="white"/>')}
 <g fill="url(#light)" stroke="${color(58, 14)}" stroke-width="3.5" stroke-linejoin="round">${motifs[kind](id, Number(num))}</g></g>
 <rect x="5" y="5" width="290" height="290" rx="18" opacity=".1" filter="url(#paper)"/>${trim(300, m)}
 ${studs ? repeat(4, (i) => '<path transform="translate(' + (i % 2 ? 287 : 13) + ' ' + (i > 1 ? 287 : 13) + ')" fill="#fff6d6" stroke="#53311a" stroke-width=".6" d="M0 -6 6 0 0 6 -6 0Z"/>') : ''}
 ${repeat(jewels, (i) => '<path transform="translate(' + (150 + (i - (jewels - 1) / 2) * 30) + ' ' + gemY + ')" fill="url(#gold)" stroke="#53311a" d="M0 -14 12 0 0 14 -12 0Z"/>')}`,
  )
}
