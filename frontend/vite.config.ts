/// <reference types="vitest/config" />
import { fileURLToPath, URL } from 'node:url';

import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

const apiTarget = process.env.VITE_API_PROXY_TARGET ?? 'http://localhost:27341';

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  build: {
    rollupOptions: {
      output: {
        // Long-lived vendor chunks: app releases do not invalidate the cached libraries.
        manualChunks: {
          react: ['react', 'react-dom', 'react-router'],
          data: ['@tanstack/react-query', 'zustand', 'i18next', 'react-i18next'],
          motion: ['motion'],
          forms: ['react-hook-form', '@hookform/resolvers', 'zod'],
        },
      },
    },
  },
  server: {
    host: true,
    port: 27340,
    strictPort: true,
    // Tailscale MagicDNS names (phone access through `tailscale serve`).
    allowedHosts: ['.ts.net'],
    proxy: { '/api': { target: apiTarget, changeOrigin: false } },
  },
  // Built app for slow links (phone over Tailscale): a few bundles instead of hundreds of modules.
  preview: {
    host: true,
    port: 27346,
    strictPort: true,
    allowedHosts: ['.ts.net'],
    proxy: { '/api': { target: apiTarget, changeOrigin: false } },
  },
  test: {
    globals: true,
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    include: ['src/**/*.test.{ts,tsx}'],
    css: { modules: { classNameStrategy: 'non-scoped' } },
  },
});
