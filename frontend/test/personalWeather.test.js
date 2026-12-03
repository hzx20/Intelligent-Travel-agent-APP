import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { parse, compileScript } from '@vue/compiler-sfc'
import { createRenderer, createVNode, nextTick, reactive } from 'vue'

const settle = async () => { await nextTick(); await new Promise(resolve => setImmediate(resolve)); await nextTick() }

async function mountWeather(trip, get, placeProfiles = {}) {
  globalThis.__personalWeatherApi = { get }
  const { descriptor } = parse(await readFile(new URL('../src/components/FeaturedWeather.vue', import.meta.url), 'utf8'))
  const code = compileScript(descriptor, { id: 'personal-weather-test' }).content
    .replace(/from ['"]vue['"]/g, `from ${JSON.stringify(import.meta.resolve('vue'))}`)
    .replace(/import \{ api \} from [^\n]+/, 'const api = globalThis.__personalWeatherApi')
    .replace(/import WeatherAttribution from [^\n]+/, 'const WeatherAttribution = {}')
  const { default: component } = await import(`data:text/javascript;base64,${Buffer.from(code).toString('base64')}#${Math.random()}`)
  component.render = () => null
  const renderer = createRenderer({ createComment: () => ({}), insert() {}, remove() {}, parentNode: () => null,
    nextSibling: () => null, createText: () => ({}), setText() {}, createElement: () => ({}), setElementText() {}, patchProp() {} })
  const root = {}, node = createVNode(component, { trip, personal: true, placeProfiles })
  renderer.render(node, root)
  await settle()
  return { state: node.component.setupState, unmount() { renderer.render(null, root); delete globalThis.__personalWeatherApi } }
}

test('个人天气忽略过期城市结果，并为缺失的日期保留占位', async () => {
  const pending = new Map()
  const trip = reactive({ id: 'guest-1', destination: '哈尔滨' })
  const view = await mountWeather(trip, path => new Promise(resolve => pending.set(decodeURIComponent(path.split('city=')[1]), resolve)))
  try {
    trip.destination = '杭州'
    await settle()
    pending.get('杭州')({ ok: true, city: '杭州', today: '2026-12-02', casts: [{ date: '2026-12-02', day: '晴' }] })
    await settle()
    pending.get('哈尔滨')({ ok: true, city: '哈尔滨', today: '2026-12-02', casts: [{ date: '2026-12-02', day: '雪' }] })
    await settle()
    assert.equal(view.state.city, '杭州')
    assert.equal(view.state.report.city, '杭州')
    assert.deepEqual(view.state.days.map(day => day.date), ['2026-12-02', '2026-12-03', '2026-12-04'])
    assert.equal(view.state.days[0].cast.day, '晴')
    assert.equal(view.state.days[1].cast, undefined)
    trip.destination = ''
    await settle()
    assert.equal(view.state.city, '')
    assert.equal(view.state.report, null)
  } finally {
    view.unmount()
  }
})

test('复制后的精选行程使用地点资料的沿途天气城市，不猜测普通地点', async () => {
  const requested = []
  // Saved account and guest items have no weather_city. These profiles have the
  // same shape returned by /api/featured-places/profile for the 青海 route.
  const trip = reactive({ id: 'guest-3', destination: '青海省', days: [{ items: [
    { name: '青海省博物馆' }, { name: '日月山' }, { name: '自定义地点' }, { name: '茶卡盐湖' },
  ] }] })
  const profiles = reactive({})
  const view = await mountWeather(trip, async path => {
    const city = decodeURIComponent(path.split('city=')[1])
    requested.push(city)
    return { ok: false, city, casts: [] }
  }, profiles)
  try {
    assert.deepEqual(view.state.cities, ['青海省'])
    Object.assign(profiles, { 青海省博物馆: { weather_city: '西宁' }, 日月山: { weather_city: '湟源' }, 茶卡盐湖: { weather_city: '乌兰' } })
    await settle()
    assert.deepEqual(view.state.cities, ['西宁', '湟源', '乌兰'])
    assert.equal(view.state.city, '西宁')
    view.state.city = '湟源'
    await settle()
    profiles['青海湖二郎剑景区'] = { weather_city: '共和' }
    trip.days[0].items.splice(2, 0, { name: '青海湖二郎剑景区' })
    await settle()
    assert.deepEqual(view.state.cities, ['西宁', '湟源', '共和', '乌兰'])
    assert.equal(view.state.city, '湟源')
    assert.deepEqual(requested, ['青海省', '西宁', '湟源'])
  } finally {
    view.unmount()
  }
})

test('多个目的地提供单独的天气城市，且保留行政区名称', async () => {
  const requested = []
  const trip = reactive({ id: 'guest-2', destination: '北京市、上海市' })
  const view = await mountWeather(trip, async path => {
    const city = decodeURIComponent(path.split('city=')[1])
    requested.push(city)
    return { ok: false, city, casts: [] }
  })
  try {
    assert.deepEqual(view.state.cities, ['北京市', '上海市'])
    assert.deepEqual(requested, ['北京市'])
    view.state.city = '上海市'
    await settle()
    assert.deepEqual(requested, ['北京市', '上海市'])
    trip.destination = '北京市·朝阳区'
    await settle()
    assert.deepEqual(view.state.cities, ['北京市·朝阳区'])
    assert.equal(requested.at(-1), '北京市·朝阳区')
  } finally {
    view.unmount()
  }
})
