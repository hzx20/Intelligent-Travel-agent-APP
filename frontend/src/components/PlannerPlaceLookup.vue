<script setup>
import { onBeforeUnmount, ref, watch } from 'vue'
import { api } from '../api'

const props = defineProps({ name: { type: String, default: '' }, city: { type: String, default: '' } })
const emit = defineEmits(['select'])
const cityInput = ref(props.city), results = ref([]), searched = ref(false), loading = ref(false), error = ref('')
let generation = 0
function reset() {
  generation++; results.value = []; searched.value = false; loading.value = false; error.value = ''
}
watch(() => props.name, reset, { flush: 'sync' })
watch(cityInput, reset, { flush: 'sync' })
watch(() => props.city, value => { cityInput.value = value })
onBeforeUnmount(() => { generation++ })
async function search() {
  const keyword = props.name.trim(), city = cityInput.value.trim()
  if (loading.value) return
  if (!keyword || !city) { error.value = '请先填写地点名称和城市。'; return }
  if (keyword.length > 80 || city.length > 50) { error.value = '地点名称或城市过长，请缩短后重试。'; return }
  const run = ++generation
  loading.value = true; results.value = []; searched.value = false; error.value = ''
  try {
    const response = await api.post('/api/map/place-search', { keyword, city }, { timeout: 10000, readOnly: true })
    if (run !== generation) return
    if (!Array.isArray(response?.items)) throw new Error('地点搜索结果暂不可用，请稍后重试。')
    results.value = response.items.filter(item => Number.isFinite(item.lng) && Number.isFinite(item.lat) &&
      Math.abs(item.lng) <= 180 && Math.abs(item.lat) <= 90 && item.name)
    searched.value = true
  } catch (e) { if (run === generation) error.value = e.message || '地点搜索失败，请稍后重试。' }
  finally { if (run === generation) loading.value = false }
}
function choose(item) {
  emit('select', { name: item.name, address: item.address || '', lng: item.lng, lat: item.lat,
    amap_id: item.amap_id || '', source: item.source || '高德地图' })
  reset()
}
</script>

<template>
  <div class="lookup">
    <label>定位城市<input v-model="cityInput" maxlength="50" placeholder="输入城市" aria-label="定位城市"></label>
    <button type="button" :disabled="loading" @click="search">{{ loading ? '搜索中…' : '搜索地图地点（可选）' }}</button>
    <p>搜索会发送地点名称和城市。请选择正确地址；不选择也能保存名称。</p>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-else-if="searched && !results.length" role="status">未找到地点，可修改名称或城市后重试。</p>
    <div v-for="(item, index) in results" :key="`${item.amap_id}-${index}`" class="candidate">
      <div><b>{{ item.name }}</b><small>{{ [item.city, item.district, item.address].filter(Boolean).join(' · ') || '地址暂无' }}</small></div>
      <button type="button" @click="choose(item)">选择</button>
    </div>
  </div>
</template>

<style scoped>
.lookup{margin:16px 0;padding:14px;border-radius:14px;background:#f4f8fa}.lookup label{margin:0 0 10px!important}.lookup input{background:white!important}.lookup button{border:0;border-radius:20px;background:#e2edf4;color:#245b78;padding:9px 14px;font:inherit;font-weight:650}.lookup button:disabled{opacity:.6}.lookup p{font-size:12px;color:#657681;margin:9px 0 0}.lookup .error{color:#a53d37}.candidate{display:flex;align-items:center;justify-content:space-between;gap:12px;border-top:1px solid #dce8ec;padding:10px 0}.candidate div{min-width:0;overflow-wrap:anywhere}.candidate b,.candidate small{display:block}.candidate small{color:#657681;margin-top:4px}.candidate button{flex:none}
.lookup { border: 1px solid var(--border,#d9dfec); border-radius: var(--radius,12px); background: var(--surface-inset,#f6f7fc); color: var(--text,#19263d); }
.lookup input { background: var(--surface,#fff)!important; color: var(--text,#19263d); }
.lookup button { min-height: 44px; border-radius: var(--control-radius,10px); background: var(--primary-soft,#eae7ff); color: var(--primary,#4938b1); }
.lookup p,.candidate small { color: var(--muted,#4e5d75); }
.lookup .error { color: var(--danger,#a33f2a); }
.candidate { border-color: var(--border,#d9dfec); }
.lookup :is(button,input):focus-visible { outline: 3px solid var(--focus,#4938b1); outline-offset: 2px; }
</style>
