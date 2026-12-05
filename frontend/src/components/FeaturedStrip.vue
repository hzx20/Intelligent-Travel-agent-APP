<script setup>
import { onBeforeUnmount, ref } from 'vue'
import FeaturedCover from './FeaturedCover.vue'
import FeaturedCoverCredit from './FeaturedCoverCredit.vue'

defineProps({
  cards: { type: Array, default: () => [] },
  expanded: { type: Boolean, default: false },
})
const emit = defineEmits(['select', 'view-all'])

const viewport = ref(null)
const items = ref(null)
const viewAll = ref(null)
const dragging = ref(false)
const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)')
const sampleWindow = 90
const coastTime = 180
let gesture = null
let suppressClick = false
let frame = 0
let edgeStretch = 0

function setEdgeStretch(amount) {
  if (edgeStretch === amount) return
  edgeStretch = amount
  items.value.style.transformOrigin = amount < 0 ? 'left' : 'right'
  items.value.style.transform = amount ? `scaleX(${1 + Math.abs(amount)})` : ''
}

function stopMotion() {
  cancelAnimationFrame(frame)
  frame = 0
  setEdgeStretch(0)
}

function coast(position, limit, velocity) {
  if (reducedMotion.matches) {
    stopMotion()
    return
  }

  let lastTime = performance.now()
  function advance(now) {
    const elapsed = Math.max(0, now - lastTime)
    lastTime = now
    if (Math.abs(velocity) > 0.025) {
      const decay = Math.exp(-elapsed / coastTime)
      const next = position + velocity * coastTime * (1 - decay)
      position = Math.min(limit, Math.max(0, next))
      viewport.value.scrollLeft = position
      if (next !== position) {
        setEdgeStretch(Math.sign(next - position) * Math.min(0.035, Math.abs(velocity) * 0.012))
        velocity = 0
      } else {
        velocity *= decay
      }
    } else {
      setEdgeStretch(edgeStretch * Math.exp(-elapsed / 45))
    }

    if (Math.abs(velocity) > 0.025 || Math.abs(edgeStretch) > 0.0005) {
      frame = requestAnimationFrame(advance)
    } else {
      stopMotion()
    }
  }
  if (Math.abs(velocity) > 0.025 || edgeStretch) frame = requestAnimationFrame(advance)
}

function recordPosition(event) {
  const { clientX: x, timeStamp: time } = event
  const samples = gesture.samples
  samples.push({ x, time })
  while (samples.length > 1 && time - samples[0].time > sampleWindow) samples.shift()
}

function onPointerDown(event) {
  if (gesture || !event.isPrimary || event.button !== 0) return
  // Focusing a partly visible card on mousedown would scroll it away from the pointer.
  if (event.pointerType === 'mouse') event.preventDefault()
  stopMotion()
  suppressClick = false
  gesture = {
    id: event.pointerId,
    x: event.clientX,
    y: event.clientY,
    start: viewport.value.scrollLeft,
    limit: viewport.value.scrollWidth - viewport.value.clientWidth,
    samples: [],
  }
  recordPosition(event)
  window.addEventListener('pointermove', onPointerMove)
  window.addEventListener('pointerup', onPointerUp)
  window.addEventListener('pointercancel', onPointerCancel)
  window.addEventListener('blur', cancelGesture)
}

function onPointerMove(event) {
  if (event.pointerId !== gesture?.id) return
  const dx = event.clientX - gesture.x
  if (!dragging.value) {
    const dy = event.clientY - gesture.y
    if (Math.max(Math.abs(dx), Math.abs(dy)) < 4) return
    suppressClick = true
    if (Math.abs(dx) < Math.abs(dy)) return
    dragging.value = true
    viewport.value.setPointerCapture(event.pointerId)
  }

  const position = gesture.start - dx
  const bounded = Math.min(gesture.limit, Math.max(0, position))
  viewport.value.scrollLeft = bounded
  const excess = position - bounded
  // Stretch against the fixed edge while the scroll position stays within bounds.
  setEdgeStretch(reducedMotion.matches ? 0 : 0.055 * excess / (Math.abs(excess) + 100))
  recordPosition(event)
}

function clearGesture() {
  gesture = null
  dragging.value = false
  window.removeEventListener('pointermove', onPointerMove)
  window.removeEventListener('pointerup', onPointerUp)
  window.removeEventListener('pointercancel', onPointerCancel)
  window.removeEventListener('blur', cancelGesture)
}

function onPointerUp(event) {
  if (event.pointerId !== gesture?.id) return
  if (dragging.value) {
    recordPosition(event)
    const first = gesture.samples[0]
    const elapsed = event.timeStamp - first.time
    const speed = (first.x - event.clientX) / Math.max(elapsed, 1)
    const velocity = elapsed ? Math.min(6, Math.max(-6, speed)) : 0
    coast(viewport.value.scrollLeft, gesture.limit, edgeStretch ? 0 : velocity)
  }
  clearGesture()
}

function onPointerCancel(event) {
  if (event.pointerId === gesture?.id) cancelGesture()
}

function onTouchMove(event) {
  // Keep the browser's touch scrolling recognizer from consuming the next tap.
  if (dragging.value && event.touches.length === 1 && event.cancelable) event.preventDefault()
}

function cancelGesture() {
  clearGesture()
  stopMotion()
}

function onClickCapture(event) {
  if (suppressClick && event.detail > 0) {
    event.preventDefault()
    event.stopPropagation()
  }
}

function getScrollLeft() { return viewport.value?.scrollLeft ?? 0 }
function restorePosition(left, cardId) {
  viewport.value.scrollLeft = left
  if (cardId) {
    const cards = viewport.value.querySelectorAll('[data-featured-id]')
    Array.from(cards).find(card => card.dataset.featuredId === cardId)?.focus({ preventScroll: true })
  }
}
function focusViewAll() { viewAll.value?.focus() }

defineExpose({ getScrollLeft, restorePosition, focusViewAll })
onBeforeUnmount(() => {
  clearGesture()
  stopMotion()
})
</script>

<template>
  <section class="featured-strip" aria-label="精选推荐">
    <h2>精选行程</h2>
    <div ref="viewport" class="featured-strip__viewport" :class="{ dragging }"
      @pointerdown="onPointerDown" @lostpointercapture.self="onPointerCancel"
      @touchmove="onTouchMove" @click.capture="onClickCapture" @focusin="stopMotion" @dragstart.prevent>
      <div class="featured-strip__bounds">
        <ul ref="items" class="featured-strip__items" role="list">
          <li v-for="(card, index) in cards" :key="card.id" class="featured-strip__item">
            <button type="button" class="mini-card" :data-featured-id="card.id" @click="emit('select', card)">
              <FeaturedCover :src="card.cover_url || card.cover" :eager="index < 2" />
              <span class="card-copy">
                <span v-if="card.recommendation_category" class="category">{{ card.recommendation_category }}</span>
                <b>{{ card.title }}</b>
                <small>{{ card.day_count }} 天 {{ Math.max(0, card.day_count - 1) }} 晚 · {{ card.place_count }} 个地点</small>
                <span class="card-arrow" aria-hidden="true">›</span>
              </span>
            </button>
            <FeaturedCoverCredit :credit="card.cover_credit" />
          </li>
          <li class="featured-strip__end">
            <button ref="viewAll" type="button" class="view-all" :aria-expanded="expanded"
              aria-controls="featured-recommendations" @click="emit('view-all')">查看全部</button>
          </li>
        </ul>
      </div>
    </div>
  </section>
</template>

<style scoped>
.featured-strip h2 { margin-block-end: 8px; font-size: 1.25rem; line-height: 1.25; }
.featured-strip__viewport {
  margin-inline: calc(-1 * var(--gutter));
  overflow: hidden;
  scrollbar-width: none;
  overscroll-behavior: none;
  touch-action: none;
  touch-action: pinch-zoom;
  user-select: none;
  container-type: inline-size;
}
.featured-strip__viewport.dragging, .featured-strip__viewport.dragging :is(button, a) { cursor: grabbing; }
.featured-strip__bounds { inline-size: max-content; overflow: clip; }
.featured-strip__items {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  grid-template-rows: auto auto;
  gap: 6px 14px;
  padding: 2px var(--gutter) 5px;
  list-style: none;
}
.featured-strip__item {
  inline-size: min(52vw, 426px);
  inline-size: 52cqw;
  display: grid;
  grid-row: span 2;
  grid-template-rows: subgrid;
}
.featured-strip__item .cover-credit { padding-inline: 6px; }
.featured-strip__end { display: grid; place-items: center; }
.view-all { min-height: 44px; padding-inline: 8px; border: 0; background: transparent; color: var(--primary); font-weight: 650; }
.view-all:focus-visible { outline-offset: -3px; }
.mini-card {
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
.mini-card small { color: var(--muted); font-variant-numeric: tabular-nums; font-size: .875rem; }
.card-arrow { position: absolute; inset-inline-end: 15px; bottom: 12px; color: var(--primary); font-size: 1.375rem; line-height: 1; }
</style>
