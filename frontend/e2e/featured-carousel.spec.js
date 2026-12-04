import { test, expect } from '@playwright/test'

const HOME = 'http://127.0.0.1:5264/travel/'

async function dragMouse(page, fromX, toX, y) {
  await page.mouse.move(fromX, y)
  await page.mouse.down()
  await page.mouse.move(toX, y, { steps: 8 })
  await page.mouse.up()
}

async function swipeTouch(page, fromX, toX, y) {
  const cdp = await page.context().newCDPSession(page)
  await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x: fromX, y }] })
  for (let i = 1; i <= 6; i++) {
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [{ x: fromX + (toX - fromX) * i / 6, y }] })
  }
  await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] })
  await cdp.detach()
}

async function expectCardAtStart(carousel, index) {
  const strip = carousel.locator('.featured-strip')
  const card = strip.locator('.mini-card').nth(index)
  await expect.poll(async () => {
    const [stripBounds, cardBounds] = await Promise.all([strip.boundingBox(), card.boundingBox()])
    return Math.abs(cardBounds.x - stripBounds.x)
  }).toBeLessThan(2)
  if (index > 0) {
    const offset = await strip.locator('.track').evaluate(element => new DOMMatrixReadOnly(getComputedStyle(element).transform).m41)
    expect(offset).toBeLessThan(-1)
  }
}

test.beforeEach(async ({ page }) => {
  await page.route('**/*', route => new URL(route.request().url()).origin === 'http://127.0.0.1:5264' ? route.continue() : route.abort())
  await page.goto(HOME)
  await expect(page.locator('.featured-strip .mini-card')).toHaveCount(5)
})

test('320px 鼠标逐张拖动并打开末端按钮', async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== 'desktop')
  await page.setViewportSize({ width: 320, height: 750 })
  const carousel = page.getByRole('region', { name: '精选推荐' })
  const strip = carousel.locator('.featured-strip')
  const bounds = await strip.boundingBox()
  for (let i = 2; i <= 5; i++) {
    await dragMouse(page, bounds.x + bounds.width * 0.8, bounds.x + bounds.width * 0.2, bounds.y + 120)
    await expect(carousel.getByText(`${i} / 5`, { exact: true })).toBeVisible()
    await expectCardAtStart(carousel, i - 1)
  }
  const button = carousel.getByRole('button', { name: /查看\s*全部/ })
  await expect(button).toBeVisible()
  await expect.poll(async () => (await button.boundingBox()).x + (await button.boundingBox()).width).toBeLessThanOrEqual(320)
  const cardBounds = await carousel.locator('.mini-card').nth(4).boundingBox()
  const buttonBounds = await button.boundingBox()
  expect(cardBounds.x).toBeGreaterThanOrEqual(0)
  expect(cardBounds.x + cardBounds.width).toBeLessThanOrEqual(320)
  expect(buttonBounds.x + buttonBounds.width).toBeLessThanOrEqual(320)
  await button.click()
  await expect(button).toHaveAttribute('aria-expanded', 'true')
  await expect(page.getByRole('button', { name: /到县城去/ })).toBeVisible()
  await expect(page.getByRole('button', { name: /小众秘境/ })).toBeVisible()
})

test('短拖回弹后点击卡片可以打开详情', async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== 'desktop')
  const card = page.locator('.featured-strip .mini-card').first()
  const title = (await card.locator('b').innerText()).trim()
  const bounds = await card.boundingBox()
  await dragMouse(page, bounds.x + 100, bounds.x + 80, bounds.y + 120)
  await card.click()
  await expect(page.getByRole('heading', { name: title, exact: true })).toBeVisible()
})

test('移动端触摸滑动并从分类详情返回', async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== 'mobile')
  const carousel = page.getByRole('region', { name: '精选推荐' })
  const strip = carousel.locator('.featured-strip')
  const bounds = await strip.boundingBox()
  for (let i = 2; i <= 5; i++) {
    await swipeTouch(page, bounds.x + bounds.width * 0.8, bounds.x + bounds.width * 0.2, bounds.y + 120)
    await expect(carousel.getByText(`${i} / 5`, { exact: true })).toBeVisible()
    await expectCardAtStart(carousel, i - 1)
  }
  await carousel.getByRole('button', { name: /查看\s*全部/ }).click()
  await page.getByRole('button', { name: /小众秘境/ }).click()
  const listing = page.locator('#featured-recommendations')
  const recommendation = listing.locator('.category-card').first()
  await expect(recommendation).toBeVisible()
  const title = (await recommendation.locator('h3, h2, strong, b').first().innerText()).trim()
  await recommendation.click()
  await expect(page.getByRole('heading', { name: title, exact: true })).toBeVisible()
  await page.getByRole('button', { name: '返回', exact: true }).click()
  await expect(carousel.getByText('5 / 5', { exact: true })).toBeVisible()
  await expectCardAtStart(carousel, 4)
  await expect(listing).toBeVisible()
  await expect(page.getByRole('button', { name: /小众秘境/ })).toHaveAttribute('aria-pressed', 'true')
})
