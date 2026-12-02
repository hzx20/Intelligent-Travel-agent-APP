export function tripDateSummary(trip) {
  if (trip.date_mode !== 'flexible' && trip.start_date) return trip.start_date
  if (trip.flexible_start && trip.flexible_end) return `${trip.flexible_start} ~ ${trip.flexible_end}`
  return '出发时间待定'
}

export function dateWindowFits(start, end, days) {
  if (!start && !end) return true
  if (!start || !end) return false
  const from = Date.parse(`${start}T00:00:00Z`)
  const to = Date.parse(`${end}T00:00:00Z`)
  return Number.isFinite(from) && Number.isFinite(to) && to - from >= (days - 1) * 86400000
}
