import { randomUUID } from 'node:crypto'
import { test, expect } from '@playwright/test'

const ORIGIN = 'http://127.0.0.1:5264'
const HOME = ORIGIN + '/travel/'
const PASSWORD = 'isolated-two-page-password'

test.beforeEach(async ({ page }) => {
  await page.route('**/*', route => new URL(route.request().url()).origin === ORIGIN ? route.continue() : route.abort())
})

test('首页和旧地址在子路径中只显示两页，游客行程保持只读', async ({ page }) => {
  await page.goto(HOME)
  await expect(page.getByRole('heading', { name: '行程计划' })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  await page.evaluate(async () => {
    const { guestTrips } = await import('/travel/src/store/guestTrips.js')
    await guestTrips.create({ title: '隔离游客行程', destination: '杭州', days: 1 })
  })
  await page.reload()
  const trip = page.getByRole('region', { name: '我的行程' }).locator('article').filter({ hasText: '隔离游客行程' })
  await expect(trip).toBeVisible()
  await expect(trip.locator('a, button')).toHaveCount(0)
  await expect(page.locator('.featured-strip article a, .featured-strip article button')).toHaveCount(0)
  await expect(page.getByRole('navigation')).toHaveCount(0)
  await expect(page.locator('.floating-plus, .local-manage')).toHaveCount(0)
  for (const old of ['share?source=old#secret', 'invite#secret', 'guides/1', 'admin', 'trips/new']) {
    await page.goto(HOME + old)
    await expect(page).toHaveURL(HOME)
    await expect(page.getByRole('heading', { name: '行程计划' })).toBeVisible()
  }
  await page.getByRole('button', { name: '个人中心' }).click()
  await expect(page).toHaveURL(HOME + 'me')
  await page.reload()
  await expect(page).toHaveURL(HOME + 'me')
  await expect(page.getByRole('button', { name: '登录', exact: true })).toBeVisible()
})

test('游客注册、修改昵称、退出及重新登录', async ({ page }) => {
  const username = 'two_' + randomUUID().replaceAll('-', '').slice(0, 16)
  await page.goto(HOME)
  await page.getByRole('button', { name: '个人中心' }).click()
  await page.getByRole('button', { name: '注册', exact: true }).click()
  let dialog = page.getByRole('dialog', { name: '注册', exact: true })
  await dialog.getByLabel('用户名', { exact: true }).fill(username)
  await dialog.getByLabel('昵称', { exact: true }).fill('隔离旅人')
  await dialog.getByLabel('密码', { exact: true }).fill(PASSWORD)
  await dialog.getByRole('button', { name: '注册并登录', exact: true }).click()
  await expect(dialog).toHaveCount(0)
  await expect(page.getByText('隔离旅人', { exact: true }).first()).toBeVisible()
  await page.getByRole('button', { name: /账号与安全/ }).click()
  const nickname = page.getByRole('textbox', { name: '昵称', exact: true })
  await expect(nickname).toHaveValue('隔离旅人')
  await nickname.fill('更新后的旅人')
  await page.getByRole('button', { name: '保存', exact: true }).click()
  await expect(page.getByText('昵称已保存。')).toBeVisible()
  await page.reload()
  await expect(page.getByText('更新后的旅人', { exact: true }).first()).toBeVisible()
  await page.getByRole('button', { name: /账号与安全/ }).click()
  await nickname.fill('未保存的草稿')
  const dismissal = page.waitForEvent('dialog').then(async confirm => {
    expect(confirm.type()).toBe('confirm')
    await confirm.dismiss()
  })
  await Promise.all([dismissal, page.getByRole('link', { name: '返回首页' }).click()])
  await expect(nickname).toHaveValue('未保存的草稿')
  await expect(page).toHaveURL(HOME + 'me')
  await nickname.fill('更新后的旅人')
  await page.getByRole('button', { name: '退出登录', exact: true }).click()
  await page.getByRole('button', { name: '登录', exact: true }).click()
  dialog = page.getByRole('dialog', { name: '登录', exact: true })
  await dialog.getByLabel('用户名', { exact: true }).fill(username)
  await dialog.getByLabel('密码', { exact: true }).fill(PASSWORD)
  await dialog.getByRole('button', { name: '登录', exact: true }).last().click()
  await expect(dialog).toHaveCount(0)
  await expect(page.getByText('更新后的旅人', { exact: true }).first()).toBeVisible()
  await page.getByRole('link', { name: '返回首页' }).click()
  await expect(page).toHaveURL(HOME)
  await page.goBack()
  await expect(page).toHaveURL(HOME + 'me')
  await expect(page.getByText('更新后的旅人', { exact: true }).first()).toBeVisible()
})
