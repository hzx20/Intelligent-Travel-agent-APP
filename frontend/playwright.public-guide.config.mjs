import { defineConfig } from '@playwright/test'
import base from './playwright.config.mjs'

export default defineConfig({
  ...base,
  testMatch: 'public-guide.spec.js',
  outputDir: './playwright-results/public-guide',
  use: { ...base.use, baseURL: 'http://127.0.0.1:5273/travel/' },
  webServer: {
    command: 'node node_modules/vite/bin/vite.js --config qa/account-sharing/vite.config.mjs --port 5273',
    url: 'http://127.0.0.1:5273/travel/', reuseExistingServer: false, timeout: 30000,
  },
})
