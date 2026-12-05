<script setup>
/** 保留已有公开攻略链接，仅展示内容与关联地点。 */
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '../api'
import { useAuth } from '../store/auth'

const route = useRoute()
const guide = ref(null)
const error = ref('')
const gi = ref(0) // 当前画廊图片下标
const failedImages = ref(new Set())
const { user } = useAuth()
let generation = 0
onBeforeUnmount(() => { generation++ })

const images = computed(() => {
  if (!guide.value) return []
  if (guide.value.images?.length) return guide.value.images
  return guide.value.cover_image ? [guide.value.cover_image] : []
})
const paragraphs = computed(() =>
  (guide.value?.content || '').split(/\n+/).map(s => s.trim()).filter(Boolean)
)

function gshow(i) {
  if (!images.value.length) return
  const n = images.value.length
  gi.value = (i + n) % n
}

async function load() {
  const run = ++generation, id = route.params.id, uid = user.value?.id
  guide.value = null; error.value = ''
  failedImages.value.clear()
  try {
    const data = await api.get(`/api/guides/${id}`)
    if (run !== generation || id !== route.params.id || uid !== user.value?.id) return
    if (data?.is_draft === true) throw new Error('这篇攻略未公开，无法查看。')
    if (data?.id !== Number(id) || typeof data.title !== 'string' || typeof data.content !== 'string' || typeof data.created_at !== 'string' || data.is_draft !== false || !Array.isArray(data.spots) || !Array.isArray(data.images)) {
      throw new Error('无法确认这篇攻略的内容，请重新加载后再试。')
    }
    guide.value = data
    gi.value = 0
  } catch (e) {
    if (run === generation) error.value = e.message
  }
}

watch(() => [route.params.id,user.value?.id], load, {immediate:true,flush:'sync'})
</script>

<template>
  <main class="guide-page">
    <p v-if="error" class="empty" role="alert">{{ error }} <button @click="load">重新加载攻略</button> <router-link to="/">返回首页</router-link></p>
    <p v-else-if="!guide" class="loading" role="status">加载中…</p>
    <template v-else>
      <header class="crumb"><router-link to="/">首页</router-link><span>旅游攻略</span></header>

      <article class="arti">
        <h1>{{ guide.title }}</h1>
        <div class="by">
          {{ guide.author }} · 发布于 {{ guide.created_at.slice(0, 10) }}
          · 浏览 {{ guide.views }} · 关联景点 {{ guide.spots.length }} 个
        </div>

        <!-- 区块一：图片画廊（与正文完全分离） -->
        <div class="gallery">
          <h2 class="glabel">图片画廊 <small>共 {{ images.length }} 图</small></h2>
          <div v-if="images.length" class="gwrap">
            <img v-if="!failedImages.has(images[gi])" class="gmain" :key="images[gi]" :src="images[gi]" :alt="`图 ${gi + 1}`" @error="failedImages.add($event.currentTarget.getAttribute('src'))" />
            <div v-else class="gmain ph" role="status">第 {{ gi + 1 }} 张图片暂不可用</div>
            <button class="gbtn l" type="button" aria-label="上一张攻略图片" @click="gshow(gi - 1)">‹</button>
            <button class="gbtn r" type="button" aria-label="下一张攻略图片" @click="gshow(gi + 1)">›</button>
          </div>
          <div v-else class="gwrap">
            <div class="gmain ph">暂无图片</div>
          </div>
          <div v-if="images.length > 1" class="gthumbs">
            <button
              v-for="(u, i) in images" :key="i"
              type="button" class="thumb-button" :aria-label="`查看攻略图片 ${i + 1}`" :aria-pressed="i === gi"
              @click="gshow(i)"
            >
              <img v-if="!failedImages.has(u)" class="gt" :src="u" :alt="`缩略图 ${i + 1}`" @error="failedImages.add(u)" />
              <span v-else class="gt gt-unavailable" aria-hidden="true">{{ i + 1 }}</span>
            </button>
          </div>
        </div>

        <!-- 区块二：正文（纯文字） -->
        <div class="articletext">
          <h2 class="glabel">正文</h2>
          <p v-for="(p, i) in paragraphs" :key="i">{{ p }}</p>
        </div>

        <h2 v-if="guide.spots.length" class="glabel related-title">
          关联景点 <small>点击直达详情页</small>
        </h2>
        <div v-if="guide.spots.length" class="linkspot">
          <router-link
            v-for="s in guide.spots" :key="s.id" class="lspot"
            :to="`/spots/${s.id}`"
          >📍 {{ s.name }}</router-link>
        </div>

      </article>
    </template>
  </main>
</template>

<style scoped>
.guide-page {
  width: min(100% - clamp(32px, 8vw, 80px), 840px);
  margin: 0 auto;
  padding-bottom: 48px;
  color: var(--text);
}
.crumb {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  min-height: 56px;
  margin-bottom: 16px;
  border-bottom: 1px solid var(--border);
  color: var(--muted);
  font-size: .9375rem;
}
.crumb a, .empty a { display: inline-flex; align-items: center; min-height: 44px; color: var(--primary); font-weight: 700; }
.arti {
  padding: clamp(12px, 4vw, 28px);
  border: 1px solid var(--border);
  border-radius: var(--radius);
  background: var(--surface);
}
.arti h1 { margin-bottom: 6px; font-size: clamp(1.5rem, 5vw, 2.25rem); line-height: 1.25; overflow-wrap: anywhere; }
.by { margin-bottom: 16px; color: var(--muted); font-size: .875rem; line-height: 1.6; font-variant-numeric: tabular-nums; }
.glabel { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 10px; margin-bottom: 8px; font-size: 1rem; }
.glabel small { color: var(--muted); font-size: .8125rem; font-weight: 400; font-variant-numeric: tabular-nums; }
.gwrap { position: relative; border: 1px solid var(--border); border-radius: var(--radius); background: var(--surface-inset); overflow: hidden; }
.gmain { display: block; width: 100%; height: clamp(156px, 42vw, 360px); object-fit: contain; }
.gmain.ph {
  display: grid;
  place-items: center;
  padding: 16px;
  background: repeating-radial-gradient(ellipse at 103% 112%, var(--primary-soft) 0 18px, var(--border) 19px, var(--primary-soft) 20px 34px);
  color: var(--muted);
}
.gbtn, .empty button {
  min-width: 44px;
  min-height: 44px;
  border: 1px solid var(--border);
  border-radius: var(--control-radius);
  background: var(--surface);
  color: var(--primary);
  font: inherit;
  font-weight: 700;
}
.gbtn { position: absolute; top: 50%; transform: translateY(-50%); font-size: 1.375rem; line-height: 1; }
.gbtn.l { left: 8px; }
.gbtn.r { right: 8px; }
.gthumbs { display: flex; gap: 6px; margin-top: 5px; padding: 4px; overflow-x: auto; }
.thumb-button {
  flex: none;
  min-width: 50px;
  min-height: 44px;
  padding: 2px;
  border: 2px solid transparent;
  border-radius: var(--control-radius);
  background: var(--surface-inset);
  color: var(--muted);
}
.thumb-button[aria-pressed="true"] { border-color: var(--primary); color: var(--primary); }
.gt { display: block; width: 44px; height: 36px; border-radius: 5px; object-fit: cover; }
.gt-unavailable { display: grid; place-items: center; font-variant-numeric: tabular-nums; }
.articletext, .related-title { margin-top: 20px; padding-top: 14px; border-top: 1px solid var(--border); }
.articletext p { margin-bottom: 10px; font-size: 1rem; line-height: 1.75; overflow-wrap: anywhere; }
.linkspot { display: grid; }
.lspot { display: flex; align-items: center; min-height: 44px; border-top: 1px solid var(--border); color: var(--primary); font-weight: 700; overflow-wrap: anywhere; }
.empty, .loading { margin-top: 16px; padding: 12px; border-radius: var(--radius); background: var(--surface-inset); text-align: start; }
.empty { color: var(--danger); }
.empty button { padding: 8px 12px; }
:where(a, button):focus-visible { outline: 2px solid var(--focus); outline-offset: 2px; }
@media (hover: hover) {
  a:hover { text-decoration: underline; }
  button:hover { background: var(--primary-soft); }
}
</style>
