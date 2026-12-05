<script setup>
import {computed,onBeforeUnmount,ref,watch} from 'vue'
import {useRoute,useRouter} from 'vue-router'
import {api} from '../api'
import {useAuth} from '../store/auth'
import {createReadResource} from '../store/readResource'
import {discoveryQuery,discoveryRoute,discoveryPath,validPage,validRegions} from '../utils/discoveryData'
import {pageList} from '../utils/pagination'
import SpotCard from '../components/SpotCard.vue'
import SpotFavorites from '../components/SpotFavorites.vue'
const kind='spots',route=useRoute(),router=useRouter(),{user}=useAuth()
const keyword=ref(''),city=ref(''),mode=ref('all')
const resource=createReadResource({read:q=>api.get(discoveryPath(q,kind)),validate:(r,q)=>validPage(r,q,kind),initial:{items:[],total:0,page:1},owner:()=>user.value?.id||0})
const recommendations=createReadResource({read:()=>api.get(`/api/spots/${user.value ? 'for-you' : 'for-you-guest'}?page=1`),validate:r=>validPage(r,{page:1},kind),initial:{items:[],total:0,page:1},owner:()=>user.value?.id||0})
const regions=createReadResource({read:()=>api.get('/api/spots/regions'),validate:validRegions,initial:{cities:[],total:0}})
const source=resource.state,items=computed(()=>source.data.items),total=computed(()=>source.data.total),page=computed(()=>source.data.page),pages=computed(()=>Math.max(1,Math.ceil(total.value/12))),pageItems=computed(()=>pageList(page.value,pages.value))
const CITIES=computed(()=>[...new Set(['',...regions.state.data.cities.map(c=>c.city),city.value])])
const applied=computed(()=>source.applied||discoveryQuery({},kind))
watch(()=>[route.query,user.value?.id||0],([query,uid],previous)=>{
  if(previous && uid!==previous[1]){resource.reset();recommendations.reset()}
  const q=discoveryQuery(query,kind);keyword.value=q.keyword;city.value=q.city;mode.value=q.is_free
  resource.load(q)
},{immediate:true,deep:true,flush:'sync'})
watch(()=>user.value?.id||0,()=>recommendations.load(),{immediate:true,flush:'sync'})
regions.load()
onBeforeUnmount(()=>{resource.dispose();recommendations.dispose();regions.dispose()})
async function commit(q){const before=route.fullPath;await router.push({query:discoveryRoute(q,kind)});if(before===route.fullPath)resource.load(q)}
function search(){return commit({page:1,keyword:keyword.value.trim(),city:city.value,is_free:mode.value})}
function goPage(n){if(n<1||n>pages.value||n===page.value)return;return commit({...applied.value,page:n})}
</script>

<template>
  <main class="explore-page">
    <header class="explore-header"><router-link to="/">← 返回行程</router-link><h1>探索地点</h1><p>发现感兴趣的地方，收藏或加入行程。</p></header>
    <SpotFavorites />
    <section class="recommendations" aria-labelledby="recommendations-title">
      <h2 id="recommendations-title">{{ user ? '为你推荐' : '热门地点' }}</h2>
      <p class="section-note">{{ user ? '根据你收藏地点的标签推荐，收藏较少时参考热门地点。' : '根据全站收藏热度推荐，数据较少时按地点顺序补充。' }}</p>
      <p v-if="recommendations.state.loading" role="status">正在加载推荐…</p>
      <p v-if="recommendations.state.error" role="alert">推荐暂时无法加载：{{ recommendations.state.error }} <button @click="recommendations.retry">重试推荐</button></p>
      <p v-if="recommendations.state.loaded && !recommendations.state.loading && !recommendations.state.data.items.length">暂无推荐地点。</p>
      <div v-if="recommendations.state.data.items.length" class="spot-grid recommendation-grid"><SpotCard v-for="s in recommendations.state.data.items.slice(0, 6)" :key="s.id" :spot="s" /></div>
    </section>
    <section class="all-spots" aria-labelledby="all-spots-title">
    <h2 id="all-spots-title">全部地点</h2>
    <div class="filters">
      <input v-model="keyword" aria-label="搜索景点" maxlength="200" class="finput" placeholder="搜索景点名、标签或区域" @keyup.enter="search" />
      <select v-model="city" aria-label="城市筛选" class="fsel" @change="search">
        <option v-for="c in CITIES" :key="c" :value="c">{{ c || '全部城市' }}</option>
      </select>
      <select v-model="mode" aria-label="门票筛选" class="fsel" @change="search">
        <option value="all">门票不限</option>
        <option value="free">免费</option>
        <option value="paid">收费</option>
      </select>
      <button class="btn-search" @click="search">搜索</button>
    </div>
    <p v-if="regions.state.error" class="section-note" role="status">城市列表暂时不可用。<button @click="regions.retry">重试城市列表</button></p>
    <div v-if="source.loaded" class="count">筛选结果：{{ applied.city || '全部城市' }} · {{ applied.is_free === 'all' ? '门票不限' : (applied.is_free === 'free' ? '免费' : '收费') }}<template v-if="applied.keyword"> · {{ applied.keyword }}</template> —— 共 {{ total }} 条</div>

    <p v-if="source.loading" class="loading" role="status">正在更新结果…</p>
    <p v-if="source.error" class="empty list-error" role="alert">暂时无法更新：{{ source.error }} <span v-if="source.loaded">仍显示上次已加载的结果。</span><button :disabled="source.loading" @click="resource.retry">重试本次查询</button></p>
    <p v-if="source.loaded && !source.loading && !source.error && !items.length" class="empty">{{ total && page > pages ? '当前页已超出结果范围，请返回第一页。' : '没有符合条件的内容，试试其他关键词或城市。' }} <button v-if="total && page > pages" @click="goPage(1)">返回第一页</button></p>

    <div v-if="items.length" class="spot-grid">
      <SpotCard v-for="s in items" :key="s.id" :spot="s" />
    </div>

    <nav class="pager" aria-label="景点结果分页" v-if="pages > 1">
      <button class="pg" :disabled="page <= 1" @click="page > 1 && goPage(Math.min(page - 1,pages))">‹ 上一页</button>
      <template v-for="(n, i) in pageItems" :key="`${n}-${i}`">
        <span v-if="n === '...'" class="pg ellipsis">…</span>
        <button v-else class="pg" :class="{ on: n === page }" :aria-current="(n === page) ? 'page' : undefined" @click="goPage(n)">{{ n }}</button>
      </template>
      <button class="pg" :disabled="page >= pages" @click="page < pages && goPage(page + 1)">下一页 ›</button>
    </nav>
    </section>
  </main>
</template>

<style scoped>
.explore-page {
  width: min(100% - clamp(32px, 8vw, 80px), 1160px);
  margin: 0 auto;
  padding-bottom: 48px;
  color: var(--text);
}
.explore-header {
  display: grid;
  justify-items: start;
  gap: 6px;
  padding: 12px 0 16px;
  border-bottom: 1px solid var(--border);
}
.explore-header a { display: inline-flex; align-items: center; min-height: 44px; color: var(--primary); font-weight: 700; }
.explore-header h1 { font-size: clamp(1.75rem, 5vw, 2.25rem); line-height: 1.2; }
.explore-header p, .section-note { color: var(--muted); line-height: 1.6; }
h2 { margin-bottom: 8px; font-size: 1.25rem; }
.recommendations { margin-bottom: 24px; }
.recommendations .section-note { margin-bottom: 12px; }
.all-spots { padding-top: 16px; border-top: 1px solid var(--border); }
.filters {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(100px, auto) minmax(100px, auto) auto;
  gap: 8px;
}
.finput, .fsel, button { min-height: 44px; border: 1px solid var(--border); border-radius: var(--control-radius); font: inherit; }
.finput, .fsel {
  width: 100%;
  min-width: 0;
  padding: 8px 12px;
  border-color: var(--field-border);
  background: var(--surface);
  color: var(--text);
}
.finput::placeholder { color: var(--muted); }
.fsel { padding-inline: 8px; }
button { padding: 7px 12px; background: var(--surface); color: var(--primary); font-weight: 700; }
.btn-search { border-color: var(--primary); background: var(--primary); color: var(--primary-ink); white-space: nowrap; }
.count, .loading { margin: 8px 0 12px; padding: 0; color: var(--muted); overflow-wrap: anywhere; text-align: start; }
.empty, .recommendations p[role="alert"], .recommendations p[role="status"] {
  margin-block: 12px;
  padding: 12px;
  border-radius: var(--radius);
  background: var(--surface-inset);
  color: var(--muted);
  overflow-wrap: anywhere;
  text-align: start;
}
.list-error, .recommendations p[role="alert"] { background: var(--danger-soft); color: var(--danger); }
.empty button, .recommendations button, .section-note button { margin-inline-start: 6px; }
.spot-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; margin-top: 8px; }
.pager { justify-content: flex-start; flex-wrap: wrap; gap: 6px; padding-top: 12px; border-top: 1px solid var(--border); }
.pager .pg {
  min-width: 44px;
  min-height: 44px;
  padding: 6px 10px;
  border-color: var(--border);
  border-radius: var(--control-radius);
  background: var(--surface);
  color: var(--primary);
  font-size: .875rem;
  font-variant-numeric: tabular-nums;
}
.pager .pg.on { border-color: var(--primary); background: var(--primary); color: var(--primary-ink); }
.pager .pg.ellipsis { display: grid; min-width: 0; place-items: center; background: transparent; color: var(--muted); }
button:disabled { opacity: .55; cursor: not-allowed; }
:where(button, a, input, select):focus-visible { outline: 2px solid var(--focus); outline-offset: 2px; }
@media (max-width: 930px) { .spot-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 640px) {
  .filters { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) auto; gap: 6px; }
  .finput { grid-column: 1 / -1; }
  .spot-grid { grid-template-columns: 1fr; gap: 6px; }
}
</style>
