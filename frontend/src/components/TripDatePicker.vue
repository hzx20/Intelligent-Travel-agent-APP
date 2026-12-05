<script setup>
import { computed, ref, watch } from 'vue'
import { dateWindowFits } from '../utils/tripDates'

const props = defineProps({ trip: { type: Object, required: true }, busy: Boolean })
const emit = defineEmits(['close', 'confirm', 'dirty'])
const mode = ref(props.trip.date_mode || (props.trip.start_date ? 'specific' : 'flexible'))
const selected = ref(props.trip.start_date || '')
const dayCount = ref(props.trip.days.length)
const kind = ref(props.trip.flexible_kind || 'none')
const rangeStart = ref(props.trip.flexible_start || '')
const rangeEnd = ref(props.trip.flexible_end || '')
const monthInput = ref((props.trip.flexible_start || '').slice(0, 7))
const weekDate = ref(props.trip.flexible_start || '')
const today = new Date()
const initial = selected.value ? new Date(selected.value + 'T00:00:00') : today
const calendar = ref(new Date(initial.getFullYear(), initial.getMonth(), 1))
const message = ref('')
const monthTitle = computed(() => `${calendar.value.getFullYear()}年${calendar.value.getMonth() + 1}月`)
const dates = computed(() => {
  const first = calendar.value
  const start = new Date(first.getFullYear(), first.getMonth(), 1 - first.getDay())
  return Array.from({ length: 42 }, (_, i) => {
    const day = new Date(start.getFullYear(), start.getMonth(), start.getDate() + i)
    return { value: iso(day), number: day.getDate(), current: day.getMonth() === first.getMonth() }
  })
})
function iso(date) {
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`
}
function changeMonth(amount) {
  calendar.value = new Date(calendar.value.getFullYear(), calendar.value.getMonth() + amount, 1)
}
function weekWindow(value) {
  const d = new Date(value + 'T00:00:00')
  if (Number.isNaN(d.valueOf())) return ['', '']
  const monday = new Date(d.getFullYear(), d.getMonth(), d.getDate() - ((d.getDay() + 6) % 7))
  return [iso(monday), iso(new Date(monday.getFullYear(), monday.getMonth(), monday.getDate() + 6))]
}
function monthWindow(value) {
  if (!/^\d{4}-\d{2}$/.test(value)) return ['', '']
  const [year, month] = value.split('-').map(Number)
  return [iso(new Date(year, month - 1, 1)), iso(new Date(year, month, 0))]
}
const dateFields = [mode, selected, dayCount, kind, rangeStart, rangeEnd, monthInput, weekDate]
const initialFields = JSON.stringify(dateFields.map(field => field.value))
watch(dateFields, () => {
  message.value = ''
  emit('dirty', JSON.stringify(dateFields.map(field => field.value)) !== initialFields)
}, { flush: 'sync' })
function confirm() {
  let from = null, to = null
  if (mode.value === 'specific' && !selected.value) { message.value = '请选择出发日期'; return }
  if (mode.value === 'flexible') {
    if (kind.value === 'week') [from, to] = weekWindow(weekDate.value)
    if (kind.value === 'month') [from, to] = monthWindow(monthInput.value)
    if (kind.value === 'range') [from, to] = [rangeStart.value, rangeEnd.value]
    if (kind.value !== 'none' && (!from || !to)) { message.value = '请选择完整的出行时段'; return }
    if (!dateWindowFits(from, to, dayCount.value)) { message.value = '所选时段不足以容纳全部行程天数，请调整日期或天数'; return }
  }
  emit('confirm', {
    date_mode: mode.value,
    start_date: mode.value === 'specific' ? selected.value : null,
    flexible_kind: mode.value === 'flexible' && kind.value !== 'none' ? kind.value : null,
    flexible_start: from, flexible_end: to, day_count: Number(dayCount.value),
  })
}
</script>

<template>
    <section class="date-sheet">
      <div class="handle" aria-hidden="true"></div>
      <button class="close" aria-label="关闭日期选择" :disabled="busy" @click="emit('close')">×</button>
      <div class="tabs" role="tablist" aria-label="日期类型">
        <button role="tab" :disabled="busy" :aria-selected="mode === 'specific'" :class="{ active: mode === 'specific' }" @click="mode = 'specific'">具体日期</button>
        <button role="tab" :disabled="busy" :aria-selected="mode === 'flexible'" :class="{ active: mode === 'flexible' }" @click="mode = 'flexible'">灵活日期</button>
      </div>
      <fieldset v-if="mode === 'specific'" class="date-content" :disabled="busy">
        <div class="month-nav"><button aria-label="上个月" @click="changeMonth(-1)">‹</button><strong>{{ monthTitle }}</strong><button aria-label="下个月" @click="changeMonth(1)">›</button></div>
        <div class="calendar" aria-label="选择出发日">
          <span v-for="weekday in ['日', '一', '二', '三', '四', '五', '六']" :key="weekday" class="weekday">{{ weekday }}</span>
          <button v-for="date in dates" :key="date.value" :class="{ muted: !date.current, chosen: date.value === selected }" :aria-label="date.value" :aria-pressed="date.value === selected" @click="selected = date.value; calendar = new Date(date.value + 'T00:00:00'); calendar.setDate(1)">{{ date.number }}</button>
        </div>
      </fieldset>
      <fieldset v-else class="date-content flexible" :disabled="busy">
        <label class="days-label" for="trip-day-count">游玩天数</label>
        <div class="day-picker">
          <button aria-label="减少一天" :disabled="dayCount <= 1" @click="dayCount--">−</button>
          <select id="trip-day-count" v-model.number="dayCount" aria-label="游玩天数">
            <option v-for="n in 30" :key="n" :value="n">{{ n }} 天 {{ n - 1 }} 晚</option>
          </select>
          <button aria-label="增加一天" :disabled="dayCount >= 30" @click="dayCount++">＋</button>
        </div>
        <div class="kinds" role="group" aria-label="选择灵活出行时段">
          <button v-for="option in [{value:'none',label:'暂不选日期'},{value:'week',label:'按周'},{value:'month',label:'按月'},{value:'range',label:'日期范围'}]" :key="option.value" :class="{ active: kind === option.value }" @click="kind = option.value">{{ option.label }}</button>
        </div>
        <label v-if="kind === 'week'">选择一周内的任一天<input v-model="weekDate" type="date"></label>
        <label v-if="kind === 'month'">选择月份<input v-model="monthInput" type="month"></label>
        <div v-if="kind === 'range'" class="range"><label>开始日期<input v-model="rangeStart" type="date"></label><label>结束日期<input v-model="rangeEnd" type="date"></label></div>
        <p v-if="kind === 'week' && weekDate" class="hint">{{ weekWindow(weekDate).join(' ~ ') }}</p>
        <p v-if="kind !== 'none'" class="hint">全部行程须在所选时段内完成</p>
      </fieldset>
      <p v-if="message" class="message" role="alert">{{ message }}</p>
      <button class="confirm" :disabled="busy" aria-label="确认日期" @click="confirm">{{ busy ? '保存中…' : '✓' }}</button>
    </section>
</template>

<style scoped>
.date-sheet{position:relative;width:100%;padding:12px 0 max(24px,env(safe-area-inset-bottom));color:var(--text,#19263d)}
.handle{width:42px;height:5px;margin:0 auto 18px;border-radius:5px;background:#bbb}.close{position:absolute;top:10px;right:20px;border:0;background:none;font-size:28px;color:#777}.tabs{display:flex;border-bottom:1px solid #ddd}.tabs button{flex:1;min-height:52px;border:0;border-bottom:2px solid transparent;background:white;font-size:17px;color:#888}.tabs button.active{border-bottom-color:#111;color:#111;font-weight:700}.date-content{padding:24px 24px 8px}.month-nav{display:flex;align-items:center;justify-content:space-between;font-size:21px}.month-nav button{border:0;background:none;font-size:32px;color:#888;padding:0 10px}.calendar{display:grid;grid-template-columns:repeat(7,1fr);place-items:center;gap:4px;margin-top:18px}.calendar button,.weekday{width:40px;height:40px;display:grid;place-items:center}.weekday{color:#888;font-size:14px}.calendar button{border:0;border-radius:50%;background:white;font-size:15px}.calendar button.muted{color:#bbb}.calendar button.chosen{background:#111;color:#fff}.flexible{min-height:260px}.days-label{font-weight:700}.day-picker{display:flex;align-items:center;justify-content:center;gap:18px;background:#f7f7f7;border-radius:16px;margin:12px 0 22px;padding:8px}.day-picker button{width:44px;height:44px;border:0;border-radius:50%;background:white;font-size:23px}.day-picker select{border:0;background:transparent;font-size:20px;font-weight:700;text-align:center;padding:8px}.kinds{display:flex;gap:8px;flex-wrap:wrap}.kinds button{border:1px solid #ddd;border-radius:20px;background:white;padding:9px 12px}.kinds button.active{border-color:#111;background:#111;color:white}.flexible label{display:block;font-size:14px;margin-top:16px}.flexible input{display:block;width:100%;box-sizing:border-box;margin-top:7px;border:1px solid #ddd;border-radius:10px;padding:11px;background:white;font:inherit}.range{display:grid;grid-template-columns:1fr 1fr;gap:12px}.hint{color:#777;font-size:13px;margin:12px 0 0}.message{color:#a33;margin:8px 24px}.confirm{display:block;width:60px;height:60px;margin:14px auto 0;border:0;border-radius:50%;background:#171717;color:white;font-size:30px}.confirm:disabled{opacity:.5;width:auto;padding:0 20px;border-radius:30px;font-size:15px}button{cursor:pointer}button:focus-visible,input:focus-visible,select:focus-visible{outline:3px solid #45b9e9;outline-offset:2px}
@media (max-width: 360px) {
  .calendar button, .weekday { width: 100%; max-width: 40px; }
  .day-picker { gap: 8px; }
}
.date-sheet { background: var(--surface,#fff); color: var(--text,#19263d); }
.handle { background: var(--border,#d9dfec); }
.close { color: var(--muted,#4e5d75); min-width: 44px; min-height: 44px; }
.tabs { border-color: var(--border,#d9dfec); }
.tabs button { background: var(--surface,#fff); color: var(--muted,#4e5d75); }
.tabs button.active { border-color: var(--primary,#4938b1); color: var(--primary,#4938b1); }
.month-nav button { min-width: 44px; min-height: 44px; color: var(--muted,#4e5d75); }
.calendar button,.weekday { width: min(100%,44px); height: 44px; }
.calendar button { color: var(--text,#19263d); background: transparent; }
.calendar button.muted { color: var(--muted,#4e5d75); opacity: .7; }
.calendar button.chosen { background: var(--primary,#4938b1); color: var(--primary-ink,#fff); }
.weekday,.hint { color: var(--muted,#4e5d75); }
.day-picker { background: var(--surface-inset,#f6f7fc); border-radius: var(--radius,12px); }
.day-picker button,.day-picker select { background: var(--surface,#fff); color: var(--text,#19263d); }
.kinds button { min-height: 44px; border-color: var(--border,#d9dfec); border-radius: var(--control-radius,10px); background: var(--surface,#fff); color: var(--text,#19263d); }
.kinds button.active,.confirm { background: var(--primary,#4938b1); border-color: var(--primary,#4938b1); color: var(--primary-ink,#fff); }
.flexible input { min-height: 44px; border-color: var(--border,#d9dfec); background: var(--surface,#fff); color: var(--text,#19263d); font-size: 16px; }
.message { color: var(--danger,#a33f2a); }
button:focus-visible,input:focus-visible,select:focus-visible { outline: 3px solid var(--focus,#4938b1); outline-offset: 2px; }
fieldset.date-content { border: 0; margin: 0; min-width: 0; }
@media(max-width:380px){.calendar{gap:0}.calendar button,.weekday{max-width:none}.date-content{padding-left:6px;padding-right:6px}}
</style>
