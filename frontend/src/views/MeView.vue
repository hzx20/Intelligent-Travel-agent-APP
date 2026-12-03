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
        <h1>{{ user ? (profile?.nickname || user.nickname || user.username) : '欢迎来到个人中心' }}</h1>
        <p v-if="!user" class="identity-note">登录后查看和管理账号资料</p>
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
.account-page { min-height: 100vh; background: linear-gradient(155deg, #dceff1 0, #edf6f4 260px, #f7f9f8 520px); color: #1c302e; padding: 0 20px 72px; }
.page-shell { max-width: 600px; margin: 0 auto; }
.page-header { display: flex; align-items: center; position: relative; min-height: 76px; }
.page-heading { position: absolute; left: 50%; transform: translateX(-50%); font-size: 15px; font-weight: 700; color: #526966; }
.back-link { display: inline-flex; align-items: center; gap: 8px; min-height: 44px; color: #284d48; text-decoration: none; font-size: 14px; }
.back-link span:first-child { font-size: 23px; line-height: 1; }
.identity { display: flex; flex-direction: column; align-items: center; padding: 48px 0 54px; text-align: center; }
.avatar { display: grid; place-items: center; width: 112px; height: 112px; border: 5px solid rgba(255,255,255,.8); border-radius: 50%; background: #c9dfdc; color: #315e58; box-shadow: 0 10px 28px rgba(35, 83, 75, .1); font-size: 39px; font-weight: 600; }
.avatar svg { width: 54px; height: 54px; }
.identity h1 { margin: 21px 0 0; font-size: 24px; line-height: 1.35; overflow-wrap: anywhere; }
.identity-note { margin: 9px 0 0; font-size: 14px; color: #6d8580; }
.auth-actions { display: flex; gap: 10px; margin-top: 22px; }
button { font: inherit; cursor: pointer; }
.primary, .secondary { min-height: 44px; padding: 9px 23px; border-radius: 12px; font-weight: 600; }
.primary { border: 1px solid #265f54; background: #265f54; color: #fff; }
.secondary { border: 1px solid #adc9c3; background: rgba(255,255,255,.7); color: #265f54; }
.admin-link { display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; padding: 18px 20px; border: 1px solid #e3ece9; border-radius: 18px; background: white; color: #265f54; text-decoration: none; font-weight: 700; }
.account-card { overflow: hidden; border: 1px solid #e3ece9; border-radius: 22px; background: #fff; box-shadow: 0 14px 38px rgba(47, 85, 75, .06); }
.account-toggle { width: 100%; min-height: 76px; display: flex; align-items: center; gap: 15px; padding: 15px 20px; background: transparent; color: inherit; border: 0; text-align: left; }
.account-icon { display: grid; place-items: center; flex: none; width: 42px; height: 42px; border-radius: 13px; background: #edf6f2; color: #366d60; }
.account-icon svg { width: 24px; height: 24px; }
.account-label { flex: 1; font-weight: 700; font-size: 16px; }
.chevron { color: #9eafaa; font-size: 29px; line-height: 1; transition: transform .2s; }
.chevron.expanded { transform: rotate(90deg); }
.account-details { border-top: 1px solid #edf1ef; padding: 20px; font-size: 14px; }
.guest-note, .loading { color: #718681; margin: 0; }
.profile-info { margin: 0 0 20px; }
.profile-info div { display: flex; justify-content: space-between; gap: 16px; padding: 8px 0; }
.profile-info dt { color: #718681; }
.profile-info dd { margin: 0; text-align: right; overflow-wrap: anywhere; }
.nickname-form label { display: block; color: #718681; margin-bottom: 8px; }
.nickname-row { display: flex; gap: 10px; }
.nickname-row input { min-width: 0; flex: 1; border: 1px solid #d7e4df; border-radius: 12px; padding: 10px 12px; font: inherit; }
.nickname-row input[readonly] { background: #f3f6f5; }
.profile-tools, .notice { margin: 16px 0 0; padding: 12px; border-radius: 12px; background: #f4f8f6; color: #486a60; line-height: 1.6; }
.profile-tools p, .notice { overflow-wrap: anywhere; }
.profile-tools p { margin: 0 0 8px; }
.profile-tools button, .notice button { min-height: 40px; margin: 4px 8px 0 0; padding: 7px 10px; border: 1px solid #c9dcd4; border-radius: 9px; background: #fff; color: #265f54; }
.error { color: #a33636; }
.logout { width: 100%; min-height: 44px; margin-top: 20px; border: 1px solid #eddbd8; border-radius: 12px; background: #fff; color: #a2473d; }
button:disabled { opacity: .5; cursor: default; }
button:focus-visible, a:focus-visible, input:focus-visible { outline: 3px solid #74ab99; outline-offset: 3px; }
@media (max-width: 480px) { .account-page { padding-left: 16px; padding-right: 16px; } .identity { padding-top: 38px; padding-bottom: 46px; } .identity h1 { font-size: 22px; } }
</style>
