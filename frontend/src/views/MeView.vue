<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
import { api } from '../api'
import { useAuth } from '../store/auth'
import { registerAuthChangeGuard } from '../store/authChangeGuard'
import { guardTripUnload } from '../utils/tripDraftGuard'

const { user, openLogin, acceptProfile, logout } = useAuth()
const profile = ref(null)
const accountOpen = ref(false)
const nickname = ref('')
const nickMsg = ref(''), nickError = ref(''), saving = ref(false), pendingWrite = ref(null), conflict = ref(false)
const baseNickname = ref(''), baseVersion = ref(null)
const profileState = reactive({loading:false,error:''})
const hasDraft = computed(() => Boolean(pendingWrite.value || nickname.value !== baseNickname.value))
let generation = 0, unregisterAuthGuard = null
const sequence = {profile:0}
const active = (run,uid) => run === generation && uid === user.value?.id
function confirmDeparture() { return !(hasDraft.value || saving.value) || window.confirm('昵称还有未保存的输入或待确认的保存。离开后本页输入会丢失，确定离开吗？') }
function beforeUnload(event) { guardTripUnload(event,hasDraft.value,saving.value) }
onBeforeRouteLeave(confirmDeparture)
onMounted(() => { window.addEventListener('beforeunload',beforeUnload); unregisterAuthGuard = registerAuthChangeGuard(confirmDeparture) })
onBeforeUnmount(() => { generation++; window.removeEventListener('beforeunload',beforeUnload); unregisterAuthGuard?.() })
function validProfile(data,uid) { return data?.id === uid && Number.isSafeInteger(data.version) && data.version > 0 && typeof data.nickname === 'string' && typeof data.avatar === 'string' }
async function loadProfile(mode = 'check') {
  const run = generation, uid = user.value?.id, request = ++sequence.profile
  if (!uid || saving.value) return
  profileState.loading = true; profileState.error = ''
  try {
    const data = await api.get('/api/me/profile')
    if (!active(run,uid) || request !== sequence.profile) return
    if (!validProfile(data,uid)) throw new Error('无法读取支持版本保护的个人资料，请更新服务后重试。')
    if (data.version < Math.max(profile.value?.version || 0,user.value?.profile_version || 0)) {
      if (!profile.value) throw new Error('资料已更新，请重试读取最新资料。')
      nickMsg.value = '已忽略较旧的资料，当前输入仍保留。'; return
    }
    const adopt = mode === 'adopt' || !profile.value
    profile.value = data; acceptProfile(data)
    if (adopt) {
      nickname.value = data.nickname; baseNickname.value = data.nickname; baseVersion.value = data.version
      pendingWrite.value = null; conflict.value = false; nickMsg.value = ''; nickError.value = ''
    } else { nickError.value = ''; nickMsg.value = '已读取云端昵称，本页输入和原保存版本仍保留。' }
  } catch (e) { if (active(run,uid) && request === sequence.profile) profileState.error = e.message }
  finally { if (active(run,uid) && request === sequence.profile) profileState.loading = false }
}
async function saveNickname() {
  if (saving.value || profileState.loading || !profile.value || conflict.value) return
  const raw = nickname.value
  const body = pendingWrite.value || Object.freeze({nickname:raw.trim(),version:baseVersion.value})
  if (!body.nickname || body.nickname.length > 50) { nickError.value = '请填写1到50字的昵称。'; return }
  const run = generation, uid = user.value?.id
  saving.value = true; nickMsg.value = ''; nickError.value = ''
  try {
    const data = await api.patch('/api/me/profile/edit',body)
    if (!active(run,uid)) return
    if (!validProfile(data,uid) || data.version !== body.version + 1 || data.nickname !== body.nickname || data.version < profile.value.version) {
      const error = new Error('昵称保存结果暂时无法确认，请先核对云端昵称。'); error.outcomeUnknown = true; throw error
    }
    sequence.profile++; profileState.loading = false
    profile.value = data; baseNickname.value = data.nickname; baseVersion.value = data.version
    if (nickname.value === raw) nickname.value = data.nickname
    pendingWrite.value = null; conflict.value = false; acceptProfile(data); nickMsg.value = '昵称已保存。'
  } catch (e) {
    if (!active(run,uid)) return
    nickError.value = [404,405,428].includes(e.status) ? '当前服务无法安全保存资料，请重新加载确认账号或更新服务后再试。' : e.message
    if (e.outcomeUnknown || e.code?.startsWith('SESSION_')) pendingWrite.value = body
    conflict.value = e.status === 409
  } finally { if (active(run,uid)) saving.value = false }
}
async function adoptCloudNickname() {
  if (saving.value || profileState.loading || !window.confirm('重新载入会用云端昵称替换本页输入。确定继续吗？')) return
  await loadProfile('adopt')
}
watch(() => user.value?.id,uid => {
  generation++; for (const key of Object.keys(sequence)) sequence[key]++
  profile.value = null; nickname.value = ''; baseNickname.value = ''; baseVersion.value = null
  saving.value = false; pendingWrite.value = null; conflict.value = false; nickMsg.value = ''; nickError.value = ''
  profileState.loading = false; profileState.error = ''
  if (uid) loadProfile('initial')
}, {immediate:true,flush:'sync'})
</script>
<template>
  <main class="account-page">
    <div class="page-shell">
      <header class="page-header">
        <router-link class="back-link" to="/" aria-label="返回首页">
          <span aria-hidden="true">←</span><span>首页</span>
        </router-link>
        <span class="page-heading">个人中心</span>
      </header>

      <section class="identity" aria-label="个人中心">
        <div class="avatar" aria-hidden="true">
          <span v-if="user">{{ (profile?.nickname || user.nickname || user.username || '旅').slice(0, 1) }}</span>
          <svg v-else viewBox="0 0 48 48" fill="none"><circle cx="24" cy="17" r="7" stroke="currentColor" stroke-width="2.5"/><path d="M11 39c1.3-7.1 6.3-11 13-11s11.7 3.9 13 11" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"/></svg>
        </div>
        <div class="identity-text">
          <h1>{{ user ? (profile?.nickname || user.nickname || user.username) : '欢迎来到个人中心' }}</h1>
          <p v-if="!user" class="identity-note">登录后查看和管理账号资料</p>
        </div>
        <div v-if="!user" class="auth-actions">
          <button type="button" class="primary" @click="openLogin('login')">登录</button>
          <button type="button" class="secondary" @click="openLogin('register')">注册</button>
        </div>
      </section>

      <router-link v-if="user?.is_admin" class="admin-link" to="/admin">管理后台 <span aria-hidden="true">›</span></router-link>

      <section class="account-card" aria-label="账号设置">
        <button type="button" class="account-toggle" :aria-expanded="accountOpen" aria-controls="account-details" @click="accountOpen = !accountOpen">
          <span class="account-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none"><rect x="4" y="3" width="16" height="18" rx="4" stroke="currentColor" stroke-width="1.7"/><circle cx="12" cy="9" r="2.4" stroke="currentColor" stroke-width="1.7"/><path d="M7.5 17.5c.5-2.3 2.1-3.5 4.5-3.5s4 1.2 4.5 3.5" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>
          </span>
          <span class="account-label">账号与安全</span>
          <span class="chevron" :class="{ expanded: accountOpen }" aria-hidden="true">›</span>
        </button>
        <div v-if="accountOpen" id="account-details" class="account-details">
          <p v-if="!user" class="guest-note">登录后可查看资料和修改昵称。</p>
          <template v-else>
            <p v-if="profileState.error" class="notice error" role="alert">{{ profileState.error }} <button type="button" :disabled="profileState.loading || saving" @click="loadProfile()">重试资料</button></p>
            <p v-if="profileState.loading && !profile" class="loading">正在加载个人资料…</p>
            <template v-if="profile">
              <dl class="profile-info">
                <div><dt>用户名</dt><dd>{{ profile.username }}</dd></div>
                <div><dt>注册时间</dt><dd>{{ profile.created_at }}</dd></div>
              </dl>
              <form class="nickname-form" @submit.prevent="saveNickname">
                <label for="nickname">昵称</label>
                <div class="nickname-row">
                  <input id="nickname" v-model="nickname" :readonly="Boolean(pendingWrite) || conflict" :disabled="saving || profileState.loading" maxlength="50" placeholder="修改昵称" />
                  <button class="primary" type="submit" :disabled="saving || profileState.loading || Boolean(pendingWrite) || conflict || !hasDraft">{{ saving ? '保存中…' : '保存' }}</button>
                </div>
              </form>
              <div v-if="nickError || nickMsg || pendingWrite || hasDraft || conflict" class="profile-tools">
                <p v-if="nickError" class="error" role="alert">{{ nickError }}</p>
                <p v-if="nickMsg" role="status">{{ nickMsg }}</p>
                <p v-if="pendingWrite">本次保存结果待核对，重试沿用原昵称和原版本。刷新或离开不会自动保存本页输入。</p>
                <button type="button" :disabled="saving || profileState.loading" @click="loadProfile()">核对云端昵称</button>
                <button v-if="pendingWrite" type="button" :disabled="saving || profileState.loading || conflict" @click="saveNickname">继续原次保存</button>
                <button v-if="hasDraft || conflict" type="button" :disabled="saving || profileState.loading" @click="adoptCloudNickname">重新载入云端昵称</button>
              </div>
            </template>
            <button type="button" class="logout" @click="logout">退出登录</button>
          </template>
        </div>
      </section>
    </div>
  </main>
</template>

<style scoped>
.account-page {
  min-height: 100vh;
  min-height: 100dvh;
  padding: 0 clamp(16px, 4vw, 40px) 64px;
  background: var(--bg);
  color: var(--text);
}
.page-shell { width: min(100%, 720px); margin: 0 auto; }
.page-header {
  min-height: 64px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
  margin-bottom: 20px;
  border-bottom: 1px solid var(--border);
}
.page-heading, .back-link { font-size: .9375rem; font-weight: 700; }
.page-heading { color: var(--muted); }
.back-link { display: inline-flex; align-items: center; gap: 8px; min-height: 44px; color: var(--primary); }
.back-link span:first-child { font-size: 1.25rem; }
.identity {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  align-items: center;
  gap: 12px 16px;
  margin-bottom: 16px;
  padding: clamp(16px, 4vw, 24px);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  background: var(--primary-soft);
}
.avatar {
  display: grid;
  place-items: center;
  inline-size: 56px;
  block-size: 56px;
  border-radius: var(--control-radius);
  background: var(--primary);
  color: var(--primary-ink);
  font-size: 1.5rem;
  font-weight: 700;
}
.avatar svg { width: 32px; height: 32px; }
.identity h1 { font-size: clamp(1.25rem, 5vw, 1.75rem); line-height: 1.3; overflow-wrap: anywhere; }
.identity-note { margin-top: 4px; color: var(--muted); }
.auth-actions { grid-column: 1 / -1; display: flex; flex-wrap: wrap; gap: 8px; }
.auth-actions button { flex: 1 0 100px; }
button { min-height: 44px; font: inherit; }
.primary, .secondary, .profile-tools button, .notice button, .logout {
  padding: 8px 16px;
  border: 1px solid var(--border);
  border-radius: var(--control-radius);
  background: var(--surface);
  color: var(--primary);
  font-weight: 700;
}
.primary { border-color: var(--primary); background: var(--primary); color: var(--primary-ink); }
.admin-link {
  display: flex;
  justify-content: space-between;
  align-items: center;
  min-height: 48px;
  margin-bottom: 16px;
  padding-inline: 16px;
  border-block: 1px solid var(--border);
  color: var(--primary);
  font-weight: 700;
}
.account-card { border: 1px solid var(--border); border-radius: var(--radius); background: var(--surface); }
.account-toggle {
  display: flex;
  align-items: center;
  gap: 12px;
  width: 100%;
  min-height: 56px;
  padding: 8px 16px;
  border: 0;
  border-radius: inherit;
  background: var(--surface-inset);
  color: inherit;
  text-align: left;
}
.account-toggle[aria-expanded="true"] { border-end-start-radius: 0; border-end-end-radius: 0; }
.account-icon { display: grid; place-items: center; flex: none; width: 32px; height: 32px; color: var(--primary); }
.account-icon svg { width: 24px; height: 24px; }
.account-label { flex: 1; font-weight: 700; font-size: 1rem; }
.chevron { color: var(--primary); font-size: 1.5rem; line-height: 1; transition: transform 160ms ease-out; }
.chevron.expanded { transform: rotate(90deg); }
.account-details { border-top: 1px solid var(--border); padding: 8px 16px 16px; line-height: 1.6; }
.guest-note, .loading { color: var(--muted); padding: 12px 0; text-align: start; }
.profile-info { margin-bottom: 12px; }
.profile-info div {
  display: grid;
  grid-template-columns: minmax(max-content, 1fr) minmax(0, 3fr);
  gap: 12px;
  padding: 10px 0;
  border-bottom: 1px solid var(--border);
}
.profile-info dt { color: var(--muted); }
.profile-info dd { margin: 0; text-align: end; overflow-wrap: anywhere; font-variant-numeric: tabular-nums; }
.nickname-form label { display: block; margin-bottom: 6px; font-weight: 700; }
.nickname-row { display: flex; flex-wrap: wrap; gap: 8px; }
.nickname-row input {
  min-width: 0;
  min-height: 44px;
  flex: 1 1 110px;
  padding: 8px 12px;
  border: 1px solid var(--field-border);
  border-radius: var(--control-radius);
  background: var(--surface-inset);
  color: var(--text);
  font: inherit;
}
.nickname-row input[readonly] { color: var(--muted); }
.profile-tools, .notice {
  margin-top: 12px;
  padding: 12px;
  border: 1px solid var(--border);
  border-radius: var(--radius);
  background: var(--surface-inset);
  overflow-wrap: anywhere;
}
.profile-tools p { margin-bottom: 6px; }
.profile-tools button, .notice button { margin: 4px 8px 0 0; }
.error { color: var(--danger); }
.logout { margin-top: 16px; color: var(--danger); }
button:disabled { opacity: .55; cursor: not-allowed; }
button:focus-visible, a:focus-visible, input:focus-visible { outline: 2px solid var(--focus); outline-offset: 2px; }
@media (hover: hover) {
  a:hover { text-decoration: underline; }
  button:not(.primary):not(:disabled):hover { background: var(--primary-soft); }
}
@media (prefers-reduced-motion: reduce) { .chevron { transition: none; } }
</style>
