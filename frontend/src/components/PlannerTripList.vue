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
  hasMore: Boolean,
  loadingMore: Boolean,
  pageError: String,
})
const emit = defineEmits(['open', 'deleted', 'refresh', 'load-more'])
const revealed = ref(null), deleting = ref(null), message = ref('')
const statusLabels = { planning: '规划中', upcoming: '即将出发', completed: '行程已结束' }

const local = trip => isGuestTripId(String(trip.id))
const canDelete = trip => local(trip) || (props.accountId > 0 && trip.can_delete === true)
const dayCount = trip => trip.day_count ?? trip.days.length
const placeCount = trip => trip.place_count ?? (trip.days.reduce((n, day) => n + day.items.length, 0) + (trip.places || []).length)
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
watch(() => props.accountId, () => { revealed.value = null; message.value = '' })
</script>

<template>
  <section v-if="displayOnly" class="my-trips" aria-label="我的行程">
    <div class="section-head"><h2>我的行程</h2></div>
    <div v-if="!trips.length && !loading && !error && !hasMore" class="empty">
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
            <span>{{ tripDateSummary(trip) }} · {{ dayCount(trip) }} 天</span>
            <span>{{ placeCount(trip) }} 个地点</span>
          </span>
          <img v-if="trip.cover_url || trip.cover" :src="trip.cover_url || trip.cover" alt="" draggable="false">
        </div>
      </div>
    </article>
  </section>
  <section v-else class="my-trips" aria-label="我的行程" @keydown.esc="revealed = null">
    <div class="section-head"><h2>我的行程</h2></div>
    <div v-if="!trips.length && !loading && !error && !hasMore" class="empty">
      <div class="travel-art" aria-hidden="true">
        <div class="folded-map"><i></i><i></i><i></i></div>
        <div class="route-line"></div><span class="map-pin"></span><span class="flight">✈</span>
      </div>
      <p>暂无行程</p>
    </div>
    <div v-for="trip in trips" :key="trip.id" class="swipe-row">
      <div class="row-face">
        <button type="button" class="personal-card" :disabled="deleting !== null" @click="openTrip(trip)">
          <span class="card-copy"><small>{{ local(trip) ? '本机 · ' : '' }}{{ statusLabels[trip.status] || '规划中' }}</small>
            <strong>{{ trip.title }}</strong>
            <span>{{ tripDateSummary(trip) }} · {{ dayCount(trip) }} 天</span>
            <span>{{ placeCount(trip) }} 个地点</span>
          </span>
          <img v-if="trip.cover_url || trip.cover" :src="trip.cover_url || trip.cover" alt="" draggable="false">
        </button>
        <button v-if="canDelete(trip)" type="button" class="actions" :aria-label="`${trip.title}的更多操作`"
                :aria-expanded="revealed === trip.id" :disabled="deleting !== null"
                @click="revealed = revealed === trip.id ? null : trip.id">•••</button>
        <button v-if="canDelete(trip) && revealed === trip.id" class="remove" type="button"
                :disabled="deleting !== null" @click="remove(trip)">
          {{ deleting === trip.id ? '删除中…' : '删除行程' }}
        </button>
      </div>
    </div>
    <p v-if="error" class="delete-error" role="alert">{{ error }}
      <button type="button" @click="emit('refresh')">重新加载行程</button>
    </p>
    <p v-if="pageError" class="delete-error" role="alert">{{ pageError }}</p>
    <button v-if="hasMore" class="next-page" type="button" :disabled="loadingMore" @click="emit('load-more')">
      {{ loadingMore ? '正在加载行程…' : '加载更多账号行程' }}
    </button>
    <p v-if="message" class="delete-error" role="alert">{{ message }}
      <button type="button" @click="message = ''; revealed = null; emit('refresh')">刷新行程</button>
    </p>
  </section>
</template>

<style scoped>
.my-trips { margin-top: 34px; }
.section-head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px 12px; margin-bottom: 14px; }
.section-head h2 { font-size: 24px; margin: 0; }
.empty { text-align: center; padding: 15px 0 38px; }
.empty p { margin: 14px 0 17px; font-size: 14px; color: #585858; }
.travel-art { position: relative; width: 126px; height: 80px; margin: 0 auto; }
.folded-map { position: absolute; inset: 25px 16px 5px 10px; display: flex; transform: rotate(-8deg) skewX(-10deg); filter: drop-shadow(0 4px 2px #23394316); }
.folded-map i { width: 34%; border: 1px solid #99b7b4; background: linear-gradient(140deg, transparent 38%, #fff9d8 39% 45%, transparent 46%), linear-gradient(31deg, #a7cfc5 42%, #cae5da 43%); transform: skewY(-10deg); }
.folded-map i:nth-child(2) { transform: skewY(10deg); background-color: #d6e5c7; filter: brightness(.94); }
.route-line { position: absolute; top: 37px; left: 39px; width: 42px; height: 20px; border: 2px dashed #657d80; border-top: 0; border-radius: 0 0 60% 55%; transform: rotate(-12deg); }
.map-pin { position: absolute; width: 22px; height: 22px; top: 18px; left: 34px; border: 6px solid #dd7355; background: #fff7e5; border-radius: 50% 50% 50% 2px; transform: rotate(-45deg); }
.flight { position: absolute; top: 0; right: 10px; transform: rotate(-25deg); color: #526a78; font-size: 31px; }
.swipe-row { position: relative; overflow: hidden; isolation: isolate; border-radius: 20px; margin-bottom: 12px; }
.row-face { position: relative; background: #e4eff7; border-radius: inherit; }
.personal-card { display: flex; width: 100%; min-height: 124px; align-items: center; justify-content: space-between; gap: 12px; padding: 18px 47px 18px 19px; background: transparent; border: 0; color: #18242b; text-align: left; }
.card-copy { display: grid; min-width: 0; gap: 2px; }
.card-copy small { justify-self: start; padding: 3px 8px; background: #fff; border-radius: 12px; font-size: 11px; color: #4e606c; }
.card-copy strong { font-size: 19px; line-height: 1.35; margin: 5px 0 3px; overflow-wrap: anywhere; }
.card-copy > span { color: #536a79; font-size: 13px; }
.personal-card img { width: 64px; height: 64px; object-fit: cover; border-radius: 10px; }
.actions { position: absolute; top: 4px; right: 2px; width: 44px; height: 44px; border: 0; background: transparent; color: #526570; letter-spacing: 1px; }
.remove { position: absolute; top: 42px; right: 10px; padding: 11px 16px; border: 0; border-radius: 10px; background: white; color: #a52f38; font-weight: 700; box-shadow: 0 4px 16px #0002; }
.delete-error { color: #922831; line-height: 1.6; }
.delete-error button { color: inherit; border: 0; background: transparent; text-decoration: underline; }
.next-page { display: block; min-height: 44px; margin: 16px auto; padding: 8px 18px; border: 1px solid #d3dfe7; border-radius: 22px; background: #fff; color: #334d5e; }
button:focus-visible { outline: 3px solid #24789d; outline-offset: -4px; }
</style>
