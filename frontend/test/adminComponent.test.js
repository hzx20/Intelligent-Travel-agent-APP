import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { parse, compileScript } from '@vue/compiler-sfc'
import { createRenderer, createVNode, nextTick, ref } from 'vue'

test('未知票价可直接设置收费或免费，并发送明确标记', async () => {
  const calls = []
  globalThis.__adminTest = {
    user: ref({id: 1, is_admin: true}), restorePending: ref(false), restoreError: ref(''), externalSessionChange: ref(false),
    api: { get: async () => ({items: [], total: 0}), patch: async (url, body) => { calls.push({url, body}) } },
  }
  const source = await readFile(new URL('../src/views/AdminView.vue', import.meta.url), 'utf8')
  const { descriptor } = parse(source)
  assert.match(descriptor.template.content, /价格状态未知/)
  assert.match(descriptor.template.content, /s\.fee_status !== 'paid'[\s\S]*?update\('spot', s, false\)/)
  assert.match(descriptor.template.content, /s\.fee_status !== 'free'[\s\S]*?update\('spot', s, true\)/)
  const code = compileScript(descriptor, {id:'admin-test'}).content
    .replace(/from ['"]vue['"]/g, `from ${JSON.stringify(import.meta.resolve('vue'))}`)
    .replace(/import \{ api \} from ['"]\.\.\/api['"]/, 'const api = globalThis.__adminTest.api')
    .replace(/import \{ useAuth \} from ['"]\.\.\/store\/auth['"]/, 'const useAuth = () => globalThis.__adminTest')
  const {default: component} = await import(`data:text/javascript;base64,${Buffer.from(code).toString('base64')}`)
  component.render = () => null
  const renderer = createRenderer({createComment:()=>({}),insert(){},remove(){},parentNode:()=>null,nextSibling:()=>null,createText:()=>({}),setText(){},createElement:()=>({}),setElementText(){},patchProp(){}})
  const vnode = createVNode(component), root = {}; renderer.render(vnode, root)
  try {
    await new Promise(resolve => setImmediate(resolve)); await nextTick()
    await vnode.component.setupState.update('spot', {id: 8, is_free: false, fee_status:'unknown'}, false)
    await vnode.component.setupState.update('spot', {id: 8, is_free: false, fee_status:'unknown'}, true)
    assert.deepEqual(calls, [
      {url:'/api/admin/spots/8', body:{is_free:false}},
      {url:'/api/admin/spots/8', body:{is_free:true}},
    ])
  } finally { renderer.render(null, root); delete globalThis.__adminTest }
})
