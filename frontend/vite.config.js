import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  // Vite does not read PORT on its own. Honouring it lets a harness that assigns a port
  // (and then opens that exact URL) actually reach the dev server, instead of Vite
  // quietly stepping to 5174 while the preview points at the port it handed us.
  server: process.env.PORT ? { port: Number(process.env.PORT) } : undefined,
  build: { outDir: 'dist' },
})
