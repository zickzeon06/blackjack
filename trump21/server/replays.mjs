import { DatabaseSync } from 'node:sqlite'
import { randomBytes } from 'node:crypto'
import { mkdirSync } from 'node:fs'
import { resolve } from 'node:path'
import { restore } from '../shared/replay.ts'

const pageSize = 20
const maxBytes = 65536
const invalid = (status = 400) => {
  throw Object.assign(new Error('Invalid replay request'), { status })
}

function validate(r) {
  if (
    !r ||
    typeof r !== 'object' ||
    Object.keys(r).some(
      (k) => !['seed', 'version', 'steps', 'date', 'pending', 'legacyRounds'].includes(k),
    ) ||
    !Number.isSafeInteger(r.seed) ||
    r.seed < 0 ||
    r.seed > 0xffffffff ||
    !Number.isSafeInteger(r.date) ||
    r.date <= 0 ||
    r.date > 8640000000000000 ||
    !Array.isArray(r.steps) ||
    r.steps.length > 4096 ||
    (r.legacyRounds !== undefined &&
      (!Number.isSafeInteger(r.legacyRounds) ||
        r.legacyRounds < 0 ||
        r.legacyRounds > r.steps.length + 1)) ||
    ![undefined, 'action', 'finalStand'].includes(r.pending)
  )
    invalid()
  let game
  try {
    game = restore(r)
  } catch {
    invalid()
  }
  if (
    r.pending &&
    (game.result ||
      (r.pending === 'finalStand'
        ? game.turn !== 'P2' || game.stood !== 'P1'
        : game.log.at(-1)?.seat !== 'P2'))
  )
    invalid()
  return game
}

function initialize(db) {
  db.exec(`PRAGMA busy_timeout=3000;
    PRAGMA journal_mode=WAL;
    PRAGMA foreign_keys=ON;
    BEGIN IMMEDIATE;
    CREATE TABLE IF NOT EXISTS replays (
      id INTEGER PRIMARY KEY AUTOINCREMENT, owner TEXT NOT NULL, stamp INTEGER NOT NULL,
      seed INTEGER NOT NULL, steps INTEGER NOT NULL, winner TEXT NOT NULL CHECK(winner IN ('P1','P2')),
      UNIQUE(owner, stamp, seed));
    CREATE INDEX IF NOT EXISTS by_owner ON replays(owner,id DESC);
    CREATE INDEX IF NOT EXISTS by_outcome ON replays(owner,winner,id DESC);
    CREATE TABLE IF NOT EXISTS brt_wins (
      replay_id INTEGER PRIMARY KEY REFERENCES replays(id) ON DELETE CASCADE, body TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS brt_losses (
      replay_id INTEGER PRIMARY KEY REFERENCES replays(id) ON DELETE CASCADE, body TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS active (owner TEXT PRIMARY KEY, body TEXT NOT NULL);`)
  // Keep original IDs and the global insertion order, even across the two partitions.
  if (
    db
      .prepare('PRAGMA table_info(replays)')
      .all()
      .some((c) => c.name === 'body')
  ) {
    db.exec(`INSERT INTO brt_wins SELECT id,body FROM replays WHERE winner='P2';
      INSERT INTO brt_losses SELECT id,body FROM replays WHERE winner='P1';`)
    const missing = db
      .prepare(
        `SELECT 1 FROM replays r
      LEFT JOIN brt_wins w ON w.replay_id=r.id
      LEFT JOIN brt_losses l ON l.replay_id=r.id
      WHERE COALESCE(w.body,l.body) IS NOT r.body LIMIT 1`,
      )
      .get()
    if (missing) throw Error('旧回放未能完整迁移')
    db.exec('ALTER TABLE replays DROP COLUMN body')
  }
  db.exec('COMMIT')
}

export function openArchive(file, limit = 10000) {
  if (!Number.isSafeInteger(limit) || limit < 1) throw Error('Invalid replay limit')
  const db = new DatabaseSync(file)
  try {
    initialize(db)
  } catch (error) {
    if (db.isTransaction) db.exec('ROLLBACK')
    db.close()
    throw error
  }
  const trim = db.prepare(
    'DELETE FROM replays WHERE id <= (SELECT id FROM replays ORDER BY id DESC LIMIT 1 OFFSET ?)',
  )
  trim.run(limit)
  const insert = db.prepare(
    'INSERT INTO replays(owner,stamp,seed,steps,winner) VALUES (?,?,?,?,?) ON CONFLICT(owner,stamp,seed) DO NOTHING',
  )
  const saveWin = db.prepare('INSERT INTO brt_wins VALUES (?,?)')
  const saveLoss = db.prepare('INSERT INTO brt_losses VALUES (?,?)')
  const update = db.prepare(
    'INSERT INTO active(owner,body) VALUES (?,?) ON CONFLICT(owner) DO UPDATE SET body=excluded.body',
  )
  const getActive = db.prepare('SELECT body FROM active WHERE owner=?')
  const clear = db.prepare('DELETE FROM active WHERE owner=?')
  const count = db.prepare(
    "SELECT COUNT(*) AS total, COUNT(*) FILTER (WHERE winner='P2') AS wins FROM replays WHERE owner=?",
  )
  const rows = 'SELECT id,stamp AS date,steps,winner FROM replays WHERE owner=?'
  const order = ' ORDER BY id DESC LIMIT ? OFFSET ?'
  const all = db.prepare(rows + order)
  const filtered = db.prepare(rows + ' AND winner=?' + order)
  const find = db.prepare(`SELECT COALESCE(w.body,l.body) AS body FROM replays r
      LEFT JOIN brt_wins w ON w.replay_id=r.id
      LEFT JOIN brt_losses l ON l.replay_id=r.id
      WHERE r.owner=? AND r.id=?`)
  return {
    close: () => db.close(),
    session: (owner) => JSON.parse(getActive.get(owner)?.body ?? 'null'),
    get: (owner, id) => JSON.parse(find.get(owner, id)?.body ?? 'null'),
    page(owner, page, outcome = 'all') {
      const { total, wins } = count.get(owner)
      const counts = { all: total, win: wins, loss: total - wins }
      if (!Object.hasOwn(counts, outcome)) invalid()
      const offset = (page - 1) * pageSize
      return {
        limit,
        pageSize,
        counts,
        total: counts[outcome],
        items:
          outcome === 'all'
            ? all.all(owner, pageSize, offset)
            : filtered.all(owner, outcome === 'win' ? 'P2' : 'P1', pageSize, offset),
      }
    },
    put(owner, r, importing = false) {
      const game = validate(r)
      const body = JSON.stringify(r)
      if (!game.result?.over) {
        if (importing) invalid()
        update.run(owner, body)
        return { archived: false }
      }
      db.exec('BEGIN IMMEDIATE')
      try {
        const added = insert.run(owner, r.date, r.seed, r.steps.length, game.result.winner)
        if (added.changes) {
          const store = game.result.winner === 'P2' ? saveWin : saveLoss
          store.run(added.lastInsertRowid, body)
          trim.run(limit)
        }
        if (!importing) clear.run(owner)
        db.exec('COMMIT')
        return { archived: true }
      } catch (err) {
        db.exec('ROLLBACK')
        throw err
      }
    },
  }
}

async function readBody(req) {
  if (req.headers['content-type']?.split(';')[0] !== 'application/json') invalid(415)
  const chunks = []
  let size = 0
  for await (const chunk of req) {
    size += chunk.length
    if (size > maxBytes) invalid(413)
    chunks.push(chunk)
  }
  try {
    return JSON.parse(Buffer.concat(chunks).toString())
  } catch {
    invalid()
  }
}

export function createReplayApi({
  file,
  limit = Number(process.env.TRUMP21_REPLAY_LIMIT ?? 10000),
} = {}) {
  if (!file) {
    const dir = resolve(process.cwd(), '../.trump21-data')
    mkdirSync(dir, { recursive: true })
    file = resolve(dir, 'replays.sqlite')
  }
  const db = openArchive(file, limit)
  async function handle(req, res, next) {
    if (!req.url.startsWith('/api/replays')) return next()
    const send = (code, value) => {
      res.writeHead(code, {
        'Content-Type': 'application/json; charset=utf-8',
        'Cache-Control': 'private, no-store',
      })
      res.end(JSON.stringify(value))
    }
    try {
      const url = new URL(req.url, 'http://localhost')
      const route = url.pathname.slice('/api/replays'.length)
      const get = req.method === 'GET'
      if (
        req.headers['x-trump21'] !== '1' ||
        (req.headers['sec-fetch-site'] && req.headers['sec-fetch-site'] !== 'same-origin') ||
        (req.headers.origin && new URL(req.headers.origin).host !== req.headers.host)
      )
        invalid(403)
      let owner = req.headers.cookie?.match(/(?:^|;\s*)trump21_owner=([a-f0-9]{48})(?:;|$)/)?.[1]
      if (get && route === '/session') {
        owner ??= randomBytes(24).toString('hex')
        res.setHeader(
          'Set-Cookie',
          'trump21_owner=' +
            owner +
            '; Path=/api/replays; Max-Age=31536000; HttpOnly; SameSite=Strict' +
            (req.socket.encrypted || req.headers['x-forwarded-proto'] === 'https' ? '; Secure' : ''),
        )
        return send(200, { active: db.session(owner) })
      }
      if (!owner) invalid(401)
      if (get && !route) {
        const n = Number(url.searchParams.get('page') ?? 1)
        if (!Number.isSafeInteger(n) || n < 1 || n > 1000000) invalid()
        return send(200, db.page(owner, n, url.searchParams.get('outcome') ?? 'all'))
      }
      if (get && /^\/[1-9]\d{0,15}$/.test(route)) {
        const record = db.get(owner, Number(route.slice(1)))
        if (record) return send(200, record)
        invalid(404)
      }
      if (req.method === 'POST' && ['/session', '/import'].includes(route)) {
        return send(200, db.put(owner, await readBody(req), route === '/import'))
      }
      invalid(404)
    } catch (e) {
      if (!e.status) console.error('Replay database request failed:', e.message)
      send(e.status ?? 500, { error: '请求未完成' })
    }
  }
  return { handle, close: db.close }
}
