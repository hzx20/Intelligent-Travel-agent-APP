<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRoute, useRouter } from 'vue-router'
import { api } from '../api'
import { useAuth } from '../store/auth'
import { guestTrips, isGuestTripId } from '../store/guestTrips'
import { saveTripSnapshot } from '../store/tripSnapshotSave'
import PlannerTripList from '../components/PlannerTripList.vue'
import FeaturedCarousel from '../components/FeaturedCarousel.vue'
import TripDatePicker from '../components/TripDatePicker.vue'
import TripMap from '../components/TripMap.vue'
import FeaturedWeather from '../components/FeaturedWeather.vue'
import DrivingItineraryMap from '../components/DrivingItineraryMap.vue'
import DrivingLeg from '../components/DrivingLeg.vue'
import PlannerPlaceLookup from '../components/PlannerPlaceLookup.vue'
import TripExpenses from '../components/TripExpenses.vue'
import { useDrivingRoutes } from '../store/drivingRoutes'
import { tripDateSummary } from '../utils/tripDates'
import { allowTripDeparture, guardTripUnload } from '../utils/tripDraftGuard'
import { registerAuthChangeGuard } from '../store/authChangeGuard'

const route = useRoute(), router = useRouter(), { user } = useAuth()
const screen = computed(() => route.path === '/' ? 'home' : route.path === '/trips/new' ? 'search' : route.path === '/trips/recommendations' ? 'recommendations' : route.path === '/trips/draft' ? 'draft' : route.path.startsWith('/trips/featured/') ? 'featured' : 'personal')
const destination = computed(() => String(route.query.destination || ''))
const list = ref([]), featured = ref([]), trip = ref(null), query = ref(''), suggestions = ref([]), selected = ref(0)
const tripsCursor = ref(null), loadingTripPage = ref(false), tripPageError = ref(''), tripListError = ref('')
const loading = ref(false), busy = ref(false), readingClipboard = ref(false), error = ref(''), tab = ref(0), panel = ref(''), preview = ref(null), input = ref(''), target = ref('new'), copied = ref(false)
const form = reactive({name:'', start_time:'', note:''}), editItem = ref(null), editVersion = ref(null), titleForm = reactive({title:'', start_date:''})
const draft = () => ({ title: `${destination.value || '新'}旅行`, destination: destination.value, start_date:null, days:[{id:1,day_number:1,theme:'',items:[]}], places:[] })
const currentDay = computed(() => trip.value?.days?.[Math.max(0,tab.value-1)])
const personal = computed(() => screen.value === 'personal' || screen.value === 'draft')
const selectedLocation = ref(null)
const mapOpen = ref(false), mapDayNumber = ref(0)
const visibleDays = computed(() => {
  if (!trip.value || screen.value === 'draft') return []
  if (mapOpen.value && mapDayNumber.value === 0) return trip.value.days.map(day => day.day_number)
  if (mapOpen.value) return [mapDayNumber.value]
  return tab.value && currentDay.value ? [currentDay.value.day_number] : []
})
const { legsByDay, retry: retryRoutes } = useDrivingRoutes(trip, visibleDays)
const placeProfiles = ref({})
watch(() => [trip.value, personal.value], async ([value, isPersonal], _, onCleanup) => {
  let active = true
  onCleanup(() => { active = false })
  placeProfiles.value = {}
  if (!value || !isPersonal || !value.destination) return
  const names = [...new Set((value.days || []).flatMap(day => day.items || []).map(item => item.name).filter(Boolean))]
  const profiles = await Promise.all(names.map(async name => {
    try {
      const result = await api.get(`/api/featured-places/profile?destination=${encodeURIComponent(value.destination)}&name=${encodeURIComponent(name)}`)
      return [name, result.profile]
    } catch { return [name, null] }
  }))
  if (active) placeProfiles.value = Object.fromEntries(profiles)
}, { immediate: true })
function profileFor(item) { return placeProfiles.value[item.name] || {} }
function openMap(dayNumber = 0) { mapDayNumber.value = dayNumber; mapOpen.value = true }
function followingLeg(item) { return (legsByDay.value[currentDay.value?.day_number] || []).find(leg => leg.start.id === item.id) }
const activeFeaturedId = ref(''), recommendationsExpanded = ref(false), recommendationCategory = ref('到县城去')
const carouselCards = computed(() => featured.value.filter(card => card.homepage_order != null).sort((a, b) => a.homepage_order - b.homepage_order))
const categoryCards = computed(() => featured.value.filter(card => card.recommendation_category === recommendationCategory.value))
let featuredReturn = null
function openFeatured(card, source = 'carousel') {
  featuredReturn = { id: card.id, source, scrollY: window.scrollY }
  router.push(`/trips/featured/${card.id}`)
}
function openRecommendations() { recommendationsExpanded.value = true }
async function restoreFeaturedReturn() {
  if (!featuredReturn || screen.value !== 'home') return
  const saved = featuredReturn
  featuredReturn = null
  await nextTick()
  requestAnimationFrame(() => requestAnimationFrame(() => {
    if (screen.value !== 'home') return
    window.scrollTo(0, saved.scrollY)
    const buttons = document.querySelectorAll(saved.source === 'list' ? '.category-card' : '.featured-strip .mini-card')
    ;[...buttons].find(button => button.dataset.featuredId === saved.id)?.focus({ preventScroll: true })
  }))
}
const popularDestinations = computed(() => [...new Set(featured.value.map(x => x.destination).filter(Boolean))])
const pendingKey = computed(() => `travel.snapshot.pending.${user.value?.id || 0}`)
const pending = ref(null)
const initialDraft = ref('')
const initialForm = ref('')
const initialLocation = ref('')
const dateDirty = ref(false)
const expenseDirty = ref(false), expenseSaving = ref(false)
const panelHasDraft = computed(() => {
  if (panel.value === 'item') return JSON.stringify(form) !== initialForm.value || JSON.stringify(selectedLocation.value) !== initialLocation.value
  if (panel.value === 'title') return JSON.stringify(titleForm) !== initialForm.value
  return (panel.value === 'dates' && dateDirty.value) || (panel.value === 'import' && Boolean(input.value.trim()))
})
const hasDraft = computed(() => panelHasDraft.value || expenseDirty.value || (screen.value === 'draft' && trip.value && JSON.stringify(trip.value) !== initialDraft.value))
let generation = 0, searchTimer, leavingAfterSave = false, unregisterAuthGuard
function confirmDeparture() {
  return leavingAfterSave || allowTripDeparture(hasDraft.value, busy.value || expenseSaving.value, message => window.confirm(message))
}
function beforeUnload(event) { guardTripUnload(event, hasDraft.value, busy.value || expenseSaving.value) }
function closePanel() {
  if (allowTripDeparture(panelHasDraft.value, busy.value, message => window.confirm(message))) panel.value = ''
}
onBeforeRouteLeave(confirmDeparture)
onBeforeRouteUpdate(confirmDeparture)
onMounted(() => {
  window.addEventListener('beforeunload', beforeUnload)
  unregisterAuthGuard = registerAuthChangeGuard(confirmDeparture)
})
onBeforeUnmount(() => {
  window.removeEventListener('beforeunload', beforeUnload)
  unregisterAuthGuard?.()
  clearTimeout(searchTimer)
})
function readPending() { try { pending.value = JSON.parse(sessionStorage.getItem(pendingKey.value) || 'null') } catch { pending.value = null } }
function requestId() { return globalThis.crypto.randomUUID() }
function abandonPending() { if(window.confirm('放弃只清除本次恢复信息，不会撤销可能已完成的保存。请先检查“我的行程”，确定放弃吗？')) { sessionStorage.removeItem(pendingKey.value); pending.value=null; error.value='' } }
function cover(t) { return t.cover_url || t.cover || '' }
function dateLabel(day) {
  if (trip.value?.date_mode === 'flexible' || !trip.value?.start_date) return `第 ${day.day_number} 天`
  const d = new Date(`${trip.value.start_date}T00:00:00`); d.setDate(d.getDate()+day.day_number-1)
  return `${String(d.getMonth()+1).padStart(2,'0')}.${String(d.getDate()).padStart(2,'0')} 周${'日一二三四五六'[d.getDay()]}`
}
function itemCount(t) { return (t.days || []).reduce((n,d) => n+(d.items || []).length,0) + (t.places || []).length }
function errorText(e) { return e?.message || '操作失败，请重试。' }
function latestTrips(rows) {
  return rows.sort((a, b) => String(b.updated_at || '').localeCompare(String(a.updated_at || '')))
}
async function loadMoreTrips() {
  if (!tripsCursor.value || !user.value || loadingTripPage.value) return
  const run = generation
  const params = new URLSearchParams({ cursor: tripsCursor.value })
  tripPageError.value = ''
  loadingTripPage.value = true
  try {
    const page = await api.get(`/api/trips/summaries?${params}`)
    if (run !== generation) return
    const byId = new Map(list.value.map(trip => [trip.id, trip]))
    for (const trip of page.items) byId.set(trip.id, trip)
    list.value = latestTrips([...byId.values()])
    tripsCursor.value = page.next_cursor
  } catch (e) {
    if (run === generation) tripPageError.value = `更多账号行程加载失败：${errorText(e)}`
  } finally {
    if (run === generation) loadingTripPage.value = false
  }
}
function tripDeleted(id) { list.value = list.value.filter(trip => trip.id !== id) }
async function load() {
  const run = ++generation; loading.value = true; error.value = ''; trip.value = null; tab.value = 0; copied.value = false
  tripsCursor.value = null; loadingTripPage.value = false; tripPageError.value = ''; tripListError.value = ''
  try {
    if (screen.value === 'home') {
      list.value = []
      const [account, local, cards] = await Promise.allSettled([
        user.value ? api.get('/api/trips/summaries') : Promise.resolve({items:[]}), guestTrips.list(), api.get('/api/featured-trips')
      ])
      if (run !== generation) return
      const failures = []
      if (account.status === 'rejected') failures.push(`账号行程加载失败：${errorText(account.reason)}`)
      if (local.status === 'rejected') failures.push(`本机行程加载失败：${errorText(local.reason)}`)
      list.value = latestTrips([...(account.status === 'fulfilled' ? account.value.items || [] : []),
        ...(local.status === 'fulfilled' ? local.value.items || [] : [])])
      if (account.status === 'fulfilled') tripsCursor.value = account.value.next_cursor
      tripListError.value = failures.join('；')
      if (cards.status === 'fulfilled') featured.value = cards.value.items || []; else featured.value=[]
      await restoreFeaturedReturn()
    } else if (screen.value === 'search') {
      const result = await api.get('/api/featured-trips')
      if (run === generation) featured.value = result.items || []
    } else if (screen.value === 'recommendations') {
      const result = await api.get(`/api/featured-trips?destination=${encodeURIComponent(destination.value)}`)
      if (run === generation) featured.value = result.items || []
    } else if (screen.value === 'featured') {
      const result = await api.get(`/api/featured-trips/${encodeURIComponent(route.params.id)}`)
      let id = 0
      result.days.forEach(day => day.items.forEach(item => { item.id = --id }))
      if (run === generation) trip.value = result
    }
    else if (screen.value === 'personal') { const result = isGuestTripId(String(route.params.id)) ? await guestTrips.get(String(route.params.id)) : await api.get(`/api/trips/${route.params.id}`); if (run === generation) trip.value = result }
    else if (screen.value === 'draft') { trip.value = draft(); initialDraft.value = JSON.stringify(trip.value); tab.value = 1 }
  } catch(e) { if (run === generation) error.value=errorText(e) }
  finally { if (run === generation) loading.value=false }
}
watch(() => [route.fullPath,user.value?.id], () => { panel.value=''; mapOpen.value=false; expenseDirty.value=false; expenseSaving.value=false; query.value=''; suggestions.value=[]; readPending(); load() }, {immediate:true})
watch(query, value => {
  clearTimeout(searchTimer); selected.value=0
  if (!value.trim()) { suggestions.value=[]; return }
  searchTimer=setTimeout(async()=> { try { const r=await api.get(`/api/destinations/suggest?q=${encodeURIComponent(value.trim())}`); if(query.value===value) suggestions.value=r.items || [] } catch { suggestions.value=[] } }, 180)
})
function choose(name) { if (name?.trim()) router.push({path:'/trips/recommendations',query:{destination:name.trim()}}) }
function goBack() {
  if (window.history.state?.back) router.back()
  else router.push('/')
}
function matchParts(name) { const index=name.toLowerCase().indexOf(query.value.toLowerCase()); return index<0 ? [name,'',''] : [name.slice(0,index),name.slice(index,index+query.value.length),name.slice(index+query.value.length)] }
function searchKey(e) { if(e.key==='ArrowDown'){e.preventDefault();selected.value=Math.min(selected.value+1,suggestions.value.length-1)} else if(e.key==='ArrowUp'){e.preventDefault();selected.value=Math.max(0,selected.value-1)} else if(e.key==='Enter'){e.preventDefault();choose(suggestions.value[selected.value]?.name || query.value)} }
function snapshot(source) { return {title: source.title, destination:source.destination || '',start_date:source.start_date || null,date_mode:source.date_mode || (source.start_date ? 'specific' : 'flexible'),flexible_kind:source.flexible_kind || null,flexible_start:source.flexible_start || null,flexible_end:source.flexible_end || null,cover_url:cover(source),days:(source.days || []).map(d=>({theme:d.theme || '',items:(d.items || []).map(i=>({...i}))})),places:(source.places || []).map(i=>({...i}))} }
async function saveSnapshot(data, targetTrip=null, resume=false) {
  if (busy.value) return
  if (pending.value && !resume) { error.value='上次保存结果待确认，请先继续原次保存。'; return }
  const owner = user.value?.id || 0, savedKey = pendingKey.value, path = route.fullPath, origin = screen.value
  error.value=''; busy.value=true
  try {
    let attempt=pending.value
    if (!attempt) { attempt={ownerId:owner,requestId:requestId(),snapshot:data,targetId:targetTrip?.id,version:targetTrip?.version}; sessionStorage.setItem(savedKey,JSON.stringify(attempt)); pending.value=attempt }
    const result=await saveTripSnapshot(attempt)
    if ((user.value?.id || 0)!==owner) return
    sessionStorage.removeItem(savedKey); pending.value=null
    if (route.fullPath!==path) return
    if (origin === 'featured') copied.value=true
    else {
      panel.value=''; leavingAfterSave=true
      try { await router.push(`/trips/${result.id}`) } finally { leavingAfterSave=false }
      if(screen.value === 'personal') await load()
    }
  } catch(e) { error.value=`${errorText(e)}。可继续原次保存，不会重新创建。` }
  finally { busy.value=false }
}
async function copyFeatured() { const data=snapshot(trip.value); data.title += ' - 副本'; await saveSnapshot(data) }
let importRevision = 0
watch(input, () => { importRevision++; preview.value = null; error.value = '' }, {flush:'sync'})
watch(panel, () => { importRevision++ }, {flush:'sync'})
function openImport() { input.value=''; preview.value=null; target.value='new'; error.value=''; panel.value='import' }
async function parseImport() {
  if (!input.value.trim() || busy.value) return
  const submitted = input.value, revision = importRevision
  busy.value=true;error.value='';preview.value=null
  try {
    const result = await api.post('/api/trips/note-import/preview',{input:submitted},{readOnly:true,timeout:30000})
    if (importRevision === revision && input.value === submitted && panel.value === 'import') preview.value=result
  } catch(e) { if (importRevision === revision && input.value === submitted && panel.value === 'import') error.value=errorText(e) }
  finally { busy.value=false }
}
async function pasteAndParse() {
  if (busy.value || readingClipboard.value) return
  if (!input.value.trim()) {
    const revision = importRevision
    readingClipboard.value=true; error.value=''
    try {
      if (!navigator.clipboard?.readText) throw new Error('clipboard unavailable')
      const value = await navigator.clipboard.readText()
      if (panel.value !== 'import' || revision !== importRevision) return
      if (!input.value.trim()) input.value=value
      if (!input.value.trim()) { error.value='剪贴板没有文字，请先复制链接，或在输入框中长按粘贴。'; return }
    } catch {
      if (panel.value !== 'import' || revision !== importRevision) return
      if (!input.value.trim()) { error.value='无法读取剪贴板，请在输入框中长按粘贴，再点击识别。'; return }
    } finally { readingClipboard.value=false }
  }
  await parseImport()
}
function importSnapshot() {
  const p=preview.value, days=[], source=(p.source_url || '').length <= 200 ? (p.source_url || '') : (p.source_type === 'xiaohongshu' ? '小红书公开笔记' : '')
  for (const d of (p.days || [])) {
    const dayNumber = Number(d.day_number)
    if (!Number.isInteger(dayNumber) || dayNumber < 1 || dayNumber > 30) continue
    while (days.length < dayNumber) days.push({theme:'',items:[]})
    days[dayNumber-1].items.push(...(d.items || []).map(i=>({name:i.name,note:i.note || '',start_time:i.time || '',kind:'地点',source})))
  }
  return {title:p.title || '导入的旅行',destination:'',start_date:null,cover_url:'',days,places:(p.unscheduled || []).map(i=>({name:i.name,note:i.note || '',source}))}
}
async function confirmImport() { const chosen=target.value === 'new' ? null : list.value.find(t=>String(t.id)===target.value); if(target.value!=='new'&&!chosen){error.value='目标行程已不可用，请重新选择';return} await saveSnapshot(importSnapshot(),chosen) }
function beginEdit(item=null) { if (expenseSaving.value) return; editItem.value=item; editVersion.value=trip.value.version; selectedLocation.value=item ? {name:item.name, lng:item.lng, lat:item.lat, amap_id:item.amap_id, address:item.address, source:item.source} : null; initialLocation.value=JSON.stringify(selectedLocation.value); Object.assign(form,{name:item?.name || '',start_time:item?.start_time || '',note:item?.note || ''}); initialForm.value=JSON.stringify(form); panel.value='item' }
function selectLocation(location) { form.name=location.name; selectedLocation.value=location }
async function mutate(kind, data) {
  if(busy.value || expenseSaving.value)return false; busy.value=true;error.value=''
  const t=trip.value,id=t.id,local=isGuestTripId(String(id)),version=editVersion.value ?? t.version, path=route.fullPath, owner=user.value?.id || 0
  try {
    let result
    if(kind==='item') result=local?await guestTrips.updateItem(id,editItem.value.id,{...data,version}):await api.patch(`/api/trips/${id}/items/${editItem.value.id}`,{...data,version})
    if(kind==='add') result=local?await guestTrips.addItem(id,currentDay.value.id,{...data,version}):await api.post(`/api/trips/${id}/days/${currentDay.value.id}/items`,{...data,version})
    if(kind==='delete') result=local?await guestTrips.deleteItem(id,editItem.value.id,{version}):await api.post(`/api/trips/${id}/items/${editItem.value.id}/delete`,{version})
    if(kind==='trip') result=local?await guestTrips.patch(id,{...data,version}):await api.patch(`/api/trips/${id}`,{...data,version})
    if(kind==='day') result=local?await guestTrips.addDay(id,{version}):await api.post(`/api/trips/${id}/days`,{version})
    if(kind==='dates') result=local?await guestTrips.updateDates(id,{...data,version}):await api.patch(`/api/trips/${id}/dates`,{...data,version})
    if (route.fullPath!==path || (user.value?.id || 0)!==owner) return false
    if(!result || String(result.id)!==String(id)) throw Error('保存回执无法确认，请重新加载行程')
    if (kind === 'dates' && (!Array.isArray(result.days) || result.days.length !== data.day_count ||
      ['date_mode','start_date','flexible_kind','flexible_start','flexible_end'].some(key => (result[key] ?? null) !== (data[key] ?? null)))) {
      throw Error('日期保存结果无法确认，请重新加载行程后核对')
    }
    trip.value=result;panel.value='';tab.value=Math.min(tab.value,result.days.length);return true
  } catch(e){if(route.fullPath===path && (user.value?.id || 0)===owner) error.value=errorText(e);return false} finally{busy.value=false}
}
async function saveItem() {
  if(!form.name.trim()){error.value='请填写地点名称';return}
  const data={...(editItem.value || {}),name:form.name.trim(),start_time:form.start_time,note:form.note}
  if (selectedLocation.value && data.name === selectedLocation.value.name) Object.assign(data, selectedLocation.value)
  else Object.assign(data, { lng: null, lat: null, amap_id: '', address: '' })
  if(screen.value==='draft') { if(editItem.value) Object.assign(editItem.value,data); else currentDay.value.items.push({...data,id:Date.now()});panel.value='';return }
  await mutate(editItem.value?'item':'add',data)
}
async function deleteItem() { if(!editItem.value || !window.confirm(`删除“${editItem.value.name}”？`))return; if(screen.value==='draft'){currentDay.value.items=currentDay.value.items.filter(i=>i!==editItem.value);panel.value=''}else await mutate('delete',{}) }
function editTitle() { if (expenseSaving.value) return; Object.assign(titleForm,{title:trip.value.title,start_date:trip.value.start_date || ''});initialForm.value=JSON.stringify(titleForm);editVersion.value=trip.value.version;panel.value='title' }
async function saveTitle(){ if(!titleForm.title.trim()){error.value='请填写行程名称';return} if(screen.value==='draft'){Object.assign(trip.value,{title:titleForm.title.trim(),start_date:titleForm.start_date || null});panel.value=''}else await mutate('trip',{title:titleForm.title.trim()}) }
function openDates() { if (expenseSaving.value) return; editVersion.value=trip.value.version;dateDirty.value=false;error.value='';panel.value='dates' }
async function saveDates(data) { await mutate('dates',data) }
async function addDay(){if(screen.value==='draft'){trip.value.days.push({id:Date.now(),day_number:trip.value.days.length+1,theme:'',items:[]});tab.value=trip.value.days.length}else{editVersion.value=trip.value.version;if(await mutate('day',{}))tab.value=trip.value.days.length}}
</script>

<template>
<main class="planner" :class="{'detail-page':['featured','personal','draft'].includes(screen)}">
  <template v-if="screen==='home'">
    <header class="home-head"><h1>行程计划</h1><button class="avatar" aria-label="个人中心" @click="router.push('/me')">♙</button></header>
    <div class="theme-row"><button class="search-round" aria-label="搜索目的地" @click="router.push('/trips/new')">⌕</button></div>
    <FeaturedCarousel v-if="carouselCards.length" :cards="carouselCards" v-model:active-id="activeFeaturedId" :expanded="recommendationsExpanded" @select="openFeatured" @view-all="openRecommendations" />
    <p v-else-if="!loading" class="muted">精选行程暂不可用</p>
    <section v-show="recommendationsExpanded" id="featured-recommendations" class="expanded-recommendations" aria-label="全部推荐">
      <div class="recommendation-heading"><h2>全部推荐</h2><button class="collapse-recommendations" @click="recommendationsExpanded=false">收起</button></div>
      <div class="theme-row" aria-label="推荐分类"><button v-for="category in ['到县城去', '小众秘境']" :key="category" class="pill" :class="{active: recommendationCategory===category}" :aria-pressed="recommendationCategory===category" @click="recommendationCategory=category">{{ category }}</button></div>
      <div class="recommendations"><button v-for="card in categoryCards" :key="card.id" class="large-card category-card" :data-featured-id="card.id" @click="openFeatured(card, 'list')"><img v-if="cover(card)" :src="cover(card)" alt=""><div v-else class="large-placeholder">✦</div><div><h2>{{card.title}}</h2><small>{{card.day_count}} 天 · {{card.place_count}} 个地点</small><p>{{card.description}}</p></div></button><p v-if="!categoryCards.length" class="muted">该分类暂无推荐路线</p></div>
    </section>
    <button class="explore-entry" @click="router.push('/spots')"><span>地点探索</span><small>发现景点与已收藏地点</small><span aria-hidden="true">→</span></button>
    <section class="my-trips">
      <PlannerTripList :trips="list" :loading="loading" :error="tripListError" :account-id="user?.id || 0"
        :has-more="!!tripsCursor" :loading-more="loadingTripPage" :page-error="tripPageError"
        @open="id => router.push(`/trips/${id}`)" @deleted="tripDeleted" @refresh="load" @load-more="loadMoreTrips" />
    </section>
    <button class="floating-plus" aria-label="创建行程" @click="panel='menu'">＋</button>
  </template>
  <template v-else-if="screen==='search'"><button class="back" aria-label="返回" @click="goBack()">‹</button><h1 class="page-title">想去哪儿</h1><div class="search-box"><input v-model="query" type="search" autocomplete="off" placeholder="输入城市 / 国家" aria-label="输入城市或国家" @keydown="searchKey"><button v-if="query" aria-label="清空" @click="query=''">×</button></div><div class="suggestions" role="listbox"><button v-for="(s,i) in suggestions" :key="s.name+s.region" :class="{chosen:i===selected}" @click="choose(s.name)"><b>{{matchParts(s.name)[0]}}<span class="hit">{{matchParts(s.name)[1]}}</span>{{matchParts(s.name)[2]}}</b><small>{{s.region}}</small></button><button v-if="query.trim()" @click="choose(query)"><b>使用“{{query.trim()}}”继续</b><small>按输入的目的地创建</small></button></div><section v-if="!query.trim() && popularDestinations.length" class="popular"><h2>热门目的地</h2><div><button v-for="city in popularDestinations" :key="city" class="pill" @click="choose(city)">{{city}}</button></div></section></template>
  <template v-else-if="screen==='recommendations'"><button class="back" aria-label="返回" @click="router.push('/trips/new')">‹</button><button class="destination-pill" @click="router.push('/trips/new')">{{destination}}　×</button><h1 class="page-title">推荐行程</h1><div class="recommendations"><button v-for="card in featured" :key="card.id" class="large-card" @click="router.push(`/trips/featured/${card.id}`)"><img v-if="cover(card)" :src="cover(card)" alt=""><div v-else class="large-placeholder">✦</div><div><h2>{{card.title}}</h2><small>{{card.day_count}} 天 · {{card.place_count}} 个地点</small><p>{{card.description}}</p></div></button><p v-if="!loading&&!featured.length" class="no-results">这里还没有精选路线，可以从空白行程开始。</p></div><div class="bottom-bar"><button class="black" @click="router.push({path:'/trips/draft',query:{destination}})">跳过推荐，继续创建</button></div></template>
  <template v-else-if="trip"><div class="detail-head"><button class="back" aria-label="返回" @click="goBack()">‹</button><div class="detail-title"><div><h1>{{trip.title}}</h1><p>{{tripDateSummary(trip)}} · {{trip.days.length}} 天 {{Math.max(0,trip.days.length-1)}} 晚</p></div><button v-if="personal" class="edit-title" @click="editTitle">编辑</button></div><button v-if="screen==='personal'" class="workspace-link date-entry" @click="openDates">选择日期 →</button></div><div class="detail-body"><div class="day-tabs"><button class="pill" :class="{active:tab===0}" @click="tab=0">总览</button><button v-for="(day,index) in trip.days" :key="day.id || index" class="pill" :class="{active:tab===index+1}" @click="tab=index+1">{{dateLabel(day)}}</button><button v-if="personal" class="pill" @click="addDay">＋ 天</button></div>
    <template v-if="tab===0">
      <h2>📝 行程说明</h2>
      <div class="note-card">{{trip.description || '记录这段旅程的点滴。'}}</div>
      <h2>行程概览</h2>
      <div v-if="screen !== 'draft'" class="map-preview"><div class="map-box"><TripMap :items="trip.days.flatMap(d=>d.items)" :connect="false" unavailable-message="地图暂不可用，仍可查看行程。" /></div><button class="preview-map-button" @click="openMap()">查看地图</button></div>
      <button v-for="(day,index) in trip.days" :key="day.id || index" class="day-summary" @click="tab=index+1"><strong>{{dateLabel(day)}}</strong><p>{{day.items.map(i=>i.name).join(' → ') || '还没有安排地点'}}</p></button>
      <div v-if="trip.places?.length" class="day-summary"><strong>待安排</strong><p>{{trip.places.map(i=>i.name).join('、')}}</p></div>
    </template>
    <template v-else-if="currentDay">
      <div class="day-heading"><h2 class="day-title">{{dateLabel(currentDay)}}</h2><button v-if="screen !== 'draft'" class="show-day-map" @click="openMap(currentDay.day_number)">查看地图</button></div>
      <div v-if="!currentDay.items.length" class="no-results">这一天还没有地点</div>
      <template v-for="(item,index) in currentDay.items" :key="item.id || index">
        <article class="attraction-card">
          <div class="attraction-heading">
            <span class="place-number">{{index+1}}</span>
            <div><small>{{item.kind || '地点'}} <template v-if="item.start_time">· {{item.start_time}}</template></small><h3>{{item.name}}</h3></div>
            <button v-if="personal" class="attraction-edit" @click="beginEdit(item)">编辑</button>
          </div>
          <img v-if="item.image_url" class="attraction-image" :src="item.image_url" :alt="item.name">
          <p v-if="item.description || profileFor(item).description">{{item.description || profileFor(item).description}}</p>
          <p v-if="item.highlight || profileFor(item).highlight"><b>游玩看点</b> {{item.highlight || profileFor(item).highlight}}</p>
          <p v-if="item.activity && item.activity !== (item.highlight || profileFor(item).highlight)"><b>游玩建议</b> {{item.activity}}</p>
          <p v-if="item.duration_min"><b>{{personal ? '计划停留' : '建议停留'}}</b> {{item.duration_min}} 分钟</p>
          <p v-if="personal && profileFor(item).duration_min"><b>建议停留</b> {{profileFor(item).duration_min}} 分钟</p>
          <p v-if="item.address || profileFor(item).address"><b>地址</b> {{item.address || profileFor(item).address}}</p>
          <p v-if="item.note"><b>备注</b> {{item.note}}</p>
        </article>
        <DrivingLeg v-if="followingLeg(item)" :leg="followingLeg(item)" @retry="retryRoutes" />
      </template>
      <button v-if="personal" class="add-place" @click="beginEdit()">＋ 添加地点</button>
    </template>
    <FeaturedWeather v-if="screen === 'featured' || screen === 'personal'" :trip="trip" :personal="screen === 'personal'" :place-profiles="placeProfiles" />
    <TripExpenses v-if="screen === 'personal'" :key="`${trip.id}-${user?.id || 0}`" :trip="trip" :current-day-id="tab ? currentDay?.id : null" :busy="busy" @updated="value => trip = value" @dirty="expenseDirty = $event" @saving="expenseSaving = $event" />
    <DrivingItineraryMap v-if="mapOpen" :trip="trip" :legs-by-day="legsByDay" :profile-for="profileFor" v-model:day-number="mapDayNumber" @retry="retryRoutes" @close="mapOpen=false" />
  </div><div v-if="screen==='featured'" class="bottom-bar"><button class="black" :disabled="busy" @click="copied ? router.push('/') : copyFeatured()">{{copied?'返回首页':busy?'正在复制…':'复制为我的行程'}}</button></div><div v-else-if="screen==='draft'" class="bottom-bar"><button class="black" :disabled="busy" @click="saveSnapshot(snapshot(trip))">{{busy?'正在保存…':'保存行程'}}</button></div></template>
  <p v-if="loading" class="status" role="status">正在加载…</p><div v-if="error && !panel" class="status error" role="alert">{{error}} <button @click="error=''">关闭</button></div><div v-if="screen !== 'home' && pending && !busy && !panel" class="recovery" role="status">上次保存结果待确认。<button @click="saveSnapshot(pending.snapshot,null,true)">继续原次保存</button><button @click="abandonPending">放弃恢复</button></div>
  <div v-if="panel" class="overlay" @click.self="closePanel"><div v-if="error" class="panel-error" role="alert">{{error}} <button @click="error=''">关闭</button><button v-if="pending" @click="panel='';saveSnapshot(pending.snapshot,null,true)">继续原次保存</button></div><div v-if="panel==='menu'" class="menu-panel"><button class="menu-create" @click="panel='';router.push('/trips/new')">创建新的行程 <span>⊕</span></button><button class="menu-import" @click="openImport">智能导入 <small>粘贴正文或分享链接</small><span>⇩</span></button><button class="close-panel" aria-label="关闭" @click="panel=''">×</button></div>
    <div v-else-if="panel==='import'" class="sheet import-sheet" role="dialog" aria-modal="true" aria-labelledby="import-title">
      <div class="sheet-head"><h2 id="import-title">智能导入地点/行程</h2><button type="button" aria-label="关闭导入" @click="closePanel">×</button></div>
      <p id="import-help">粘贴小红书分享文案、链接或中文维基导游链接，也可以直接粘贴正文。识别后可预览并确认保存。</p>
      <textarea v-model="input" aria-label="分享链接或正文" aria-describedby="import-help" placeholder="在这里长按粘贴链接或正文" rows="5"></textarea>
      <p v-if="error" class="import-error" role="alert">{{error}}</p>
      <div class="import-actions"><button type="button" class="black" :disabled="busy || readingClipboard" @click="pasteAndParse">{{busy || readingClipboard ? '正在识别…' : input.trim() ? '识别内容' : '粘贴并识别'}}</button></div>
      <template v-if="preview">
        <p v-if="preview.source_type==='wikivoyage'">来源：<a :href="preview.source_url" target="_blank" rel="noopener noreferrer">中文维基导游</a> · <a :href="preview.license_url" target="_blank" rel="noopener noreferrer">使用许可</a></p>
        <label>保存到<select v-model="target"><option value="new">新建行程</option><option v-for="t in list" :key="t.id" :value="String(t.id)">{{t.title}}</option></select></label>
        <p v-if="tripPageError || tripListError" class="import-error" role="alert">{{tripPageError || tripListError}}</p>
        <button v-if="tripListError" type="button" class="outline" :disabled="loading || busy" @click="load">重新加载行程</button>
        <button v-if="tripsCursor" type="button" class="outline" :disabled="loadingTripPage || busy" @click="loadMoreTrips">{{loadingTripPage ? '正在加载行程…' : '加载更多账号行程'}}</button>
        <h3>即将添加到：{{target==='new'?'新行程':list.find(t=>String(t.id)===target)?.title}}</h3>
        <p v-if="target!=='new' && preview.days?.length">识别出的日程会追加在已有行程的最后。</p>
        <div v-for="(d,index) in preview.days" :key="index" class="import-day"><b>第 {{d.day_number}} 天</b><p>{{d.items.map(i=>i.name).join(' → ')}}</p></div>
        <div v-if="preview.unscheduled?.length" class="import-day"><b>待安排</b><p>{{preview.unscheduled.map(i=>i.name).join('、')}}</p></div>
        <button class="black" :disabled="busy" @click="confirmImport">确认保存</button>
      </template>
    </div>
    <div v-else-if="panel==='item'" class="sheet"><div class="sheet-head"><h2>{{editItem?'编辑地点':'添加地点'}}</h2><button @click="closePanel">×</button></div><label>地点名称<input v-model="form.name" maxlength="160"></label><p v-if="selectedLocation && form.name.trim() === selectedLocation.name && Number.isFinite(selectedLocation.lng) && Number.isFinite(selectedLocation.lat)" role="status">已定位：{{ selectedLocation.address || selectedLocation.name }}</p><PlannerPlaceLookup :name="form.name" :city="trip.destination || ''" @select="selectLocation" /><label>时间<input v-model="form.start_time" type="time"></label><label>备注<textarea v-model="form.note" rows="5" maxlength="4000" placeholder="添加备注"></textarea></label><button class="black" :disabled="busy" @click="saveItem">保存</button><button v-if="editItem" class="delete" :disabled="busy" @click="deleteItem">删除地点</button></div>
    <div v-else-if="panel==='title'" class="sheet"><div class="sheet-head"><h2>编辑行程</h2><button @click="closePanel">×</button></div><label>行程名称<input v-model="titleForm.title" maxlength="100"></label><label v-if="screen==='draft'">出发日期<input v-model="titleForm.start_date" type="date"></label><button class="black" :disabled="busy" @click="saveTitle">保存</button></div>
    <TripDatePicker v-else-if="panel==='dates'" :trip="trip" :busy="busy" @dirty="dateDirty=$event" @close="closePanel" @confirm="saveDates" />
  </div>
</main>
</template>

<style scoped>
.expanded-recommendations { margin-top: 30px; }
.recommendation-heading { display: flex; align-items: center; justify-content: space-between; margin-bottom: 16px; }
.recommendation-heading h2 { font-size: 23px; }
.collapse-recommendations { border: 0; background: transparent; color: #666; padding: 8px; }
:global(body:has(.planner)){background:#f4f5f6;padding-bottom:0!important}.planner{--ink:#111;color:var(--ink);background:white;min-height:100dvh;max-width:600px;margin:auto;padding:48px 22px 140px;position:relative;box-shadow:0 0 45px #2638470a}.planner button{font:inherit;cursor:pointer}.planner button:focus-visible,.planner input:focus-visible,.planner textarea:focus-visible,.planner select:focus-visible{outline:3px solid #45b9e9;outline-offset:2px}.home-head{display:flex;align-items:center;justify-content:space-between;margin-bottom:30px}.home-head h1,.page-title{font-size:34px;line-height:1.2;letter-spacing:-.04em;font-weight:800}.avatar{width:44px;height:44px;border:1px solid #e8e8e8;border-radius:50%;background:#f8f8f8;color:#aaa;font-size:24px!important}.theme-row{display:flex;align-items:center;gap:9px;overflow:auto;scrollbar-width:none;margin-bottom:24px}.theme-row::-webkit-scrollbar,.featured-strip::-webkit-scrollbar,.day-tabs::-webkit-scrollbar{display:none}.pill,.search-round,.destination-pill{flex:none;border:1px solid #ebebeb;background:white;border-radius:28px;padding:10px 18px;min-height:43px;font-weight:650;color:#8c8c8c;white-space:nowrap}.pill.active{border:2px solid #111;color:#111}.search-round{padding:0;width:44px;font-size:25px!important;color:#111}.featured-strip{display:flex;gap:12px;overflow:auto;scroll-snap-type:x mandatory;margin-right:-22px;padding:0 22px 8px 0;scrollbar-width:none}.mini-card{scroll-snap-align:start;flex:0 0 235px;min-height:240px;border:0;border-radius:24px;background:#f6f6f6;text-align:left;padding:22px;display:flex;flex-direction:column;align-items:flex-start;gap:15px}.mini-card b{font-size:18px;line-height:1.4;min-height:50px}.mini-card img,.cover-placeholder{width:100px;height:76px;object-fit:cover;border-radius:14px}.cover-placeholder,.large-placeholder{display:grid;place-items:center;background:#dcebf5;color:#81b0c7;font-size:38px}.mini-card small{color:#999;font-weight:650;font-size:13px}.my-trips{margin-top:42px}.my-trips h2{font-size:24px;margin-bottom:18px}.empty{text-align:center;padding:12px 0 40px}.empty-art{font-size:30px;color:#ef9b67;height:110px;display:flex;align-items:center;justify-content:center;gap:10px}.empty-art span{display:grid;place-items:center;width:80px;height:80px;border:3px solid #333;border-radius:24px;transform:rotate(-15deg);font-size:46px;color:#42bcea}.empty h3{font-size:18px}.empty p{color:#999;margin:10px 0 22px}.black{display:flex;align-items:center;justify-content:center;min-height:50px;border:0;background:#080808;color:white;border-radius:40px;padding:12px 25px;font-size:16px!important;font-weight:700!important}.black:disabled{opacity:.55}.empty .black{margin:auto}.personal-card{width:100%;display:flex;justify-content:space-between;align-items:flex-start;gap:15px;border:0;border-radius:24px;background:#e0efff;text-align:left;padding:25px;margin-bottom:12px}.personal-card small{display:inline-block;background:#fff;border-radius:20px;color:#888;padding:5px 10px}.personal-card h3{font-size:20px;line-height:1.35;margin:16px 0 10px}.personal-card p{color:#78909d;font-weight:650;line-height:1.7}.personal-card img{width:84px;height:84px;object-fit:cover;border-radius:14px}.floating-plus{position:fixed;bottom:max(28px,env(safe-area-inset-bottom));right:max(calc((100vw - 600px)/2 + 24px),24px);z-index:12;width:58px;height:58px;border-radius:50%;border:2px solid #444;background:#000;color:#fff;font-size:37px!important;line-height:1;box-shadow:0 10px 24px #0003}.back{width:44px;height:44px;border:0;background:transparent;text-align:left;font-size:42px!important;line-height:1;padding:0;margin:-15px 0 38px}.page-title{margin:0 0 30px}.search-box{display:flex;border-radius:28px;background:#f4f4f4;align-items:center;padding:0 18px}.search-box input{width:100%;min-width:0;height:54px;border:0;outline:0;background:transparent;font-size:16px}.search-box input::-webkit-search-cancel-button{display:none}.search-box button{border:0;background:#ddd;color:#777;border-radius:50%;width:24px;height:24px;font-size:18px}.suggestions{padding-top:14px}.suggestions button{display:block;text-align:left;width:100%;background:white;border:0;border-bottom:1px solid #f3f3f3;padding:15px 0;min-height:66px}.suggestions b,.suggestions small{display:block}.suggestions b{font-size:19px}.suggestions small{color:#999;margin-top:5px}.suggestions .hit{color:#30b9ee}.suggestions .chosen{background:#f8fbfd}.destination-pill{display:block;background:#f5f5f5;color:#111;margin:0 0 40px}.recommendations{display:grid;gap:17px}.large-card{display:block;width:100%;padding:0;border:0;background:#fff;box-shadow:0 8px 30px #0000000d;border-radius:24px;overflow:hidden;text-align:left}.large-card img,.large-placeholder{width:100%;height:190px;object-fit:cover}.large-card>div:last-child{padding:20px}.large-card h2{font-size:22px;line-height:1.3}.large-card small{display:block;color:#999;margin:8px 0}.large-card p{font-size:15px;color:#555;line-height:1.6}.bottom-bar{position:fixed;z-index:10;bottom:0;left:50%;transform:translateX(-50%);width:min(100%,600px);padding:14px 22px max(18px,env(safe-area-inset-bottom));background:linear-gradient(transparent,#fff 30%)}.bottom-bar .black{width:100%}.no-results,.muted{color:#999;line-height:1.6;padding:25px 0}.detail-page{padding:0 0 140px;background:#e1f0ff}.detail-head{padding:48px 22px 30px}.detail-head .back{margin-bottom:38px}.detail-title{display:flex;align-items:end;justify-content:space-between;gap:10px}.detail-title h1{font-size:30px;line-height:1.2;letter-spacing:-.04em;overflow-wrap:anywhere}.detail-title p{color:#788d9a;margin-top:13px;font-weight:650}.edit-title{border:0;border-radius:30px;background:white;padding:9px 14px;white-space:nowrap}.detail-body{background:white;border-radius:25px 25px 0 0;min-height:65vh;padding:24px 22px 30px}.day-tabs{display:flex;gap:9px;overflow:auto;scrollbar-width:none;margin:0 -22px 28px;padding:0 22px}.detail-body h2{font-size:19px;margin:25px 0 14px}.note-card,.day-summary{background:#fafafa;border:1px solid #f0f0f0;border-radius:20px;padding:18px;line-height:1.7}.note-card{color:#666}.map-box{height:240px;border-radius:20px;overflow:hidden}.map-box :deep(.map-wrap){min-height:240px}.day-map{height:180px;margin-bottom:24px}.day-map :deep(.map-wrap){min-height:180px}.day-summary{display:block;text-align:left;width:100%;margin:10px 0;color:#111}.day-summary strong{font-size:19px}.day-summary p{font-size:14px;line-height:1.6;margin-top:8px}.day-title{font-size:27px!important}.place-row{display:flex;align-items:flex-start;gap:15px;width:100%;text-align:left;background:white;border:0;border-bottom:1px solid #f1f1f1;padding:18px 0;color:#111}.place-row:disabled{opacity:1;cursor:default}.place-row>span:nth-child(2){flex:1;min-width:0}.place-number{display:grid;place-items:center;width:48px;height:48px;flex:none;border-radius:14px;background:#e2f2fb;color:#4fa5c9;font-weight:700;font-size:18px}.place-row strong,.place-row small{display:block}.place-row strong{font-size:19px;line-height:1.4;margin:4px 0;overflow-wrap:anywhere}.place-row small{color:#999}.place-row p{color:#555;font-size:14px;line-height:1.6;margin-top:7px;white-space:pre-wrap}.chevron{font-size:24px;color:#bbb}.add-place{width:100%;border:1px dashed #b8cbd4;background:#f8fcff;border-radius:15px;padding:15px;margin-top:18px}.status{padding:20px;color:#777}.error{color:#a53d37}.status button,.recovery button{border:0;background:none;text-decoration:underline;color:inherit}.recovery{position:fixed;z-index:31;left:50%;bottom:90px;transform:translateX(-50%);width:min(90%,540px);background:#fff5dd;border-radius:12px;padding:12px;box-shadow:0 4px 20px #0002}.overlay{position:fixed;z-index:30;inset:0;background:#0007;display:flex;align-items:flex-end;justify-content:center}.menu-panel{width:min(100%,600px);padding:20px 24px max(24px,env(safe-area-inset-bottom));display:flex;flex-direction:column;align-items:flex-end;gap:10px}.menu-create,.menu-import{position:relative;display:block;width:min(100%,360px);min-height:110px;border:0;border-radius:28px;text-align:left;padding:22px;font-size:20px!important;font-weight:750!important}.menu-create{background:#000;color:#fff}.menu-import{background:#f7fcff;color:#111}.menu-import small{display:block;font-size:13px;font-weight:400;color:#888;margin-top:9px}.menu-create span,.menu-import span{position:absolute;right:22px;bottom:18px;font-size:28px}.close-panel{width:52px;height:52px;border:0;border-radius:50%;background:#858b8e;color:white;font-size:30px!important}.sheet{width:min(100%,600px);max-height:min(90dvh,900px);overflow:auto;background:white;border-radius:25px 25px 0 0;padding:24px 22px max(24px,env(safe-area-inset-bottom))}.sheet-head{display:flex;justify-content:space-between;align-items:center;margin-bottom:18px}.sheet-head h2{font-size:22px}.sheet-head button{border:0;background:none;font-size:28px;color:#888}.sheet p{color:#777;line-height:1.6;margin-bottom:12px}.sheet label{display:block;font-weight:650;margin:15px 0}.sheet input,.sheet textarea,.sheet select{display:block;width:100%;padding:13px;border:1px solid #e5e5e5;border-radius:12px;background:#fafafa;font:inherit;margin-top:8px}.sheet textarea{resize:vertical}.sheet .black{width:100%;margin-top:14px}.outline{border:1px solid #111;background:white;border-radius:25px;padding:10px 20px;margin-top:10px}.import-sheet{overscroll-behavior:contain}.import-sheet textarea{font-size:16px;min-height:110px}.import-sheet .import-error{color:#a53d37;margin:10px 0 0}.import-actions{display:flex;justify-content:flex-end}.import-actions .black{width:auto;margin-top:14px}.import-day{padding:10px 0;border-bottom:1px solid #eee}.import-day p{margin:5px 0}.delete{display:block;margin:14px auto 0;color:#b45151;border:0;background:none;padding:10px}@media(max-width:380px){.planner{padding-left:18px;padding-right:18px}.detail-page{padding-left:0;padding-right:0}.home-head h1,.page-title{font-size:31px}.mini-card{flex-basis:220px}.detail-title h1{font-size:27px}}
.local-manage{display:inline-block;margin:0 0 18px;color:#557a8f;font-size:14px;text-decoration:underline}.panel-error{position:fixed;z-index:32;top:max(16px,env(safe-area-inset-top));left:50%;transform:translateX(-50%);width:min(90%,540px);padding:14px;border-radius:12px;background:#fff3e8;color:#a53d37;box-shadow:0 5px 22px #0002;line-height:1.5}.panel-error button{background:none;border:0;color:inherit;text-decoration:underline;margin-left:8px}.workspace-link{display:inline-block;color:#557a8f;font-size:13px;margin-top:18px}
.date-entry{border:0;background:transparent;padding:0}
</style>

<style scoped>
.explore-entry { display:flex; align-items:center; gap:12px; width:100%; margin-top:25px; padding:17px 19px; border:0; border-radius:18px; background:#eef7fa; color:#203d47; text-align:left; }
.explore-entry span:first-child { font-weight:750; white-space:nowrap; }
.explore-entry small { flex:1; color:#6e8992; }
.explore-entry span:last-child { font-size:20px; }
.popular { margin-top: 32px; }
.popular h2 { font-size: 19px; margin-bottom: 14px; }
.popular div { display: flex; flex-wrap: wrap; gap: 9px; }
.map-preview { position: relative; }
.preview-map-button { position: absolute; right: 12px; bottom: 12px; border: 0; border-radius: 24px; background: white; padding: 10px 16px; font-weight: 700; box-shadow: 0 3px 14px #0002; }
.day-heading { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.show-day-map, .attraction-edit { border: 0; background: #f4f5f6; border-radius: 20px; padding: 9px 14px; color: #333; white-space: nowrap; }
.attraction-card { border: 1px solid #eee; border-radius: 20px; padding: 18px; background: #fff; }
.attraction-heading { display: flex; gap: 14px; align-items: center; }
.attraction-heading > div { flex: 1; min-width: 0; }
.attraction-heading small { color: #999; }
.attraction-heading h3 { font-size: 19px; overflow-wrap: anywhere; margin-top: 4px; }
.attraction-image { width: 100%; height: 160px; object-fit: cover; border-radius: 14px; margin-top: 14px; }
.attraction-card p { margin: 12px 0 0; color: #555; font-size: 14px; line-height: 1.7; white-space: pre-wrap; }
.attraction-card p b { color: #222; }
</style>
