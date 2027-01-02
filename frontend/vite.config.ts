import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

const proxy = {
  '^/api/(health|models|replay|subsystems|incidents|reliability|aiops/drift|predict/(forecast|anomaly|equipment)|calculate/cost|benchmarks/)':
    {
      target: 'http://127.0.0.1:8765',
      rewrite: (url: string) => url.replace(/^\/api/, ''),
    },
  '^/source/v1/telemetry/(schema|events|stream)': {
    target: 'http://127.0.0.1:8766',
    rewrite: (url: string) => url.replace(/^\/source/, ''),
  },
  '/v1/telemetry/events': 'http://127.0.0.1:8765',
}
export default defineConfig({ plugins: [react()], server: { proxy }, preview: { proxy } })
