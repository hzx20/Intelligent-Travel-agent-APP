<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import DrivingLeg from './DrivingLeg.vue'
import TripMap from './TripMap.vue'
import { isLocationFreeRest, routeDayColor } from '../utils/tripRouteSummary'

const props = defineProps({
  trip: { type: Object, required: true },
  dayNumber: { type: Number, default: 0 },
  legsByDay: { type: Object, required: true },
  routeSchematic: { type: Boolean, default: false },
  profileFor: { type: Function, default: item => item.profile || item },
})
const emit = defineEmits(['close', 'update:dayNumber', 'retry'])
const dialog = ref(null), strip = ref(null), selectedId = ref(null)
const currentDay = computed(() => props.trip.days.find(day => day.day_number === props.dayNumber))
const days = computed(() => currentDay.value ? [currentDay.value] : props.trip.days)
const groups = computed(() => days.value.map(day => (day.items || []).filter(item => !isLocationFreeRest(item))))
const points = computed(() => groups.value.flat())
const dayLegs = computed(() => days.value.flatMap(day => props.legsByDay[day.day_number] || []))
const routes = computed(() => dayLegs.value.filter(leg => leg.status === 'ok' && leg.polyline?.length > 1)
  .map(leg => ({ mode: 'driving', origin_id: leg.start.id, destination_id: leg.end.id, polyline: leg.polyline })))
const selected = computed(() => currentDay.value ? points.value.find(item => item.id === selectedId.value) || points.value[0] : null)
const index = computed(() => points.value.indexOf(selected.value))
const profile = computed(() => selected.value ? props.profileFor(selected.value) || {} : {})
const photo = computed(() => profile.value.image_url || selected.value?.image_url)
const legAfter = computed(() => new Map(dayLegs.value.map(leg => [leg.start.id, leg])))
const partial = computed(() => dayLegs.value.some(leg => ['missing','unavailable'].includes(leg.status) ||
  (leg.status === 'ok' && !leg.polyline?.length)))
const loading = computed(() => dayLegs.value.some(leg => leg.status === 'loading'))
function chooseDay(number) {
  selectedId.value = null
  emit('update:dayNumber', number)
}
function chooseMarker(id) {
  if (!currentDay.value) {
    const day = days.value.find(d => d.items.some(item => item.id === id))
    if (day) emit('update:dayNumber', day.day_number)
  }
  selectedId.value = id
}
function move(step) {
  const next = points.value[index.value + step]
  if (next) selectedId.value = next.id
}
watch(() => selected.value?.id, () => {
  strip.value?.querySelector('[aria-current="step"]')?.scrollIntoView({ block: 'nearest', inline: 'nearest' })
}, { flush: 'post' })
onMounted(() => {
  if (dialog.value?.showModal) dialog.value.showModal()
  else dialog.value?.setAttribute('open', '')
})
</script>

<template>
  <dialog ref="dialog" class="driving-map" aria-label="行程驾车地图" @cancel.prevent="emit('close')">
    <div class="map-screen">
      <header>
        <div class="map-title"><button type="button" class="back" aria-label="返回行程详情" @click="emit('close')">‹</button><h2>驾车路线</h2></div>
        <nav aria-label="选择地图日期">
          <button type="button" :aria-pressed="!currentDay" @click="chooseDay(0)">全程</button>
          <button v-for="day in trip.days" :key="day.day_number" type="button" :aria-pressed="dayNumber === day.day_number" @click="chooseDay(day.day_number)">
            <i :style="{ background: routeDayColor(day.day_number) }"></i>第 {{ day.day_number }} 天
          </button>
        </nav>
      </header>
      <section class="canvas" aria-label="驾车路线地图">
        <TripMap :items="points" :routes="routes" :connect-groups="groups" :day-numbers="days.map(day=>day.day_number)"
          :selected-id="selected?.id ?? null" :route-schematic="routeSchematic" :route-days="days" :route-check-days="trip.days" driving-only unavailable-message="地图暂不可用，仍可查看地点与路段信息。"
          empty-message="所选行程暂无已定位的地点。" @select="chooseMarker" />
      </section>
      <div v-if="currentDay" class="map-footer">
        <template v-if="selected">
          <div class="place-preview">
            <img v-if="photo" :src="photo" alt="" @error="$event.target.style.display='none'" :key="photo">
            <strong v-else class="number" :style="{ background: routeDayColor(dayNumber) }">{{ index + 1 }}</strong>
            <div class="place-info"><span>第 {{ dayNumber }} 天 · {{ index + 1 }} / {{ points.length }}</span>
              <h3>{{ selected.name }}</h3>
              <p v-if="selected.address || profile.address">{{ selected.address || profile.address }}</p>
            </div>
            <div class="switch-stop">
              <button type="button" aria-label="上一个地点" :disabled="index === 0" @click="move(-1)">‹</button>
              <button type="button" aria-label="下一个地点" :disabled="index === points.length - 1" @click="move(1)">›</button>
            </div>
          </div>
          <div ref="strip" v-if="points.length > 1" class="leg-strip" aria-label="当天相邻地点与驾车路段" :style="{ '--day-ink': routeDayColor(dayNumber) }">
            <template v-for="(point, stopIndex) in points" :key="point.id">
              <button type="button" class="stop" :aria-current="selected.id===point.id ? 'step' : undefined"
                :aria-label="`查看第 ${stopIndex+1} 站，${point.name}`" @click="selectedId=point.id">{{ stopIndex + 1 }}</button>
              <DrivingLeg v-if="legAfter.has(point.id)" :leg="legAfter.get(point.id)" @retry="emit('retry')" />
            </template>
          </div>
          <p v-if="dayLegs.some(leg => leg.status === 'ok' && leg.polyline.length < 2)" class="map-status">部分路段暂缺道路轨迹</p>
        </template>
        <p v-else class="map-status">这一天还没有游览地点</p>
      </div>
      <div v-else-if="partial || loading" class="overview-status" role="status">
        {{ loading ? '正在加载驾车路段…' : '部分路段暂无道路轨迹，可切换日期查看。' }}
        <button v-if="dayLegs.some(leg => leg.status==='unavailable')" type="button" @click="emit('retry')">重试路线</button>
      </div>
    </div>
  </dialog>
</template>

<style scoped>
.driving-map{position:fixed;inset:0;height:100dvh;width:100vw;max-height:none;max-width:none;margin:0;padding:0;border:0;color:#162127;background:#f4f7f8}
.driving-map::backdrop{background:#26313b80}.map-screen{height:100%;display:flex;flex-direction:column;overflow:hidden}
header,.map-footer,.overview-status{z-index:1;background:#fff}header{padding:calc(8px + env(safe-area-inset-top)) max(16px,calc((100vw - 880px) / 2)) 12px;box-shadow:0 1px 0 #dce4e9}
.map-title{display:flex;align-items:center;gap:10px}.map-title h2{font-size:20px}.back,.switch-stop button{display:grid;place-items:center;width:42px;height:42px;border:0;border-radius:50%;background:#f0f4f6;color:#17242a;font-size:26px}
nav{display:flex;gap:8px;overflow-x:auto;padding:8px 0 1px}nav button{padding:9px 15px;border:0;background:#eff3f5;color:#34414a;font-size:14px;border-radius:999px;flex:none;display:flex;align-items:center;gap:6px;font-weight:600}
nav button[aria-pressed=true]{background:#162127;color:white}nav i{width:8px;height:8px;border-radius:50%;box-shadow:0 0 0 1px #ffffff75}
.canvas{flex:1;min-height:100px;position:relative}.canvas :deep(.map-wrap){position:absolute;inset:0;min-height:0;height:auto}
.map-footer,.overview-status{padding:12px max(16px,calc((100vw - 720px) / 2)) calc(12px + env(safe-area-inset-bottom));box-shadow:0 -1px 0 #dae3e8}
.place-preview{display:flex;align-items:center;gap:12px;min-height:60px;margin-bottom:8px}.place-preview img,.number{flex:none;width:54px;height:54px;border-radius:13px;object-fit:cover}.number{display:grid;place-items:center;color:#fff;font-size:20px}
.place-info{flex:1;min-width:0}.place-info span,.place-info p,.map-status,.overview-status{font-size:13px;color:#576773}.place-info h3{line-height:1.35;font-size:18px;margin:2px 0;overflow-wrap:anywhere}.place-info p{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.switch-stop{display:flex;gap:2px}.switch-stop button:disabled{opacity:.3}.map-status{padding:6px 0}.overview-status button{border:0;background:none;color:#245b9b;text-decoration:underline;margin-left:8px;font:inherit}
.leg-strip{display:flex;align-items:center;gap:4px;overflow-x:auto;overscroll-behavior-x:contain;scrollbar-width:thin;padding:4px 0 6px}
.leg-strip .stop{flex:none;display:grid;place-items:center;min-width:32px;height:32px;border:1px solid var(--day-ink);border-radius:50%;background:white;color:var(--day-ink);font:inherit;font-weight:700}
.leg-strip .stop[aria-current=step]{background:var(--day-ink);color:white}.leg-strip :deep(.drive-leg){flex:none;gap:5px;padding:6px 8px;font-size:12px;min-height:32px}.leg-strip :deep(.drive-leg svg){width:15px;height:15px}
@media(max-height:480px){.place-preview{min-height:32px}.place-preview img,.number{height:34px;width:34px}header{padding-top:3px;padding-bottom:3px}.map-footer{padding-top:5px;padding-bottom:5px}}
.driving-map { background: var(--bg,#f0f3fb); color: var(--text,#19263d); }
header,.map-footer,.overview-status { background: var(--surface,#fff); box-shadow: 0 1px 0 var(--border,#d9dfec); }
.back,.switch-stop button { width: 44px; height: 44px; background: var(--surface-inset,#f6f7fc); color: var(--text,#19263d); }
nav button { min-height: 44px; border-radius: var(--control-radius,10px); background: var(--surface-inset,#f6f7fc); color: var(--text,#19263d); }
nav button[aria-pressed=true] { background: var(--primary,#4938b1); color: var(--primary-ink,#fff); }
.place-info span,.place-info p,.map-status,.overview-status { color: var(--muted,#4e5d75); }
.overview-status button { min-height: 44px; color: var(--primary,#4938b1); }
.leg-strip .stop { min-width: 44px; height: 44px; }
.leg-strip :deep(.drive-leg) { min-height: 44px; }
.driving-map button:focus-visible { outline: 3px solid var(--focus,#4938b1); outline-offset: 2px; }
.canvas :deep(.map-wrap.is-schematic) { overflow-y: auto; overscroll-behavior: contain; }
.canvas :deep(.route-schematic) { padding-bottom: 18px; }
</style>
