import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { parse, compileScript } from '@vue/compiler-sfc'
import { createRenderer, createVNode, nextTick, ref, reactive } from 'vue'

const tick = async () => { await nextTick(); await new Promise(resolve => setImmediate(resolve)); await nextTick() }

async function mountPlanner() {
  const context = {
    route: reactive({path:'/', fullPath:'/', query:{}, params:{}}), user:ref(null),
    api:{get:async()=>({items:[]}),post:async()=>({title:'预览',days:[],unscheduled:[{name:'西湖'}]})},
    guestTrips:{list:async()=>({items:[]})},
  }
  globalThis.__plannerImportTest=context
  globalThis.sessionStorage={getItem:()=>null,setItem(){},removeItem(){}}
  const {descriptor}=parse(await readFile(new URL('../src/views/PlannerView.vue',import.meta.url),'utf8'))
  const code=compileScript(descriptor,{id:'planner-import-test'}).content
    .replace(/from ['"]vue['"]/g,`from ${JSON.stringify(import.meta.resolve('vue'))}`)
    .replace(/import \{ useRoute, useRouter \} from [^\n]+/,"const useRoute=()=>globalThis.__plannerImportTest.route, useRouter=()=>({push(){},back(){}})")
    .replace(/import \{ api \} from [^\n]+/,"const api=globalThis.__plannerImportTest.api")
    .replace(/import \{ useAuth \} from [^\n]+/,"const useAuth=()=>({user:globalThis.__plannerImportTest.user,openLogin(){}})")
    .replace(/import \{ guestTrips, isGuestTripId \} from [^\n]+/,"const guestTrips=globalThis.__plannerImportTest.guestTrips, isGuestTripId=()=>false")
    .replace(/import \{ saveTripSnapshot \} from [^\n]+/,"const saveTripSnapshot=()=>{}")
    .replace(/import TripMap from [^\n]+/,"const TripMap={}")
  const {default:component}=await import(`data:text/javascript;base64,${Buffer.from(code).toString('base64')}#${Math.random()}`)
  component.render=()=>null
  const renderer=createRenderer({createComment:()=>({}),insert(){},remove(){},parentNode:()=>null,nextSibling:()=>null,createText:()=>({}),setText(){},createElement:()=>({}),setElementText(){},patchProp(){}})
  const root={},node=createVNode(component);renderer.render(node,root);await tick()
  node.component.setupState.panel='import'
  return {state:node.component.setupState,context,unmount(){renderer.render(null,root)}}
}

test('链接面板读取剪贴板、保留人工输入并丢弃过期预览', async () => {
  const oldNavigator=Object.getOwnPropertyDescriptor(globalThis,'navigator')
  let readCount=0
  Object.defineProperty(globalThis,'navigator',{configurable:true,value:{clipboard:{readText:async()=>{readCount++;return 'https://xhslink.com/o/example'}}}})
  const m=await mountPlanner(), {state,context}=m
  try {
    let submitted=''
    context.api.post=async(_,body)=>{submitted=body.input;return {title:'识别成功',days:[],unscheduled:[]}}
    await state.pasteAndParse()
    assert.equal(submitted,'https://xhslink.com/o/example')
    assert.equal(state.input,submitted);assert.equal(state.preview.title,'识别成功')
    state.input='手动粘贴的正文';assert.equal(state.preview,null)
    await state.pasteAndParse();assert.equal(submitted,'手动粘贴的正文');assert.equal(readCount,1)
    let complete
    context.api.post=()=>new Promise(resolve=>{complete=resolve})
    const pending=state.pasteAndParse()
    state.input='已修改';state.input='手动粘贴的正文'
    complete({title:'旧结果',days:[],unscheduled:[]});await pending
    assert.equal(state.preview,null)
    state.input=''
    navigator.clipboard.readText=async()=>{throw Error('denied')}
    await state.pasteAndParse();assert.equal(state.input,'');assert.match(state.error,/长按粘贴/)
  } finally {
    m.unmount();delete globalThis.__plannerImportTest;delete globalThis.sessionStorage
    if(oldNavigator)Object.defineProperty(globalThis,'navigator',oldNavigator);else delete globalThis.navigator
  }
})

test('登录后首页同时保留账号行程与本机行程', async () => {
  const m=await mountPlanner(), {state,context}=m
  try {
    context.api.get=async path=>path==='/api/trips' ? {items:[{id:4,title:'账号旅行',updated_at:'2026-11-01',days:[]}]} : {items:[]}
    context.guestTrips.list=async()=>({items:[{id:'guest-abc',title:'本机旅行',updated_at:'2026-12-01',days:[]}]})
    context.user.value={id:1}
    await tick(); await tick()
    assert.deepEqual(state.list.map(row=>row.title),['本机旅行','账号旅行'])
  } finally {m.unmount();delete globalThis.__plannerImportTest;delete globalThis.sessionStorage}
})
