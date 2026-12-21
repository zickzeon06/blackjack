import { defineConfig } from 'vite'
import { createReplayApi } from './server/replays.mjs'
function attach(server) {
  const api = createReplayApi({ file: process.env.TRUMP21_TEST_MEMORY === '1' ? ':memory:' : undefined })
  server.middlewares.use(api.handle)
  server.httpServer?.once('close', api.close)
}
export default defineConfig({
  plugins: [{ name: 'trump21-replays', configureServer: attach, configurePreviewServer: attach }],
  server: { host: '127.0.0.1', port: 5173, strictPort: true },
  build: {
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.includes('/node_modules/three/')) return 'three'
        },
      },
    },
  },
})
