<script setup>
import { ref } from 'vue'

defineProps({ spot: { type: Object, required: true } })
const failedImage = ref('')
</script>

<template>
  <router-link :to="`/spots/${spot.id}`" class="gcard">
    <div class="spot-art" aria-hidden="true">
      <img v-if="spot.image_url && failedImage !== spot.image_url" :src="spot.image_url" alt="" loading="lazy" @error="failedImage = spot.image_url" />
      <span v-else class="spot-initial">{{ spot.name.slice(0, 1) }}</span>
    </div>
    <div class="gi">
      <b>{{ spot.name }}</b>
      <small>{{ spot.city }} · {{ spot.district || '未知区域' }}</small>
      <div class="row">
        <span v-if="spot.is_free" class="badge-free">免费</span>
        <span v-else-if="spot.price" class="badge-price">¥{{ spot.price }} 起</span>
        <span v-else-if="spot.fee_status === 'paid'" class="badge-price">收费 · 票价待确认</span>
        <!-- 票价未采集到：不能用绿色"免费"样式冒充（会让人误以为不要钱），
             也不该承诺"详情页看票价"——详情页同样没有这个数。 -->
        <span v-else class="badge-unknown">票价以景区为准</span>
        <span class="spot-tag">{{ spot.tags ? spot.tags.split(',')[0] : '景点' }}</span>
      </div>
    </div>
    <span class="spot-arrow" aria-hidden="true">›</span>
  </router-link>
</template>

<style scoped>
.gcard {
  display: grid;
  grid-template-columns: 48px minmax(0, 1fr) 12px;
  align-items: center;
  min-height: 76px;
  gap: 10px;
  padding: 9px;
  border: 1px solid var(--border);
  border-radius: var(--radius);
  background: var(--surface);
  color: var(--text);
  overflow: visible;
  transition: background-color 140ms ease, border-color 140ms ease;
}
.gcard:hover { transform: none; box-shadow: none; border-color: var(--primary); background: var(--surface-inset); }
.gcard:focus-visible { outline: 2px solid var(--focus); outline-offset: 2px; }
.spot-art {
  position: relative;
  display: grid;
  place-items: center;
  width: 48px;
  height: 48px;
  border-radius: 8px;
  background-color: var(--primary-soft);
  background-image: repeating-radial-gradient(ellipse at 108% 115%, transparent 0 6px, var(--border) 7px 8px, transparent 9px 13px);
  color: var(--primary);
  overflow: hidden;
}
.spot-art img { width: 100%; height: 100%; object-fit: cover; }
.spot-initial { font-size: 1.125rem; font-weight: 700; }
.gcard .gi { min-width: 0; padding: 0; line-height: 1.4; }
.gcard .gi b { margin: 0; font-size: 1rem; overflow-wrap: anywhere; }
.gcard .gi small { color: var(--muted); font-size: .8125rem; text-overflow: clip; white-space: normal; overflow-wrap: anywhere; }
.gcard .row { justify-content: flex-start; flex-wrap: wrap; gap: 4px 7px; margin-top: 4px; }
.badge-free, .badge-price, .badge-unknown {
  padding: 1px 5px;
  border: 1px solid var(--border);
  border-radius: 4px;
  background: var(--surface-inset);
  color: var(--muted);
  font-size: .75rem;
  white-space: normal;
}
.badge-free { background: var(--primary-soft); color: var(--primary); }
.spot-tag { color: var(--muted); font-size: .75rem; overflow-wrap: anywhere; }
.spot-arrow { color: var(--primary); font-size: 1.25rem; line-height: 1; }
@media (prefers-reduced-motion: reduce) { .gcard { transition: none; } }
</style>
