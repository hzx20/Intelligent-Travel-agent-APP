import { defineConfig } from '@playwright/test'
import accounts from './playwright.accounts.config.mjs'

export default defineConfig({ ...accounts, testMatch: 'two-page.spec.js', outputDir: './playwright-results/two-page' })
