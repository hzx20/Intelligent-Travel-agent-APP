<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import FeaturedCover from './FeaturedCover.vue'
import FeaturedCoverCredit from './FeaturedCoverCredit.vue'

const props = defineProps({
  cards: { type: Array, default: () => [] },
  activeId: { type: String, default: '' },
  expanded: { type: Boolean, default: false },
})
const emit = defineEmits(['update:activeId', 'select', 'view-all'])

const viewport = ref(null)
const step = ref(0)
const offset = ref(0)
const dragging = ref(false)
const index = computed(() => Math.max(0, props.cards.findIndex(card => card.id === props.activeId)))
const atEnd = computed(() => props.cards.length > 0 && index.value === props.cards.length - 1)
const activeCard = computed(() => props.cards[index.value])
let gesture = null
let suppressClick = false
let suppressTimer
let resizeObserver

function measure() {
  const card = viewport.value?.querySelector('.mini-card')
  if (card) step.value = card.getBoundingClientRect().width + 12
}

function goTo(nextIndex) {
  if (!props.cards.length) return
  const bounded = Math.max(0, Math.min(nextIndex, props.cards.length - 1))
  emit('update:activeId', props.cards[bounded].id)
}

function onPointerDown(event) {
  if (gesture || event.isPrimary === false || (event.pointerType === 'mouse' && event.button !== 0)) return
  // A new press is a new interaction, even if it follows a drag immediately.
  suppressClick = false
  clearTimeout(suppressTimer)
  gesture = { id: event.pointerId, x: event.clientX, y: event.clientY, direction: '' }
  window.addEventListener('pointermove', onPointerMove, { passive: false })
  window.addEventListener('pointerup', onPointerUp)
  window.addEventListener('pointercancel', onPointerCancel)
}

function onPointerMove(event) {
  if (!gesture || event.pointerId !== gesture.id) return
  const dx = event.clientX - gesture.x
  const dy = event.clientY - gesture.y
  if (!gesture.direction && Math.max(Math.abs(dx), Math.abs(dy)) > 8) {
    gesture.direction = Math.abs(dx) > Math.abs(dy) ? 'horizontal' : 'vertical'
    if (gesture.direction === 'horizontal') {
      dragging.value = true
      viewport.value?.setPointerCapture(event.pointerId)
    }
  }
  if (gesture.direction !== 'horizontal') return
  event.preventDefault()
  const beyondEnd = (index.value === 0 && dx > 0) || (atEnd.value && dx < 0)
  offset.value = beyondEnd ? dx * 0.2 : dx
}

function removeListeners() {
  window.removeEventListener('pointermove', onPointerMove)
  window.removeEventListener('pointerup', onPointerUp)
  window.removeEventListener('pointercancel', onPointerCancel)
}

function finishGesture(event, cancelled = false) {
  if (!gesture || event.pointerId !== gesture.id) return
  const horizontal = gesture.direction === 'horizontal'
  const dx = event.clientX - gesture.x
  if (horizontal && !cancelled) {
    const threshold = Math.min(70, step.value * 0.22)
    if (Math.abs(dx) >= threshold) goTo(index.value + (dx < 0 ? 1 : -1))
    suppressClick = true
    clearTimeout(suppressTimer)
    suppressTimer = setTimeout(() => { suppressClick = false }, 350)
  }
  dragging.value = false
  offset.value = 0
  gesture = null
  removeListeners()
}
function onPointerUp(event) { finishGesture(event) }
function onPointerCancel(event) { finishGesture(event, true) }
function onClickCapture(event) {
  if (!suppressClick || event.detail === 0) return
  suppressClick = false
  event.preventDefault()
  event.stopPropagation()
}
function onKeydown(event) {
  if (event.key !== 'ArrowRight' && event.key !== 'ArrowLeft') return
  if (event.target.closest('a, .view-all')) return
  event.preventDefault()
  const moveFocus = event.target.classList.contains('mini-card')
  goTo(index.value + (event.key === 'ArrowRight' ? 1 : -1))
  if (moveFocus) nextTick(() => viewport.value?.querySelector('.mini-card[tabindex="0"]')?.focus())
}

watch(() => props.cards, () => requestAnimationFrame(measure), { flush: 'post' })
onMounted(() => {
  measure()
  resizeObserver = new ResizeObserver(measure)
  if (viewport.value) resizeObserver.observe(viewport.value)
})
onBeforeUnmount(() => {
  removeListeners()
  resizeObserver?.disconnect()
  clearTimeout(suppressTimer)
})
</script>

<template>
  <section class="carousel" aria-label="精选推荐" @keydown="onKeydown">
    <div class="carousel-heading">
      <h2>精选行程</h2>
      <button v-if="cards.length" type="button" class="view-all" :aria-expanded="expanded"
        aria-controls="featured-recommendations" @click="emit('view-all')">查看全部 <span aria-hidden="true">↓</span></button>
    </div>
    <div ref="viewport" class="featured-strip" @pointerdown="onPointerDown" @click.capture="onClickCapture">
      <div class="track" :class="{ dragging }" :style="{ transform: `translate3d(${-(index * step) + offset}px, 0, 0)` }">
        <button
          v-for="(card, cardIndex) in cards"
          :key="card.id"
          type="button"
          class="mini-card"
          :tabindex="cardIndex === index ? 0 : -1"
          :aria-hidden="cardIndex !== index"
          :inert="cardIndex !== index"
          :data-featured-id="card.id"
          @click="emit('select', card)"
        >
          <FeaturedCover :src="card.cover_url || card.cover" :eager="cardIndex === index" />
          <span class="card-copy">
            <span v-if="card.recommendation_category" class="category">{{ card.recommendation_category }}</span>
            <b>{{ card.title }}</b>
            <small>{{ card.day_count }} 天 {{ Math.max(0, card.day_count - 1) }} 晚 · {{ card.place_count }} 个地点</small>
            <span class="card-arrow" aria-hidden="true">›</span>
          </span>
        </button>
      </div>
    </div>
    <div class="carousel-footer">
      <span v-if="cards.length > 1" class="position" aria-live="polite">{{ index + 1 }} / {{ cards.length }}</span>
      <FeaturedCoverCredit :credit="activeCard?.cover_credit" />
      <div v-if="cards.length > 1" class="carousel-controls" role="group" aria-label="推荐卡片切换">
        <button type="button" :disabled="index === 0" aria-label="上一张推荐" @click="goTo(index - 1)">‹</button>
        <button type="button" :disabled="atEnd" aria-label="下一张推荐" @click="goTo(index + 1)">›</button>
      </div>
    </div>
  </section>
</template>

<style scoped>
.carousel-heading, .carousel-footer { display: flex; align-items: center; flex-wrap: wrap; gap: 8px 12px; }
.carousel-heading { justify-content: space-between; margin-bottom: 8px; }
.carousel-heading h2 { font-size: 1.25rem; line-height: 1.25; }
.view-all { min-height: 44px; padding-inline: 8px; border: 0; background: transparent; color: var(--primary); font-weight: 650; }
.featured-strip { overflow: hidden; border-radius: var(--radius); touch-action: pan-y pinch-zoom; user-select: none; }
.track { display: flex; gap: 12px; transition: transform 180ms ease-out; }
.track.dragging { transition: none; }
.mini-card {
  flex: 0 0 100%;
  min-width: 0;
  border: 1px solid var(--border);
  border-radius: var(--radius);
  overflow: hidden;
  background: var(--surface);
  text-align: left;
  display: flex;
  flex-direction: column;
  transition: border-color 150ms, background-color 150ms;
}
.mini-card:hover { border-color: var(--primary); }
.mini-card:active { background: var(--primary-soft); }
.mini-card:focus-visible { outline-offset: -4px; }
.card-copy {
  position: relative;
  flex: 1;
  display: grid;
  width: 100%;
  gap: 4px;
  border-inline-start: 3px solid var(--primary);
  padding: 12px 36px 14px 13px;
  overflow-wrap: anywhere;
}
.category { color: var(--primary); font-size: .8125rem; font-weight: 650; }
.mini-card b { font-size: 1.125rem; line-height: 1.35; }
.mini-card small, .position { color: var(--muted); font-variant-numeric: tabular-nums; font-size: .875rem; }
.card-arrow { position: absolute; inset-inline-end: 15px; bottom: 12px; color: var(--primary); font-size: 1.375rem; line-height: 1; }
.carousel-footer { min-height: 44px; margin-top: 8px; }
.carousel-footer .cover-credit { flex: 1 1 120px; }
.carousel-controls { display: flex; gap: 4px; margin-inline-start: auto; }
.carousel-controls button {
  min-width: 44px;
  min-height: 44px;
  border: 1px solid var(--border);
  border-radius: var(--control-radius);
  background: var(--surface);
  font-size: 1.375rem;
  line-height: 1;
}
.carousel-controls button:hover:not(:disabled) { background: var(--primary-soft); }
.carousel-controls button:disabled { color: var(--muted); background: var(--surface-inset); opacity: .66; }
</style>
