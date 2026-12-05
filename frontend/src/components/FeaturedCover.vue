<script setup>
import { computed, ref, watch } from 'vue'

const props = defineProps({ src: String, eager: Boolean })
const curatedCovers = import.meta.glob('../assets/featured-covers/*.webp', { eager: true, query: '?url', import: 'default' })
const failed = ref(false)
const coverSrc = computed(() => props.src?.startsWith('/featured-covers/')
  ? curatedCovers[`../assets${props.src}`]
  : props.src)
watch(coverSrc, () => { failed.value = false })
</script>

<template>
  <span class="featured-cover">
    <img v-if="coverSrc && !failed" :key="coverSrc" :src="coverSrc" :loading="eager ? 'eager' : 'lazy'"
      decoding="async" alt="" draggable="false" @error="failed = true">
    <span v-else class="cover-placeholder">暂无封面图片</span>
  </span>
</template>

<style scoped>
.featured-cover {
  display: grid;
  grid-template-rows: minmax(0, 1fr);
  width: 100%;
  aspect-ratio: 2.24;
  overflow: hidden;
  background: var(--surface-inset);
}
.featured-cover img { width: 100%; height: 100%; min-height: 0; object-fit: cover; }
.cover-placeholder { place-self: center; padding: 8px; color: var(--muted); font-size: .8125rem; text-align: center; }
</style>
