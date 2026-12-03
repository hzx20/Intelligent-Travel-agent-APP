<script setup>
import { ref, watch } from 'vue'
import { api } from '../api'
import { guestTrips, isGuestTripId } from '../store/guestTrips'
import { tripDateSummary } from '../utils/tripDates'

const props = defineProps({
  trips: { type: Array, required: true },
  loading: Boolean,
  error: String,
  accountId: { type: Number, default: 0 },
  displayOnly: Boolean,
})
const emit = defineEmits(['open', 'create', 'deleted', 'refresh'])
const revealed = ref(null), deleting = ref(null), message = ref('')
const offset = ref(0), dragging = ref(null)
const revealWidth = 82
const statusLabels = { planning: '规划中', upcoming: '即将出发', completed: '行程已结束' }
let gesture = null, suppressClick = false

const local = trip => isGuestTripId(String(trip.id))
const canDelete = trip => local(trip) || (props.accountId > 0 && trip.can_delete === true)
function position(trip) {
  if (dragging.value === trip.id) return offset.value
  return revealed.value === trip.id ? -revealWidth : 0
}
function pointerDown(event, trip) {
  if (!event.isPrimary || event.button !== 0 || deleting.value !== null) return
  suppressClick = false
  if (revealed.value !== trip.id) revealed.value = null
  if (!canDelete(trip)) return
  gesture = { pointer: event.pointerId, id: trip.id, x: event.clientX, y: event.clientY, start: position(trip) }
}
function pointerMove(event) {
  if (!gesture || gesture.pointer !== event.pointerId) return
  const dx = event.clientX - gesture.x, dy = event.clientY - gesture.y
  if (dragging.value === null) {
    if (Math.abs(dy) > 9 && Math.abs(dy) > Math.abs(dx)) { gesture = null; return }
    if (Math.abs(dx) < 9 || Math.abs(dx) <= Math.abs(dy)) return
    dragging.value = gesture.id
    suppressClick = true
    event.currentTarget.setPointerCapture(event.pointerId)
  }
  offset.value = Math.max(-revealWidth, Math.min(0, gesture.start + dx))
}
function finishGesture(event) {
  if (!gesture || gesture.pointer !== event.pointerId) return
  if (dragging.value !== null && event.type === 'pointerup') {
    revealed.value = offset.value < -revealWidth / 2 ? gesture.id : null
  }
  gesture = null
  dragging.value = null
}
function handleClick(event) {
  if (suppressClick && event.detail !== 0) {
    event.preventDefault()
    event.stopPropagation()
    suppressClick = false
  }
}
function openTrip(trip) {
  if (revealed.value !== null) { revealed.value = null; return }
  emit('open', trip.id)
}
async function remove(trip) {
  if (!canDelete(trip) || deleting.value !== null) return
  if (!window.confirm(`确定删除“${trip.title}”吗？行程中的安排和记录将一并删除。`)) return
  const owner = props.accountId
  deleting.value = trip.id
  message.value = ''
  try {
    if (local(trip)) await guestTrips.deleteTrip(trip.id, { version: trip.version })
    else await api.post(`/api/trips/${trip.id}/delete`, { version: trip.version })
    if (props.accountId === owner) {
      revealed.value = null
      emit('deleted', trip.id)
    }
  } catch (error) {
    if (props.accountId === owner) message.value = error.message || '删除失败，请刷新后再试。'
  } finally {
    deleting.value = null
  }
}
watch(() => props.accountId, () => { revealed.value = null; message.value = ''; gesture = null; dragging.value = null })
</script>

<template>
  <section v-if="displayOnly" class="my-trips" aria-label="我的行程">
    <div class="section-head"><h2>我的行程</h2></div>
    <div v-if="!trips.length && !loading && !error" class="empty">
      <div class="travel-art" aria-hidden="true">
        <div class="folded-map"><i></i><i></i><i></i></div>
        <div class="route-line"></div><span class="map-pin"></span><span class="flight">✈</span>
      </div>
      <p>暂无行程</p>
    </div>
    <article v-for="trip in trips" :key="trip.id" class="swipe-row">
      <div class="row-face">
        <div class="personal-card">
          <span class="card-copy"><small>{{ local(trip) ? '本机 · ' : '' }}{{ statusLabels[trip.status] || '规划中' }}</small>
            <strong>{{ trip.title }}</strong>
            <span>{{ tripDateSummary(trip) }} · {{ trip.days.length }} 天</span>
            <span>{{ trip.days.reduce((n, day) => n + day.items.length, 0) + (trip.places || []).length }} 个地点</span>
          </span>
          <img v-if="trip.cover_url || trip.cover" :src="trip.cover_url || trip.cover" alt="" draggable="false">
        </div>
      </div>
    </article>
  </section>
  <section v-else class="my-trips" aria-label="我的行程" @keydown.esc="revealed = null">
    <div v-if="trips.length || accountId" class="section-head">
      <h2 v-if="trips.length">我的行程</h2>
      <router-link v-if="accountId" class="local-manage" to="/trips/local-management">管理本机行程与复制 →</router-link>
    </div>
    <div v-if="!trips.length && !loading && !error" class="empty">
      <div class="travel-art" aria-hidden="true">
        <div class="folded-map"><i></i><i></i><i></i></div>
        <div class="route-line"></div><span class="map-pin"></span><span class="flight">✈</span>
      </div>
      <p>导入小红书旅行攻略，一键规划路线</p>
      <button class="start" type="button" @click="emit('create')">开始新旅行</button>
    </div>
    <div v-for="trip in trips" :key="trip.id" class="swipe-row">
      <button v-if="canDelete(trip) && (revealed === trip.id || dragging === trip.id)" class="remove" type="button"
              :tabindex="revealed === trip.id ? 0 : -1" :disabled="deleting !== null" @click="remove(trip)">
        {{ deleting === trip.id ? '删除中…' : '删除' }}
      </button>
      <div class="row-face" :class="{ dragging: dragging === trip.id }" :style="{ transform: `translateX(${position(trip)}px)` }"
           @pointerdown="pointerDown($event, trip)" @pointermove="pointerMove" @pointerup="finishGesture" @pointercancel="finishGesture" @click.capture="handleClick">
        <button type="button" class="personal-card" :disabled="deleting !== null" @click="openTrip(trip)">
          <span class="card-copy"><small>{{ local(trip) ? '本机 · ' : '' }}{{ statusLabels[trip.status] || '规划中' }}</small>
            <strong>{{ trip.title }}</strong>
            <span>{{ tripDateSummary(trip) }} · {{ trip.days.length }} 天</span>
            <span>{{ trip.days.reduce((n, day) => n + day.items.length, 0) + (trip.places || []).length }} 个地点</span>
          </span>
          <img v-if="trip.cover_url || trip.cover" :src="trip.cover_url || trip.cover" alt="" draggable="false">
        </button>
        <button v-if="canDelete(trip)" type="button" class="actions" :aria-label="`${trip.title}的更多操作`"
                :aria-expanded="revealed === trip.id" :disabled="deleting !== null"
                @click="revealed = revealed === trip.id ? null : trip.id">•••</button>
      </div>
    </div>
    <p v-if="message" class="delete-error" role="alert">{{ message }}
      <button type="button" @click="message = ''; revealed = null; emit('refresh')">刷新行程</button>
    </p>
  </section>
</template>

<style scoped>
.my-trips { margin-top: 34px; }
.section-head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px 12px; margin-bottom: 14px; }
.section-head h2 { font-size: 24px; margin: 0; }
.local-manage { color: #4f6b79; font-size: 13px; text-decoration: underline; }
.empty { text-align: center; padding: 15px 0 38px; }
.empty p { margin: 14px 0 17px; font-size: 14px; color: #585858; }
.start { border: 0; border-radius: 28px; background: #101010; color: #fff; font-weight: 700; padding: 0 26px; min-height: 46px; }
.travel-art { position: relative; width: 126px; height: 80px; margin: 0 auto; }
.folded-map { position: absolute; inset: 25px 16px 5px 10px; display: flex; transform: rotate(-8deg) skewX(-10deg); filter: drop-shadow(0 4px 2px #23394316); }
.folded-map i { width: 34%; border: 1px solid #99b7b4; background: linear-gradient(140deg, transparent 38%, #fff9d8 39% 45%, transparent 46%), linear-gradient(31deg, #a7cfc5 42%, #cae5da 43%); transform: skewY(-10deg); }
.folded-map i:nth-child(2) { transform: skewY(10deg); background-color: #d6e5c7; filter: brightness(.94); }
.route-line { position: absolute; top: 37px; left: 39px; width: 42px; height: 20px; border: 2px dashed #657d80; border-top: 0; border-radius: 0 0 60% 55%; transform: rotate(-12deg); }
.map-pin { position: absolute; width: 22px; height: 22px; top: 18px; left: 34px; border: 6px solid #dd7355; background: #fff7e5; border-radius: 50% 50% 50% 2px; transform: rotate(-45deg); }
.flight { position: absolute; top: 0; right: 10px; transform: rotate(-25deg); color: #526a78; font-size: 31px; }
.swipe-row { position: relative; overflow: hidden; isolation: isolate; border-radius: 20px; margin-bottom: 12px; }
.row-face { position: relative; background: #e4eff7; border-radius: inherit; transition: transform .17s ease; touch-action: pan-y; }
.row-face.dragging { transition: none; user-select: none; }
.personal-card { display: flex; width: 100%; min-height: 124px; align-items: center; justify-content: space-between; gap: 12px; padding: 18px 47px 18px 19px; background: transparent; border: 0; color: #18242b; text-align: left; }
.card-copy { display: grid; min-width: 0; gap: 2px; }
.card-copy small { justify-self: start; padding: 3px 8px; background: #fff; border-radius: 12px; font-size: 11px; color: #4e606c; }
.card-copy strong { font-size: 19px; line-height: 1.35; margin: 5px 0 3px; overflow-wrap: anywhere; }
.card-copy > span { color: #536a79; font-size: 13px; }
.personal-card img { width: 64px; height: 64px; object-fit: cover; border-radius: 10px; }
.actions { position: absolute; top: 4px; right: 2px; width: 44px; height: 44px; border: 0; background: transparent; color: #526570; letter-spacing: 1px; }
.remove { position: absolute; inset: 0 0 0 auto; width: 82px; border: 0; background: #b62833; color: white; font-weight: 700; }
.delete-error { color: #922831; line-height: 1.6; }
.delete-error button { color: inherit; border: 0; background: transparent; text-decoration: underline; }
button:focus-visible { outline: 3px solid #24789d; outline-offset: -4px; }
@media (prefers-reduced-motion: reduce) { .row-face { transition: none; } }
</style>
