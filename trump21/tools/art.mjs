import { mkdirSync, writeFileSync } from 'node:fs'
import { cards, ids, numbers } from '../shared/cards.ts'
// Generate the original placeholder set only into an explicitly chosen directory.
const dir = process.argv[2]
if (!dir) throw Error('Choose an empty output directory')
mkdirSync(dir, { recursive: true })
const repeat = (n, fn) => Array.from({ length: n }, (_, i) => fn(i)).join('')
function save(id, body) {
  writeFileSync(
    dir + '/' + id + '.svg',
    '<svg xmlns="http://www.w3.org/2000/svg" width="600" height="840" viewBox="0 0 300 420">' +
      body +
      '</svg>',
    { flag: 'wx' },
  )
}
const diamond = '<path d="M0 -7 5 0 0 7 -5 0Z"/>'
const frame = (fill) => '<rect width="300" height="420" rx="17" fill="' + fill + '"/>'
for (const n of numbers) {
  const corner =
    '<text x="32" y="52" text-anchor="middle" font-family="Times New Roman,serif" font-size="38">' +
    n +
    '</text><g transform="translate(32 68)">' +
    diamond +
    '</g>'
  save(
    n,
    frame('#ffffff') +
      (n === 6 || n === 9 ? '<path d="M125 291H175" stroke="#121513" stroke-width="4"/>' : '') +
      '<g fill="#121513">' +
      corner +
      '<g transform="rotate(180 150 210)">' +
      corner +
      '</g><text x="150" y="274" text-anchor="middle" font-family="Times New Roman,serif" font-size="196" letter-spacing="-6">' +
      n +
      '</text></g><path d="M64 30H248Q270 30 270 52V321 M236 390H52Q30 390 30 368V99" fill="none" stroke="#b6a987" stroke-width="1.1"/>',
  )
}
const rays = repeat(
  72,
  (i) => '<path transform="rotate(' + i * 5 + ')" d="M0 64V' + (i % 3 ? 81 : 92) + '"/>',
)
save(
  'back',
  frame('#f4e6bc') +
    `<defs><pattern id="p" patternUnits="userSpaceOnUse" width="30" height="42"><path fill="none" stroke="#c7a55b" stroke-width=".8" d="M15 0 30 21 15 42 0 21Z M-15 0 0 21 -15 42 M45 0 30 21 45 42"/><path fill="#d8b765" d="M15 16 18 21 15 26 12 21Z"/></pattern></defs>
<rect x="6" y="6" width="288" height="408" rx="12" fill="#143f34"/><rect x="14" y="14" width="272" height="392" rx="8" stroke="#e9c677" stroke-width="2" fill="url(#p)"/>
<g stroke="#edca78" fill="#10362e" transform="translate(150 210)"><path stroke-width="3" d="M0 -171 122 0 0 171 -122 0Z"/><path d="M0 -158 114 0 0 158 -114 0Z"/>${rays}<circle r="61" stroke-width="2"/><circle r="54"/><g fill="#edca78" transform="translate(0 -115)">${diamond}</g><g fill="#edca78" transform="translate(0 115)">${diamond}</g><text y="23" fill="#edca78" stroke="none" text-anchor="middle" font-family="Times New Roman,serif" font-size="70">21</text></g>`,
)
const motifs = {
  sword:
    'M-32 31 23 -34 36 -38 33 -22 -26 36 M-35 10 -10 35 M-36 36 -24 24 M-34 -33 -24 -30 -8 -12 M10 9 34 35 M11 34 35 11',
  minus: 'M-23 -39H24V35H-23Z M-34 -27V44H16 M-13 0H14',
  undo: 'M-40 -5H12A23 23 0 1 1 12 41H-12 M-14 -30 -40 -5 -14 20',
  swap: 'M-42 -15H39L19 -35 M42 15H-39L-19 35',
  cycle: 'M-36 -6A37 37 0 0 1 32 -17L39 -6 M39 -28V-6H17 M36 6A37 37 0 0 1 -32 17L-39 6 M-39 28V6H-17',
  shield: 'M0 -43Q16 -31 35 -30V-6Q35 24 0 44Q-35 24 -35 -6V-30Q-16 -31 0 -43Z',
  break: 'M-8 -39H-30V39H-5L7 3 -8 8 6 -39H30V39H13',
  burst:
    'M0 -44 9 -15 32 -32 16 -9 45 0 16 9 32 32 9 15 0 44 -9 15 -32 32 -15 9 -44 0 -15 -9 -32 -32 -9 -15Z',
  star: 'M0 -47 10 -12 40 0 10 12 0 47 -10 12 -40 0 -10 -12Z M-30 -30 -19 -19 M30 -30 19 -19 M-30 30 -19 19 M30 30 19 19',
  heart: 'M0 38 -34 3C-60 -26 -21 -56 0 -21C21 -56 60 -26 34 3Z',
  crown: 'M-40 -23 -19 -4 0 -36 19 -4 40 -23 29 22H-29Z M-28 32H28',
  target: 'M0 -45V-31 M0 45V31 M-45 0H-31 M45 0H31 M0 -37A37 37 0 1 1 -0.01 -37',
  leaf: 'M-32 39 21 -17 M-18 25Q-48 -24 34 -38Q43 43 -18 25Z M-3 10 -6 -14 M7 0 22 0',
}
for (const id of ids) {
  const [name, r, _, icon, v] = cards[id]
  const [bg, ink] = {
    普通: ['#f5ebd3', '#2c5144'],
    强力: ['#dbe8f1', '#304f75'],
    稀有: ['#f9dd9e', '#804825'],
  }[r]
  const center = ['number', 'target', 'shield', 'cycle'].includes(icon)
  save(
    id,
    frame(bg) +
      `<g fill="${ink}" text-anchor="middle" font-family="Microsoft YaHei, sans-serif"><rect x="11" y="11" width="278" height="398" rx="11" stroke="${ink}" stroke-width="2" fill="none"/><g transform="translate(150 145)" stroke="${ink}" fill="none">
 <circle r="101" stroke-width="1.5"/><circle r="94" stroke-dasharray="1 6"/>${repeat(32, (i) => '<path transform="rotate(' + i * 11.25 + ')" d="M0 71V87"/>')}
 <path d="M0 -76 76 0 0 76 -76 0Z" opacity=".4"/><path d="${motifs[icon] || ''}" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/></g>
 <text x="150" y="${center ? (icon === 'number' ? 180 : 159) : 238}" font-family="Times New Roman,serif" font-size="${icon === 'number' ? 105 : 42}" font-weight="bold">${v}</text>
 <text x="150" y="320" font-weight="bold" font-size="${name.length > 3 ? 51 : 57}">${name}</text>
 <path d="M54 364H103M197 364H246" stroke="${ink}" stroke-width="2"/><text x="150" y="375" font-size="29">${r}</text></g>`,
  )
}
