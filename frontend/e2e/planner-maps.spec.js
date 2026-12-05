import { test, expect } from '@playwright/test'

const ORIGIN = 'http://127.0.0.1:5272'
const HOME = ORIGIN + '/travel/'
const trip = { id: 'map-fixture', title: '杭州精选路线', destination: '杭州', description: '测试路线',
  weather_cities: ['杭州', '嘉兴'], days: [
    { day_number: 1, items: [
      { name: '西湖', lng: 120.1, lat: 30.2, amap_id: 'west', source: '精选行程', driving_point: { lng: 120.11, lat: 30.21, amap_id: 'west' } },
      { name: '灵隐寺', lng: 120.2, lat: 30.3, amap_id: 'temple', source: '精选行程', driving_point: { lng: 120.21, lat: 30.31, amap_id: 'temple' } },
    ] },
    { day_number: 2, items: [{ name: '河坊街', lng: 120.3, lat: 30.4, amap_id: 'street', source: '精选行程' }] },
  ] }
const sdk = `
  class FakeMap { on(event, fn) { if(event==='complete') queueMicrotask(fn) } off() {} add() {} remove() {} setFitView() {} setCenter() {} destroy() {} }
  class Marker { on() {} }
  window.AMap={Map:FakeMap,Marker,Polyline:class {},ToolBar:class {},Scale:class {},InfoWindow:class {}};
`

test.beforeEach(async ({ page }) => {
  await page.route('**/*', async route => {
    const url = new URL(route.request().url())
    if (url.hostname === 'webapi.amap.com') return route.fulfill({ contentType: 'application/javascript', body: sdk })
    if (url.origin !== ORIGIN) return route.abort()
    if (!url.pathname.startsWith('/travel/api/')) return route.continue()
    const json = value => route.fulfill({ status: 200, json: value })
    if (url.pathname === '/travel/api/map/config') return json({ enabled: true, js_key: 'test', security_code: '' })
    if (url.pathname === '/travel/api/featured-trips/map-fixture') return json(trip)
    if (url.pathname === '/travel/api/featured-trips') return json({ items: [trip] })
    if (url.pathname.endsWith('/weather') || url.pathname.endsWith('/destinations/weather')) {
      const city = url.searchParams.get('city')
      return json({ city, ok: true, today: '2026-12-03', source: '测试天气', casts: [
        { date: '2026-12-03', day: '晴', night: '晴', temp_low: 5, temp_high: 15 },
        { date: '2026-12-04', day: '多云', night: '多云', temp_low: 6, temp_high: 14 },
        { date: '2026-12-05', day: '小雨', night: '小雨', temp_low: 7, temp_high: 12 },
      ] })
    }
    if (url.pathname === '/travel/api/map/guest-route') return json({ status: 'ok', distance_m: 12500, duration_s: 1200, queried_at: new Date().toISOString(), polyline: [[120.1, 30.2], [120.2, 30.3]] })
    if (url.pathname === '/travel/api/map/place-search') return json({ items: [
      { name: '西湖景区', city: '杭州', district: '西湖区', address: '西湖地址', lng: 120.145, lat: 30.24, amap_id: 'west-poi', source: '高德地图' },
    ] })
    if (url.pathname === '/travel/api/featured-places/profile') return json({ profile: null })
    return json({ items: [] })
  })
})

test('精选行程的全程和单日地图、站点切换及天气城市', async ({ page }) => {
  await page.route('**/api/map/config', route => route.fulfill({ json: { enabled: false } }), { times: 1 })
  await page.goto(HOME + 'trips/featured/map-fixture')
  await expect(page.getByRole('heading', { name: '杭州精选路线' })).toBeVisible()
  const preview = page.getByRole('region', { name: '路线预览' })
  await preview.getByRole('button', { name: '重试地图' }).click()
  await expect(preview.getByRole('button', { name: '查看全部地点' })).toBeVisible()
  await expect(preview.getByRole('region', { name: '行程路线顺序示意' })).toHaveCount(0)
  const weather = page.getByRole('region', { name: '近三天天气' })
  await expect(weather.getByText('晴', { exact: true })).toBeVisible()
  await expect(weather.locator('li')).toHaveCount(3)
  await weather.getByLabel('选择天气预报城市').selectOption('嘉兴')
  await expect(weather.getByText('小雨')).toBeVisible()
  await page.getByRole('button', { name: '查看地图' }).click()
  const map = page.getByRole('dialog', { name: '行程驾车地图' })
  await expect(map.getByRole('button', { name: '查看全部地点' })).toBeVisible()
  await map.getByRole('button', { name: '第 1 天' }).click()
  await expect(map.getByRole('heading', { name: '西湖' })).toBeVisible()
  await expect(map.getByText(/12.5 公里/)).toBeVisible()
  await map.getByRole('button', { name: '下一个地点' }).click()
  await expect(map.getByRole('heading', { name: '灵隐寺' })).toBeVisible()
  await map.getByRole('button', { name: '第 2 天' }).click()
  await expect(map.getByRole('heading', { name: '河坊街' })).toBeVisible()
  await map.getByRole('button', { name: '返回行程详情' }).click()
  await expect(map).toHaveCount(0)
})

test('精选行程有未核实坐标时，全程和单日都按原顺序显示路线示意', async ({ page }) => {
  const mixedTrip = structuredClone(trip)
  mixedTrip.days[1].items[0] = { name: '河坊街', lng: null, lat: null, amap_id: '', source: '精选行程' }
  await page.route('**/travel/api/featured-trips/map-fixture', route => route.fulfill({ status: 200, json: mixedTrip }))
  await page.goto(HOME + 'trips/featured/map-fixture')
  const preview = page.getByRole('region', { name: '路线预览' })
  const schematic = preview.getByRole('region', { name: '行程路线顺序示意' })
  await expect(schematic).toBeVisible()
  await expect(schematic.locator('ol').nth(0).locator('li .stop-name')).toHaveText(['西湖', '灵隐寺'])
  await expect(schematic.locator('ol').nth(1).locator('li .stop-name')).toHaveText(['河坊街'])
  await expect(preview.locator('.map')).toHaveCount(0)
  await preview.getByRole('button', { name: '查看地图' }).click()
  const map = page.getByRole('dialog', { name: '行程驾车地图' })
  const fullSchematic = map.getByRole('region', { name: '行程路线顺序示意' })
  await expect(fullSchematic.locator('ol').nth(0).locator('li .stop-name')).toHaveText(['西湖', '灵隐寺'])
  await expect(fullSchematic.locator('ol').nth(1).locator('li .stop-name')).toHaveText(['河坊街'])
  await expect(map.locator('.map')).toHaveCount(0)
  await map.getByRole('button', { name: '第 1 天' }).click()
  await expect(fullSchematic.locator('li .stop-name')).toHaveText(['西湖', '灵隐寺'])
  await expect(map.locator('.map')).toHaveCount(0)
  await map.getByRole('button', { name: '第 2 天' }).click()
  await expect(fullSchematic.locator('li .stop-name')).toHaveText(['河坊街'])
  await expect(map.locator('.map')).toHaveCount(0)
})

test('游客可确认地点坐标并持久保存，改名后清除旧定位', async ({ page }) => {
  await page.goto(HOME)
  const id = await page.evaluate(async () => {
    const { guestTrips } = await import('/travel/src/store/guestTrips.js')
    return (await guestTrips.create({ title: '游客地图行程', destination: '杭州', days: 1 })).id
  })
  await page.goto(HOME + 'trips/' + id)
  await expect(page.getByRole('region', { name: '近三天天气' }).getByText('晴', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: /第 1 天/ }).first().click()
  await page.getByRole('button', { name: '＋ 添加地点' }).click()
  const sheet = page.locator('.sheet')
  await sheet.getByLabel('地点名称').fill('西湖')
  await sheet.getByRole('button', { name: '搜索地图地点（可选）' }).click()
  await expect(sheet.getByText('西湖地址', { exact: false })).toBeVisible()
  await sheet.getByRole('button', { name: '选择', exact: true }).click()
  await sheet.getByRole('button', { name: '保存', exact: true }).click()
  const readItem = () => page.evaluate(async id => {
    const { guestTrips } = await import('/travel/src/store/guestTrips.js')
    return (await guestTrips.get(id)).days[0].items[0]
  }, id)
  await page.reload()
  let item = await readItem()
  expect([item.name, item.lng, item.lat, item.amap_id, item.address]).toEqual(['西湖景区', 120.145, 30.24, 'west-poi', '西湖地址'])
  await expect(page.getByRole('region', { name: '近三天天气' }).getByText('晴', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: /第 1 天/ }).first().click()
  await page.getByRole('button', { name: '查看地图' }).click()
  const map = page.getByRole('dialog', { name: '行程驾车地图' })
  await expect(map.getByRole('heading', { name: '西湖景区' })).toBeVisible()
  await expect(map.getByRole('button', { name: '查看全部地点' })).toBeVisible()
  await expect(map.getByRole('region', { name: '行程路线顺序示意' })).toHaveCount(0)
  await map.getByRole('button', { name: '返回行程详情' }).click()
  await page.locator('.attraction-card').getByRole('button', { name: '编辑' }).click()
  await sheet.getByLabel('地点名称').fill('西湖新名称')
  await sheet.getByRole('button', { name: '保存', exact: true }).click()
  await page.reload()
  item = await readItem()
  expect([item.name, item.lng, item.lat, item.amap_id, item.address]).toEqual(['西湖新名称', null, null, '', ''])
  await page.getByRole('button', { name: '总览', exact: true }).click()
  await expect(page.getByRole('region', { name: '路线预览' }).getByRole('region', { name: '行程路线顺序示意' })).toHaveCount(0)
})
