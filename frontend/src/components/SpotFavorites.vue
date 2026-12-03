<script setup>
import { onBeforeUnmount, ref, watch } from 'vue'
import { api } from '../api'
import { useAuth } from '../store/auth'
import SpotCard from './SpotCard.vue'

const { user, openLogin } = useAuth()
const items = ref([]), loading = ref(false), error = ref('')
let sequence = 0
async function load() {
  const run = ++sequence, uid = user.value?.id
  items.value = []; error.value = ''; loading.value = Boolean(uid)
  if (!uid) return
  try {
    const result = await api.get('/api/me/favorites')
    if (run !== sequence || uid !== user.value?.id) return
    if (!Array.isArray(result) || result.some(row => !Number.isSafeInteger(row?.spot?.id) || row.spot.id < 1 || typeof row.spot.name !== 'string')) throw Error('收藏列表数据不完整，请重试。')
    items.value = result.map(row => row.spot)
  } catch (e) { if (run === sequence && uid === user.value?.id) error.value = e.message || '加载失败，请重试。' }
  finally { if (run === sequence && uid === user.value?.id) loading.value = false }
}
watch(() => user.value?.id, load, {immediate:true, flush:'sync'})
onBeforeUnmount(() => { sequence++ })
</script>
<template>
  <section class="favorites" aria-labelledby="favorites-title">
    <h2 id="favorites-title">我的收藏</h2>
    <p v-if="!user">登录后可查看收藏的地点。 <button type="button" @click="openLogin('login')">登录</button></p>
    <p v-else-if="loading" role="status">正在加载收藏…</p>
    <p v-else-if="error" role="alert">{{ error }} <button type="button" @click="load">重试</button></p>
    <p v-else-if="!items.length">还没有收藏地点，可在地点详情中收藏。</p>
    <div v-else class="grid-3"><SpotCard v-for="spot in items" :key="spot.id" :spot="spot" /></div>
  </section>
</template>
<style scoped>
.favorites{margin:24px 0;padding:18px;border:1px solid var(--green-border);border-radius:12px;background:#fff}.favorites h2{font-size:17px;margin:0 0 12px}.favorites p{font-size:13px;color:#61766a;line-height:1.7}.favorites button{min-height:44px;border:1px solid var(--green-border);border-radius:8px;padding:7px 14px;background:white;color:var(--green)}
</style>
