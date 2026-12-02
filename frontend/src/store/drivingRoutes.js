import { computed, onScopeDispose, reactive, watch } from 'vue'
import { api } from '../api'
import { routePairs } from '../utils/tripRouteSummary.js'

const lifetime = 15 * 60 * 1000
const validSeconds = value => Number.isSafeInteger(value) && value >= 0

function endpoint(item) {
  const point = item.driving_point || item
  if (!Number.isFinite(point.lng) || !Number.isFinite(point.lat) ||
      Math.abs(point.lng) > 180 || Math.abs(point.lat) > 90) return null
  // Original featured coordinates were approximate map markers, including city centres.
  if (item.source === '精选行程' && !item.driving_point && !item.amap_id) return null
  return { lng: point.lng, lat: point.lat, amap_id: point.amap_id || '' }
}

function legResult(data) {
  if (data?.status !== 'ok' || !validSeconds(data.distance_m) || !validSeconds(data.duration_s)) {
    return { status: 'unavailable', message: data?.message || '暂时无法获取驾车路线' }
  }
  const freeFlow = validSeconds(data.free_flow_duration_s)
  const seconds = freeFlow ? data.free_flow_duration_s : data.duration_s
  const km = data.distance_m / 1000
  return {
    status: 'ok', distance_m: data.distance_m, duration_s: seconds,
    distanceLabel: km > 0 && km < 0.1 ? '不足 0.1 公里' : `${Number(km.toFixed(1))} 公里`,
    timeLabel: `${freeFlow ? '畅通约' : '预计'} ${Math.ceil(seconds / 60)} 分钟`,
    polyline: Array.isArray(data.polyline) ? data.polyline : [],
    queriedAt: Date.parse(data.queried_at) || Date.now(),
  }
}

export function useDrivingRoutes(trip, visibleDayNumbers, client = api) {
  const records = reactive(new Map())
  let disposed = false, running = false, expiry = null
  const days = computed(() => {
    const value = trip.value
    return (value?.days || []).map(day => ({
      number: day.day_number,
      pairs: routePairs(day.items || []).map(({ start, end }) => {
        const origin = endpoint(start), destination = endpoint(end)
        const key = JSON.stringify([value.id, value.version, day.day_number, start.id, end.id, origin, destination])
        return { key, start, end, origin, destination, dayId: day.id, tripId: value.id, version: value.version }
      }),
    }))
  })
  const active = computed(() => days.value.filter(day => visibleDayNumbers.value.includes(day.number)).flatMap(day => day.pairs))
  const legsByDay = computed(() => Object.fromEntries(days.value.map(day => [day.number,
    day.pairs.map(pair => {
      const missing = !pair.origin || !pair.destination
      const state = missing ? { status: 'missing', message: '驾车端点待确认' } :
        records.get(pair.key) || { status: 'loading' }
      return { key: pair.key, start: pair.start, end: pair.end, mode: 'driving', ...state }
    }),
  ])))

  async function query(pair) {
    const { tripId, version, dayId, start, end, origin, destination } = pair
    if (Number.isInteger(Number(tripId)) && Number(tripId) > 0 && dayId && !start.driving_point && !end.driving_point) {
      const params = new URLSearchParams({ origin_id: start.id, destination_id: end.id, mode: 'driving', version })
      const result = await client.get(`/api/trips/${tripId}/days/${dayId}/route?${params}`, { timeout: 12000 })
      if (result.trip_version !== version || result.origin_id !== start.id || result.destination_id !== end.id) {
        return { status: 'unavailable', message: '行程已更新，请刷新后查看路线' }
      }
      return legResult(result)
    }
    const result = await client.post('/api/map/guest-route', { origin, destination, mode: 'driving' }, { timeout: 12000, readOnly: true })
    return legResult(result)
  }

  function nextExpiry() {
    clearTimeout(expiry)
    const ends = active.value.map(pair => records.get(pair.key)).filter(record => record?.status === 'ok')
      .map(record => record.queriedAt + lifetime)
    if (!ends.length || disposed) return
    expiry = setTimeout(() => {
      for (const pair of active.value) {
        const record = records.get(pair.key)
        if (record?.status === 'ok' && record.queriedAt + lifetime <= Date.now()) records.delete(pair.key)
      }
      load()
    }, Math.max(1000, Math.min(...ends) - Date.now()))
  }

  async function load() {
    if (running || disposed) return
    running = true
    try {
      while (!disposed) {
        const pair = active.value.find(p => p.origin && p.destination && !records.has(p.key))
        if (!pair) break
        try {
          const result = await query(pair)
          if (!disposed && days.value.some(day => day.pairs.some(p => p.key === pair.key))) records.set(pair.key, result)
        } catch (error) {
          if (disposed) break
          const rateLimited = error.status === 429
          const message = rateLimited ? '路线查询较频繁，请稍后重试' :
            [404, 409].includes(error.status) ? '行程已更新，请刷新后查看路线' : '驾车路线暂不可用'
          records.set(pair.key, { status: 'unavailable', message })
          if (rateLimited) {
            for (const waiting of active.value.filter(p => p.origin && p.destination && !records.has(p.key))) {
              records.set(waiting.key, { status: 'unavailable', message })
            }
            break
          }
        }
      }
    } finally {
      running = false
      nextExpiry()
    }
  }
  function retry() {
    for (const pair of active.value) if (records.get(pair.key)?.status === 'unavailable') records.delete(pair.key)
    load()
  }
  watch(days, latest => {
    const keys = new Set(latest.flatMap(day => day.pairs.map(pair => pair.key)))
    for (const key of records.keys()) if (!keys.has(key)) records.delete(key)
  })
  watch(active, () => {
    for (const pair of active.value) {
      const record = records.get(pair.key)
      if (record?.status === 'ok' && Date.now() - record.queriedAt >= lifetime) records.delete(pair.key)
    }
    load()
  }, { immediate: true })
  onScopeDispose(() => { disposed = true; clearTimeout(expiry) })
  return { legsByDay, retry }
}
