import { test, expect } from '@playwright/test'
import { randomUUID } from 'node:crypto'

const HOME = 'http://127.0.0.1:5265/travel/'
const spot = { id: 901, name: '测试西湖', city: '杭州', district: '西湖区', tags: '湖泊', is_free: true, price: null, image_url: '', lng: 120.1, lat: 30.2, amap_id: 'mock-west-lake' }
const listing = { total: 1, page: 1, page_size: 12, items: [spot] }

test('地点探索加入游客行程，刷新保留并可跳转公开攻略', async ({ page }) => {
  await page.route('**/*', route => new URL(route.request().url()).origin === new URL(HOME).origin ? route.continue() : route.abort())
  await page.route('**/api/spots**', async route => {
    const path = new URL(route.request().url()).pathname
    let body
    if (path.endsWith('/api/spots/regions')) body = { cities: [{ city: '杭州', count: 1, districts: [] }], total: 1 }
    else if (path.endsWith('/api/spots/for-you-guest') || path.endsWith('/api/spots')) body = listing
    else if (path.endsWith('/api/spots/901/guides')) body = { items: [{ id: 801, title: '西湖公开攻略', city: '杭州' }] }
    else if (path.endsWith('/api/spots/901')) body = { spot, address: '湖边', description: '风景优美', source: '测试来源', source_url: '', favorite_count: 0, favorited: false, favorite_version: 0 }
    else return route.continue()
    await route.fulfill({ json: body })
  })
  await page.route('**/api/guides/801', route => route.fulfill({ json: { id: 801, title: '西湖公开攻略', content: '攻略正文', city: '杭州', author: '作者', created_at: '2026-01-01', is_draft: false, views: 1, images: [], spots: [spot], cover_image: '' } }))
  await page.route('**/api/map/static**', route => route.abort())
  await page.goto(HOME)
  await page.evaluate(async () => {
    const { guestTrips } = await import('/travel/src/store/guestTrips.js')
    await guestTrips.create({ title: '西湖游客旅行', destination: '杭州', days: 1 })
  })
  await page.getByRole('button', { name: /地点探索/ }).click()
  await expect(page.getByRole('heading', { name: '探索地点' })).toBeVisible()
  await page.getByRole('link', { name: /测试西湖/ }).first().click()
  await expect(page.getByRole('heading', { name: '测试西湖' })).toBeVisible()
  await expect(page.getByText('静态地图暂时不可用。')).toBeVisible()
  await page.getByRole('button', { name: '＋ 加入旅行' }).click()
  const dialog = page.getByRole('dialog', { name: '加入哪段旅行？' })
  await dialog.getByLabel('选择旅行').selectOption({ label: '西湖游客旅行 · 杭州' })
  await dialog.getByRole('button', { name: '加入待安排' }).click()
  await expect(page.getByText('已加入「西湖游客旅行」的待安排。')).toBeVisible()
  await page.getByRole('link', { name: '查看旅行 →' }).click()
  await page.reload()
  await expect(page.getByText('测试西湖', { exact: true })).toBeVisible()
  await page.goto(HOME + 'spots/901')
  await page.getByRole('link', { name: '西湖公开攻略 →' }).click()
  await expect(page.getByRole('heading', { name: '西湖公开攻略' })).toBeVisible()
  await expect(page.getByText('攻略正文')).toBeVisible()
  await page.getByRole('link', { name: '📍 测试西湖' }).click()
  await expect(page.getByRole('heading', { name: '测试西湖' })).toBeVisible()
  await page.getByRole('link', { name: '← 返回地点探索' }).click()
  await expect(page.getByRole('heading', { name: '探索地点' })).toBeVisible()
})


test('登录后收藏地点，在探索页查看并取消收藏', async ({ page, request }) => {
  await page.route('**/*', route => new URL(route.request().url()).origin === new URL(HOME).origin ? route.continue() : route.abort())
  const username = 'fav_' + randomUUID().replaceAll('-', '').slice(0, 16)
  const password = 'isolated-favorite-password'
  expect((await request.post(HOME + 'api/auth/register', { data: { username, password } })).status()).toBe(201)
  const list = await (await request.get(HOME + 'api/spots?page_size=12')).json()
  const target = list.items.find(item => item.name === '隔离景点一')
  expect(target).toBeTruthy()
  await page.goto(HOME)
  await page.getByRole('button', { name: '个人中心' }).click()
  await page.getByRole('button', { name: '登录', exact: true }).click()
  const dialog = page.getByRole('dialog', { name: '登录', exact: true })
  await dialog.getByLabel('用户名', { exact: true }).fill(username)
  await dialog.getByLabel('密码', { exact: true }).fill(password)
  await dialog.getByRole('button', { name: '登录', exact: true }).last().click()
  await expect(dialog).toHaveCount(0)
  await page.goto(HOME + `spots/${target.id}`)
  await page.getByRole('button', { name: /♡ 收藏/ }).click()
  await expect(page.getByRole('button', { name: /❤ 已收藏/ })).toBeVisible()
  await page.getByRole('link', { name: '← 返回地点探索' }).click()
  const favorites = page.getByRole('region', { name: '我的收藏' })
  await expect(favorites.getByRole('link', { name: /隔离景点一/ })).toBeVisible()
  await favorites.getByRole('link', { name: /隔离景点一/ }).click()
  await page.getByRole('button', { name: /❤ 已收藏/ }).click()
  await expect(page.getByRole('button', { name: /♡ 收藏/ })).toBeVisible()
  await page.getByRole('link', { name: '← 返回地点探索' }).click()
  await expect(page.getByRole('region', { name: '我的收藏' }).getByText('还没有收藏地点', { exact: false })).toBeVisible()
})
