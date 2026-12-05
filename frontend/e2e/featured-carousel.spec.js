import { test, expect } from '@playwright/test'

const ORIGIN = 'http://127.0.0.1:5264'
const HOME = ORIGIN + '/travel/'

const getRegion = page => page.getByRole('region', { name: '精选推荐' })
const getViewport = page => getRegion(page).locator('.featured-strip__viewport')
const scrollOffset = viewport => viewport.evaluate(element => element.scrollLeft)

function layout(viewport) {
  return viewport.evaluate(element => {
    const { left, right } = element.getBoundingClientRect()
    const cards = [...element.querySelectorAll('.mini-card')].map(card => {
      const { x, right, width, height } = card.getBoundingClientRect()
      return { x, right, width, height }
    })
    return { left, right, max: element.scrollWidth - element.clientWidth, cards }
  })
}

function stableOffset(viewport) {
  return viewport.evaluate(element => new Promise((resolve, reject) => {
    let offset = element.scrollLeft
    const started = performance.now()
    let lastChanged = started
    function check(now) {
      if (offset !== element.scrollLeft) {
        offset = element.scrollLeft
        lastChanged = now
      }
      if (now - lastChanged >= 160) resolve(offset)
      else if (now - started >= 3000) reject(new Error('精选行程横向滚动未停止'))
      else requestAnimationFrame(check)
    }
    requestAnimationFrame(check)
  }))
}

async function mouseStart(page, x, y) {
  await page.mouse.move(x, y)
  await page.mouse.down()
}

async function mouseDrag(page, fromX, toX, y) {
  await mouseStart(page, fromX, y)
  await page.mouse.move(toX, y, { steps: 4 })
  await page.mouse.up()
}

async function touch(cdp, type, x, y) {
  await cdp.send('Input.dispatchTouchEvent', {
    type: 'touch' + type,
    touchPoints: type === 'End' ? [] : [{ x, y }],
  })
}

async function flickTouch(cdp, fromX, toX, y) {
  await touch(cdp, 'Start', fromX, y)
  for (let step = 1; step <= 4; step++) {
    await touch(cdp, 'Move', fromX + (toX - fromX) * step / 4, y)
  }
  await touch(cdp, 'End')
}

test.beforeEach(async ({ page }) => {
  await page.route('**/*', route => new URL(route.request().url()).origin === ORIGIN ? route.continue() : route.abort())
  await page.goto(HOME)
  await expect(getViewport(page).locator('.mini-card')).toHaveCount(5)
})

test('窄屏展示一张完整卡片和下一张的部分内容，卡片等高且没有翻页控件', async ({ page }, testInfo) => {
  if (testInfo.project.name === 'desktop') await page.setViewportSize({ width: 320, height: 750 })
  const viewport = getViewport(page)
  const { left, right, cards } = await layout(viewport)
  const [first, second] = cards
  const gap = second.x - first.right
  const viewportWidth = page.viewportSize().width
  expect(first.x).toBeGreaterThan(0)
  expect(first.x).toBeGreaterThanOrEqual(left)
  expect(first.right).toBeLessThan(right)
  expect(first.width / viewportWidth).toBeGreaterThanOrEqual(0.47)
  expect(first.width / viewportWidth).toBeLessThanOrEqual(0.56)
  expect(gap).toBeGreaterThanOrEqual(12)
  expect(gap).toBeLessThanOrEqual(16)
  expect(right - second.x).toBeGreaterThanOrEqual(second.width * 0.5)
  expect(second.right).toBeGreaterThan(right)
  expect(Math.max(...cards.map(card => card.height)) - Math.min(...cards.map(card => card.height))).toBeLessThan(1)
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(viewportWidth)
  expect(await viewport.evaluate(element => {
    const style = getComputedStyle(element)
    return style.scrollSnapType === 'none' && style.scrollbarWidth === 'none'
  })).toBe(true)
  const region = getRegion(page)
  await expect(region.getByRole('button', { name: /上一张|下一张|切换/ })).toHaveCount(0)
  await expect(region.getByText(/^\d+\s*\/\s*\d+$/)).toHaveCount(0)
  await expect(region.getByRole('button', { name: '查看全部' })).not.toBeInViewport()
})

test('桌面鼠标拖动时按位移跟手，松手后可停在两张卡片之间', async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== 'desktop')
  const viewport = getViewport(page)
  const { x, y } = await viewport.boundingBox()
  const cardY = y + 55
  await mouseStart(page, x + 250, cardY)
  for (const distance of [33, 76, 114]) {
    await page.mouse.move(x + 250 - distance, cardY)
    expect(Math.abs(await scrollOffset(viewport) - distance)).toBeLessThanOrEqual(2)
  }
  await stableOffset(viewport)
  await page.mouse.up()
  expect(await stableOffset(viewport)).toBe(114)
  await expect(page).toHaveURL(HOME)
})

test('鼠标快速拖动后继续滑行，两端保持边距并能展开全部推荐', async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== 'desktop')
  await page.setViewportSize({ width: 390, height: 844 })
  const viewport = getViewport(page)
  const { x, y, width } = await viewport.boundingBox()
  const start = x + width - 30
  const end = x + 30
  const cardY = y + 55
  const initial = await layout(viewport)
  const pitch = initial.cards[1].x - initial.cards[0].x
  const viewAll = getRegion(page).getByRole('button', { name: '查看全部' })

  await mouseStart(page, end, cardY)
  await page.mouse.move(start, cardY, { steps: 4 })
  expect(await scrollOffset(viewport)).toBe(0)
  expect((await layout(viewport)).cards[0].width).toBeGreaterThan(initial.cards[0].width)
  await page.mouse.up()
  expect(await stableOffset(viewport)).toBe(0)
  await expect.poll(async () => {
    const firstCard = (await layout(viewport)).cards[0]
    return Math.max(Math.abs(firstCard.x - initial.cards[0].x), Math.abs(firstCard.width - initial.cards[0].width))
  }).toBeLessThan(1)

  await mouseDrag(page, start, end, cardY)
  const afterFlick = await stableOffset(viewport)
  expect(afterFlick).toBeGreaterThan(start - end + 30)
  expect(afterFlick).toBeGreaterThan(pitch * 2)
  for (let swipe = 0; swipe < 4 && await scrollOffset(viewport) < initial.max; swipe++) {
    await mouseDrag(page, start, end, cardY)
    await stableOffset(viewport)
  }
  await expect(viewAll).toBeInViewport({ ratio: 0.99 })
  const settled = await layout(viewport)
  expect(await scrollOffset(viewport)).toBe(settled.max)
  expect(settled.cards.at(-1).x).toBeGreaterThanOrEqual(settled.left)
  expect(settled.cards.at(-1).right).toBeLessThan(settled.right)

  await mouseStart(page, start, cardY)
  await page.mouse.move(end, cardY, { steps: 4 })
  expect(await scrollOffset(viewport)).toBe(settled.max)
  expect((await layout(viewport)).cards.at(-1).width).toBeGreaterThan(settled.cards.at(-1).width)
  await page.mouse.up()
  expect(await stableOffset(viewport)).toBe(settled.max)
  await viewAll.click()
  await expect(viewAll).toHaveAttribute('aria-expanded', 'true')
  const categories = page.getByRole('group', { name: '推荐分类' })
  await expect(categories.getByRole('button', { name: '到县城去', exact: true })).toBeVisible()
  await expect(categories.getByRole('button', { name: '小众秘境', exact: true })).toBeVisible()
})

test('手机对角触摸滑动锁定横向，快速滑过多张并能从分类详情回到原位', async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== 'mobile')
  await page.evaluate(async () => {
    const { guestTrips } = await import('/travel/src/store/guestTrips.js')
    for (let index = 1; index <= 3; index++) await guestTrips.create({ title: '滑动测试 ' + index, days: 1 })
  })
  await page.reload()
  await expect(page.getByRole('region', { name: '我的行程' }).getByText('滑动测试 3')).toBeVisible()
  const cdp = await page.context().newCDPSession(page)
  const viewport = getViewport(page)
  const viewAll = getRegion(page).getByRole('button', { name: '查看全部' })
  let endOffset
  try {
    await page.setViewportSize({ width: 390, height: 590 })
    const { x, y, width } = await viewport.boundingBox()
    const start = x + width - 35
    const end = x + 35
    const cardY = y + 80
    const initial = await layout(viewport)
    const pageScroll = await page.evaluate(() => ({ x: scrollX, y: scrollY }))
    const pitch = initial.cards[1].x - initial.cards[0].x
    expect(await page.evaluate(() => document.documentElement.scrollHeight)).toBeGreaterThan(590)

    await touch(cdp, 'Start', start, cardY)
    await touch(cdp, 'Move', start - 40, cardY - 11)
    await expect.poll(() => scrollOffset(viewport)).toBe(40)
    await touch(cdp, 'Move', start - 108, cardY - 31)
    await expect.poll(() => scrollOffset(viewport)).toBe(108)
    expect(await page.evaluate(() => ({ x: scrollX, y: scrollY }))).toEqual(pageScroll)
    await stableOffset(viewport)
    await touch(cdp, 'End')
    expect(await stableOffset(viewport)).toBe(108)
    await expect(page).toHaveURL(HOME)

    await flickTouch(cdp, start, end, cardY)
    const flung = await stableOffset(viewport)
    expect(flung - 108).toBeGreaterThan(start - end + 30)
    expect(flung - 108).toBeGreaterThan(pitch * 2)
    for (let swipe = 0; swipe < 4 && await scrollOffset(viewport) < initial.max; swipe++) {
      await flickTouch(cdp, start, end, cardY)
      await stableOffset(viewport)
    }
    expect(await scrollOffset(viewport)).toBe(initial.max)
    expect(await page.evaluate(() => ({ x: scrollX, y: scrollY }))).toEqual(pageScroll)
    endOffset = initial.max
    await expect(viewAll).toBeInViewport({ ratio: 0.99 })
    const button = await viewAll.boundingBox()
    await touch(cdp, 'Start', button.x + button.width / 2, button.y + button.height / 2)
    await touch(cdp, 'End')
    await expect(viewAll).toHaveAttribute('aria-expanded', 'true')
  } finally {
    await cdp.detach()
  }
  const listing = page.locator('#featured-recommendations')
  const category = listing.getByRole('button', { name: '小众秘境', exact: true })
  await category.click()
  const recommendation = listing.locator('.category-card').first()
  await expect(recommendation).toBeVisible()
  const title = (await recommendation.locator('h3, h2, strong, b').first().innerText()).trim()
  await recommendation.click()
  await expect(page.getByRole('heading', { name: title, exact: true })).toBeVisible()
  await page.getByRole('button', { name: '返回', exact: true }).click()
  await expect.poll(() => scrollOffset(viewport)).toBe(endOffset)
  await expect(recommendation).toBeFocused()
  await expect(category).toHaveAttribute('aria-pressed', 'true')
})

test('首页精选照片进入详情后才显示路线示意，返回恢复原位置和卡片焦点', async ({ page }) => {
  const viewport = getViewport(page)
  await viewport.evaluate(element => { element.scrollLeft = 91 })
  const card = viewport.locator('[data-featured-id="tonglu-2"]')
  const image = card.locator('img')
  await expect.poll(() => image.evaluate(element => element.naturalWidth)).toBeGreaterThan(0)
  await expect(getRegion(page).getByRole('link', { name: /Gisling/ })).toHaveAttribute('href', /commons\.wikimedia\.org/)
  await expect(page.getByRole('region', { name: '路线预览' })).toHaveCount(0)
  await image.click()
  await expect(page).toHaveURL(/\/trips\/featured\/tonglu-2$/)
  const route = page.getByRole('region', { name: '路线预览' })
  await expect(route.locator('.stop-name')).toHaveText(['严子陵钓台', '桐君山', '瑶琳仙境', '大奇山国家森林公园'])
  await expect(route.locator('.map')).toHaveCount(0)
  await page.getByRole('button', { name: '返回', exact: true }).click()
  await expect(card).toBeFocused()
  expect(await scrollOffset(viewport)).toBe(91)
})

test('精选照片加载失败时仍可通过原卡进入详情', async ({ page }) => {
  await page.route(/\/dujiangyan-2[^/]*\.webp(?:\?.*)?$/, route =>
    route.request().resourceType() === 'image' ? route.abort() : route.fallback())
  await page.reload()
  const card = getViewport(page).locator('[data-featured-id="dujiangyan-2"]')
  await expect(card.getByText('暂无封面图片')).toBeVisible()
  await card.click()
  await expect(page).toHaveURL(/\/trips\/featured\/dujiangyan-2$/)
})

test('移动首页滚动后保留新建，关闭菜单恢复焦点和滚动位置', async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== 'mobile')
  await page.evaluate(async () => {
    const { guestTrips } = await import('/travel/src/store/guestTrips.js')
    for (let index = 1; index <= 8; index++) await guestTrips.create({ title: '测试行程 ' + index, days: 1 })
  })
  await page.reload()
  await expect(page.getByRole('region', { name: '我的行程' }).getByText('测试行程 8')).toBeVisible()
  await page.evaluate(() => window.scrollTo(0, 600))
  const scrollY = await page.evaluate(() => window.scrollY)
  expect(scrollY).toBeGreaterThan(300)
  const create = page.getByRole('button', { name: /新建.*创建行程/ })
  await expect(create).toBeInViewport()
  expect((await create.boundingBox()).y).toBeLessThan(24)
  await create.click()
  const menu = page.getByRole('dialog', { name: '新建行程' })
  await expect(menu.getByRole('button', { name: /创建新的行程/ })).toBeVisible()
  await expect(menu.getByRole('button', { name: /智能导入/ })).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(menu).toHaveCount(0)
  await expect(create).toBeFocused()
  expect(await page.evaluate(() => window.scrollY)).toBe(scrollY)
})
