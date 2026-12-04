<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'

const props = defineProps({
  cards: { type: Array, default: () => [] },
  activeId: { type: String, default: '' },
  expanded: { type: Boolean, default: false },
})
const emit = defineEmits(['update:activeId', 'select', 'view-all'])

const viewport = ref(null)
const firstCard = ref(null)
const step = ref(0)
const offset = ref(0)
const dragging = ref(false)
const index = computed(() => Math.max(0, props.cards.findIndex(card => card.id === props.activeId)))
const atEnd = computed(() => props.cards.length > 0 && index.value === props.cards.length - 1)
let gesture = null
let suppressClick = false
let suppressTimer
let resizeObserver

function measure() {
  const card = firstCard.value?.[0] || firstCard.value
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
  if (event.target.closest('.view-all')) return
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
  if (!suppressClick) return
  suppressClick = false
  event.preventDefault()
  event.stopPropagation()
}
function onKeydown(event) {
  if (event.key !== 'ArrowRight' && event.key !== 'ArrowLeft') return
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
    <div ref="viewport" class="featured-strip" @pointerdown="onPointerDown" @click.capture="onClickCapture">
      <div class="track" :class="{ dragging }" :style="{ transform: `translate3d(${-(index * step) + offset}px, 0, 0)` }">
        <button
          v-for="(card, cardIndex) in cards"
          :key="card.id"
          :ref="cardIndex === 0 ? 'firstCard' : undefined"
          class="mini-card"
          :tabindex="cardIndex === index ? 0 : -1"
          :aria-hidden="cardIndex !== index"
          :data-featured-id="card.id"
          @click="emit('select', card)"
        >
          <b>{{ card.title }}</b>
          <img v-if="card.cover_url || card.cover" :src="card.cover_url || card.cover" alt="" draggable="false">
          <span v-else class="cover-placeholder" aria-hidden="true">✦</span>
          <small>{{ card.day_count }} 天 · {{ card.place_count }} 个地点</small>
        </button>
        <button v-if="cards.length" class="view-all" :tabindex="atEnd ? 0 : -1" :aria-hidden="!atEnd" :aria-expanded="expanded" aria-controls="featured-recommendations" @click="emit('view-all')">查看<br>全部</button>
      </div>
    </div>
    <div v-if="cards.length > 1" class="carousel-controls" aria-label="推荐卡片切换">
      <button type="button" :disabled="index === 0" aria-label="上一张推荐" @click="goTo(index - 1)">‹</button>
      <span aria-live="polite">{{ index + 1 }} / {{ cards.length }}</span>
      <button type="button" :disabled="atEnd" aria-label="下一张推荐" @click="goTo(index + 1)">›</button>
    </div>
  </section>
</template>

<style scoped>
.featured-strip { overflow: hidden; touch-action: pan-y pinch-zoom; user-select: none; cursor: grab; }
.track { display: flex; align-items: center; gap: 12px; transition: transform 260ms ease; will-change: transform; }
.track.dragging { transition: none; cursor: grabbing; }
.mini-card { flex: 0 0 min(235px, calc(100% - 72px)); box-sizing: border-box; min-width: 0; min-height: 240px; border: 0; border-radius: 24px; background: #f6f6f6; text-align: left; padding: 22px; display: flex; flex-direction: column; align-items: flex-start; gap: 15px; }
.mini-card b { font-size: 18px; line-height: 1.4; min-height: 50px; }
.mini-card img, .cover-placeholder { width: 100px; height: 76px; object-fit: cover; border-radius: 14px; }
.cover-placeholder { display: grid; place-items: center; background: #dcebf5; color: #81b0c7; font-size: 38px; }
.mini-card small { color: #777; font-weight: 650; font-size: 13px; }
.view-all { flex: 0 0 60px; width: 60px; height: 60px; border: 1px solid #e4e4e4; border-radius: 50%; background: white; color: #555; line-height: 1.2; font-weight: 650; }
.carousel-controls { display: flex; align-items: center; justify-content: center; gap: 12px; color: #777; font-size: 13px; margin-top: 8px; }
.carousel-controls button { border: 0; background: transparent; padding: 2px 10px; font-size: 24px; line-height: 1; }
.carousel-controls button:disabled { color: #bbb; }
@media (prefers-reduced-motion: reduce) { .track { transition: none; } }
</style>
