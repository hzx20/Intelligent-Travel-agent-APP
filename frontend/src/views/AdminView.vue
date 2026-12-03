<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { api } from '../api'
import { useAuth } from '../store/auth'

const { user, openLogin, restorePending, restoreError, externalSessionChange, restore } = useAuth()
const modules = [{ key: 'users', label: '用户管理' }, { key: 'spots', label: '景点管理' }, { key: 'guides', label: '攻略管理' }]
const active = ref('users'), keyword = ref(''), page = ref(1), total = ref(0), rows = ref([])
const loading = ref(false), saving = ref(false), error = ref(''), notice = ref('')
const pages = computed(() => Math.max(1, Math.ceil(total.value / 20)))
const authorized = computed(() => !!user.value?.is_admin && !restorePending.value && !externalSessionChange.value && !restoreError.value)
let generation = 0, request = 0
function reset() { generation++; request++; rows.value = []; total.value = 0; page.value = 1; loading.value = false; saving.value = false; error.value = ''; notice.value = '' }
async function load(p = 1, keepNotice = false) {
  if (!authorized.value || saving.value) return
  const run = generation, seq = ++request, module = active.value
  loading.value = true; error.value = ''; if (!keepNotice) notice.value = ''
  rows.value = []; total.value = 0
  try {
    const params = new URLSearchParams({page: String(p), page_size: '20'})
    if (keyword.value.trim()) params.set('keyword', keyword.value.trim())
    const result = await api.get(`/api/admin/${module}?${params}`)
    if (run !== generation || seq !== request) return
    if (!Array.isArray(result?.items) || !Number.isInteger(result.total)) throw new Error('管理数据格式不兼容，请更新服务后重试。')
    rows.value = result.items; total.value = result.total; page.value = p
  } catch (e) { if (run === generation && seq === request) error.value = e.message }
  finally { if (run === generation && seq === request) loading.value = false }
}
function switchModule(key) { if (saving.value) return; active.value = key; keyword.value = ''; load(1) }
async function update(kind, item, isFree = null) {
  if (!authorized.value || saving.value || loading.value) return
  const run = generation; saving.value = true; error.value = ''; notice.value = ''
  try {
    if (kind === 'user') await api.patch(`/api/admin/users/${item.id}?is_active=${!item.is_active}`, {})
    else await api.patch(`/api/admin/spots/${item.id}`, {is_free: isFree})
    if (run !== generation) return
    notice.value = '修改已保存。'
  } catch (e) {
    if (run !== generation) return
    notice.value = `修改未能确认：${e.message}。请核对当前状态后再操作。`
  } finally {
    if (run === generation) { saving.value = false; await load(page.value, true) }
  }
}
watch(() => [user.value?.id, user.value?.is_admin, restorePending.value, externalSessionChange.value, restoreError.value], () => {
  reset(); if (authorized.value) load(1)
}, { immediate: true, flush: 'sync' })
onBeforeUnmount(() => { generation++; request++ })
</script>

<template>
  <main class="admin-page">
    <header class="heading"><router-link to="/me">← 个人中心</router-link><h1>管理后台</h1></header>
    <p v-if="restorePending" role="status">正在确认登录状态…</p>
    <div v-else-if="externalSessionChange || restoreError" class="message" role="alert">登录状态需要重新确认。{{ restoreError }} <button type="button" @click="restore">重新确认</button></div>
    <div v-else-if="!user" class="message"><p>请使用管理员账户登录后访问。</p><button type="button" @click="openLogin('login')">登录</button></div>
    <p v-else-if="!user.is_admin" class="message">当前账户没有管理员权限。</p>
    <template v-else>
      <nav class="tabs" aria-label="管理功能"><button v-for="m in modules" :key="m.key" type="button" :class="{selected: active === m.key}" :aria-current="active === m.key ? 'page' : undefined" :disabled="saving" @click="switchModule(m.key)">{{ m.label }}</button></nav>
      <section class="panel">
        <form class="search" @submit.prevent="load(1)"><label for="admin-search">关键词</label><input id="admin-search" v-model="keyword" placeholder="输入关键词" :disabled="saving"/><button type="submit" :disabled="loading || saving">搜索</button><button type="button" :disabled="loading || saving" @click="load(page)">刷新</button><span>共 {{ total }} 条</span></form>
        <p v-if="error" class="error" role="alert">{{ error }}</p><p v-if="notice" role="status">{{ notice }}</p>
        <p v-if="loading">加载中…</p><p v-else-if="!rows.length && !error">暂无数据</p>
        <div v-if="rows.length" class="table-wrap"><table>
          <template v-if="active === 'users'"><thead><tr><th>ID</th><th>用户名</th><th>昵称</th><th>注册时间</th><th>状态</th><th>操作</th></tr></thead><tbody><tr v-for="u in rows" :key="u.id"><td>{{ u.id }}</td><td>{{ u.username }}</td><td>{{ u.nickname }}</td><td>{{ u.created_at }}</td><td>{{ u.is_active ? '正常' : '停用' }}{{ u.is_admin ? ' · 管理员' : '' }}</td><td><button type="button" :disabled="saving || loading || (u.id === user.id && u.is_active)" @click="update('user', u)">{{ u.is_active ? '停用' : '启用' }}</button></td></tr></tbody></template>
          <template v-else-if="active === 'spots'"><thead><tr><th>ID</th><th>名称</th><th>城市</th><th>标签</th><th>收费标记</th><th>收藏总数</th><th>操作</th></tr></thead><tbody><tr v-for="s in rows" :key="s.id"><td>{{ s.id }}</td><td>{{ s.name }}</td><td>{{ s.city }}</td><td>{{ s.tags }}</td><td>{{ s.fee_status === 'free' ? '免费' : s.fee_status === 'paid' ? '收费' : '价格状态未知' }}</td><td>{{ s.favorite_count }}</td><td><button v-if="s.fee_status !== 'paid'" type="button" :disabled="saving || loading" @click="update('spot', s, false)">标为收费</button> <button v-if="s.fee_status !== 'free'" type="button" :disabled="saving || loading" @click="update('spot', s, true)">标为免费</button></td></tr></tbody></template>
          <template v-else><thead><tr><th>ID</th><th>公开攻略</th><th>作者</th><th>城市</th><th>配图</th><th>关联景点</th><th>时间</th></tr></thead><tbody><tr v-for="g in rows" :key="g.id"><td>{{ g.id }}</td><td><router-link :to="`/guides/${g.id}`">{{ g.title }}</router-link></td><td>{{ g.author }}</td><td>{{ g.city }}</td><td><div class="images"><img v-for="(url, i) in g.images" :key="i" :src="url" :alt="`${g.title} 配图 ${i + 1}`" loading="lazy"/><span v-if="!g.images?.length">—</span></div></td><td>{{ g.spots?.map(s => s.name).join('、') || '—' }}</td><td>{{ g.created_at }}</td></tr></tbody></template>
        </table></div>
        <div v-if="pages > 1" class="pager"><button type="button" :disabled="page <= 1 || loading || saving" @click="load(page - 1)">上一页</button><span>第 {{ page }} / {{ pages }} 页</span><button type="button" :disabled="page >= pages || loading || saving" @click="load(page + 1)">下一页</button></div>
      </section>
    </template>
  </main>
</template>
<style scoped>
.admin-page { max-width: 1200px; min-height: 80vh; margin: auto; padding: 24px 20px 64px; color: #1c302e; }
.heading { display: flex; align-items: center; gap: 24px; } h1 { font-size: 24px; } a { color: #265f54; }
.tabs { display: flex; flex-wrap: wrap; gap: 8px; margin: 20px 0; } button { cursor: pointer; border: 1px solid #c9dcd4; background: white; color: #265f54; border-radius: 9px; padding: 9px 12px; font: inherit; } button.selected { background: #265f54; color: white; } button:disabled { opacity: .5; cursor: default; }
.panel, .message { background: white; border: 1px solid #e3ece9; border-radius: 16px; padding: 18px; } .search { display: flex; flex-wrap: wrap; gap: 9px; align-items: center; } input { border: 1px solid #c9dcd4; border-radius: 9px; padding: 9px; font: inherit; } .error { color: #a33636; overflow-wrap: anywhere; }
.table-wrap { overflow-x: auto; } table { border-collapse: collapse; width: 100%; margin-top: 12px; font-size: 14px; } th, td { padding: 10px; text-align: left; border-bottom: 1px solid #e3ece9; vertical-align: top; } th { white-space: nowrap; } .images { display: flex; gap: 5px; } .images img { width: 55px; height: 55px; object-fit: cover; border-radius: 5px; } .pager { display: flex; align-items: center; gap: 12px; margin-top: 18px; }
</style>
