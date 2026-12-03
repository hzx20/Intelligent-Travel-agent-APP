<script setup>
import { reactive, ref } from 'vue'
import { useAuth } from './store/auth'
import TripEditDialog from './components/TripEditDialog.vue'

const { user, showLogin, loginMode, restore, restoreError, restorePending, externalSessionChange, login, register, openLogin } = useAuth()
const form = reactive({ username: '', nickname: '', password: '' })
const err = ref('')
const busy = ref(false)
function closeLogin() {
  if (busy.value) return
  showLogin.value = false; form.password = ''; err.value = ''
}
function changeLoginMode(mode) {
  if (busy.value) return
  loginMode.value = mode; err.value = ''
}

async function submit() {
  if (busy.value) return
  err.value = ''
  busy.value = true
  try {
    if (loginMode.value === 'login') await login(form.username, form.password)
    else await register(form.username, form.password, form.nickname || form.username)
    showLogin.value = false; form.password = ''
  } catch (e) {
    err.value = e.message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div :inert="busy">
  <div v-if="externalSessionChange" class="auth-warning" role="status">
    <span>其他页面已更改登录状态。本页仍保留原账号内容和草稿，账号请求已暂停；已发出的操作可能仍会完成。请处理未保存内容后同步账号。</span>
    <button type="button" :disabled="restorePending" @click="restore">{{ restorePending ? '正在同步…' : '同步账号' }}</button>
  </div>
  <div v-if="restoreError" class="auth-warning" role="status">
    <span>{{ restoreError }}</span>
    <button type="button" :disabled="restorePending" @click="restore">{{ restorePending ? '正在重试…' : '重试' }}</button>
    <button v-if="!user" type="button" @click="openLogin('login')">登录</button>
  </div>
  <router-view />

  </div>

  <!-- 登录/注册弹窗（状态在 store，任何页面可唤起） -->
  <TripEditDialog v-if="showLogin" class="auth-dialog" :label="loginMode === 'login' ? '登录' : '注册'" :busy="busy" @close="closeLogin">
    <div class="modal">
      <div class="tabs">
        <button type="button" :disabled="busy" :class="{ on: loginMode === 'login' }" @click="changeLoginMode('login')">登录</button>
        <button type="button" :disabled="busy" :class="{ on: loginMode === 'register' }" @click="changeLoginMode('register')">注册</button>
      </div>
      <input v-model="form.username" :disabled="busy" aria-label="用户名" autocomplete="username" placeholder="用户名（3 位以上，字母/数字/中文）" />
      <input v-if="loginMode === 'register'" v-model="form.nickname" :disabled="busy" aria-label="昵称" autocomplete="nickname" placeholder="昵称（可留空）" />
      <input v-model="form.password" :disabled="busy" aria-label="密码" :autocomplete="loginMode === 'login' ? 'current-password' : 'new-password'" type="password" placeholder="密码（6 位以上）" @keyup.enter="submit" />
      <p v-if="err" class="err">{{ err }}</p>
      <button class="btn-main" :disabled="busy" @click="submit">
        {{ busy ? '请稍候…' : (loginMode === 'login' ? '登录' : '注册并登录') }}
      </button>
      <button type="button" class="close-login" :disabled="busy" @click="closeLogin">取消</button>
    </div>
  </TripEditDialog>
</template>

<style scoped>
.auth-warning { display:flex;align-items:center;gap:10px;flex-wrap:wrap;padding:10px 5%;background:#fff6e5;color:#765d2f;font-size:13px; }
.auth-warning button { border:0;background:none;color:#1a6e50;text-decoration:underline;cursor:pointer; }
.auth-warning button:disabled { opacity:.5; }
.auth-dialog { width: min(364px, calc(100% - 32px)); }
.modal {
  width: 100%; background: #fff; border-radius: 14px; padding: 22px;
  display: flex; flex-direction: column; gap: 12px;
}
.tabs { display: flex; gap: 6px; margin-bottom: 4px; }
.tabs button {
  flex: 1; text-align: center; padding: 8px 0; border-radius: 8px;
  border: 0; background: #f2f1ed; color: #666; cursor: pointer; font-size: 13.5px;
}
.tabs button.on { background: var(--green); color: #fff; }
.close-login { border:0; background:none; color:#557568; padding:5px; }
.modal input {
  border: 1.5px solid #ccc; border-radius: 10px; padding: 10px 12px; font-size: 13.5px;
}
.modal input:focus { outline: none; border-color: var(--green); }
.err { color: #c0392b; font-size: 12.5px; }
.btn-main {
  background: var(--green); color: #fff; border: none;
  border-radius: 10px; padding: 11px 0; font-size: 14.5px;
}
.btn-main:disabled { opacity: .6; }
</style>
