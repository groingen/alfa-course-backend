import { defineConfig, type Plugin } from 'vite'
import react from '@vitejs/plugin-react'

// The case archive and extracted snapshot must not be served as static files.
const protectPrivateData = (): Plugin => ({
  name: 'protect-local-case-data',
  configureServer(server) {
    server.middlewares.use((request, response, next) => {
      const url = (request as unknown as { url?: string }).url || ''
      const path = url.split('?')[0]
      let decoded: string
      try { decoded = decodeURIComponent(path) } catch { response.statusCode = 400; response.end(); return }
      if (decoded === '/private-data' || decoded.includes('/private-data/')) {
        response.statusCode = 404
        response.end('Not found')
        return
      }
      next()
    })
  },
})

export default defineConfig({
  plugins: [protectPrivateData(), react()],
  server: { host: '127.0.0.1', fs: { deny: ['.env', '.env.*', '*.{crt,pem}', '**/.git/**', '**/private-data/**'] }, proxy: { '/api': 'http://127.0.0.1:8000' } },
})
