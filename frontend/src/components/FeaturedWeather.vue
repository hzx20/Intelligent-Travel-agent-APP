<script setup>
import { computed, ref, watch } from 'vue'
import { api } from '../api'
import WeatherAttribution from './WeatherAttribution.vue'

const props = defineProps({
  trip: { type: Object, required: true },
  personal: { type: Boolean, default: false },
  placeProfiles: { type: Object, default: () => ({}) },
})
const cities = computed(() => {
  if (!props.personal) return props.trip.weather_cities || []
  // Only use explicitly associated weather cities; a POI name itself is not a city.
  const alongRoute = (props.trip.days || []).flatMap(day => day.items || [])
    .map(item => item.weather_city || props.placeProfiles[item.name]?.weather_city)
    .filter(city => typeof city === 'string' && city.trim())
    .map(city => city.trim())
  if (alongRoute.length) return [...new Set(alongRoute)]
  const destination = (props.trip.destination || '').trim()
  return [...new Set(destination.split(/[、，,\/／→]/).map(city => city.trim()).filter(Boolean))]
})
const city = ref('')
const report = ref(null)
const loading = ref(false)
const retry = ref(0)

watch(() => [props.trip.id, cities.value], ([id], previous) => {
  if (!previous || id !== previous[0] || !cities.value.includes(city.value)) city.value = cities.value[0] || ''
}, { immediate: true })

watch(() => [props.trip.id, city.value, retry.value, props.personal], async ([id, selected], _, onCleanup) => {
  let active = true
  onCleanup(() => { active = false })
  report.value = null
  loading.value = Boolean(id && selected)
  if (!loading.value) return
  try {
    const path = props.personal
      ? '/api/destinations/weather?city=' + encodeURIComponent(selected)
      : '/api/featured-trips/' + encodeURIComponent(id) + '/weather?city=' + encodeURIComponent(selected)
    const result = await api.get(path, { timeout: 27000 })
    if (active && result.city === selected) report.value = result
  } catch {
    // This card can be retried independently from the itinerary.
  } finally {
    if (active) loading.value = false
  }
}, { immediate: true })

const days = computed(() => {
  if (!report.value?.ok || !report.value.today) return []
  const first = Date.parse(report.value.today + 'T00:00:00Z')
  return ['今天', '明天', '后天'].map((label, index) => {
    const date = new Date(first + index * 86400000).toISOString().slice(0, 10)
    return { label, date, cast: report.value.casts.find(cast => cast.date === date) }
  })
})

function conditions(cast) {
  return cast.night && cast.night !== cast.day ? cast.day + '转' + cast.night : cast.day
}
</script>

<template>
  <section v-if="personal || cities.length" class="featured-weather" aria-label="近三天天气">
    <header>
      <h2>近三天天气</h2>
      <select v-if="cities.length > 1" v-model="city" aria-label="选择天气预报城市">
        <option v-for="name in cities" :key="name" :value="name">{{ name }}</option>
      </select>
      <span v-else class="city">{{ personal && report?.place_name || city }}</span>
    </header>
    <p v-if="!city" role="status">该行程没有目的地，暂时无法显示天气预报。</p>
    <p v-else-if="loading" role="status">正在获取{{ city }}天气…</p>
    <template v-else-if="days.length">
      <ul>
        <li v-for="day in days" :key="day.date">
          <span>{{ day.label }} <time :datetime="day.date">{{ day.date.slice(5).replace('-', '/') }}</time></span>
          <template v-if="day.cast">
            <strong>{{ conditions(day.cast) }}</strong>
            <span>{{ day.cast.temp_low }}～{{ day.cast.temp_high }}℃</span>
          </template>
          <span v-else>暂无预报</span>
        </li>
      </ul>
      <WeatherAttribution v-if="report.attributions?.length" :attributions="report.attributions" />
      <small v-else>数据来源：{{ report.source }}</small>
    </template>
    <p v-else role="status">{{ city }}天气暂不可用 <button type="button" @click="retry++">重试</button></p>
  </section>
</template>

<style scoped>
.featured-weather { margin: 14px 0; padding: 14px 16px; border: 1px solid #dce7ea; border-radius: 16px; background: #f2f8fa; color: #263e47; }
header { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
h2 { margin: 0; font-size: 16px; }
select, button { min-height: 44px; font: inherit; color: inherit; cursor: pointer; }
select { max-width: 55%; padding: 0 8px; border: 1px solid #acbfc5; border-radius: 10px; background: white; }
.city, p, li { font-size: 14px; }
ul { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); list-style: none; gap: 8px; padding: 0; margin: 14px 0; }
li { display: grid; align-content: start; gap: 4px; line-height: 1.45; }
time, small { font-size: 12px; color: #475e68; }
p { margin: 6px 0 0; }
button { padding: 0 10px; background: transparent; border: 0; text-decoration: underline; }
.featured-weather{border-color:var(--border,#d9dfec);border-radius:var(--radius,12px);background:var(--surface-inset,#f6f7fc);color:var(--text,#19263d)}
select{border-color:var(--border,#d9dfec);border-radius:var(--control-radius,10px);background:var(--surface,#fff);color:var(--text,#19263d)}
time,small{color:var(--muted,#4e5d75)}button{color:var(--primary,#4938b1)}
:is(button,select):focus-visible{outline:3px solid var(--focus,#4938b1);outline-offset:2px}
</style>
