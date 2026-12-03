import { defineConfig } from '@playwright/test'
import accounts from './playwright.accounts.config.mjs'

export default defineConfig({ ...accounts, testMatch: 'expenses-flow.spec.js', outputDir: './playwright-results/expenses' })
