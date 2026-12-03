import { defineConfig } from '@playwright/test'
import accounts from './playwright.accounts.config.mjs'
export default defineConfig({ ...accounts, webServer: { ...accounts.webServer, command: accounts.webServer.command + ' --port 5265', url: 'http://127.0.0.1:5265/travel/' }, metadata: { seedSpots: true }, testMatch: 'spot-explore-flow.spec.js', outputDir: './playwright-results/spot-explore-flow' })
