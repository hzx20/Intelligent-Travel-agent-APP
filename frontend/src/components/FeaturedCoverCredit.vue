<script setup>
defineProps({ credit: Object })
</script>

<template>
  <small v-if="credit" class="cover-credit">
    <a :href="credit.source_url" target="_blank" rel="noopener noreferrer" :title="[credit.title, credit.changes].filter(Boolean).join(' · ')">照片：{{ credit.author }}</a>
    <span aria-hidden="true"> · </span>
    <a :href="credit.license_url" target="_blank" rel="noopener noreferrer">{{ credit.license_name }}</a>
    <span v-if="credit.changes" class="crop-note" :title="credit.changes"> · 已裁切</span>
  </small>
</template>

<style scoped>
.cover-credit { display: block; color: var(--muted); font-size: .8125rem; overflow-wrap: anywhere; }
.cover-credit a { color: var(--primary); text-decoration: underline; text-underline-offset: .15em; }
.crop-note { white-space: nowrap; }
</style>
