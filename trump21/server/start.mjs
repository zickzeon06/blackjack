import { createServer } from 'node:http'
import { createReadStream, statSync } from 'node:fs'
import { resolve, extname, sep } from 'node:path'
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
const server = createServer((req, res) =>
  api.handle(req, res, () => {
    res.setHeader('X-Content-Type-Options', 'nosniff')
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
  }),
)
server.on('close', api.close)
server.listen(Number(process.env.PORT ?? 4173), '127.0.0.1', () =>
  console.log('TRUMP 21 http://127.0.0.1:' + server.address().port),
)
