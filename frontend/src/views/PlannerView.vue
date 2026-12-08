<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRoute, useRouter } from 'vue-router'
import { api } from '../api'
import { useAuth } from '../store/auth'
import { guestTrips, isGuestTripId } from '../store/guestTrips'
import { saveTripSnapshot } from '../store/tripSnapshotSave'
import PlannerTripList from '../components/PlannerTripList.vue'
import FeaturedStrip from '../components/FeaturedStrip.vue'
import FeaturedCover from '../components/FeaturedCover.vue'
import FeaturedCoverCredit from '../components/FeaturedCoverCredit.vue'
import TripDatePicker from '../components/TripDatePicker.vue'
import TripEditDialog from '../components/TripEditDialog.vue'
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
const recommendationsExpanded = ref(false), recommendationCategory = ref('到县城去')
const destinationRecommendations = ref([]), recommendationError = ref('')
const featuredStrip = ref(null)
const recommendationsHeading = ref(null)
const featuredCards = computed(() => featured.value.filter(card => card.homepage_order != null).sort((a, b) => a.homepage_order - b.homepage_order))
const categoryCards = computed(() => featured.value.filter(card => card.recommendation_category === recommendationCategory.value))
const coverCredits = computed(() => Object.fromEntries(featured.value.filter(card => card.cover_url && card.cover_credit)
  .map(card => [card.cover_url, card.cover_credit])))
let featuredReturn = null
function openFeatured(card, source = 'strip') {
  featuredReturn = { id: card.id, source, scrollY: window.scrollY, scrollLeft: featuredStrip.value?.getScrollLeft() ?? 0 }
  router.push(`/trips/featured/${card.id}`)
}
async function openRecommendations() {
  recommendationsExpanded.value = true
  await nextTick()
  recommendationsHeading.value?.focus()
}
async function collapseRecommendations() {
  recommendationsExpanded.value = false
  await nextTick()
  featuredStrip.value?.focusViewAll()
}
async function restoreFeaturedReturn() {
  if (!featuredReturn || screen.value !== 'home') return
  const saved = featuredReturn
  featuredReturn = null
  await nextTick()
  requestAnimationFrame(() => requestAnimationFrame(() => {
    if (screen.value !== 'home') return
    window.scrollTo(0, saved.scrollY)
    featuredStrip.value?.restorePosition(saved.scrollLeft, saved.source === 'strip' ? saved.id : null)
    if (saved.source === 'list') {
      const buttons = document.querySelectorAll('.category-card')
      Array.from(buttons).find(button => button.dataset.featuredId === saved.id)?.focus({ preventScroll: true })
    }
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
const createButton = ref(null)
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
watch(panel, async (next, previous) => {
  await nextTick()
  if (previous === 'menu' && next === 'import') document.querySelector('.import-sheet textarea')?.focus()
  if ((previous === 'menu' || previous === 'import') && !next && screen.value === 'home') {
    createButton.value?.focus({ preventScroll: true })
  }
})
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
      destinationRecommendations.value = []
      recommendationError.value = ''
      try {
        const result = await api.get(`/api/featured-trips?destination=${encodeURIComponent(destination.value)}`)
        if (run === generation) destinationRecommendations.value = result.items || []
      } catch (e) {
        if (run === generation) recommendationError.value = errorText(e)
      }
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
function searchKey(event) {
  if (event.isComposing) return
  if (event.key === 'Enter') {
    event.preventDefault()
    choose(suggestions.value[selected.value]?.name || query.value)
  } else if (suggestions.value.length && ['ArrowDown', 'ArrowUp'].includes(event.key)) {
    event.preventDefault()
    const delta = event.key === 'ArrowDown' ? 1 : -1
    selected.value = Math.max(0, Math.min(selected.value + delta, suggestions.value.length - 1))
  }
}
function snapshot(source) { return {title: source.title, destination:source.destination || '',start_date:source.start_date || null,date_mode:source.date_mode || (source.start_date ? 'specific' : 'flexible'),flexible_kind:source.flexible_kind || null,flexible_start:source.flexible_start || null,flexible_end:source.flexible_end || null,cover_url:cover(source),days:(source.days || []).map(d=>({theme:d.theme || '',items:(d.items || []).map(i=>({...i}))})),places:(source.places || []).map(i=>({...i}))} }
async function saveSnapshot(data, targetTrip=null, resume=false) {
  if (busy.value) return
  if (pending.value && !resume) { error.value='上次保存结果待确认，请先继续原次保存。'; return }
  if (resume && !pending.value) return
  if (resume && screen.value === 'draft' && !confirmDeparture()) return
  const owner = user.value?.id || 0, savedKey = pendingKey.value, path = route.fullPath, origin = screen.value
  error.value = ''
  busy.value = true
  try {
    let attempt = pending.value
    if (!attempt) {
      attempt = { ownerId: owner, requestId: requestId(), snapshot: data, targetId: targetTrip?.id, version: targetTrip?.version }
      sessionStorage.setItem(savedKey, JSON.stringify(attempt))
      pending.value = attempt
    }
    const result = await saveTripSnapshot(attempt)
    if ((user.value?.id || 0) !== owner) return
    sessionStorage.removeItem(savedKey)
    pending.value = null
    if (route.fullPath !== path) return
    if (origin === 'featured' && !resume) copied.value = true
    else {
      panel.value = ''
      const savedPath = `/trips/${result.id}`
      if (route.fullPath === savedPath) {
        await load()
      } else {
        leavingAfterSave = true
        try { await router.push(savedPath) } finally { leavingAfterSave = false }
      }
    }
  } catch (e) {
    if ((user.value?.id || 0) === owner && route.fullPath === path) error.value = errorText(e)
  } finally { busy.value = false }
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
<main class="planner" :class="{ 'home-page': screen === 'home' }">
    <header v-if="screen==='home'" class="home-head">
      <div class="home-toolbar">
        <h1><span class="brand-mark" aria-hidden="true"></span>行程计划</h1>
        <div class="home-actions">
          <button type="button" class="toolbar-link" @click="router.push('/me')">个人中心</button>
          <button ref="createButton" type="button" class="main-action" aria-label="新建 · 创建行程" aria-haspopup="dialog"
            @click="panel='menu'"><span aria-hidden="true">+</span> 新建</button>
        </div>
      </div>
    </header>
    <div v-if="pending && !busy && !panel" class="recovery">
      <span role="status">上次保存结果待确认。</span>
      <button type="button" @click="saveSnapshot(null,null,true)">继续原次保存</button>
      <button type="button" @click="abandonPending">放弃恢复</button>
    </div>
    <div v-if="screen==='home'" class="home-content">
      <button type="button" class="home-search" aria-label="搜索目的地" @click="router.push('/trips/new')">
        <span class="search-symbol" aria-hidden="true"></span>
        <span>搜索城市或国家</span>
        <span class="home-arrow" aria-hidden="true">›</span>
      </button>
      <FeaturedStrip v-if="featuredCards.length" ref="featuredStrip" :cards="featuredCards"
        :expanded="recommendationsExpanded" @select="openFeatured" @view-all="openRecommendations" />
      <p v-else-if="!loading" class="no-results">精选行程暂不可用</p>
      <section v-show="recommendationsExpanded" id="featured-recommendations" class="expanded-recommendations" aria-labelledby="recommendations-heading">
        <div class="recommendation-heading">
          <h2 id="recommendations-heading" ref="recommendationsHeading" tabindex="-1">全部推荐</h2>
          <button type="button" class="toolbar-link" @click="collapseRecommendations">收起</button>
        </div>
        <div class="theme-row" role="group" aria-label="推荐分类">
          <button v-for="category in ['到县城去', '小众秘境']" :key="category" class="pill"
            :class="{active: recommendationCategory===category}" :aria-pressed="recommendationCategory===category"
            @click="recommendationCategory=category">{{ category }}</button>
        </div>
        <div class="recommendations">
          <article v-for="card in categoryCards" :key="card.id" class="recommendation">
            <button type="button" class="large-card category-card" :data-featured-id="card.id" @click="openFeatured(card, 'list')">
              <FeaturedCover :src="cover(card)" />
              <span class="recommendation-copy"><strong>{{card.title}}</strong><small>{{card.day_count}} 天 · {{card.place_count}} 个地点</small><span>{{card.description}}</span></span>
            </button>
            <FeaturedCoverCredit :credit="card.cover_credit" />
          </article>
          <p v-if="!categoryCards.length" class="no-results">该分类暂无推荐路线</p>
        </div>
      </section>
      <button type="button" class="explore-entry" @click="router.push('/spots')">
        <span class="explore-symbol" aria-hidden="true">⌖</span>
        <span><strong>地点探索</strong><small>发现景点与已收藏地点</small></span>
        <span class="home-arrow" aria-hidden="true">↗</span>
      </button>
      <PlannerTripList class="home-trip-list" :trips="list" :loading="loading" :error="tripListError" :account-id="user?.id || 0"
        :has-more="!!tripsCursor" :loading-more="loadingTripPage" :page-error="tripPageError" :cover-credits="coverCredits"
        @open="id => router.push(`/trips/${id}`)" @deleted="tripDeleted" @refresh="load" @load-more="loadMoreTrips" />
    </div>
  <template v-else-if="screen==='search'">
    <button class="back" aria-label="返回" @click="goBack()"><span aria-hidden="true">‹</span> 返回</button>
    <h1 class="page-title">想去哪儿</h1>
    <div class="search-box">
      <span class="search-symbol" aria-hidden="true"></span>
      <input v-model="query" type="search" autocomplete="off" placeholder="输入城市 / 国家" aria-label="输入城市或国家" @keydown="searchKey">
      <button v-if="query" type="button" aria-label="清空" @click="query=''">×</button>
    </div>
    <div v-if="query.trim()" class="suggestions" role="group" aria-label="匹配的目的地">
      <button v-for="(s,i) in suggestions" :key="s.name+s.region" :class="{chosen:i===selected}" @click="choose(s.name)">
        <span>{{matchParts(s.name)[0]}}<b class="hit">{{matchParts(s.name)[1]}}</b>{{matchParts(s.name)[2]}}</span><small>{{s.region}}</small>
      </button>
      <button @click="choose(query)"><b>使用“{{query.trim()}}”继续</b><small>按输入的目的地创建</small></button>
    </div>
    <section v-if="!query.trim() && popularDestinations.length" class="popular">
      <h2>热门目的地</h2>
      <div><button v-for="city in popularDestinations" :key="city" class="outline" @click="choose(city)">{{city}}</button></div>
    </section>
  </template>
  <template v-else-if="screen==='recommendations'">
    <button class="back" aria-label="返回" @click="router.push('/trips/new')"><span aria-hidden="true">‹</span> 返回</button>
    <h1 class="page-title">推荐行程</h1>
    <div class="destination-row"><span>{{ destination }}</span><button type="button" class="toolbar-link" @click="router.push('/trips/new')">更换目的地</button></div>
    <div v-if="recommendationError" class="status error" role="alert">
      推荐行程加载失败：{{ recommendationError }}
      <button type="button" @click="load">重新加载推荐</button>
    </div>
    <div class="recommendations destination-results">
      <article v-for="card in destinationRecommendations" :key="card.id" class="recommendation">
        <button type="button" class="large-card" @click="router.push(`/trips/featured/${card.id}`)">
          <FeaturedCover :src="cover(card)" />
          <span class="recommendation-copy"><strong>{{card.title}}</strong><small>{{card.day_count}} 天 · {{card.place_count}} 个地点</small><span>{{card.description}}</span></span>
        </button>
        <FeaturedCoverCredit :credit="card.cover_credit" />
      </article>
      <p v-if="!loading && !recommendationError && !destinationRecommendations.length" class="no-results">这里还没有精选路线，可以从空白行程开始。</p>
    </div>
    <div class="bottom-bar"><button class="main-action" @click="router.push({path:'/trips/draft',query:{destination}})">跳过推荐，继续创建</button></div>
  </template>
  <template v-else-if="trip">
    <header class="detail-head">
      <div class="detail-actions">
        <button class="back" aria-label="返回" @click="goBack()"><span aria-hidden="true">‹</span> 返回</button>
        <button v-if="screen==='featured'" class="toolbar-link" :disabled="busy" @click="copied ? router.push('/') : copyFeatured()">
          {{copied?'返回首页':busy?'正在复制…':'复制为我的行程'}}
        </button>
      </div>
      <div class="detail-title">
        <div>
          <h1>{{trip.title}}</h1>
          <p>{{tripDateSummary(trip)}} · {{trip.days.length}} 天 {{Math.max(0,trip.days.length-1)}} 晚<template v-if="screen === 'featured'"> · {{itemCount(trip)}} 个地点</template></p>
        </div>
        <button v-if="personal" class="edit-title" @click="editTitle">编辑</button>
      </div>
      <button v-if="screen==='personal'" class="date-entry" @click="openDates">选择日期 →</button>
    </header>
    <div class="detail-body">
    <div class="day-tabs" role="group" aria-label="行程天次">
      <button class="pill" :class="{active:tab===0}" :aria-pressed="tab===0" @click="tab=0">总览</button>
      <button v-for="(day,index) in trip.days" :key="day.id || index" class="pill" :class="{active:tab===index+1}"
        :aria-pressed="tab===index+1" @click="tab=index+1">{{dateLabel(day)}}</button>
      <button v-if="personal" class="pill" aria-label="添加一天" @click="addDay">＋ 天</button>
    </div>
    <template v-if="tab===0">
      <section v-if="screen !== 'draft'" class="map-preview" aria-label="路线预览">
        <div class="day-heading"><h2>路线预览</h2><button class="preview-map-button" @click="openMap()">查看地图</button></div>
        <div class="map-box">
          <TripMap :items="trip.days.flatMap(d=>d.items)" :connect="screen === 'featured'" :connect-groups="trip.days.map(d => d.items)"
            :day-numbers="trip.days.map(d => d.day_number)" :route-days="trip.days"
            :route-schematic="screen === 'featured'" unavailable-message="地图暂不可用，仍可查看行程。" />
        </div>
      </section>
      <section class="notes"><h2>行程说明</h2><div class="note-card">{{trip.description || '记录这段旅程的点滴。'}}</div></section>
      <h2 class="section-heading">行程概览</h2>
      <button v-for="(day,index) in trip.days" :key="day.id || index" class="day-summary" @click="tab=index+1"><strong>{{dateLabel(day)}}</strong><span>{{day.items.map(i=>i.name).join(' → ') || '还没有安排地点'}}</span></button>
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
    <DrivingItineraryMap v-if="mapOpen" :trip="trip" :legs-by-day="legsByDay" :profile-for="profileFor" :route-schematic="screen === 'featured'"
      v-model:day-number="mapDayNumber" @retry="retryRoutes" @close="mapOpen=false" />
  </div>
  <div v-if="screen==='draft'" class="bottom-bar"><button class="main-action" :disabled="busy" @click="saveSnapshot(snapshot(trip))">{{busy?'正在保存…':'保存行程'}}</button></div>
  </template>
  <p v-if="loading" class="status" role="status">正在加载…</p><div v-if="error && !panel" class="status error" role="alert">{{error}} <button @click="error=''">关闭</button></div>
  <TripEditDialog v-if="panel" class="planner-dialog" :class="{ 'create-dialog': panel === 'menu' }"
    :label="{menu:'新建行程', import:'智能导入地点/行程', item:editItem ? '编辑地点' : '添加地点', title:'编辑行程', dates:'选择行程日期'}[panel]"
    :busy="busy" @close="closePanel">
    <div v-if="error && (panel !== 'import' || pending)" class="panel-error" role="alert">
      {{error}} <button type="button" @click="error=''">关闭提示</button>
      <button v-if="pending && !busy" type="button" @click="saveSnapshot(null,null,true)">继续原次保存</button>
      <button v-if="pending && !busy" type="button" @click="abandonPending">放弃恢复</button>
    </div>
    <section v-if="panel==='menu'" class="sheet menu-panel">
      <div class="sheet-head"><h2>新建行程</h2><button type="button" aria-label="关闭" @click="closePanel">×</button></div>
      <button type="button" class="create-option" @click="panel='';router.push('/trips/new')">
        <span class="option-symbol" aria-hidden="true">+</span><span><strong>创建新的行程</strong><small>从目的地开始</small></span><span aria-hidden="true">›</span>
      </button>
      <button type="button" class="create-option" @click="openImport">
        <span class="option-symbol" aria-hidden="true">↓</span><span><strong>智能导入</strong><small>粘贴正文或分享链接</small></span><span aria-hidden="true">›</span>
      </button>
    </section>
    <div v-else-if="panel==='import'" class="sheet import-sheet">
      <div class="sheet-head"><h2 id="import-title">智能导入地点/行程</h2><button type="button" aria-label="关闭导入" @click="closePanel">×</button></div>
      <p id="import-help">粘贴小红书分享文案、链接或中文维基导游链接，也可以直接粘贴正文。识别后可预览并确认保存。</p>
      <textarea v-model="input" aria-label="分享链接或正文" aria-describedby="import-help" placeholder="在这里长按粘贴链接或正文" rows="5"></textarea>
      <p v-if="error && !pending" class="import-error" role="alert">{{error}}</p>
      <div class="import-actions"><button type="button" class="main-action" :disabled="busy || readingClipboard" @click="pasteAndParse">{{busy || readingClipboard ? '正在识别…' : input.trim() ? '识别内容' : '粘贴并识别'}}</button></div>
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
        <button class="main-action" :disabled="busy" @click="confirmImport">确认保存</button>
      </template>
    </div>
    <div v-else-if="panel==='item'" class="sheet"><div class="sheet-head"><h2>{{editItem?'编辑地点':'添加地点'}}</h2><button type="button" aria-label="关闭地点编辑" @click="closePanel">×</button></div><label>地点名称<input v-model="form.name" maxlength="160"></label><p v-if="selectedLocation && form.name.trim() === selectedLocation.name && Number.isFinite(selectedLocation.lng) && Number.isFinite(selectedLocation.lat)" role="status">已定位：{{ selectedLocation.address || selectedLocation.name }}</p><PlannerPlaceLookup :name="form.name" :city="trip.destination || ''" @select="selectLocation" /><label>时间<input v-model="form.start_time" type="time"></label><label>备注<textarea v-model="form.note" rows="5" maxlength="4000" placeholder="添加备注"></textarea></label><button class="main-action" :disabled="busy" @click="saveItem">保存</button><button v-if="editItem" class="delete" :disabled="busy" @click="deleteItem">删除地点</button></div>
    <div v-else-if="panel==='title'" class="sheet"><div class="sheet-head"><h2>编辑行程</h2><button type="button" aria-label="关闭行程编辑" @click="closePanel">×</button></div><label>行程名称<input v-model="titleForm.title" maxlength="100"></label><label v-if="screen==='draft'">出发日期<input v-model="titleForm.start_date" type="date"></label><button class="main-action" :disabled="busy" @click="saveTitle">保存</button></div>
    <TripDatePicker v-else-if="panel==='dates'" :trip="trip" :busy="busy" @dirty="dateDirty=$event" @close="closePanel" @confirm="saveDates" />
  </TripEditDialog>
</main>
</template>

<style scoped>
.planner {
  --gutter: max(20px, env(safe-area-inset-left), env(safe-area-inset-right));
  width: min(100%, 820px);
  min-height: 100dvh;
  margin-inline: auto;
  padding: max(12px, env(safe-area-inset-top)) var(--gutter) max(32px, env(safe-area-inset-bottom));
}
.home-page { width: 100%; padding: 0 0 max(32px, env(safe-area-inset-bottom)); }
.home-head {
  position: sticky;
  inset-block-start: 0;
  z-index: 12;
  padding-top: env(safe-area-inset-top);
  border-bottom: 1px solid var(--border);
  background: var(--surface);
}
.home-toolbar, .home-content {
  width: min(100%, 820px);
  margin-inline: auto;
  padding-inline: var(--gutter);
}
.home-toolbar, .home-actions, .recommendation-heading, .detail-actions, .day-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 4px 8px;
}
.home-toolbar { min-height: 60px; padding-block: 8px; }
.home-toolbar h1 { display: flex; align-items: center; gap: 8px; font-size: 1.125rem; line-height: 1.25; }
.home-actions { justify-content: flex-end; margin-inline-start: auto; }
.brand-mark, .explore-symbol, .option-symbol {
  flex: none;
  display: grid;
  place-items: center;
  border-radius: 8px;
  background: var(--primary-soft);
  color: var(--primary);
}
.brand-mark { position: relative; width: 28px; height: 28px; border: 1px solid var(--border); }
.brand-mark::before {
  content: "";
  width: 10px;
  height: 10px;
  border-inline-start: 2px solid var(--primary);
  border-block-end: 2px solid var(--primary);
  transform: translate(-1px, 1px) skewY(-30deg);
}
.brand-mark::after { content: ""; position: absolute; top: 5px; right: 5px; width: 4px; height: 4px; border-radius: 50%; background: var(--route-point); }
.home-content { display: grid; grid-template-columns: minmax(0, 1fr); gap: 24px; padding-block: 16px 0; }
.home-content .home-trip-list { margin-top: 0; }
.home-search, .explore-entry {
  display: flex;
  align-items: center;
  gap: 12px;
  width: 100%;
  min-height: 48px;
  border: 1px solid var(--border);
  border-radius: var(--radius);
  background: var(--surface);
  text-align: start;
  padding: 12px;
}
.home-search { color: var(--muted); }
.home-arrow { margin-inline-start: auto; color: var(--primary); font-size: 1.25rem; line-height: 1; }
.search-symbol { position: relative; flex: none; width: 15px; height: 15px; margin-inline-end: 4px; border: 1.5px solid var(--primary); border-radius: 50%; }
.search-symbol::after { content: ""; position: absolute; width: 7px; height: 1.5px; top: 11px; left: 10px; transform: rotate(45deg); transform-origin: left center; background: var(--primary); }
.explore-entry:hover, .home-search:hover { border-color: var(--primary); }
.explore-entry:active, .home-search:active { background: var(--primary-soft); }
.explore-symbol, .option-symbol { width: 36px; height: 36px; font-size: 1.125rem; }
.explore-entry small { display: block; color: var(--muted); font-size: .875rem; }
.expanded-recommendations { scroll-margin-block-start: calc(72px + env(safe-area-inset-top)); }
.recommendation-heading h2 { scroll-margin-block-start: calc(72px + env(safe-area-inset-top)); }
.recommendation-heading h2, .popular h2, .detail-body h2 { font-size: 1.25rem; line-height: 1.35; overflow-wrap: anywhere; }
.theme-row, .day-tabs {
  display: flex;
  align-items: stretch;
  flex-wrap: wrap;
  gap: 0 12px;
  margin-block-end: 16px;
  border-bottom: 1px solid var(--border);
}
.pill {
  min-height: 44px;
  padding: 8px 8px 6px;
  border: 0;
  border-bottom: 3px solid transparent;
  background: transparent;
  color: var(--muted);
  font-variant-numeric: tabular-nums;
}
.pill.active { border-bottom-color: var(--primary); color: var(--primary); font-weight: 700; }
.pill:hover { background: var(--primary-soft); }
.recommendations { display: grid; gap: 12px; }
.recommendation { min-width: 0; }
.recommendation .cover-credit { margin: 4px 0 0 12px; }
.large-card {
  width: 100%;
  height: auto;
  display: grid;
  grid-template-columns: minmax(68px, 24%) minmax(0, 1fr);
  align-items: start;
  gap: 12px;
  padding: 12px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  text-align: start;
}
.large-card:hover { border-color: var(--primary); }
.large-card:active { background: var(--primary-soft); }
.large-card .featured-cover { border-radius: 7px; aspect-ratio: 1.3; }
.large-card .featured-cover :deep(.cover-placeholder) { padding: 2px; }
.recommendation-copy { display: grid; gap: 4px; overflow-wrap: anywhere; }
.recommendation-copy small, .recommendation-copy > span { color: var(--muted); font-size: .875rem; }
.recommendation-copy small, .detail-title p { font-variant-numeric: tabular-nums; }
.destination-results .large-card { grid-template-columns: minmax(0, 1fr); padding: 0; overflow: hidden; gap: 0; }
.destination-results .featured-cover { aspect-ratio: 2.24; border-radius: 0; }
.destination-results .recommendation-copy { padding: 14px 16px; }
.destination-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 4px 8px;
  margin-block: 12px 16px;
  padding-inline: 12px 4px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  font-weight: 650;
  overflow-wrap: anywhere;
}
.main-action, .outline, .back, .toolbar-link, .edit-title, .date-entry, .preview-map-button, .show-day-map,
.attraction-edit, .add-place, .sheet-head button, .delete {
  min-height: 44px;
  border: 1px solid transparent;
  border-radius: var(--control-radius);
  padding: 8px 12px;
  background: transparent;
  color: var(--primary);
  font-weight: 650;
  transition: background-color 150ms, border-color 150ms;
}
.main-action { background: var(--primary); color: var(--primary-ink); }
.main-action:hover:not(:disabled) { background: color-mix(in srgb, var(--primary) 86%, var(--text)); }
.main-action:active:not(:disabled) { background: color-mix(in srgb, var(--primary) 68%, var(--text)); }
.main-action:disabled, .toolbar-link:disabled { opacity: .66; }
.home-actions button { font-size: .875rem; white-space: nowrap; }
.home-actions .toolbar-link { padding-inline: 6px; }
.back { padding-inline: 0 8px; text-align: start; }
.back span { font-size: 1.25em; line-height: 1; }
.outline, .edit-title, .preview-map-button, .show-day-map, .attraction-edit { border-color: var(--border); background: var(--surface); }
.outline:hover, .toolbar-link:hover, .back:hover, .edit-title:hover, .date-entry:hover, .preview-map-button:hover,
.show-day-map:hover, .attraction-edit:hover, .add-place:hover, .sheet-head button:hover, .create-option:hover { background: var(--primary-soft); }
.page-title, .detail-title h1 { font-size: clamp(1.75rem, 4vw, 2rem); line-height: 1.25; overflow-wrap: anywhere; }
.detail-title h1 { text-wrap: balance; }
.page-title { margin-block: 8px 16px; }
.search-box {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 0 4px 0 14px;
  border: 1px solid var(--field-border);
  border-radius: var(--control-radius);
  background: var(--surface);
}
.search-box:focus-within { border-color: var(--focus); }
.search-box input { width: 100%; min-width: 0; min-height: 48px; background: transparent; border: 0; padding: 0 6px; }
.search-box input::-webkit-search-cancel-button { appearance: none; }
.search-box button { min-width: 44px; min-height: 44px; border: 0; background: transparent; color: var(--primary); font-size: 1.25rem; }
.suggestions { display: grid; margin-block-start: 12px; border: 1px solid var(--border); border-radius: var(--radius); background: var(--surface); }
.suggestions button {
  min-height: 48px;
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 4px 12px;
  padding: 10px 12px;
  border: 0;
  border-inline-start: 3px solid transparent;
  border-radius: var(--control-radius);
  background: transparent;
  text-align: start;
  overflow-wrap: anywhere;
}
.suggestions button + button { border-top: 1px solid var(--border); }
.suggestions button.chosen { border-inline-start-color: var(--primary); }
.suggestions button.chosen, .suggestions button:hover { background: var(--primary-soft); color: var(--primary); }
.suggestions small { color: var(--muted); font-size: .8125rem; }
.popular { margin-block: 24px; }
.popular div { display: flex; flex-wrap: wrap; gap: 8px; margin-block-start: 12px; }
.detail-head { padding-bottom: 12px; }
.detail-actions { margin-bottom: 10px; }
.detail-title { display: flex; align-items: start; justify-content: space-between; gap: 8px 12px; }
.detail-title > div { min-width: 0; }
.detail-title p { margin-block: 6px 0; color: var(--muted); font-size: .875rem; }
.detail-title .edit-title { flex-shrink: 0; }
.date-entry { margin: 6px 0 0; padding-inline-start: 0; }
.day-tabs { margin-bottom: 16px; }
.day-heading { margin-block-end: 12px; }
.map-preview, .notes { margin-block-end: 24px; }
.map-box { min-width: 0; overflow: hidden; border: 1px solid var(--border); border-radius: var(--radius); }
.section-heading, .notes h2 { margin-block-end: 8px; }
.note-card, .day-summary, .attraction-card, .no-results {
  padding: 14px 16px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  overflow-wrap: anywhere;
}
.note-card { white-space: pre-wrap; }
.day-summary { display: block; width: 100%; margin-block-end: 8px; text-align: start; }
.day-summary span, .day-summary p { display: block; margin-block-start: 4px; color: var(--muted); }
button.day-summary:hover { border-color: var(--primary); }
.attraction-card { margin-block: 8px; border-inline-start: 3px solid var(--primary); }
.attraction-heading { display: flex; align-items: center; flex-wrap: wrap; gap: 8px 12px; }
.attraction-heading > div { flex: 1 1 116px; min-width: 0; }
.attraction-heading small, .attraction-card p, .no-results { color: var(--muted); }
.attraction-heading small { font-size: .8125rem; font-variant-numeric: tabular-nums; }
.attraction-heading h3 { font-size: 1.125rem; line-height: 1.35; }
.place-number { flex: none; display: grid; place-items: center; min-width: 36px; min-height: 36px; padding: 2px 6px; border-radius: 8px; background: var(--route-soft); color: var(--route-point); font-weight: 700; }
.attraction-image { width: 100%; aspect-ratio: 2.24; object-fit: cover; border-radius: var(--control-radius); margin-block-start: 12px; }
.attraction-card p { margin-block-start: 8px; white-space: pre-wrap; }
.attraction-card p b { color: var(--text); }
.add-place { width: 100%; border: 1px dashed var(--field-border); margin-block-start: 12px; background: var(--surface); }
.bottom-bar {
  position: sticky;
  z-index: 6;
  bottom: 0;
  margin-block-start: 24px;
  padding: 12px 0 max(12px, env(safe-area-inset-bottom));
  border-top: 1px solid var(--border);
  background: var(--bg);
}
.bottom-bar .main-action { width: 100%; }
.status, .recovery, .panel-error { padding: 12px; color: var(--muted); overflow-wrap: anywhere; }
.home-page > :is(.status, .recovery) { width: min(calc(100% - 2 * var(--gutter)), 756px); margin-inline: auto; }
.status button, .recovery button, .panel-error button { min-height: 44px; padding: 6px; border: 0; background: transparent; text-decoration: underline; color: inherit; }
.status.error, .panel-error { color: var(--danger); background: var(--danger-soft); border-radius: var(--control-radius); }
.recovery { margin-top: 12px; background: var(--warning-soft); color: var(--warning); border-radius: var(--radius); }
dialog.planner-dialog { width: min(560px, calc(100% - 24px)); max-height: calc(100dvh - max(32px, env(safe-area-inset-top))); overscroll-behavior: contain; }
dialog.create-dialog { width: min(360px, calc(100% - 24px)); }
.sheet { padding: 16px 20px 20px; }
.sheet-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 8px; }
.sheet-head h2 { font-size: 1.25rem; line-height: 1.35; }
.sheet-head button { flex: none; min-width: 44px; font-size: 1.25rem; }
.sheet p { color: var(--muted); margin-bottom: 8px; }
.sheet a { color: var(--primary); text-decoration: underline; }
.sheet label { display: block; font-weight: 650; margin: 12px 0; }
.sheet input, .sheet textarea, .sheet select {
  display: block;
  width: 100%;
  min-width: 0;
  min-height: 44px;
  margin-top: 6px;
  padding: 8px 10px;
  border: 1px solid var(--field-border);
  border-radius: var(--control-radius);
  background: var(--surface-inset);
}
.sheet textarea { resize: vertical; }
.sheet > .main-action { width: 100%; margin-top: 12px; }
.import-actions { display: flex; justify-content: flex-end; margin-block: 12px; }
.import-sheet .import-error { color: var(--danger); margin-block-start: 8px; }
.import-day { margin-block-start: 8px; padding: 8px 12px; border-inline-start: 3px solid var(--primary); background: var(--surface-inset); }
.import-day p { margin: 4px 0 0; }
.delete { display: block; margin: 8px auto 0; color: var(--danger); }
.delete:hover { background: var(--danger-soft); }
.create-option {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: center;
  gap: 12px;
  width: 100%;
  padding: 10px;
  margin-bottom: 8px;
  border: 1px solid var(--border);
  border-radius: var(--control-radius);
  background: var(--surface);
  text-align: start;
}
.create-option small { display: block; color: var(--muted); font-size: .875rem; }
.create-option span:last-child { color: var(--primary); }
@media (min-width: 650px) {
  .planner { --gutter: 32px; }
  .home-toolbar { min-height: 66px; }
  .destination-results { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .destination-results .no-results { grid-column: 1 / -1; }
}
@media (max-width: 550px) {
  dialog.planner-dialog:not(.create-dialog) { width: 100%; margin: auto 0 0; border-radius: var(--radius) var(--radius) 0 0; padding-bottom: env(safe-area-inset-bottom); }
  dialog.create-dialog { margin: calc(68px + env(safe-area-inset-top)) 12px auto auto; }
}
</style>
