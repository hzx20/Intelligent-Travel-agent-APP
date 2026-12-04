import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { parse, compileScript } from '@vue/compiler-sfc'
import { createRenderer, createVNode, nextTick, ref, reactive } from 'vue'

const tick = async () => { await nextTick(); await new Promise(resolve => setImmediate(resolve)); await nextTick() }

async function mountPlanner() {
  const previousWindow = globalThis.window
  globalThis.window = { addEventListener(){}, removeEventListener(){}, confirm:()=>true }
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
    .replace(/import \{ onBeforeRouteLeave, onBeforeRouteUpdate, useRoute, useRouter \} from [^\n]+/,"const onBeforeRouteLeave=()=>{}, onBeforeRouteUpdate=()=>{}, useRoute=()=>globalThis.__plannerImportTest.route, useRouter=()=>({push(){},back(){}})")
    .replace(/import \{ api \} from [^\n]+/,"const api=globalThis.__plannerImportTest.api")
    .replace(/import \{ useAuth \} from [^\n]+/,"const useAuth=()=>({user:globalThis.__plannerImportTest.user,openLogin(){}})")
    .replace(/import \{ guestTrips, isGuestTripId \} from [^\n]+/,"const guestTrips=globalThis.__plannerImportTest.guestTrips, isGuestTripId=()=>false")
    .replace(/import \{ saveTripSnapshot \} from [^\n]+/,"const saveTripSnapshot=()=>{}")
    .replace(/import TripMap from [^\n]+/,"const TripMap={}")
    .replace(/import (PlannerTripList|FeaturedCarousel|FeaturedWeather|DrivingItineraryMap|DrivingLeg|TripDatePicker|PlannerPlaceLookup|TripExpenses) from [^\n]+/g, "const $1={}")
    .replace(/import \{ tripDateSummary \} from [^\n]+/, "const tripDateSummary=trip=>trip.start_date || '出发时间待定'")
    .replace(/import \{ allowTripDeparture, guardTripUnload \} from [^\n]+/, `import { allowTripDeparture, guardTripUnload } from ${JSON.stringify(new URL('../src/utils/tripDraftGuard.js',import.meta.url).href)}`)
    .replace(/import \{ registerAuthChangeGuard \} from [^\n]+/, `import { registerAuthChangeGuard } from ${JSON.stringify(new URL('../src/store/authChangeGuard.js',import.meta.url).href)}`)
    .replace(/import \{ useDrivingRoutes \} from [^\n]+/, "const useDrivingRoutes=()=>({legsByDay:ref({}),retry(){}})")
  const {default:component}=await import(`data:text/javascript;base64,${Buffer.from(code).toString('base64')}#${Math.random()}`)
  component.render=()=>null
  const renderer=createRenderer({createComment:()=>({}),insert(){},remove(){},parentNode:()=>null,nextSibling:()=>null,createText:()=>({}),setText(){},createElement:()=>({}),setElementText(){},patchProp(){}})
  const root={},node=createVNode(component);renderer.render(node,root);await tick()
  node.component.setupState.panel='import'
  return {state:node.component.setupState,context,unmount(){renderer.render(null,root); globalThis.window=previousWindow}}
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

test('导入预览中乱序或重复天数仍保存到对应日期', async () => {
  const m=await mountPlanner(), {state}=m
  try {
    state.preview={title:'导入',days:[
      {day_number:2,items:[{name:'西湖'}]},
      {day_number:1,items:[{name:'灵隐寺'}]},
      {day_number:2,items:[{name:'河坊街'}]},
    ],unscheduled:[]}
    const data=state.importSnapshot()
    assert.deepEqual(data.days.map(day=>day.items.map(item=>item.name)),[['灵隐寺'],['西湖','河坊街']])
  } finally {m.unmount();delete globalThis.__plannerImportTest;delete globalThis.sessionStorage}
})

test('登录后首页同时保留账号行程与本机行程', async () => {
  const m=await mountPlanner(), {state,context}=m
  try {
    context.api.get=async path=>path==='/api/trips/summaries' ? {items:[{id:4,title:'账号旅行',updated_at:'2026-11-01',day_count:1}],next_cursor:null} : {items:[]}
    context.guestTrips.list=async()=>({items:[{id:'guest-abc',title:'本机旅行',updated_at:'2026-12-01',days:[]}]})
    context.user.value={id:1}
    await tick(); await tick()
    assert.deepEqual(state.list.map(row=>row.title),['本机旅行','账号旅行'])
  } finally {m.unmount();delete globalThis.__plannerImportTest;delete globalThis.sessionStorage}
})

test('切换账号会丢弃旧账号正在加载的下一页', async () => {
  const m=await mountPlanner(), {state,context}=m
  try {
    let completePage
    context.api.get=async path=>{
      if(path==='/api/trips/summaries?cursor=owner-one') return new Promise(resolve=>{completePage=resolve})
      if(path!=='/api/trips/summaries') return {items:[]}
      if(context.user.value.id===1) return {items:[{id:4,title:'前一账号'}],next_cursor:'owner-one'}
      return {items:[{id:7,title:'当前账号'}],next_cursor:null}
    }
    context.user.value={id:1}
    await tick()
    const page=state.loadMoreTrips()
    assert.equal(state.loadingTripPage,true)
    context.user.value={id:2}
    await tick()
    completePage({items:[{id:5,title:'前一账号的较早行程'}],next_cursor:null})
    await page
    assert.deepEqual(state.list.map(row=>row.title),['当前账号'])
    assert.equal(state.loadingTripPage,false)
  } finally {m.unmount();delete globalThis.__plannerImportTest;delete globalThis.sessionStorage}
})

test('日期回执与提交不一致时保留弹层，正确回执后切换为具体日期', async () => {
  const m=await mountPlanner(), {state,context}=m
  try {
    state.trip={id:7,version:3,title:'哈尔滨',date_mode:'flexible',start_date:null,
      flexible_kind:'range',flexible_start:'2026-12-20',flexible_end:'2026-12-27',
      days:[{id:1,day_number:1,items:[]},{id:2,day_number:2,items:[{name:'冰雪大世界'}]}]}
    state.openDates()
    const change={date_mode:'specific',start_date:'2026-12-20',flexible_kind:null,flexible_start:null,flexible_end:null,day_count:2}
    let received
    context.api.patch=async (path,body)=>{received={path,body};return {...state.trip,version:4}}
    await state.saveDates(change)
    assert.equal(state.panel,'dates')
    assert.match(state.error,/无法确认/)
    assert.equal(state.trip.date_mode,'flexible')
    assert.equal(received.path,'/api/trips/7/dates')
    assert.equal(received.body.version,3)
    context.api.patch=async ()=>({...state.trip,...change,version:4})
    await state.saveDates(change)
    assert.equal(state.panel,'')
    assert.equal(state.trip.start_date,'2026-12-20')
    assert.equal(state.trip.days[1].items[0].name,'冰雪大世界')
  } finally {m.unmount();delete globalThis.__plannerImportTest;delete globalThis.sessionStorage}
})
