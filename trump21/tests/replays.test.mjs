import test from 'node:test'
import assert from 'node:assert/strict'
import { mkdtempSync, rmSync } from 'node:fs'
import { join } from 'node:path'
import { tmpdir } from 'node:os'
import { Game } from '../shared/game.ts'
import { snapshot, restore } from '../client/storage.ts'
import { openArchive } from '../server/replays.mjs'
import { DatabaseSync } from 'node:sqlite'

function complete(seed = 41) {
  const g = new Game(seed)
  while (!g.result?.over) g.step(g.result ? 'next' : 'stand')
  return snapshot(g)
}

// 全停牌对局里找一个由指定座位获胜的记录，避免卡池变化时写死种子。
function completeWith(winner) {
  for (let seed = 0; seed < 400; seed++) {
    const r = complete(seed)
    if (restore(r).result.winner === winner) return r
  }
  throw Error('找不到满足条件的种子')
}

test('server keeps active progress separate, archives once and restores after reopening SQLite', (t) => {
  const dir = mkdtempSync(join(tmpdir(), 'trump21-test-'))
  const file = join(dir, 'test.sqlite')
  let db = openArchive(file, 3)
  t.after(() => {
    db.close()
    rmSync(dir, { recursive: true, force: true })
  })
  const saved = snapshot(new Game(41)),
    record = complete()
  db.put('one', saved)
  db.put('two', saved)
  assert.equal(db.page('one', 1).total, 0)
  assert.throws(() => db.put('one', saved, true))
  assert.throws(() => db.put('one', { ...record, steps: ['next'] }))
  assert.throws(() => db.put('one', { ...record, steps: [...record.steps, 'stand'] }))
  assert.deepEqual(db.session('one'), JSON.parse(JSON.stringify(saved)))
  db.put('one', record)
  db.put('one', record)
  db.close()
  db = openArchive(file, 3)
  assert.equal(db.session('one'), null)
  assert.equal(db.session('two').seed, 41)
  const page = db.page('one', 1)
  assert.equal(page.total, 1)
  assert.deepEqual(db.get('one', page.items[0].id).steps, record.steps)
  assert.equal(db.get('two', page.items[0].id), null)
  assert.equal(db.page('two', 1).total, 0)
  db.put('two', record, true)
  assert.equal(db.session('two').seed, 41)
  db.put('two', { ...record, date: record.date + 1 })
  db.put('two', { ...record, date: record.date + 2 })
  assert.equal(db.page('one', 1).total, 0)
  assert.equal(db.page('two', 1).total, 3)
})
test('old bodies migrate into separate tables without renumbering, with global cascade eviction', (t) => {
  const dir = mkdtempSync(join(tmpdir(), 'trump21-upgrade-'))
  const file = join(dir, 'old.sqlite')
  t.after(() => rmSync(dir, { recursive: true, force: true }))
  const old = new DatabaseSync(file)
  old.exec(`CREATE TABLE replays (id INTEGER PRIMARY KEY AUTOINCREMENT,owner TEXT NOT NULL,stamp INTEGER NOT NULL,
    seed INTEGER NOT NULL, steps INTEGER NOT NULL,winner TEXT NOT NULL,body TEXT NOT NULL,UNIQUE(owner,stamp,seed))`)
  const put = old.prepare('INSERT INTO replays VALUES (?,?,?,?,?,?,?)')
  const won = completeWith('P2'),
    lost = completeWith('P1')
  for (const [id, winner, r] of [
    [7, 'P2', won],
    [19, 'P1', lost],
  ])
    put.run(id, 'a', r.date, r.seed, r.steps.length, winner, JSON.stringify(r))
  old.close()
  const db = openArchive(file, 2)
  assert.equal(db.page('a', 1, 'win').items[0].id, 7)
  assert.equal(db.page('a', 1, 'loss').items[0].id, 19)
  assert.deepEqual(db.get('a', 19).steps, lost.steps)
  assert.deepEqual(db.get('a', 7).steps, won.steps)
  assert.throws(() => db.page('a', 1, 'other'))
  assert.deepEqual(db.page('b', 1, 'loss').counts, { all: 0, win: 0, loss: 0 })
  db.put('a', won, true)
  db.put('b', lost)
  db.close()
  const check = new DatabaseSync(file, { readOnly: true })
  assert.equal(check.prepare('SELECT COUNT(*) AS n FROM brt_wins').get().n, 0)
  assert.equal(check.prepare('SELECT MIN(replay_id) AS oldest FROM brt_losses').get().oldest,19)
  assert.equal(check.prepare('SELECT COUNT(*) AS n FROM brt_losses').get().n, 2)
  assert.equal(check.prepare('PRAGMA foreign_key_check').all().length, 0)
  assert.ok(
    !check
      .prepare('PRAGMA table_info(replays)')
      .all()
      .some((c) => c.name === 'body'),
  )
  check.close()
})
test('10001 mixed matches retain the most recent 10000, paginated newest first', (t) => {
  const db = openArchive(':memory:')
  t.after(() => db.close())
  // 需要一份 P2 获胜和一份 P1 获胜的记录，覆盖两种归档分类。
  const won = completeWith('P2'),
    lost = completeWith('P1')
  for (let date = 1; date <= 10001; date++) db.put('one', { ...(date % 4 === 0 ? lost : won), date })
  const first = db.page('one', 1)
  assert.equal(first.total, 10000)
  assert.deepEqual(first.counts, { all: 10000, win: 7500, loss: 2500 })
  assert.equal(db.page('one', 2, 'loss').items[0].date, 9920)
  assert.equal(db.page('one', 1, 'win').total, 7500)
  assert.ok(db.page('one', 1, 'win').items.every((r) => r.winner === 'P2'))
  assert.ok(db.page('one', 1, 'loss').items.every((r) => r.winner === 'P1'))
  assert.equal(first.items.length, 20)
  assert.equal(first.items[0].date, 10001)
  assert.equal(db.page('one', 500).items.at(-1).date, 2)
  assert.equal(db.get('one', 1), null)
  assert.equal(db.get('one', 2).date, 2)
  assert.equal(db.page('one', 501).items.length, 0)
})
