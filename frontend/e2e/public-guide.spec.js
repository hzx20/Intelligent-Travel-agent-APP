import { test, expect } from '@playwright/test'

const origin = 'http://127.0.0.1:5273'
const guide = {
  id: 42, title: '湖边游记', content: '沿湖漫步\n看夕阳', city: '杭州',
  author: '旅行者', created_at: '2026-12-01 09:00', views: 12,
  is_draft: false, is_owner: true, images: [],
  spots: [{ id: 7, name: '西湖' }],
}

test.beforeEach(async ({ page }) => {
  await page.route('**/*', async route => {
    const url = new URL(route.request().url())
    if (url.origin !== origin) return route.abort()
    if (!url.pathname.startsWith('/travel/api/')) return route.continue()
    if (url.pathname === '/travel/api/guides/42') return route.fulfill({ json: guide })
    if (url.pathname === '/travel/api/guides/43') return route.fulfill({ json: { ...guide, id: 43, is_draft: true, title: '私人草稿' } })
    return route.fulfill({ json: {} })
  })
})

test('公开旧链接可只读浏览并保留地点详情跳转', async ({ page }) => {
  await page.goto('/travel/guides/42')
  await expect(page.getByRole('heading', { name: '湖边游记' })).toBeVisible()
  await expect(page.getByText('沿湖漫步')).toBeVisible()
  await expect(page.getByRole('link', { name: /西湖/ })).toHaveAttribute('href', '/travel/spots/7')
  await expect(page.getByRole('button', { name: /编辑|删除/ })).toHaveCount(0)
  await page.reload()
  await expect(page.getByRole('heading', { name: '湖边游记' })).toBeVisible()
})

test('草稿即使作为作者也不在公开攻略页面展示', async ({ page }) => {
  await page.goto('/travel/guides/43')
  await expect(page.getByRole('alert')).toContainText('未公开')
  await expect(page.getByText('私人草稿')).toHaveCount(0)
  await expect(page.getByText('沿湖漫步')).toHaveCount(0)
})
