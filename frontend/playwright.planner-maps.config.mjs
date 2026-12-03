import { defineConfig } from '@playwright/test'
import base from './playwright.config.mjs'

export default defineConfig({
  ...base,
  testMatch: 'planner-maps.spec.js',
  outputDir: './playwright-results/planner-maps',
  use: { ...base.use, baseURL: 'http://127.0.0.1:5272/travel/' },
  webServer: {
    command: 'node node_modules/vite/bin/vite.js --config qa/account-sharing/vite.config.mjs --port 5272',
    url: 'http://127.0.0.1:5272/travel/', reuseExistingServer: false, timeout: 30000,
  },
})
