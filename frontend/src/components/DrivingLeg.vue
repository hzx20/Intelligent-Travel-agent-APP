<script setup>
defineProps({ leg: { type: Object, required: true }, showNames: Boolean })
defineEmits(['retry'])
</script>

<template>
  <div class="drive-leg" :aria-label="`${leg.start.name}到${leg.end.name}的驾车路段`">
    <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
      <path d="m5 10 1.7-4.2A2 2 0 0 1 8.6 4.5h6.8a2 2 0 0 1 1.9 1.3L19 10m-14 0h14l1 2.2V18H4v-5.8L5 10Zm1 8v2m12-2v2m-10-6h1m6 0h1"/>
    </svg>
    <div>
      <span v-if="showNames" class="places">{{ leg.start.name }} → {{ leg.end.name }}</span>
      <span v-if="leg.status === 'ok'">驾车 {{ leg.distanceLabel }}<span class="divider">·</span>{{ leg.timeLabel }}</span>
      <span v-else-if="leg.status === 'loading'" role="status">正在查询驾车路线…</span>
      <span v-else>{{ leg.message }}</span>
    </div>
    <button v-if="leg.status === 'unavailable'" type="button" @click="$emit('retry')">重试</button>
  </div>
</template>

<style scoped>
.drive-leg{display:flex;align-items:center;gap:10px;min-width:0;padding:11px 14px;border-radius:14px;background:#f1f5f7;color:#354752;font-size:13px;line-height:1.45;font-weight:550}
.drive-leg svg{width:19px;height:19px;flex:none;color:#516774}
.drive-leg>div{min-width:0;overflow-wrap:anywhere}.places{display:block;font-size:12px;color:#586975;margin-bottom:2px}
.divider{padding:0 .55em;color:#8a99a2}.drive-leg button{border:0;margin-left:auto;min-height:32px;background:none;color:#215282;font:inherit;text-decoration:underline}
.drive-leg { border-radius: var(--radius,12px); background: var(--surface-inset,#f6f7fc); color: var(--text,#19263d); }
.drive-leg svg,.places { color: var(--muted,#4e5d75); }
.drive-leg button { min-height: 44px; color: var(--primary,#4938b1); }
.drive-leg button:focus-visible { outline: 3px solid var(--focus,#4938b1); outline-offset: 2px; }
</style>
