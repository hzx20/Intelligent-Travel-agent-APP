<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRoute } from 'vue-router'
import { api, BASE } from '../api'
import { useAuth } from '../store/auth'
import SpotToTrip from '../components/SpotToTrip.vue'
import { registerAuthChangeGuard } from '../store/authChangeGuard'
import { guardTripUnload } from '../utils/tripDraftGuard'

const route = useRoute()
const { user, openLogin } = useAuth()
const detail = ref(null), error = ref(''), favBusy = ref(false), collectDirty = ref(false)
const guides = ref([]), guidesError = ref(''), guidesLoading = ref(false), mapFailed = ref(false)
const favError = ref(''), favUncertain = ref(false), checking = ref(false), checkMsg = ref('')
const pendingFavorite = ref(null), favConflict = ref(false)
const hasDraft = computed(() => Boolean(collectDirty.value || favUncertain.value))
const pageBusy = computed(() => favBusy.value || checking.value)
let unregisterAuthGuard = null
function confirmDeparture() { return !(hasDraft.value || pageBusy.value) || window.confirm('本页还有待确认结果或正在进行的操作。离开后本页内容可能丢失，确定离开吗？') }
function beforeUnload(event) { guardTripUnload(event,hasDraft.value,pageBusy.value) }
onBeforeRouteLeave(confirmDeparture); onBeforeRouteUpdate(confirmDeparture)
onMounted(() => { window.addEventListener('beforeunload',beforeUnload); unregisterAuthGuard = registerAuthChangeGuard(confirmDeparture) })
onBeforeUnmount(() => { loadSequence++; window.removeEventListener('beforeunload',beforeUnload); unregisterAuthGuard?.() })
const mainType = computed(() => (detail.value?.spot?.tags || '').split(',').map(t => t.trim()).filter(Boolean)[0] || '景点')
let loadSequence = 0
const active = (run,id,uid) => run === loadSequence && id === route.params.id && uid === user.value?.id
async function load() {
  const run = ++loadSequence, id = route.params.id, uid = user.value?.id
  detail.value = null; error.value = ''; guides.value = []; guidesError.value = ''; mapFailed.value = false; collectDirty.value = false; favBusy.value = false; checking.value = false
  favError.value = ''; favUncertain.value = false; checkMsg.value = ''; pendingFavorite.value = null; favConflict.value = false
  try {
    const result = await api.get(`/api/spots/${id}`)
    if (!active(run,id,uid)) return
    if (result?.spot?.id !== Number(id) || typeof result.favorited !== 'boolean') throw new Error('无法确认当前景点，请重新加载后再试。')
    detail.value = result
    loadGuides(run,id,uid)
  } catch (e) { if (active(run,id,uid)) error.value = e.message }
}
async function loadGuides(run = loadSequence, id = route.params.id, uid = user.value?.id) {
  guidesLoading.value = true; guidesError.value = ''
  try {
    const result = await api.get(`/api/spots/${id}/guides`)
    if (!active(run,id,uid)) return
    if (!Array.isArray(result?.items) || result.items.some(g => !Number.isSafeInteger(g?.id) || g.id < 1 || typeof g.title !== 'string')) throw Error('关联攻略数据不完整，请重试。')
    guides.value = result.items
  } catch (e) { if (active(run,id,uid)) guidesError.value = e.message || '加载关联攻略失败。' }
  finally { if (active(run,id,uid)) guidesLoading.value = false }
}
async function toggleFav() {
  if (!user.value) { openLogin('login'); return }
  if (favBusy.value || checking.value || favConflict.value || !detail.value) return
  if (!Number.isSafeInteger(detail.value.favorite_version) || detail.value.favorite_version < 0) { favError.value = '当前服务不支持可靠收藏，请更新后重新加载。'; return }
  const run = loadSequence, id = route.params.id, uid = user.value.id
  const body = pendingFavorite.value || Object.freeze({favorited:!detail.value.favorited,version:detail.value.favorite_version})
  favBusy.value = true; favError.value = ''
  try {
    const r = await api.put(`/api/spots/${detail.value.spot.id}/favorite-state`,body)
    if (!active(run,id,uid)) return
    if (r?.favorited !== body.favorited || !Number.isSafeInteger(r.favorite_count) || r.favorite_count < 0 || !Number.isSafeInteger(r.favorite_version) || r.favorite_version < Math.max(body.version,detail.value.favorite_version)) { const e = new Error('收藏结果无法确认，请先核对。'); e.outcomeUnknown = true; throw e }
    detail.value.favorited = r.favorited; detail.value.favorite_count = r.favorite_count; detail.value.favorite_version = r.favorite_version
    pendingFavorite.value = null; favUncertain.value = false; favConflict.value = false
  } catch (e) {
    if (active(run,id,uid)) {
      favError.value = [404,405,428].includes(e.status) ? '当前服务无法可靠保存收藏，请更新服务或核对景点状态。' : e.message
      if (e.outcomeUnknown || e.code?.startsWith('SESSION_') || e.status === 409) pendingFavorite.value = body
      favUncertain.value = Boolean(pendingFavorite.value); favConflict.value = e.status === 409
    }
  } finally { if (active(run,id,uid)) favBusy.value = false }
}
async function checkInteractions() {
  if (!detail.value || pageBusy.value) return
  const run = loadSequence, id = route.params.id, uid = user.value?.id
  checking.value = true; checkMsg.value = ''
  try {
    const result = await api.get(`/api/spots/${id}`)
    if (!active(run,id,uid)) return
    if (result?.spot?.id !== Number(id) || typeof result.favorited !== 'boolean' || !Number.isSafeInteger(result.favorite_version) || result.favorite_version < (detail.value.favorite_version || 0)) throw new Error('无法核对当前景点状态，请稍后再试。')
    detail.value = {...detail.value,favorited:result.favorited,favorite_count:result.favorite_count,favorite_version:result.favorite_version}
    favUncertain.value = false; favError.value = ''; pendingFavorite.value = null; favConflict.value = false
    checkMsg.value = '已读取最新收藏状态。'
  } catch (e) { if (active(run,id,uid)) checkMsg.value = e.message }
  finally { if (active(run,id,uid)) checking.value = false }
}
watch(() => [route.params.id,user.value?.id], load, {immediate:true,flush:'sync'})
</script>

<template>
  <main class="spot-page">
    <header class="page-header"><router-link class="back-link" to="/spots">← 返回地点探索</router-link></header>
    <p v-if="error" class="empty" role="alert">{{ error }} <button @click="load">重新加载景点</button></p>
    <p v-else-if="!detail" class="loading">加载中…</p>
    <template v-else>
      <div class="crumb">当前位置：旅游景点 / {{ detail.spot.city }} / <b>{{ detail.spot.name }}</b></div>

      <div class="hero" :style="detail.spot.image_url ? { backgroundImage: `url(${detail.spot.image_url})` } : {}" aria-hidden="true"></div>
      <div class="hero-cap">
        <h1>{{ detail.spot.name }}</h1>
        <p>{{ detail.spot.city }} · {{ detail.spot.district || '未知区域' }} · {{ detail.address || '地址待补' }}</p>
      </div>

      <div class="panel">
        <div class="meta">
          <span v-if="detail.spot.is_free" class="badge-free">免费</span>
          <span v-else-if="detail.spot.price" class="badge-price">¥{{ detail.spot.price }} 起</span>
          <span v-else-if="detail.spot.fee_status === 'paid'" class="badge-price">收费 · 票价待确认</span>
          <span v-else class="badge-unknown">票价以景区公示为准</span>

          <a v-if="detail.source_url" class="src-link" :href="detail.source_url" target="_blank" rel="noopener">
            ↗ 在{{ detail.source }}查看
          </a>
        </div>
        <div class="place-actions">
          <SpotToTrip :detail="detail" @dirty="collectDirty = $event" />
          <button class="fav-btn" :aria-pressed="detail.favorited" :disabled="favBusy || checking || favUncertain" @click="toggleFav">
            {{ detail.favorited ? '❤ 已收藏' : '♡ 收藏' }} · {{ detail.favorite_count }} 人
          </button>
        </div>
        <p v-if="favError" role="alert">{{ favError }}</p>
        <button v-if="pendingFavorite" class="interaction-retry" type="button" :disabled="favBusy || checking || favConflict" @click="toggleFav">继续这次收藏操作</button>
        <div class="interaction-check"><button type="button" :disabled="checking || pageBusy" @click="checkInteractions">核对收藏状态</button><p v-if="checkMsg" role="status">{{ checkMsg }}</p></div>
        <p class="tags" v-if="detail.spot.tags">标签：{{ detail.spot.tags.split(',').join(' / ') }}</p>
        <p class="desc" v-if="detail.description">{{ detail.description }}</p>

        <!-- 简介没收录时不再甩一句"待补充（后台可编辑）"给用户看：
             那是写给我们自己的备注，不是内容。改成把手里确实有的真实字段摊开，
             并诚实说明简介缺什么、去哪儿能看原始资料。 -->
        <div v-else class="facts">
          <div class="fact">
            <span>所在区域</span>
            <b>{{ detail.spot.city }}{{ detail.spot.district ? ' · ' + detail.spot.district : '' }}</b>
          </div>
          <div class="fact" v-if="mainType">
            <span>景点类型</span>
            <b>{{ mainType }}</b>
          </div>
          <div class="fact" v-if="detail.address || detail.spot.address">
            <span>详细地址</span>
            <b>{{ detail.address || detail.spot.address }}</b>
          </div>
          <div class="fact" v-if="detail.spot.lng && detail.spot.lat">
            <span>地理坐标</span>
            <b>{{ detail.spot.lng.toFixed(4) }}, {{ detail.spot.lat.toFixed(4) }}</b>
          </div>
          <p class="fact-note">
            该景点的文字简介尚未收录。以上地址、类型与坐标取自
            {{ detail.source || '高德地图开放平台' }}，点「在{{ detail.source }}查看」可阅读原始 POI 资料。
          </p>
        </div>
      </div>

      <!-- 位置地图（静态图，后端代理生成，key 不外泄） -->
      <div v-if="detail.spot.lng && detail.spot.lat" class="panel">
        <h2 class="pos-title">位置 <small>静态地图 · 红点为景区位置</small></h2>
        <a
          v-if="!mapFailed"
          class="map-link"
          :href="`https://uri.amap.com/marker?position=${detail.spot.lng},${detail.spot.lat}&name=${encodeURIComponent(detail.spot.name)}&src=travel-planner&coordinate=gaode`"
          target="_blank" rel="noopener"
        >
          <img
            class="pos-map" alt="景区位置图"
            :src="`${BASE}/api/map/static?points=${detail.spot.lng},${detail.spot.lat}&size=640*240&zoom=14&label=0&path=0`"
            @error="mapFailed = true"
          />
        </a>
        <p v-if="mapFailed" role="status">静态地图暂时不可用。<a :href="`https://uri.amap.com/marker?position=${detail.spot.lng},${detail.spot.lat}&name=${encodeURIComponent(detail.spot.name)}&src=travel-planner&coordinate=gaode`" target="_blank" rel="noopener">在地图中查看位置 →</a></p>
      </div>

      <section class="panel related" aria-labelledby="related-title">
        <h2 id="related-title">相关攻略</h2>
        <p v-if="guidesLoading" role="status">正在加载相关攻略…</p>
        <p v-else-if="guidesError" role="alert">{{ guidesError }} <button type="button" @click="loadGuides()">重试</button></p>
        <p v-else-if="!guides.length">暂无相关公开攻略。</p>
        <ul v-else><li v-for="guide in guides" :key="guide.id"><router-link :to="`/guides/${guide.id}`">{{ guide.title }} →</router-link></li></ul>
      </section>

    </template>
  </main>
</template>

<style scoped>
.spot-page {
  width: min(100% - clamp(32px, 8vw, 80px), 840px);
  margin: 0 auto;
  padding-bottom: 48px;
  color: var(--text);
}
.page-header { margin-bottom: 16px; border-bottom: 1px solid var(--border); }
.back-link { display: inline-flex; align-items: center; min-height: 52px; color: var(--primary); font-weight: 700; }
.crumb { margin-bottom: 10px; color: var(--muted); font-size: .875rem; overflow-wrap: anywhere; }
.hero {
  min-height: clamp(138px, 32vw, 290px);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  background-color: var(--primary-soft);
  background-image: repeating-radial-gradient(ellipse at 102% 112%, transparent 0 16px, var(--border) 17px 18px, transparent 19px 32px);
  background-position: center;
  background-size: cover;
}
.hero-cap { margin: 14px 0 0; }
.hero-cap h1 { font-size: clamp(1.75rem, 5vw, 2.25rem); line-height: 1.2; overflow-wrap: anywhere; }
.hero-cap p, .tags { margin-top: 5px; color: var(--muted); line-height: 1.6; }
.panel {
  margin-top: 14px;
  padding: clamp(12px, 3vw, 20px);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  background: var(--surface);
}
.meta, .place-actions { display: flex; align-items: start; flex-wrap: wrap; gap: 8px; }
.meta { align-items: center; justify-content: space-between; }
.place-actions { margin-top: 6px; }
button {
  min-height: 44px;
  padding: 8px 12px;
  border: 1px solid var(--border);
  border-radius: var(--control-radius);
  background: var(--surface);
  color: var(--primary);
  font: inherit;
  font-weight: 700;
}
button:disabled { opacity: .55; cursor: not-allowed; }
.fav-btn[aria-pressed="true"] { background: var(--primary-soft); color: var(--primary); }
.src-link, .related a { display: inline-flex; align-items: center; min-height: 44px; color: var(--primary); font-weight: 700; }
.badge-free, .badge-price, .badge-unknown {
  padding: 3px 7px;
  border: 1px solid var(--border);
  border-radius: 5px;
  background: var(--surface-inset);
  color: var(--muted);
  font-size: .8125rem;
  font-weight: 700;
}
.badge-free { background: var(--primary-soft); color: var(--primary); }
.interaction-check, .interaction-retry { margin-top: 10px; }
.panel p[role="status"], .panel p[role="alert"] { padding: 8px 0; color: var(--muted); line-height: 1.6; overflow-wrap: anywhere; }
.panel p[role="alert"] { color: var(--danger); }
.panel p[role="status"] a { display: inline-flex; align-items: center; min-height: 44px; color: var(--primary); }
.desc { margin-top: 8px; font-size: 1rem; line-height: 1.75; overflow-wrap: anywhere; }
.facts { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px 20px; margin-top: 12px; }
.fact { display: grid; grid-template-columns: max-content minmax(0, 1fr); gap: 10px; padding: 5px 0; }
.fact span, .fact-note { color: var(--muted); }
.fact b { font-weight: 650; overflow-wrap: anywhere; font-variant-numeric: tabular-nums; }
.fact-note { grid-column: 1 / -1; padding-top: 8px; border-top: 1px solid var(--border); line-height: 1.6; }
.pos-title, .related h2 { margin-bottom: 8px; font-size: 1.125rem; }
.pos-title small { display: inline-block; margin-inline-start: 6px; color: var(--muted); font-size: .8125rem; font-weight: 400; }
.map-link { display: block; border-radius: var(--control-radius); }
.pos-map { width: 100%; border: 1px solid var(--border); border-radius: inherit; }
.related ul { list-style: none; }
.related li { border-top: 1px solid var(--border); overflow-wrap: anywhere; }
.related p { color: var(--muted); }
.empty, .loading { padding: 12px; border-radius: var(--radius); background: var(--surface-inset); text-align: start; }
.empty { color: var(--danger); }
:where(button, a):focus-visible { outline: 2px solid var(--focus); outline-offset: 2px; }
@media (hover: hover) {
  a:hover { text-decoration: underline; }
  button:not(:disabled):hover { background: var(--primary-soft); }
}
@media (max-width: 640px) { .facts { grid-template-columns: 1fr; gap: 4px; } }
</style>
