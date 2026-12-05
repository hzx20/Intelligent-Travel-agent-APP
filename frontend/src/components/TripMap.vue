<script setup>
import { computed, onMounted, onBeforeUnmount, nextTick, ref, watch } from 'vue'
import { loadAmap } from '../utils/amap'
import { waitForMapReady } from '../utils/mapReady'
import { isLocationFreeRest, routeDayColor } from '../utils/tripRouteSummary'
const props = defineProps({
  items: { type: Array, default: () => [] }, selectedId: { type: Number, default: null },
  routes: { type: Array, default: () => [] }, connect: { type: Boolean, default: true },
  connectGroups: { type: Array, default: null }, active: { type: Boolean, default: true },
  drivingOnly: Boolean, dayNumbers: { type: Array, default: () => [] },
  routeSchematic: { type: Boolean, default: false },
  routeDays: { type: Array, default: () => [] },
  routeCheckDays: { type: Array, default: () => [] },
  unavailableMessage: { type: String, default: '地图暂不可用，行程编辑不受影响。' },
  emptyMessage: { type: String, default: '添加带坐标的地点后，将在这里显示。' },
})
const emit = defineEmits(['select'])
const container = ref(null), error = ref(''), ready = ref(false), hasPoints = ref(false)
let map = null, AMap = null, overlays = [], disposed = false, lastGeometry = null
let initialization = null, reactivateAfterStart = false
const starting=ref(false)
// Curated POIs without a verified AMap ID must never appear as partial or
// approximate map markers. Keep every stop, in itinerary order, in the fallback.
const schematicDays = computed(() => props.routeDays.length
  ? props.routeDays.map(day => ({ number: day.day_number, items: day.items || [] })).filter(day => day.items.length)
  : [{ number: null, items: props.items }].filter(day => day.items.length))
const checkDays = computed(() => props.routeCheckDays.length ? props.routeCheckDays : schematicDays.value)
const showSchematic = computed(() => props.routeSchematic && checkDays.value.some(day => (day.items || []).some(item =>
  !isLocationFreeRest(item) && (!item.amap_id || !Number.isFinite(item.lng) || !Number.isFinite(item.lat) || Math.abs(item.lng) > 180 || Math.abs(item.lat) > 90))))
let focusedKey=null
function focusSelected(){
  if(!ready.value||!map||!props.active)return
  const item=props.items.find(i=>i.id===props.selectedId),key=item?JSON.stringify([item.id,item.lng,item.lat]):null
  if(key===focusedKey)return
  focusedKey=key
  if(item?.lng!=null&&item?.lat!=null)map.setCenter([item.lng,item.lat])
}
function fitAll() {
  if (ready.value && map && overlays.length && hasPoints.value) map.setFitView(overlays, false, [55, 55, 55, 55], 14)
}
function draw() {
  if (!ready.value || !map || !AMap || !props.active) return
  const geometry = JSON.stringify(props.items.map(i => [i.id, i.lng, i.lat]))
  const fit = geometry !== lastGeometry
  lastGeometry = geometry
  if (overlays.length) map.remove(overlays)
  overlays = []
  const groups = props.connectGroups || [props.items]
  const markerInfo = new Map()
  groups.forEach((group, index) => {
    const color = routeDayColor(props.dayNumbers[index] || index + 1)
    group.filter(item => !isLocationFreeRest(item)).forEach((item, stopIndex) => {
      markerInfo.set(item.id, { color, number: stopIndex + 1 })
    })
  })
  const points = props.items.filter(i => i.lng != null && i.lat != null)
  hasPoints.value = points.length > 0
  points.forEach((item) => {
    const position = markerInfo.get(item.id)
    const index = props.drivingOnly && position ? position.number : props.items.findIndex(i => i.id === item.id) + 1
    const style = props.drivingOnly && position ? ` style="background:${position.color}"` : ''
    // Only the numeric index is embedded; names remain plain marker titles.
    const selected = item.id === props.selectedId
    const marker = new AMap.Marker({ position: [item.lng, item.lat], title: item.name,
      content: `<div class="trip-map-marker${selected ? ' selected' : ''}"${style}>${index}</div>`,
      anchor: 'center', zIndex: selected ? 120 : 100 })
    marker.on('click', () => emit('select', item.id))
    overlays.push(marker)
  })
  // Match the route API's adjacency rule and keep unresolved place stops as breaks.
  if (props.connect) groups.forEach((group, groupIndex) => { const stops = group.filter(item => !isLocationFreeRest(item)); stops.slice(1).forEach((end, index) => {
    const start = stops[index]
    if (start.lng == null || start.lat == null || end.lng == null || end.lat == null) return
    const route = props.routes.find(r => r.origin_id === start.id && r.destination_id === end.id && (!props.drivingOnly || r.mode === 'driving'))
    const actual = route?.polyline?.length > 1
    if (props.drivingOnly && !actual) return
    const color = props.drivingOnly ? routeDayColor(props.dayNumbers[groupIndex] || groupIndex + 1) :
      ['#27a9df','#05b7b9','#00b985','#8c82d9'][groupIndex % 4]
    overlays.push(new AMap.Polyline({ path: actual ? route.polyline : [[start.lng, start.lat], [end.lng, end.lat]], strokeColor: color, strokeWeight: props.drivingOnly ? 5 : 3, strokeStyle: actual ? 'solid' : 'dashed' }))
  }) })
  if (overlays.length) map.add(overlays)
  if (fit) fitAll()
}
async function activate(){
  if(!props.active||disposed||starting.value||showSchematic.value)return
  await nextTick()
  if(!props.active||disposed||starting.value||showSchematic.value)return
  if(map){draw();focusSelected();return}
  starting.value=true
  error.value=''
  try {
    AMap = await loadAmap()
    if (disposed||!props.active||showSchematic.value) return
    map = new AMap.Map(container.value, { zoom: 10, viewMode: '2D',resizeEnable:true })
    initialization = new AbortController()
    await waitForMapReady(map, initialization.signal)
    if (disposed||showSchematic.value) return
    ready.value = true; draw()
    focusSelected()
  } catch {
    try { map?.destroy() } catch { /* 清理失败也要显示重试入口 */ }
    map=null; ready.value=false; lastGeometry=null; focusedKey=null; overlays=[]
    if (!disposed && !showSchematic.value) error.value = props.unavailableMessage
  }
  finally{initialization=null;starting.value=false;if(reactivateAfterStart&&!disposed&&!showSchematic.value){reactivateAfterStart=false;activate()}else reactivateAfterStart=false}
}
onMounted(activate)
watch(()=>props.active,value=>{if(value)activate()})
watch(showSchematic, value => {
  if (!value) { if(starting.value) reactivateAfterStart=true; else activate(); return }
  initialization?.abort()
  map?.destroy(); map = null; ready.value = false; error.value = ''; overlays = []; lastGeometry = null; focusedKey = null
})
onBeforeUnmount(() => { disposed = true; initialization?.abort(); map?.destroy(); map=null })
watch(() => props.items, ()=>{draw();focusSelected()}, { deep: true })
watch(() => props.routes, draw, { deep: true })
watch(() => props.connect, draw)
watch(() => props.connectGroups, draw, { deep: true })
watch(() => props.selectedId, id => {
  draw()
  focusSelected()
})
</script>
<template>
  <div class="map-wrap" :class="{ 'is-schematic': showSchematic }" :aria-busy="starting && !showSchematic">
    <section v-if="showSchematic" class="route-schematic" aria-label="行程路线顺序示意">
      <h3>行程路线示意</h3>
      <p>部分地点尚未核实坐标，以下按行程顺序展示，不代表实际路线。</p>
      <p v-if="!schematicDays.length">所选行程暂无安排地点。</p>
      <div v-for="(day, index) in schematicDays" :key="day.number ?? index" class="schematic-day">
        <h4 v-if="day.number">第 {{ day.number }} 天</h4>
        <ol role="list">
          <li v-for="(item, stopIndex) in day.items" :key="item.id ?? stopIndex">
            <span class="stop-number" aria-hidden="true">{{ stopIndex + 1 }}</span>
            <span class="stop-name">{{ item.name }}</span>
          </li>
        </ol>
      </div>
    </section>
    <template v-else>
      <div ref="container" class="map"></div>
      <div v-if="starting" class="map-message" role="status">正在加载地图…</div>
      <div v-else-if="error" class="map-message" role="status">{{ error }} <button type="button" @click="activate">重试地图</button></div>
      <div v-else-if="ready && !hasPoints" class="map-message empty">{{ emptyMessage }}</div>
      <button v-if="ready && hasPoints" class="fit-button" type="button" @click="fitAll">查看全部地点</button>
      <p v-if="ready && hasPoints && connect && !drivingOnly" class="map-note">实线：高德路线 · 虚线：地点顺序示意</p>
    </template>
  </div>
</template>
<style scoped>
.map-wrap{position:relative;height:100%;min-height:350px;background:var(--surface-inset,#f6f7fc)}
.map-wrap.is-schematic{height:auto;min-height:0}
.route-schematic{padding:18px 20px;color:var(--text,#19263d)}
.route-schematic h3{font-size:16px;margin:0 0 6px}
.route-schematic p{font-size:13px;line-height:1.5;color:var(--muted,#4e5d75);margin:0 0 14px}
.schematic-day h4{font-size:14px;margin:14px 0 8px}
.schematic-day ol{list-style:none;margin:0;padding:0}
.schematic-day li{position:relative;display:grid;grid-template-columns:32px minmax(0,1fr);align-items:center;gap:10px;min-height:44px;padding:0 0 10px;line-height:1.5}
.schematic-day li:not(:last-child)::after{content:'';position:absolute;left:15px;top:31px;bottom:-3px;width:2px;background:var(--route-point,#a33f2a);opacity:.55}
.stop-number{position:relative;z-index:1;display:grid;place-items:center;width:32px;height:32px;border:2px solid var(--route-point,#a33f2a);border-radius:50%;background:var(--surface-inset,#f6f7fc);color:var(--route-point,#a33f2a);font-size:13px;font-weight:700}
.stop-name{min-width:0;overflow-wrap:anywhere}
.map{position:absolute;inset:0}
.map-message{position:absolute;top:16px;left:16px;right:16px;padding:12px;border-radius:9px;background:var(--surface,#fff);color:var(--muted,#4e5d75);line-height:1.5;pointer-events:none}
.map-message.empty{inset:0;display:grid;place-items:center;text-align:center;border-radius:0;padding:24px}
.fit-button,.map-message button{min-height:44px;border:1px solid var(--border,#d9dfec);border-radius:var(--control-radius,10px);background:var(--surface,#fff);color:var(--primary,#4938b1);cursor:pointer}
.fit-button{position:absolute;right:12px;top:12px;padding:8px 10px;font-size:12px;font-weight:700;box-shadow:0 2px 8px #183c2920}
.map-message button{pointer-events:auto;margin-left:6px;padding:8px 12px}
.map-note{position:absolute;bottom:12px;left:12px;padding:7px 10px;border-radius:7px;background:var(--surface,#fff);color:var(--muted,#4e5d75);font-size:11px;pointer-events:none}
.map :deep(.trip-map-marker){width:28px;height:28px;border:2px solid var(--surface,#fff);border-radius:50%;background:var(--route-point,#a33f2a);color:var(--surface,#fff);font-size:12px;font-weight:700;display:grid;place-items:center;box-shadow:0 2px 8px #183c2955}
.map :deep(.trip-map-marker.selected){background:var(--primary,#4938b1);color:var(--primary-ink,#fff);transform:scale(1.22);box-shadow:0 2px 10px #8a3f2980}
.map-wrap button:focus-visible{outline:3px solid var(--focus,#4938b1);outline-offset:2px}
</style>
