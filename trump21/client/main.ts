import './style.css'
import { version } from '../package.json'
import { cards, ids, cap, stays, protection, sum, maxHp, type Card } from '../shared/cards.ts'
import { Game, total, seats, other, type Step, type Seat, type Move } from '../shared/game.ts'
import { Table, face, type Theme } from './table.ts'
import { icon, type Icon } from './icons.ts'
import { read, save, snapshot, restore, type Record21, type Pending } from './storage.ts'
import { topHint } from '../shared/estimate.ts'
import { loadSession, putSession, listPage, fetchReplay, type Outcome } from './archive.ts'

const $ = (id: string) => document.getElementById(id)!
const app = $('app'),
  modal = $('modal') as HTMLDialogElement,
  opponentAction = $('opponentAction') as HTMLDialogElement,
  tip = $('tip')
const table = new Table()
let themes: Record<string, Theme>
const prefs = read('prefs', { theme: 'arcana', speed: 1, odds: true, quality: 1 })
const theme = () => themes[prefs.theme] ?? themes.arcana
const art = (id: string | number) => face(theme(), id)
const duration = (ms: number) => Math.round(ms / [1, 1.75, 3.4][prefs.speed])
let game: Game | null = null,
  replay: Record21 | null = null,
  cursor = 0,
  busy = false,
  token = 0,
  worker: Worker | undefined
let saved: Record21 | null = null
let latest: Record21 | null = null
let pending: Pending | undefined
// 结算演出：翻牌后分阶段揭晓胜负与扣血。show 覆盖侧栏显示，fresh 记录结算前的血量。
type Stage = 'suspense' | 'scores' | 'verdict' | 'damage'
let show: { stage: Stage; hp: Record<Seat, number>; winner: Seat | null } | undefined
let fresh: Record<Seat, number> | undefined
const calm = matchMedia('(prefers-reduced-motion: reduce)').matches
const button = (id: string, title: string, symbol?: Icon, cls = '', disabled = false) =>
  `<button data-do="${id}" class="${cls}" ${disabled ? 'disabled' : ''}>${symbol ? icon(symbol) : ''}${title}</button>`
const closeButton =
  '<button data-do="close" class="icon" aria-label="关闭">' + icon('close') + '</button>'
const brand = '<span class="brand"><img src="/mark.svg" alt="">TRUMP 21</span>'
function header(playing = false) {
  return (
    '<header>' +
    (playing ? button('home', '返回', 'back', 'subtle') + brand : brand) +
    '<nav>' +
    button('rules', '玩法', 'book') +
    button('atlas', '图鉴', 'cards') +
    (!playing ? button('records', '回放', 'history') : '') +
    button('settings', '设置', 'settings') +
    '</nav></header>'
  )
}
function mount(ms = 0, played?: Card) {
  table.mount($('stage'), game, theme(), [1, 1.5, 2][prefs.quality], ms, played)
}
function applyTheme() {
  const t = theme()
  document.documentElement.dataset.theme = prefs.theme
  for (const key of ['table', 'shade', 'panel', 'accent'] as const)
    document.documentElement.style.setProperty('--' + key, t[key])
}
function stop() {
  token++
  pending = undefined
  show = undefined
  fresh = undefined
  opponentAction.close()
  worker?.terminate()
  worker = undefined
  busy = false
  tip.hidden = true
  modal.close()
}
function home() {
  stop()
  game = null
  replay = null
  app.innerHTML = `<main class="home stone">${header()}<div class="hero"><section class="intro">
 <div class="eyebrow"><i></i> 王牌对战 <i></i></div><h1>TRUMP <em>21</em></h1>
 <div class="start">${button(saved ? 'resume' : 'new', (saved ? '继续对战' : '开始对战') + icon('arrow'), undefined, 'primary big')}
 ${saved ? button('restart', '新对局', undefined, 'outline big') : ''}</div>
 <span class="mode">人机对战　·　BRT</span></section>
 <div class="showcase"><div id="stage" role="img"></div></div></div>
 <footer><span>TRUMP 21 <b> / </b> V${version}</span><span>经典规则 <b>◆</b> ${theme().name}</span></footer></main>`
  mount()
}
function board() {
  app.innerHTML = `<main class="game">${header(true)}
 <div class="layout"><aside class="left"><section id="P2"></section><section id="P1"></section><section id="odds"></section></aside>
 <section class="board stone"><div id="round"></div>
 <div class="field"><div id="stage" role="img"></div><span id="privateCard" hidden>暗牌</span>
 <div id="middle"><div class="lane" id="laneP2"></div><div class="divider"></div><div class="lane" id="laneP1"></div></div><div id="flash"></div><div id="verdict" hidden aria-live="polite"></div></div>
 <div id="actions"></div></section>
 <aside class="right"><h3>${icon('cards')}我的王牌 <span id="count"></span></h3><div id="hand"></div><small>左键出牌　·　右键查看详情</small></aside></div></main>`
}
function cardButton(c: Card, action: string, disabled = false) {
  return `<button class="tile" data-card="${c}" data-do="${action}" aria-label="${cards[c][0]}" aria-disabled="${disabled}"><img draggable="false" alt="${cards[c][0]}" src="${art(c)}"></button>`
}
function details(c: Card) {
  const [name, r, desc] = cards[c]
  return `<img class="largeCard" src="${art(c)}" alt=""><div><small>${r}　·　${stays(c) ? '留场' : '即时'}</small><h2>${name}</h2><p>${desc}</p></div>`
}
function player(g: Game, s: Seat, hint = '') {
  const p = g[s],
    mine = s === 'P1',
    st = show,
    // 悬念阶段对手点数保持未揭晓、血量停在结算前的数值；判定后胜方发光、败方变暗。
    hidden = st ? st.stage === 'suspense' && !mine : !mine && !g.result,
    hp = st ? st.hp[s] : p.hp,
    role =
      st && st.winner && (st.stage === 'verdict' || st.stage === 'damage')
        ? st.winner === s
          ? ' win'
          : ' lose'
        : ''
  const score = hidden ? sum(p.open) + '+?' + (hint ? '<em>' + hint + '</em>' : '') : String(total(p))
  const turn = !pending && !g.result && g.turn === s
  const status =
    (g.stood === s || pending === 'finalStand') && !g.result ? '已停牌' : turn ? '行动中' : ''
  const shield = protection(p.active)
  // 本局若落败会被扣掉的血量：双方都提示，不预判胜负。结算后由演出接手。
  const peril = g.result ? 0 : Math.min(hp, Math.max(0, g.damage - shield))
  $(s).className = 'player' + (turn ? ' acting' : '') + role
  $(s).innerHTML =
    `<div class="identity"><strong>${s}</strong><b>${mine ? '你' : 'BRT'}</b><span class="status">${status}</span></div>
   <div class="vitals"><span class="life">♥ <b>${hp}</b> / ${maxHp}</span><span>护盾 ${shield}</span></div>
   <div class="meter" aria-hidden="true"><i style="width:${(hp / maxHp) * 100}%"></i>${peril ? `<b style="left:${((hp - peril) / maxHp) * 100}%;width:${(peril / maxHp) * 100}%"></b>` : ''}</div>
   <div class="scoreline"><span>王牌 ${p.hand.length}</span></div>`
  $('lane' + s).className = 'lane' + role
  $('lane' + s).innerHTML =
    `<span class="score ${!hidden && total(p) > g.target ? 'bust' : ''}">${score}<small>/${g.target}</small></span><div class="effects">` +
    p.active
      .map(
        (c) =>
          cardButton(c, 'detail:' + c) + (c === 'harvest' ? '<small>' + p.progress + '/2</small>' : ''),
      )
      .join('') +
    '</div>'
  const lane = $('lane' + s)
  lane.querySelectorAll<HTMLElement>('.tile').forEach((tile, i) => {
    const phase = g.round * 11 + i * 5 + (mine ? 1 : 4)
    tile.style.rotate = (i % 2 ? -1 : 1) * (mine ? 1 : -1) * (2 + 3 * Math.abs(Math.sin(phase))) + 'deg'
  })
  const effects = lane.querySelector('.effects')!
  effects.scrollLeft = effects.scrollWidth
}
function render(ms = 0, played?: Card) {
  const g = game!
  tip.hidden = true
  const enabled = !pending && !busy && !replay && !g.result && g.turn === 'P1'
  $('round').innerHTML =
    `<span>第 ${g.round} 小局　·　${g.opener} 先手</span><span>目标 <b>${g.target}</b> <i>✦</i> 伤害 <b>${g.damage}</b></span>`
  const { values, label } = g.estimate.predict(g.view('P1'))
  const instant = played && !stays(played) ? played : undefined
  $('middle').hidden = !!instant
  player(g, 'P2', prefs.odds && !show ? topHint(values) : '')
  player(g, 'P1')
  const high = Math.max(...values)
  const unequal = values.some((v) => v > 0 && v < high - 0.00001)
  $('odds').innerHTML = prefs.odds
    ? `<h3>${icon('eye')}对手暗牌</h3><small>${g.result ? '已揭晓' : label}</small><div class="oddsGrid">${values.map((p, i) => `<div class="${!p ? 'out' : p === high && unequal ? 'likely' : ''}" style="--chance:${unequal ? (p / high) * 100 : 0}%"><b>${i + 1}</b><span>${p ? (p < 0.001 ? '&lt;0.1%' : +(p * 100).toFixed(1) + '%') : '—'}</span></div>`).join('')}</div>`
    : ''
  $('odds').hidden = !prefs.odds
  const hand = $('hand'),
    n = g.P1.hand.length
  const scroll = hand.scrollTop
  hand.style.setProperty('--cols', String(n > 16 ? 5 : n > 9 ? 4 : 3))
  hand.innerHTML =
    g.P1.hand.map((c, i) => cardButton(c, 'use:' + i, !enabled)).join('') || '<p>暂无王牌</p>'
  hand.scrollTop = scroll
  $('count').textContent = n + ' / ' + cap
  if (replay) {
    $('actions').innerHTML =
      button('prev', '上一步', 'back', 'outline', !cursor) +
      '<span>回放 ' +
      cursor +
      ' / ' +
      replay.steps.length +
      (g.result ? ' · ' + outcome(g) : '') +
      '</span>' +
      button('forward', '下一步', 'arrow', 'primary', cursor === replay.steps.length)
  } else if (g.result && !busy)
    $('actions').innerHTML = button('result', '查看结算', undefined, 'primary')
  else
    $('actions').innerHTML =
      button('hit', '抽牌', 'plus', 'primary', !enabled || !g.canHit) +
      button('stand', '停牌', undefined, 'outline', !enabled) +
      '<small aria-live="polite">' +
      (show ? '揭晓中' : g.result
        ? '揭牌中'
        : pending || g.turn === 'P2'
          ? 'BRT 行动中'
          : busy
            ? '出牌中'
            : !g.canHit
              ? '无法抽牌，可出王牌或停牌'
              : '轮到你了') +
      '</small>'
  mount(ms, instant)
  if (pending && !busy && !opponentAction.open) showOpponentAction(g)
}
function showOpponentAction(g: Game) {
  const final = pending === 'finalStand'
  const last = g.log.at(-1)!
  const card = final ? undefined : last.card
  const picture = card ?? (!final && g.history.at(-1) === 'hit' ? g.P2.open.at(-1) : undefined)
  const title = final ? '停牌' : last.text
  const description = card ? cards[card][2] : final ? '双方均已停牌，确认后揭牌。' : ''
  $('actionBody').innerHTML =
    (picture ? `<img draggable="false" alt="" src="${art(picture)}">` : '') +
    `<span><strong id="actionTitle">${title}</strong>${description ? '<span>' + description + '</span>' : ''}</span>`
  opponentAction.showModal()
}
function confirmOpponentAction(event: Event) {
  event.preventDefault()
  event.stopPropagation()
  if (!opponentAction.open || !game || !pending || busy || replay) return
  const reveal = pending === 'finalStand'
  pending = undefined
  opponentAction.close()
  if (reveal) {
    const g = game!,
      before = { P1: g.P1.hp, P2: g.P2.hp }
    g.step('stand')
    fresh = g.result ? before : undefined
  }
  persist()
  if (reveal) void animate(820)
  else void advance(++token)
}
// Native modal backdrops deliver outside clicks to the dialog itself.
opponentAction.onclick = confirmOpponentAction
opponentAction.oncancel = confirmOpponentAction
const queue: Record21[] = []
let saving: Promise<void> | undefined
function flush() {
  if (saving) return saving
  saving = (async () => {
    while (queue.length) {
      await putSession(queue[0])
      queue.shift()
    }
    $('retrySave').hidden = true
  })()
    .catch(() => {
      $('retrySave').hidden = false
    })
    .finally(() => {
      saving = undefined
    })
  return saving
}
window.addEventListener('online', () => void flush())
window.addEventListener('beforeunload', (e) => {
  if (queue.length && !$('retrySave').hidden) {
    e.preventDefault()
    e.returnValue = true
  }
})
function persist() {
  const g = game!,
    record = snapshot(g, pending)
  if (g.result?.over) {
    latest = record
    saved = null
  } else saved = record
  queue.push(record)
  void flush()
}
function begin(resume = false) {
  stop()
  replay = null
  latest = null
  game = resume && saved ? restore(saved) : new Game(crypto.getRandomValues(new Uint32Array(1))[0])
  pending = resume ? saved?.pending : undefined
  board()
  if (!resume) persist()
  animate(610)
}
const wait = (ms: number) => new Promise<void>((r) => setTimeout(r, ms))
function land(seat: Seat, ms: number) {
  const tile = $('lane' + seat).querySelector<HTMLElement>('.tile:last-of-type')!
  const flash = $('flash')
  const rect = tile.getBoundingClientRect(),
    field = flash.getBoundingClientRect()
  const impact = Math.round(ms * 0.58)
  // Lift a copy outside the scrollable lane so its shadow isn't clipped.
  const falling = tile.cloneNode(true) as HTMLElement
  falling.removeAttribute('data-do')
  falling.inert = true
  Object.assign(falling.style, {
    position: 'absolute',
    visibility: 'hidden',
    left: rect.left - field.left + (rect.width - tile.offsetWidth) / 2 + 'px',
    top: rect.top - field.top + (rect.height - tile.offsetHeight) / 2 + 'px',
    width: tile.offsetWidth + 'px',
  })
  flash.append(falling)
  tile.animate([{ visibility: 'hidden' }, { visibility: 'hidden' }], impact)
  falling.animate(
    [
      {
        visibility: 'visible',
        transform: 'perspective(480px) translateY(-12px) translateZ(112px)',
        filter: 'drop-shadow(5px 20px 8px #0009)',
      },
      {
        visibility: 'visible',
        transform: 'perspective(480px) translateY(0) translateZ(0)',
        filter: 'drop-shadow(0 0 0 transparent)',
      },
    ],
    { duration: impact, easing: 'cubic-bezier(.43,0,.8,.45)' },
  )
  $('middle')
    .querySelectorAll<HTMLElement>('.tile')
    .forEach((other, i) => {
      const power = other === tile ? 2.6 : 1.4
      other.animate(
        [0, 1, -0.78, 0.48, -0.28, 0.14, 0].map((k) => ({
          transform: `translate(${(i % 2 ? -1 : 1) * power * k * 0.6}px, ${-power * k}px) rotate(${power * k * 0.6}deg)`,
        })),
        { delay: impact, duration: ms - impact },
      )
    })
}
async function animate(base: number, played?: Card, seat?: Seat) {
  const run = ++token
  busy = true
  // 刚结算的一局：翻牌期间先按悬念阶段显示，揭牌后再走演出。
  if (fresh && game!.result) {
    if (calm) fresh = undefined
    else show = { stage: 'suspense', hp: fresh, winner: game!.result.winner }
  }
  const ms = duration(base)
  render(ms, played)
  const flash = $('flash')
  if (played && stays(played)) {
    land(seat!, ms)
  } else if (played) {
    flash.innerHTML = '<div><span>' + seat + ' · ' + cards[played][0] + '</span></div>'
    flash.firstElementChild!.animate(
      [
        { opacity: 0, transform: 'translateY(' + (seat === 'P2' ? -60 : 60) + 'px) scale(.65)' },
        { opacity: 1, transform: 'none', offset: 0.2 },
        { opacity: 1, transform: 'none', offset: 0.75 },
        { opacity: 0, transform: 'scale(.9)' },
      ],
      { duration: ms, fill: 'both' },
    )
  }
  await wait(ms)
  if (run !== token) return
  flash.replaceChildren()
  while (modal.open && run === token) await wait(100)
  if (run !== token) return
  if (show && game!.result) {
    if (!(await showdown(run))) return
    fresh = undefined
  }
  await advance(run)
}
async function advance(run: number) {
  const g = game!
  busy = false
  render()
  if (pending) return
  if (g.result) {
    result()
    return
  }
  if (g.turn === 'P2') {
    busy = true
    render()
    await wait(duration(450))
    if (run !== token) return
    worker ??= new Worker(new URL('./ai.worker.ts', import.meta.url), { type: 'module' })
    worker.onerror = () => {
      if (run === token) {
        home()
        message('人机线程启动失败。进度已保留，请刷新后继续。')
      }
    }
    worker.onmessage = async ({ data }: { data: Move }) => {
      while (modal.open && run === token) await wait(100)
      if (run === token) act(data)
    }
    worker.postMessage(g.view('P2'))
  }
}
// 结算演出：悬念停顿 → 亮点数 → 判定横幅与胜方喝彩 → 败方扣血。点击牌桌空白处可跳过。
async function showdown(run: number) {
  const g = game!,
    r = g.result!,
    banner = document.getElementById('verdict')
  let skip = false
  const onSkip = (e: Event) => {
    if ((e.target as Element).closest('button, dialog, a, select, input')) return
    skip = true
  }
  document.addEventListener('pointerdown', onSkip)
  document.addEventListener('keydown', onSkip)
  const hold = async (ms: number) => {
    let left = ms
    while (run === token && !skip && left > 0) {
      if (modal.open) {
        await wait(100)
        continue
      }
      const t = performance.now()
      await wait(Math.min(30, left))
      left -= performance.now() - t
    }
    return run === token
  }
  const stage = async (s: Stage, ms: number, after?: () => void) => {
    show!.stage = s
    render()
    after?.()
    return hold(duration(ms))
  }
  let ok = await stage('suspense', 350)
  if (ok)
    ok = await stage('scores', 450, () => {
      for (const s of seats) $('lane' + s).querySelector('.score')?.classList.add('pop')
    })
  if (ok)
    ok = await stage('verdict', 500, () => {
      if (!banner) return
      const title = r.winner
        ? (r.winner === 'P1' ? '你' : 'BRT') + (r.over ? '赢得整场' : '赢下本局')
        : '平局'
      banner.className = r.winner === 'P1' ? 'win' : r.winner ? 'lose' : ''
      banner.innerHTML =
        `<div><h2>${title}</h2><p>P1 ${total(g.P1)} : ${total(g.P2)} P2　·　目标 ${g.target}</p></div>`
      banner.hidden = false
    })
  if (ok && r.winner && !skip) {
    show!.stage = 'damage'
    const loser = other(r.winner),
      from = show!.hp[loser],
      to = g[loser].hp,
      panel = $(loser),
      meter = panel.querySelector<HTMLElement>('.meter i')!,
      num = panel.querySelector<HTMLElement>('.life b')!,
      absorbed = Math.max(0, g.damage - r.loss),
      // 扣血数字飘在败方牌面上方，比侧栏提示更醒目。
      hit = document.createElement('div')
    hit.className = 'hit ' + (loser === 'P2' ? 'top' : 'bottom')
    hit.style.animationDuration = duration(950) + 'ms'
    hit.innerHTML =
      '<strong>' +
      (r.loss ? '-' + r.loss : '0') +
      '</strong>' +
      (absorbed ? '<small>护盾抵消 ' + absorbed + '</small>' : '')
    $('flash').parentElement!.append(hit)
    meter.style.width = (to / maxHp) * 100 + '%'
    const step = duration(700) / Math.max(1, from - to)
    for (let v = from; v > to && ok && !skip; v--) {
      num.textContent = String(v - 1)
      ok = await hold(step)
    }
    show!.hp[loser] = to
    num.textContent = String(to)
    if (ok) ok = await hold(duration(250))
    hit.remove()
  }
  if (banner) banner.hidden = true
  document.removeEventListener('pointerdown', onSkip)
  document.removeEventListener('keydown', onSkip)
  if (run === token) show = undefined
  return ok
}
function act(step: Step) {
  const g = game!,
    seat = g.turn,
    played = typeof step === 'number' ? g[seat].hand[step] : undefined
  // A second stand would reveal the hidden card. Wait for confirmation first.
  if (seat === 'P2' && step === 'stand' && g.stood === 'P1') {
    pending = 'finalStand'
    busy = false
    persist()
    render()
    return
  }
  const before = { P1: g.P1.hp, P2: g.P2.hp }
  g.step(step)
  fresh = g.result ? before : undefined
  if (seat === 'P2' && step !== 'next') pending = 'action'
  persist()
  animate(
    played ? (stays(played) ? 760 : 1150) : g.result ? 820 : step === 'stand' ? 320 : 560,
    played,
    seat,
  )
}
function outcome(g: Game) {
  const r = g.result!
  return r.winner ? (r.winner === 'P1' ? '你' : 'BRT') + (r.over ? '赢得整场' : '赢得本局') : '本局平局'
}
function result() {
  const g = game!,
    r = g.result!
  dialog(
    outcome(g),
    `<p>第 ${g.round} 小局　·　目标 ${g.target}　·　实际伤害 ${r.loss}</p>
 ${(['P2', 'P1'] as Seat[]).map((s) => '<div class="summary"><b>' + s + '</b><div>' + [g[s].hidden, ...g[s].open].map((n) => '<img src="' + art(n) + '" alt="' + n + '">').join('') + '</div><strong>' + total(g[s]) + ' 点</strong><span>♥ ' + g[s].hp + '</span></div>').join('')}
 <div class="row">${button('home', '返回菜单', undefined, 'outline')}${r.over ? button('export', '导出回放', 'download', 'outline') : ''}${button(r.over ? 'new' : 'next', r.over ? '再来一场' : '下一局 · ' + (g.opener === 'P1' ? 'P2' : 'P1') + ' 先手', 'arrow', 'primary')}</div>`,
  )
}
function dialog(title: string, html: string, wide = false) {
  tip.hidden = true
  modal.className = wide ? 'wide' : ''
  document.body.append(tip)
  modal.innerHTML = '<div class="dialogHead"><h2>' + title + '</h2>' + closeButton + '</div>' + html
  if (!modal.open) modal.showModal()
}
function message(text: string) {
  dialog('提示', '<p>' + text + '</p>')
}
function settings() {
  const select = (key: string, names: string[], v: number) =>
    '<select data-pref="' +
    key +
    '">' +
    names
      .map((n, i) => '<option value="' + i + '" ' + (i === v ? 'selected' : '') + '>' + n + '</option>')
      .join('') +
    '</select>'
  dialog(
    '游戏设置',
    `<label>牌桌主题${select(
      'theme',
      Object.values(themes).map((t) => t.name),
      Object.keys(themes).indexOf(prefs.theme),
    )}</label>
 <label>动画速度${select('speed', ['正常', '快速', '极速'], prefs.speed)}</label>
 <label>渲染精度${select('quality', ['低', '标准', '高'], prefs.quality)}</label>
 <label>显示暗牌概率<input type="checkbox" data-pref="odds" ${prefs.odds ? 'checked' : ''}></label><div class="row">${button('close', '完成', undefined, 'primary')}</div>`,
  )
}
modal.onclose = () => {
  tip.hidden = true
  document.body.append(tip)
}
modal.onchange = (e) => {
  const input = e.target as HTMLInputElement,
    key = input.dataset.pref
  if (key === 'theme') prefs.theme = Object.keys(themes)[+input.value]
  if (key === 'speed' || key === 'quality') prefs[key] = +input.value
  if (key === 'odds') prefs.odds = input.checked
  save('prefs', prefs)
  applyTheme()
  if (game) render()
  else {
    document.querySelector('footer span:last-child')!.textContent = '经典规则　◆　' + theme().name
    mount()
  }
}
function atlas() {
  dialog(
    '王牌图鉴 · 26',
    `<div class="atlas">${ids.map((c) => cardButton(c, 'detail:' + c)).join('')}</div>`,
    true,
  )
}
const categories = { all: '全部', win: 'BRT 胜利', loss: 'BRT 失败' }
async function history(outcome: Outcome = 'all', page = 1) {
  dialog('服务器回放', '<p>正在读取回放…</p>')
  const loading = modal.firstChild
  try {
    await flush()
    const { items, limit, pageSize, total, counts } = await listPage(page, outcome)
    if (!modal.open || modal.firstChild !== loading) return
    const pages = Math.max(1, Math.ceil(total / pageSize))
    dialog(
      '服务器回放',
      `<p>服务器按归档顺序保留最近 ${limit} 场，胜负共用额度。</p>
      <div class="recordFilters" role="group" aria-label="按 BRT 胜负筛选">${(Object.keys(categories) as Outcome[]).map((key) => `<button data-do="records:${key}" aria-pressed="${outcome === key}">${categories[key]} <b>${counts[key]}</b></button>`).join('')}</div>` +
        (items
          .map(
            (r) =>
              `<div class="record"><span>${new Date(r.date).toLocaleString('zh-CN')} · ${r.winner === 'P2' ? categories.win : categories.loss} · ${r.steps} 步</span>${button('watch:' + r.id, '查看', 'play', 'outline')}${button('save:' + r.id, '导出', 'download', 'outline')}</div>`,
          )
          .join('') || '<p>本页暂无回放。</p>') +
        (pages > 1 || page > 1
          ? '<div class="row">' +
            button('records:' + outcome + ':' + (page - 1), '上一页', undefined, 'outline', page === 1) +
            page +
            ' / ' +
            pages +
            button(
              'records:' + outcome + ':' + (page + 1),
              '下一页',
              undefined,
              'outline',
              page >= pages,
            ) +
            '</div>'
          : ''),
      true,
    )
    modal.scrollTop = 0
  } catch {
    if (modal.open && modal.firstChild === loading) message('服务器回放暂时不可用，请稍后重试。')
  }
}
async function openRecord(id: number, exportFile: boolean) {
  const panel = modal.firstChild
  try {
    const r = await fetchReplay(id)
    if (!modal.open || modal.firstChild !== panel) return
    if (exportFile) return download(r)
    stop()
    replay = r
    cursor = 0
    game = restore(r, 0)
    board()
    render()
  } catch {
    if (modal.open && modal.firstChild === panel) message('无法读取该场回放，请刷新列表后重试。')
  }
}
function download(r: Record21) {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob([JSON.stringify(r)], { type: 'application/json' }))
  a.download = 'trump21-' + r.date + '.json'
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}
function rules() {
  dialog(
    '玩法说明',
    `<h4>赢下整场</h4><p>双方各有 ${maxHp} 点生命。你是 P1，第一小局先手，之后逐局交替。让对方生命降至 0 即获胜。</p>
 <h4>接近目标</h4><p>双方共享 1 至 11 各一张数字牌，各有一张暗牌和一张明牌。默认目标为 21。未爆牌者优先，同样爆牌或都未爆牌时，更接近目标者胜。同点平局。</p>
 <h4>轮到你时</h4><p>可连续打出王牌，再抽牌或停牌。爆牌仍可行动。明牌合计超过目标或牌堆为空时不能抽牌。双方连续停牌即揭牌，出王牌或抽牌会打断连续停牌。</p>
 <h4>留牌与伤害</h4><p>开局发 4 张王牌，之后每局再补当前小局数张（首局合计 5 张，第 2 局再补 2 张，依此类推）。未用的手牌跨局保留，上限 ${cap} 张。每小局基础伤害等于小局数，双方留场的加伤牌再叠加，被破坏后相应加成立即消失。护盾只保护自己。</p>
 <p>对手每次行动后会弹出提示，点击框内或框外任意位置即可确认。对手点数旁的括号显示唯一最可能的暗牌及其概率，并列时省略。</p>
 <p>悬停预览，左键出牌，右键查看详情。暗牌预测先排除已知数字，再参考完美抽牌结果，以及对手每次抽牌和停牌时的爆牌风险。开局缺乏线索时等概率，之后的估计可能有误。可在设置中关闭。</p>`,
  )
}
document.addEventListener('click', (e) => {
  const b = (e.target as Element).closest<HTMLButtonElement>('button[data-do]')
  if (!b || b.disabled || b.getAttribute('aria-disabled') === 'true') return
  const [cmd, id, page] = b.dataset.do!.split(':')
  tip.hidden = true
  switch (cmd) {
    case 'close':
      modal.close()
      break
    case 'home':
      home()
      break
    case 'new':
      begin()
      break
    case 'resume':
      begin(true)
      break
    case 'restart':
      dialog(
        '开始新对局？',
        '<p>这会替换当前未完成的对局。</p><div class="row">' +
          button('close', '取消', undefined, 'outline') +
          button('new', '开始新对局', undefined, 'primary') +
          '</div>',
      )
      break
    case 'rules':
      rules()
      break
    case 'atlas':
      atlas()
      break
    case 'settings':
      settings()
      break
    case 'records':
      void history(id as Outcome, page ? +page : 1)
      break
    case 'retrySave':
      void flush()
      break
    case 'detail': {
      const back = !!modal.querySelector('.atlas')
      dialog(
        '王牌详情',
        '<div class="detail">' +
          details(id as Card) +
          '</div>' +
          (back ? button('atlas', '返回图鉴', 'back', 'outline') : ''),
      )
      break
    }
    case 'result':
      result()
      break
    case 'export':
      if (latest) download(latest)
      break
    case 'save':
    case 'watch':
      void openRecord(+id, cmd === 'save')
      break
    case 'prev':
    case 'forward':
      if (replay) {
        cursor += cmd === 'prev' ? -1 : 1
        game = restore(replay, cursor)
        render(duration(240))
      }
      break
    case 'next':
      modal.close()
      act('next')
      break
    case 'use':
    case 'hit':
    case 'stand':
      if (game && !pending && !replay && !busy && !game.result && game.turn === 'P1')
        act(cmd === 'use' ? +id : cmd)
      break
  }
})
document.addEventListener('contextmenu', (e) => {
  const b = (e.target as Element).closest<HTMLElement>('[data-card]')
  if (!b) return
  e.preventDefault()
  if (modal.open) b.click()
  else dialog('王牌详情', '<div class="detail">' + details(b.dataset.card as Card) + '</div>')
})
document.addEventListener('pointermove', (e) => {
  const b = (e.target as Element).closest<HTMLElement>('[data-card]')
  if (!b || (modal.open && !b.closest('.atlas'))) {
    tip.hidden = true
    return
  }
  const id = b.dataset.card as Card
  if (tip.dataset.id !== id || tip.hidden) {
    tip.dataset.id = id
    tip.innerHTML = details(id)
  }
  const host = modal.open ? modal : document.body
  if (tip.parentElement !== host) host.append(tip)
  tip.hidden = false
  const rect = (b.closest('#hand') ?? b).getBoundingClientRect()
  tip.style.left =
    (rect.left > tip.offsetWidth + 20 ? rect.left - tip.offsetWidth - 14 : rect.right + 14) + 'px'
  tip.style.top =
    Math.max(8, Math.min(innerHeight - tip.offsetHeight - 8, b.getBoundingClientRect().top)) + 'px'
})
document.addEventListener('scroll', () => (tip.hidden = true), true)
document.documentElement.onmouseleave = () => (tip.hidden = true)
Promise.all([fetch('/themes.json').then((r) => r.json()), loadSession()])
  .then(([t, session]) => {
    saved = session.active
    themes = t
    if (!Object.hasOwn(themes, prefs.theme)) prefs.theme = 'arcana'
    applyTheme()
    home()
    if (session.warning) message('部分旧存档未能迁移，原数据已保留。请检查服务器后刷新重试。')
  })
  .catch(() => (app.textContent = '无法连接游戏或存档服务，请通过本地启动脚本运行并刷新页面。'))
