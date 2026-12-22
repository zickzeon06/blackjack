import { createHash, randomBytes, timingSafeEqual } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

// 通行码门禁：未持有效凭证的请求只拿到一个自带表单的极简页面，
// 静态资源和 /api/replays 全部拒绝。凭证是内存里的随机令牌，重启即失效。
const SESSION_TTL = 7 * 24 * 60 * 60 * 1000
const MAX_FAILURES = 5
const WINDOW_MS = 10 * 60 * 1000
const LOCK_MS = 10 * 60 * 1000
const MAX_BODY = 1024
const MAX_PIN = 64
const CSP =
  "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"

const digest = (value) => createHash('sha256').update(value).digest()

const esc = (value) =>
  String(value).replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c],
  )

const color = (value, fallback) => (/^#[0-9a-f]{3,8}$/i.test(String(value)) ? value : fallback)

const readJson = (file, fallback) => {
  try {
    return JSON.parse(readFileSync(file, 'utf8'))
  } catch {
    return fallback
  }
}

// 页面沿用游戏的配色、字体和按钮样式，不引用任何受门禁保护的资源。
function page({ theme, version, error }) {
  const accent = color(theme.accent, '#edce92')
  const panel = color(theme.panel, '#191822')
  return `<!doctype html>
<html lang="zh-CN">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width,initial-scale=1" />
    <meta name="theme-color" content="${panel}" />
    <title>TRUMP 21 · 私人牌桌</title>
    <link rel="icon" href="data:," />
    <style>
      :root {
        color-scheme: dark;
        --ink: #f6f3e8;
        --muted: #c2c0ce;
        --line: #ffffff21;
        --accent: ${accent};
        --panel: ${panel};
        --serif: Georgia, 'Times New Roman', serif;
        font:
          17px/1.5 'Segoe UI',
          'Microsoft YaHei',
          sans-serif;
        color: var(--ink);
        background: #16151e;
      }
      * {
        box-sizing: border-box;
      }
      body {
        margin: 0;
        min-height: 100dvh;
        display: grid;
        place-items: center;
        padding: 24px;
        background:
          radial-gradient(ellipse at 50% 0%, #2b2542 0%, transparent 60%),
          linear-gradient(180deg, #151324, #110f1e);
      }
      .gate {
        width: min(460px, 88vw);
        padding: 30px 28px 24px;
        background: var(--panel);
        border: 1px solid #ffffff36;
        border-radius: 14px;
        box-shadow: 0 20px 80px #0008;
      }
      .eyebrow {
        display: flex;
        align-items: center;
        gap: 14px;
        color: var(--accent);
        font-size: 15px;
        letter-spacing: 0.45em;
        font-weight: 500;
      }
      .eyebrow i {
        flex: 1;
        height: 1px;
        background: currentColor;
        opacity: 0.65;
      }
      h1 {
        font: normal 46px/1.1 var(--serif);
        letter-spacing: -0.04em;
        margin: 18px 0 10px;
      }
      h1 em {
        font-style: normal;
        color: var(--accent);
      }
      .mode {
        display: block;
        margin: 0 0 24px;
        font-size: 16px;
        letter-spacing: 0.12em;
        color: #c4d5c9;
      }
      label {
        display: block;
        margin-bottom: 8px;
        font-size: 16px;
        color: var(--muted);
      }
      input {
        width: 100%;
        height: 58px;
        padding: 0 18px;
        font: inherit;
        font-size: 22px;
        letter-spacing: 0.35em;
        text-align: center;
        color: var(--ink);
        background: #0001;
        border: 1px solid #ffffff60;
        border-radius: 7px;
      }
      input:focus-visible,
      button:focus-visible {
        outline: 2px solid var(--accent);
        outline-offset: 3px;
      }
      button {
        display: flex;
        align-items: center;
        justify-content: center;
        width: 100%;
        height: 58px;
        margin-top: 16px;
        padding: 0 26px;
        font: inherit;
        font-size: 20px;
        font-weight: 650;
        letter-spacing: 2px;
        color: #271e17;
        background:
          linear-gradient(115deg, #ffffff29, transparent 72%),
          var(--accent);
        border: 0;
        border-radius: 7px;
        box-shadow:
          inset 0 1px #ffffff74,
          0 4px 14px #0002;
        cursor: pointer;
        transition:
          filter 0.18s,
          box-shadow 0.18s,
          transform 0.18s;
      }
      button:hover {
        filter: brightness(1.07);
        box-shadow: 0 3px 22px #0004;
      }
      button:active {
        transform: translateY(1px);
      }
      .error {
        margin: 16px 0 0;
        padding: 9px 14px;
        border-radius: 7px;
        background: #732d32;
        color: #ffe9e4;
        font-size: 16px;
      }
      footer {
        display: flex;
        justify-content: space-between;
        gap: 10px;
        margin-top: 22px;
        padding-top: 14px;
        border-top: 1px solid var(--line);
        font-size: 15px;
        color: #d2c8bb;
        letter-spacing: 0.13em;
      }
      footer b {
        font-weight: 400;
        color: var(--accent);
        margin: 0 0.5em;
      }
    </style>
  </head>
  <body>
    <main class="gate">
      <div class="eyebrow"><i></i> 王牌对战 <i></i></div>
      <h1>TRUMP <em>21</em></h1>
      <span class="mode">私人牌桌　·　需要通行码</span>
      <form method="post" action="/auth">
        <label for="pin">通行码</label>
        <input
          id="pin"
          name="pin"
          type="password"
          autocomplete="current-password"
          maxlength="${MAX_PIN}"
          autofocus
        />
        <button type="submit">进入牌桌</button>
      </form>
      ${error ? `<p class="error" role="alert">${esc(error)}</p>` : ''}
      <footer>
        <span>TRUMP 21 <b> / </b> V${esc(version)}</span>
        <span>经典规则 <b>◆</b> ${esc(theme.name ?? '星盘石阵')}</span>
      </footer>
    </main>
  </body>
</html>
`
}

export function createGate(pin, root) {
  const enabled = typeof pin === 'string' && pin.length > 0
  const expected = enabled ? digest(pin) : null
  const sessions = new Map()
  const failures = new Map()
  const theme = readJson(resolve(root, 'themes.json'), {}).arcana ?? {}
  const version = readJson(new URL('../package.json', import.meta.url), {}).version ?? ''

  const clientIp = (req) => {
    // 服务只监听回环地址，外部请求必然经过 Cloudflare 隧道，由它写入真实来源。
    const cf = req.headers['cf-connecting-ip']
    const raw = Array.isArray(cf) ? cf[0] : cf
    return (raw ? String(raw).split(',')[0].trim() : req.socket.remoteAddress) || 'unknown'
  }

  const cookie = (req, name) => {
    const raw = req.headers.cookie
    if (!raw) return ''
    for (const part of raw.split(';')) {
      const i = part.indexOf('=')
      if (i > 0 && part.slice(0, i).trim() === name) return part.slice(i + 1).trim()
    }
    return ''
  }

  const authorized = (req) => {
    if (!enabled) return true
    const token = cookie(req, 'trump21_auth')
    if (!token) return false
    const expires = sessions.get(token)
    if (expires === undefined) return false
    if (expires <= Date.now()) {
      sessions.delete(token)
      return false
    }
    return true
  }

  const lockedFor = (ip) => {
    const f = failures.get(ip)
    if (!f) return 0
    const now = Date.now()
    if (f.until) {
      if (now < f.until) return f.until - now
      failures.delete(ip)
      return 0
    }
    if (now - f.start >= WINDOW_MS) failures.delete(ip)
    return 0
  }

  const recordFailure = (ip) => {
    const now = Date.now()
    const f = failures.get(ip)
    if (!f || now - f.start >= WINDOW_MS) {
      failures.set(ip, { count: 1, start: now, until: 0 })
      return
    }
    f.count += 1
    if (f.count >= MAX_FAILURES) f.until = now + LOCK_MS
  }

  const send = (res, status, html, extra = {}) =>
    res
      .writeHead(status, {
        'Content-Type': 'text/html; charset=utf-8',
        'Cache-Control': 'no-store',
        'X-Content-Type-Options': 'nosniff',
        'X-Frame-Options': 'DENY',
        'Referrer-Policy': 'no-referrer',
        'Content-Security-Policy': CSP,
        ...extra,
      })
      .end(html)

  const readForm = async (req) => {
    const chunks = []
    let size = 0
    for await (const chunk of req) {
      size += chunk.length
      if (size > MAX_BODY) return null
      chunks.push(chunk)
    }
    try {
      return new URLSearchParams(Buffer.concat(chunks).toString('utf8'))
    } catch {
      return null
    }
  }

  async function handle(req, res) {
    const path = req.url.split('?')[0]
    if (req.method === 'POST' && path === '/auth') {
      const ip = clientIp(req)
      const wait = lockedFor(ip)
      if (wait > 0) {
        const minutes = Math.ceil(wait / 60000)
        console.warn(`[gate] ${ip} 处于锁定期，剩余约 ${minutes} 分钟`)
        send(
          res,
          429,
          page({
            theme,
            version,
            error: `尝试次数过多，请 ${minutes} 分钟后再试`,
          }),
          {
            'Retry-After': String(Math.ceil(wait / 1000)),
          },
        )
        return
      }
      const form = await readForm(req)
      const input = form?.get('pin') ?? ''
      if (input && input.length <= MAX_PIN && timingSafeEqual(digest(input), expected)) {
        failures.delete(ip)
        for (const [token, expires] of sessions) if (expires <= Date.now()) sessions.delete(token)
        const token = randomBytes(32).toString('hex')
        sessions.set(token, Date.now() + SESSION_TTL)
        const secure = req.socket.encrypted || req.headers['x-forwarded-proto'] === 'https'
        res
          .writeHead(303, {
            Location: '/',
            'Cache-Control': 'no-store',
            'Set-Cookie':
              `trump21_auth=${token}; Path=/; Max-Age=${SESSION_TTL / 1000}; HttpOnly; SameSite=Lax` +
              (secure ? '; Secure' : ''),
          })
          .end()
        return
      }
      recordFailure(ip)
      console.warn(`[gate] ${ip} 通行码错误`)
      send(res, 401, page({ theme, version, error: '通行码不正确，请重试' }))
      return
    }
    if (req.method === 'GET' || req.method === 'HEAD') {
      if (path === '/') {
        send(res, 200, page({ theme, version }))
        return
      }
      res
        .writeHead(401, {
          'Content-Type': 'text/plain; charset=utf-8',
          'Cache-Control': 'no-store',
          'X-Content-Type-Options': 'nosniff',
        })
        .end('需要通行码')
      return
    }
    res.writeHead(405, { Allow: 'GET, HEAD, POST', 'Cache-Control': 'no-store' }).end()
  }

  return { enabled, authorized, handle }
}
