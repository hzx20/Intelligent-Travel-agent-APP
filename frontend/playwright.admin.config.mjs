import { defineConfig } from '@playwright/test'
import accounts from './playwright.accounts.config.mjs'

export default defineConfig({ ...accounts, testMatch: 'admin-flow.spec.js',
  metadata: { adminFixture: true }, outputDir: './playwright-results/admin' })
