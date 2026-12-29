import { chromium } from 'playwright-core'
import { preview } from 'vite'
import { mkdirSync } from 'node:fs'
import assert from 'node:assert/strict'
import { Game } from '../shared/game.ts'
import { snapshot } from '../client/storage.ts'
mkdirSync('.qa', { recursive: true })
process.env.TRUMP21_TEST_MEMORY = '1'
const server = await preview({ preview: { host: '127.0.0.1', port: 0, open: false } })
let browser
try {
  browser = await chromium.launch({
    channel: process.env.BROWSER_CHANNEL || 'msedge',
    headless: true,
    args: ['--enable-unsafe-swiftshader', '--use-angle=swiftshader'],
  })
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } })
  await page.addInitScript(() => {
    crypto.getRandomValues = (a) => {
      a[0] = 13
      return a
    }
  })
  const errors = []
  page.on('pageerror', (e) => errors.push(String(e)))
  page.on('console', (m) => {
    if (m.type() === 'error') errors.push(m.text())
  })
  page.setDefaultTimeout(7500)
  const click = (cmd) =>
    page
      .locator('[data-do="' + cmd + '"]')
      .last()
      .click()
  const snap = async (name) => {
    await page.waitForTimeout(900)
    await page.screenshot({ path: '.qa/' + name + '.png' })
  }
  await page.goto('http://127.0.0.1:' + server.httpServer.address().port)
  const session = async () =>
    (
      await page.evaluate(async () =>
        (await fetch('/api/replays/session', { headers: { 'X-Trump21': '1' } })).json(),
      )
    ).active
  await page.locator('[data-do=new]').waitFor()
  await snap('home')
  assert.match(await page.locator('footer').textContent(), /V0\.3\.0/)
  assert.equal(await page.locator('#stage canvas').count(), 1, 'WebGL 2 renderer')
  assert.equal(await page.locator('.intro p').count(), 0)
  const artwork = (await page.locator('.showcase #stage').getAttribute('aria-label')).split('、')
  assert.equal(artwork.length, 9)
  for (const face of ['暗牌', '4', '7', '11']) assert.ok(artwork.includes(face))
  await click('atlas')
  assert.equal(await page.locator('.atlas button').count(), 26)
  await snap('atlas')
  await click('detail:swap_hidden')
  await click('close')
  await click('settings')
  await page.locator('[data-pref=speed]').selectOption('2')
  await page.locator('[data-pref=theme]').selectOption('1')
  await page.locator('[data-pref=theme]').selectOption('0')
  await click('close')
  await click('new')
  await snap('game')
  assert.equal(await page.locator('#log').count(), 0)
  assert.equal(await page.locator('.left .player').count(), 2)
  assert.equal(await page.locator('#laneP2 .score').textContent(), '9+?/21')
  assert.equal(await page.locator('#laneP1 .score').textContent(), '11/21')
  const rect = await page.locator('#hand button').first().boundingBox()
  assert.ok(Math.abs(rect.width - rect.height) < 1)
  assert.equal(await page.locator('#stage').getAttribute('aria-label'), '7、4、暗牌、9')
  await page.locator('#hand button').first().hover()
  await page.locator('#tip:visible').waitFor()
  await snap('hover')
  await page.locator('#hand button').first().click({ button: 'right' })
  await page.locator('.detail').waitFor()
  await click('close')
  await page.evaluate(() => {
    window.landing = []
    const animate = Element.prototype.animate
    Element.prototype.animate = function (frames, options) {
      if (this.matches('.tile')) window.landing.push({ holder: this.parentElement.id, frames, options })
      return animate.call(this, frames, options)
    }
  })
  await click('use:0')
  await snap('shield')
  const motions = await page.evaluate(() => window.landing)
  assert.ok(motions.some((m) => m.holder === 'flash' && m.frames[0].transform.includes('translateZ')))
  assert.ok(motions.some((m) => m.options.delay && m.frames.length > 3))
  assert.notEqual(await page.locator('#laneP1 .tile').evaluate((e) => e.style.rotate), '')
  await page.locator('#laneP1 [data-card=shield_plus]').hover()
  await page.locator('#tip:visible').waitFor()
  assert.match(await page.locator('#tip').textContent(), /护盾二/)
  const anchor = await page.locator('#privateCard').boundingBox()
  await click('hit')
  const popup = page.locator('#opponentAction[open]')
  await popup.waitFor({ timeout: 30000 })
  const pending = await popup.locator('#actionTitle').textContent()
  assert.equal(pending, '抽到 11')
  assert.equal(await popup.evaluate((d) => d.getAnimations({ subtree: true }).length), 0)
  assert.match(await popup.evaluate((d) => getComputedStyle(d, '::backdrop').backdropFilter), /blur\(/)
  assert.equal(await page.locator('#laneP2 .score').textContent(), '20+?(1|22.9%)/21')
  await snap('confirm')
  assert.equal(await page.locator('[data-do=stand]:enabled').count(), 0)
  assert.equal((await page.locator('#privateCard').boundingBox()).x, anchor.x)
  await page.reload()
  await click('resume')
  await popup.waitFor()
  assert.equal(await popup.locator('#actionTitle').textContent(), pending)
  // A backdrop click over a playable card must confirm only, never play it.
  const handCard = await page.locator('#hand button').first().boundingBox()
  await page.mouse.click(handCard.x + handCard.width / 2, handCard.y + handCard.height / 2)
  await popup.waitFor({ state: 'hidden' })
  await page.waitForSelector('[data-do=stand]:enabled')
  assert.equal(await page.locator('#hand button').count(), 3)
  assert.deepEqual((await session()).steps, [0, 'hit', 'hit'])
  await snap('board')
  assert.ok((await page.locator('#odds .likely').count()) > 0)
  await page.setViewportSize({ width: 1280, height: 720 })
  await snap('compact')
  await click('settings')
  await page.locator('[data-pref=odds]').uncheck()
  await click('close')
  assert.equal(await page.locator('#odds').isVisible(), false)
  assert.equal(await page.locator('#laneP2 .score').textContent(), '20+?/21')
  const observed = new Set()
  let rounds = 0,
    finished = false
  for (let i = 0; i < 250; i++) {
    const control = page.locator(
      'dialog[open] [data-do=next],dialog[open] [data-do=new],[data-do=stand]:enabled,#opponentAction[open]',
    )
    await control.first().waitFor({ timeout: 30000 })
    const action = await control.first().getAttribute('data-do')
    if (await popup.count()) {
      const data = await session()
      const move = data.pending === 'finalStand' ? 'finalStand' : data.steps.at(-1)
      const kind = typeof move === 'number' ? 'trump' : move
      if (kind === 'trump' && !observed.has(kind)) {
        await snap('opponent')
        assert.ok(await popup.locator('#actionTitle + span').textContent())
      }
      observed.add(kind)
      assert.equal(await page.locator('#modal[open]').count(), 0)
      assert.match(await page.locator('#laneP2 .score').textContent(), /\+\?\//)
      if (kind === 'trump') await popup.locator('img').click()
      else if (kind === 'stand') await page.mouse.click(10, 10)
      else await popup.locator('#actionTitle').click()
      continue
    }
    if (action === 'new') {
      finished = true
      break
    }
    if (action === 'next') {
      rounds++
      if (rounds === 1) await snap('result')
    }
    await click(action)
  }
  assert.ok(finished && rounds > 0)
  assert.deepEqual(observed, new Set(['trump', 'hit', 'stand', 'finalStand']))
  console.log('Confirmed opponent actions', [...observed])
  const dl = page.waitForEvent('download')
  await click('export')
  assert.match((await dl).suggestedFilename(), /trump21-/)
  await click('home')
  assert.equal(await page.locator('.showcase #stage').getAttribute('aria-label'), artwork.join('、'))
  await click('records')
  await page.locator('[data-do^="watch:"]').first().waitFor()
  assert.equal(await session(), null)
  assert.deepEqual(
    await page.evaluate(() => [
      localStorage.getItem('trump21.active'),
      localStorage.getItem('trump21.records'),
    ]),
    [null, null],
  )
  assert.match(await page.locator('#modal').textContent(), /10000/)
  await page.locator('[data-do^="watch:"]').first().click()
  await click('forward')
  await click('prev')
  // A legal sequence of consecutive stands accumulates a full hand without test hooks in the app.
  let full
  for (let seed = 0; seed < 100 && !full; seed++) {
    const g = new Game(seed)
    while (g.round < 13) {
      g.step('stand')
      g.step('stand')
      if (g.result.over) break
      g.step('next')
    }
    if (g.round === 13) full = snapshot(g)
  }
  assert.ok(full)
  const oldGame = new Game(77)
  while (!oldGame.result?.over) oldGame.step(oldGame.result ? 'next' : 'stand')
  await page.evaluate(
    ([r, old]) => {
      localStorage.setItem('trump21.active', JSON.stringify(r))
      localStorage.setItem('trump21.records', JSON.stringify([old, old]))
    },
    [full, snapshot(oldGame)],
  )
  await page.reload()
  await click('records')
  await page.locator('.record').nth(1).waitFor()
  assert.equal(await page.locator('.record').count(), 2)
  await snap('replays')
  for (const [filter, label] of [
    ['win', 'BRT 胜利'],
    ['loss', 'BRT 失败'],
  ]) {
    await click('records:' + filter)
    await page.locator(`[data-do="records:${filter}"][aria-pressed=true]`).waitFor()
    assert.equal(await page.locator('.record').count(), 1)
    assert.ok((await page.locator('.record').textContent()).includes(label))
  }
  assert.equal(await page.evaluate(() => localStorage.getItem('trump21.records')), null)
  await click('close')
  await click('resume')
  assert.equal(await page.evaluate(() => localStorage.getItem('trump21.active')), null)
  assert.equal(await page.locator('#hand button').count(), 25)
  await page.locator('#hand button').last().hover()
  await page.locator('#tip:visible').waitFor()
  await snap('full')
  await click('use:24')
  assert.ok(
    (await page.locator('#flash span').count()) || (await page.locator('#hand button').count()) < 25,
  )
  assert.deepEqual(errors, [])
  console.log('Browser match, settings, resume, export and replay passed.', rounds + 1, 'rounds')
} finally {
  await browser?.close()
  await server.close()
}
