import { fileURLToPath, URL } from 'node:url'

import tailwindcss from '@tailwindcss/vite'
import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'
import { VitePWA } from 'vite-plugin-pwa'

// `npm run dev` in the repo root exports these so the proxy follows whichever
// API port the dev orchestrator picked. Direct `npm run dev` in frontend/ keeps
// the usual localhost:5000 default.
const apiTarget =
  process.env.FLANGOMIU_API_URL ??
  `http://127.0.0.1:${process.env.FLANGOMIU_API_PORT ?? 5000}`
const webPort = Number(process.env.FLANGOMIU_WEB_PORT ?? 5173)

export default defineConfig({
  plugins: [
    vue(),
    tailwindcss(),
    VitePWA({
      registerType: 'autoUpdate',
      includeAssets: ['favicon.svg'],
      workbox: {
        // Never answer API requests with the cached app shell.
        navigateFallbackDenylist: [/^\/api\//],
        runtimeCaching: [
          {
            // Picture files are immutable per URL (a new upload gets a new
            // id, files are never replaced in place), so they can be served
            // from cache first — cached photos open offline in the app.
            urlPattern: /\/api\/pictures\/\d+\/(file|thumb)$/,
            handler: 'CacheFirst',
            options: {
              cacheName: 'Flangomiu-pictures',
              expiration: { maxEntries: 200, maxAgeSeconds: 60 * 60 * 24 * 30 },
              cacheableResponse: { statuses: [0, 200] },
            },
          },
        ],
      },
      manifest: {
        name: 'Flangomiu — Familientagebuch',
        short_name: 'Flangomiu',
        description: 'Familientagebuch und Planung',
        lang: 'de',
        id: '/',
        theme_color: '#EE6C5A',
        background_color: '#FFF3F0',
        display: 'standalone',
        start_url: '/',
        icons: [
          { src: 'icons/pwa-192.png', sizes: '192x192', type: 'image/png' },
          { src: 'icons/pwa-512.png', sizes: '512x512', type: 'image/png' },
          {
            src: 'icons/pwa-maskable-192.png',
            sizes: '192x192',
            type: 'image/png',
            purpose: 'maskable',
          },
          {
            src: 'icons/pwa-maskable-512.png',
            sizes: '512x512',
            type: 'image/png',
            purpose: 'maskable',
          },
        ],
      },
    }),
  ],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    port: webPort,
    proxy: {
      // Keep the browser's Host header (Vite's string shorthand would set
      // changeOrigin and rewrite it to the API target). The backend's CSRF
      // guard compares Origin against Host, so rewriting it makes every
      // mutating request look cross-site and rejects login/logout with 403.
      '/api': { target: apiTarget, changeOrigin: false },
    },
  },
})
