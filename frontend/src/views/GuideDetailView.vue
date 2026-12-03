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
  <div class="wrap">
    <p v-if="error" class="empty" role="alert">{{ error }} <button @click="load">重新加载攻略</button> <router-link to="/">返回首页</router-link></p>
    <p v-else-if="!guide" class="loading">加载中…</p>
    <template v-else>
      <div class="crumb"><router-link to="/">首页</router-link> / 旅游攻略 / <b>{{ guide.title }}</b></div>

      <div class="arti">
        <h2>
          {{ guide.title }}
        </h2>
        <div class="by">
          {{ guide.author }} · 发布于 {{ guide.created_at.slice(0, 10) }}
          · 👁 {{ guide.views }} · 关联景点 {{ guide.spots.length }} 个
        </div>

        <!-- 区块一：图片画廊（与正文完全分离） -->
        <div class="gallery">
          <div class="glabel">🖼️ 图片画廊 · 共 {{ images.length }} 图</div>
          <div v-if="images.length" class="gwrap">
            <img class="gmain" :src="images[gi]" :alt="`图 ${gi + 1}`" />
            <button class="gbtn l" type="button" aria-label="上一张攻略图片" @click="gshow(gi - 1)">‹</button>
            <button class="gbtn r" type="button" aria-label="下一张攻略图片" @click="gshow(gi + 1)">›</button>
          </div>
          <div v-else class="gwrap">
            <div class="gmain ph">暂无图片 · 图占位</div>
          </div>
          <div v-if="images.length > 1" class="gthumbs">
            <button
              v-for="(u, i) in images" :key="i"
              type="button" class="thumb-button" :aria-label="`查看攻略图片 ${i + 1}`" :aria-pressed="i === gi"
              @click="gshow(i)"
            ><img class="gt" :class="{ on: i === gi }" :src="u" :alt="`缩略图 ${i + 1}`" /></button>
          </div>
        </div>

        <!-- 区块二：正文（纯文字） -->
        <div class="articletext">
          <div class="glabel">📝 正文</div>
          <p v-for="(p, i) in paragraphs" :key="i">{{ p }}</p>
        </div>

        <div v-if="guide.spots.length" class="sec">
          关联景点 <small>点击直达详情页</small>
        </div>
        <div v-if="guide.spots.length" class="linkspot">
          <router-link
            v-for="s in guide.spots" :key="s.id" class="lspot"
            :to="`/spots/${s.id}`"
          >📍 {{ s.name }}</router-link>
        </div>

      </div>
    </template>
  </div>
</template>

<style scoped>
.thumb-button{flex-shrink:0;border:0;padding:0;background:none;border-radius:8px;cursor:pointer}.thumb-button .gt{display:block}.empty button{min-height:44px;padding:8px 12px;border:1px solid var(--green-border);border-radius:8px;background:white;color:var(--green)}
.crumb { font-size: 12.5px; color: var(--text-sub); margin-bottom: 10px; }
.crumb a { color: var(--green); }
.crumb b { color: var(--text); }
.arti {
  background: var(--card); border: 1px solid var(--line);
  border-radius: var(--radius); padding: 20px 22px 24px;
}
.arti h2 { font-size: 20px; line-height: 1.45; margin-bottom: 8px; }
.by { font-size: 12.5px; color: var(--text-sub); margin-bottom: 16px; }

.glabel { font-size: 13px; font-weight: 600; color: #555; margin-bottom: 8px; }
.gwrap { position: relative; border-radius: 10px; overflow: hidden; background: #dfe8e2; }
.gmain { width: 100%; height: 360px; object-fit: cover; display: block; }
.gmain.ph {
  height: 200px; display: flex; align-items: center; justify-content: center;
  color: #8aa39a; font-size: 13px;
}
.gbtn {
  position: absolute; top: 50%; transform: translateY(-50%);
  width: 44px; height: 44px; border:0;border-radius: 50%;cursor:pointer;
  background: rgba(0,0,0,.35); color: #fff; font-size: 22px;
  display: flex; align-items: center; justify-content: center; user-select: none;
}
.gbtn:hover { background: rgba(0,0,0,.55); }
.gbtn.l { left: 10px; }
.gbtn.r { right: 10px; }
.gthumbs { display: flex; gap: 8px; margin-top: 8px; overflow-x: auto; padding-bottom: 4px; }
.gt {
  width: 84px; height: 58px; object-fit: cover; border-radius: 8px;
  cursor: pointer; opacity: .65; border: 2px solid transparent; flex-shrink: 0;
}
.gt.on { opacity: 1; border-color: var(--green); }

.articletext { margin-top: 22px; }
.articletext p { font-size: 14px; line-height: 1.9; color: #3a3a3a; margin-bottom: 12px; }

.linkspot { display: flex; flex-wrap: wrap; gap: 8px; }
.lspot {
  font-size: 12.5px; padding: 5px 12px; border-radius: 20px;
  background: var(--green-soft); border: 1px solid var(--green-border);
  color: var(--green); cursor: pointer;
}
.lspot:hover { background: #dcefe6; }

@media (max-width: 640px) {
  .arti { padding: 16px 14px 20px; }
  .arti h2 { font-size: 17px; }
  .gmain { height: 210px; }
}
</style>
