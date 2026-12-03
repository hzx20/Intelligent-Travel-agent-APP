import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { parse, compileScript } from '@vue/compiler-sfc'
import { createRenderer, createVNode, nextTick } from 'vue'

const tick = async () => { await nextTick(); await new Promise(resolve => setImmediate(resolve)); await nextTick() }
async function mount(id = 'guest-test') {
  const trip = { id, version: 4, start_date: '2027-01-01', days: [{ id: 10, day_number: 1, items: [{ id: 11, name: '西湖' }] }] }
  const ctx = { calls: [], result: { items: [], totals: {} }, confirm: globalThis.window }
  globalThis.window = { confirm: () => true }
  ctx.guestTrips = {
    listExpenses: async id => { ctx.calls.push(['list', id]); return ctx.result },
    get: async id => ({ ...trip, id, version: 5 }),
    addExpense: async (id, data) => { ctx.calls.push(['add', id, data]); return { ...trip, version: 5 } },
    updateExpense: async (id, expense, data) => { ctx.calls.push(['edit', id, expense, data]); return { ...trip, version: 5 } },
    deleteExpense: async (id, expense, data) => { ctx.calls.push(['delete', id, expense, data]); return { ...trip, version: 5 } },
  }
  ctx.api = { get: async path => { ctx.calls.push(['api-get', path]); return ctx.result }, post: async (path, data) => { ctx.calls.push(['api-post', path, data]); return { ...trip, version: 5 } } }
  globalThis.__expenseTest = ctx
  const { descriptor } = parse(await readFile(new URL('../src/components/TripExpenses.vue', import.meta.url), 'utf8'))
  const code = compileScript(descriptor, { id: 'expenses-test' }).content
    .replace(/from ['"]vue['"]/g, `from ${JSON.stringify(import.meta.resolve('vue'))}`)
    .replace(/import \{ api \} from [^\n]+/, 'const api = globalThis.__expenseTest.api')
    .replace(/import \{ guestTrips, isGuestTripId \} from [^\n]+/, "const guestTrips = globalThis.__expenseTest.guestTrips; const isGuestTripId = id => id.startsWith('guest-')")
  const { default: component } = await import(`data:text/javascript;base64,${Buffer.from(code).toString('base64')}#${Math.random()}`)
  component.render = () => null
  const renderer = createRenderer({ createComment: () => ({}), insert() {}, remove() {}, parentNode: () => null,
    nextSibling: () => null, createText: () => ({}), setText() {}, createElement: () => ({}), setElementText() {}, patchProp() {} })
  const updates = [], dirty = [], saving = [], root = {}
  const vnode = createVNode(component, { trip, currentDayId: 10, onUpdated: value => updates.push(value), onDirty: value => dirty.push(value), onSaving: value => saving.push(value) })
  renderer.render(vnode, root); await tick()
  return { state: vnode.component.setupState, ctx, updates, dirty, saving, unmount() { renderer.render(null, root); globalThis.window = ctx.confirm; delete globalThis.__expenseTest } }
}

test('访客账本使用本机接口，金额按币种转换并保存关联安排', async () => {
  const m = await mount()
  try {
    const s = m.state
    assert.deepEqual(m.ctx.calls[0], ['list', 'guest-test'])
    Object.assign(s.form, { amount: '88.50', currency: 'CNY', category: '餐饮', day_id: 10, item_id: 11, spent_on: '2027-01-01', note: '晚餐' })
    await s.save()
    assert.deepEqual(m.ctx.calls[1], ['add', 'guest-test', { version: 4, amount_minor: 8850, currency: 'CNY', category: '餐饮', day_id: 10, item_id: 11, spent_on: '2027-01-01', note: '晚餐' }])
    assert.equal(m.updates[0].version, 5); assert.ok(m.saving.includes(true)); assert.equal(m.saving.at(-1), false)
    s.form.currency = 'JPY'; s.form.amount = '2.5'; await s.save()
    assert.match(s.error, /正整数/); assert.equal(m.ctx.calls.length, 2)
  } finally { m.unmount() }
})

test('账号保存冲突保留输入、禁止重复提交，核对并清空后才可重新填写', async () => {
  const m = await mount(123)
  try {
    const s = m.state
    m.ctx.api.post = async () => { throw Object.assign(new Error('conflict'), { status: 409 }) }
    s.form.amount = '12.50'; s.formTouched = true; await s.save()
    assert.equal(s.form.amount, '12.50'); assert.equal(s.reviewRequired, true)
    let retried = false; m.ctx.api.post = async () => { retried = true }
    await s.save(); assert.equal(retried, false)
    s.clearForm(); assert.equal(s.form.amount, '12.50'); assert.match(s.error, /先核对/)
    m.ctx.api.get = async path => path === '/api/trips/123' ? { id: 123, version: 5, days: [] } : m.ctx.result
    await s.review(); assert.match(s.reviewMessage, /核对/); assert.equal(s.reviewRequired, true)
    s.clearForm(); assert.equal(s.reviewRequired, false); assert.equal(s.form.amount, '')
  } finally { m.unmount() }
})
