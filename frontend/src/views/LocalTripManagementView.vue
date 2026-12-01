<script setup>
import { onBeforeUnmount, watch } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
import { api } from '../api'
import { guestTrips } from '../store/guestTrips'
import { useAuth } from '../store/auth'
import { createTripHome } from '../store/tripHome'
import { registerAuthChangeGuard } from '../store/authChangeGuard'

const { user, openLogin } = useAuth()
const home = createTripHome({api, guestTrips, owner:()=>user.value?.id || 0, storage:()=>sessionStorage})
const { local, migrations, operation, recoveryError, notice, hasPending, locked } = home
const confirmLeave = () => !hasPending.value || window.confirm('还有一次复制待确认。离开会保留本标签的恢复信息，确定继续吗？')
const beforeUnload = event => { if (hasPending.value) { event.preventDefault(); event.returnValue='' } }
const removeGuard = registerAuthChangeGuard(confirmLeave)
onBeforeRouteLeave(confirmLeave)
window.addEventListener('beforeunload', beforeUnload)
watch(() => user.value?.id || 0, () => home.reset(), { immediate:true, flush:'sync' })
onBeforeUnmount(() => { home.dispose(); removeGuard(); window.removeEventListener('beforeunload', beforeUnload) })
</script>

<template>
  <main class="local-management">
    <router-link class="back" to="/">‹ 返回首页</router-link>
    <h1>本机行程</h1>
    <p>本机行程保存在当前浏览器。复制到账号后，本机原件仍会保留。</p>
    <button v-if="!user" type="button" @click="openLogin('login')">登录后复制到账号</button>
    <section v-if="operation || recoveryError" class="transfer" role="status" aria-label="复制状态">
      <template v-if="operation">
        <h2>{{ operation.resolved ? '账号行程已确认' : '复制待确认' }} · {{ operation.label }}</h2>
        <p>{{ operation.kind === 'local' ? `使用首次提交的本机版本 ${operation.body.guest_version}，本机原件会保留。` : `使用首次选择的方案版本 ${operation.body.version}，原方案会保留。` }}</p>
        <p v-if="operation.busy">正在确认，请稍候…</p><p v-if="operation.error">{{ operation.error }}</p>
        <router-link v-if="operation.resolved" :to="`/trips/${operation.trip.id}`">打开已确认行程</router-link>
        <template v-else><button :disabled="operation.busy" @click="home.check">核对账号结果</button><button :disabled="operation.busy" @click="home.retry">继续原次操作</button></template>
      </template>
      <p v-if="recoveryError" role="alert">{{ recoveryError }}</p>
      <p v-if="!operation?.resolved">恢复信息只保存在本标签；离开不会撤销已发出的请求。</p>
      <button v-if="!operation?.resolved" :disabled="operation?.busy" @click="home.discard">放弃本标签恢复</button>
    </section>
    <p v-if="notice" role="status">{{ notice }}</p>
    <p v-if="local.loading" role="status">正在读取本机行程…</p>
    <p v-if="local.error" role="alert">{{ local.error }} <button @click="home.load('local')">重试</button></p>
    <p v-if="local.loaded && !local.items.length && !local.error">这个浏览器中还没有本机行程。</p>
    <article v-for="trip in local.items" :key="trip.id" class="local-card">
      <router-link :to="`/trips/${trip.id}`"><strong>{{ trip.title }}</strong><span>{{ trip.destination || '目的地待定' }} · {{ trip.days.length }} 天</span></router-link>
      <template v-if="user"><router-link v-if="migrations[trip.id]" :to="`/trips/${migrations[trip.id].server_trip_id}`">查看已复制版本 →</router-link><button v-else :disabled="locked" @click="home.begin('local',trip)">复制到账号</button></template>
    </article>
  </main>
</template>

<style scoped>
.local-management{min-height:100dvh;max-width:600px;margin:auto;padding:38px 22px 100px;background:#fff;color:#111}.local-management h1{font-size:30px;margin:32px 0 12px}.local-management p{line-height:1.6;color:#66727b;margin:12px 0}.back,.local-card a{color:inherit;text-decoration:none}.local-management button{border:1px solid #cddbe1;border-radius:24px;background:white;padding:10px 16px;font:inherit;cursor:pointer}.local-management button:disabled{opacity:.5}.transfer{border-radius:20px;padding:18px;background:#fff8e7;margin:20px 0}.transfer h2{font-size:17px}.transfer button{margin:4px 8px 4px 0}.local-card{border-radius:20px;background:#e0efff;margin:12px 0;padding:20px}.local-card>a:first-child{display:block;margin-bottom:15px}.local-card strong,.local-card span{display:block}.local-card strong{font-size:19px}.local-card span{color:#718795;margin-top:8px;font-size:14px}.local-card a:focus-visible,.local-management button:focus-visible{outline:3px solid #45b9e9;outline-offset:2px}
</style>
