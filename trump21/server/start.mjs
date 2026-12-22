import { createServer } from 'node:http'
import { createReadStream, statSync } from 'node:fs'
import { resolve, extname, sep } from 'node:path'
import { createGate } from './gate.mjs'
import { createReplayApi } from './replays.mjs'

const root = resolve('dist')
if (!statSync(resolve(root, 'index.html'), { throwIfNoEntry: false }))
  throw Error('请先执行 npm run build')
const mime = {
  '.html': 'text/html; charset=utf-8',
  '.css': 'text/css',
  '.js': 'text/javascript',
  '.json': 'application/json',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.webp': 'image/webp',
  '.jpg': 'image/jpeg',
  '.woff2': 'font/woff2',
}
const api = createReplayApi()
const gate = createGate(process.env.TRUMP21_PIN ?? '', root)
const serve = (req, res) =>
  api.handle(req, res, () => {
    res.setHeader('X-Content-Type-Options', 'nosniff')
    // 门禁开启时不能让 CDN 缓存静态资源，否则未认证的请求会直接命中边缘缓存里的旧副本。
    if (gate.enabled) res.setHeader('Cache-Control', 'private, no-store')
    const path = req.url.split('?')[0]
    const file = resolve(root, path === '/' ? 'index.html' : path.slice(1))
    if (
      !['GET', 'HEAD'].includes(req.method) ||
      !/^\/[\w.\/-]*$/.test(path) ||
      !file.startsWith(root + sep) ||
      !statSync(file, { throwIfNoEntry: false })?.isFile()
    ) {
      res.writeHead(404).end()
      return
    }
    res.setHeader('Content-Type', mime[extname(file)] ?? 'application/octet-stream')
    createReadStream(file)
      .on('error', () => res.destroy())
      .pipe(res)
  })
const server = createServer((req, res) => {
  if (gate.authorized(req)) return serve(req, res)
  gate.handle(req, res).catch(() => {
    if (res.headersSent) res.destroy()
    else res.writeHead(400).end()
  })
})
server.on('close', api.close)
server.listen(Number(process.env.PORT ?? 4173), '127.0.0.1', () => {
  console.log('TRUMP 21 http://127.0.0.1:' + server.address().port)
  console.log(gate.enabled ? '[gate] 通行码门禁已启用' : '[gate] 未设置 TRUMP21_PIN，门禁未启用')
})
