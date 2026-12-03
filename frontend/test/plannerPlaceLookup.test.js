import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { parse, compileScript } from '@vue/compiler-sfc'
import { createRenderer, createVNode, nextTick, reactive } from 'vue'

const tick = async () => { await nextTick(); await new Promise(resolve => setImmediate(resolve)); await nextTick() }

async function mountLookup() {
  const context = { post: async () => ({ items: [] }) }
  globalThis.__placeLookupTest = context
  const { descriptor } = parse(await readFile(new URL('../src/components/PlannerPlaceLookup.vue', import.meta.url), 'utf8'))
  const code = compileScript(descriptor, { id: 'place-lookup-test' }).content
    .replace(/from ['"]vue['"]/g, `from ${JSON.stringify(import.meta.resolve('vue'))}`)
    .replace(/import \{ api \} from [^\n]+/, 'const api=globalThis.__placeLookupTest')
  const { default: component } = await import(`data:text/javascript;base64,${Buffer.from(code).toString('base64')}#${Math.random()}`)
  component.render = () => null
  const renderer = createRenderer({ createComment: () => ({}), insert() {}, remove() {}, parentNode: () => null,
    nextSibling: () => null, createText: () => ({}), setText() {}, createElement: () => ({}), setElementText() {}, patchProp() {} })
  const root = {}, props = reactive({ name: '西湖', city: '杭州' }), selected = []
  const vnode = createVNode(component, { ...props, onSelect: value => selected.push(value) })
  renderer.render(vnode, root); await tick()
  return { state: vnode.component.setupState, instance: vnode.component, context, selected,
    changeName(value) { vnode.component.props.name = value },
    unmount() { renderer.render(null, root); delete globalThis.__placeLookupTest } }
}

test('仅明确选择有效候选时发送地图坐标', async () => {
  const m = await mountLookup()
  try {
    let request
    m.context.post = async (path, body) => {
      request = { path, body }
      return { items: [{ name: '西湖风景名胜区', city: '杭州', address: '西湖区', lng: 120.1, lat: 30.2, amap_id: 'poi' },
        { name: '无坐标结果', lng: null, lat: null }] }
    }
    await m.state.search()
    assert.deepEqual(request, { path: '/api/map/place-search', body: { keyword: '西湖', city: '杭州' } })
    assert.equal(m.selected.length, 0); assert.equal(m.state.results.length, 1)
    m.state.choose(m.state.results[0])
    assert.deepEqual(m.selected[0], { name: '西湖风景名胜区', address: '西湖区', lng: 120.1, lat: 30.2, amap_id: 'poi', source: '高德地图' })
  } finally { m.unmount() }
})

test('修改名称或城市后丢弃过期结果，服务失败不触发选择', async () => {
  const m = await mountLookup()
  try {
    let resolve
    m.context.post = () => new Promise(done => { resolve = done })
    const request = m.state.search()
    m.changeName('西溪'); resolve({ items: [{ name: '旧结果', lng: 120, lat: 30 }] }); await request
    assert.equal(m.state.results.length, 0); assert.equal(m.state.searched, false)
    m.context.post = async () => { throw new Error('地图不可用') }
    await m.state.search(); assert.equal(m.state.error, '地图不可用'); assert.equal(m.selected.length, 0)
    m.state.cityInput = ''; await m.state.search(); assert.match(m.state.error, /城市/)
  } finally { m.unmount() }
})
