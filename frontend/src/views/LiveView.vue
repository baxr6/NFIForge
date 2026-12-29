<script lang="ts">
type Point = [number, number]
type Value = number | null
type Outcomes = { trades: number; wins: number; losses: number; hours: Value }
type Day = { day: string; pct: Value; trades: number; wins?: number; losses?: number; hours?: Value }
type Summary = { return: number; won: Value; trades: number; profit_factor: Value }
type RangeStats = {
  cards?: Summary & { deepest: number; wins: number; hours: Value }
  compare?: Summary & { deepest: number }
  trading?: Summary & Outcomes & { avgWin: Value; avgLoss: Value; ratio: Value; expectancy: Value; winRun: number; lossRun: number }
  risk?: { deepest: number; current: number; under: number; longest: number; recovery: Value; best: Value; worst: Value; profitable: Value; frequency: Value }
  direction?: Record<string, Summary & Outcomes>
  times?: number[]; equity?: number[]; drawdown?: number[]
}
type Bot = {
  name: string; description: string; mode: string; connected: boolean; unavailable?: boolean; updated: Value
  since?: string; first?: string; months?: Record<string, Value>; years?: Record<string, Value>
  daily?: Day[]; calendarTotals?: Record<string, Value>; recent?: { today: Value; month: Value; year: Value }
  ranges?: Record<number, RangeStats>
}
export type Snapshot = { title: string; description: string; theme: string; bots: Bot[]; today: string; delay: number; generated: number; maxAge: number }
</script>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from "vue"

const props = defineProps<{ preview?: Snapshot }>()
const page = ref(props.preview)
watch(() => props.preview, value => { page.value = value })
const error = ref("")
const saved = () => { try { return localStorage.getItem("live-theme") || "" } catch { return "" } }  // storage blocked
const override = ref(props.preview ? "" : saved())
const theme = computed({ get: () => override.value || page.value?.theme || "system", set: value => { override.value = value } })
watch(override, value => { try { if (!props.preview) localStorage.setItem("live-theme", value) } catch { /* not saved */ } })
const selected = ref("")
const bot = computed(() => page.value?.bots.find(b => b.name === selected.value) ?? page.value?.bots[0])

const now = ref(props.preview?.generated ?? Date.now() / 1000)
const ageOf = (b: Bot) => b.updated ? Math.max(0, now.value - b.updated) : Infinity
const expired = (b: Bot) => ageOf(b) >= (page.value?.maxAge ?? 180)
const age = computed(() => bot.value ? ageOf(bot.value) : Infinity)
let offset = 0
let busy = false
let timer: number
let clock: number

function tick() {
  now.value = Date.now() / 1000 + offset
  if (page.value && now.value - page.value.generated >= page.value.maxAge) {
    page.value = undefined
    document.title = error.value = "Results expired · waiting for a fresh update"
  }
}

async function refresh() {
  tick()
  if (busy || document.hidden) return
  busy = true
  try {
    const response = await fetch("/api/live", { credentials: "omit", cache: "no-store", signal: AbortSignal.timeout(12000) })
    if (response.status === 404 || response.status === 503) {
      page.value = undefined
      document.title = error.value = response.status === 404 ? "Dashboard unavailable" : "Waiting for fresh results"
      return
    }
    if (!response.ok) throw Error()
    const data: Snapshot = await response.json()
    // Age the original snapshot even if a failed refresh returns it again.
    offset = Number(response.headers.get("X-Live-Time") ?? data.generated) - Date.now() / 1000
    page.value = data
    document.title = data.title
    error.value = response.headers.has("X-Live-Stale") ? "Refresh delayed · showing the last successful snapshot" : ""
  } catch {
    error.value = page.value ? "Connection interrupted · showing the last successful snapshot" : "Waiting for a connection · retrying every minute"
  } finally {
    busy = false
    tick()
  }
}
onMounted(() => {
  if (props.preview) return
  refresh()
  timer = window.setInterval(refresh, 60000)
  clock = window.setInterval(tick, 5000)
  document.addEventListener("visibilitychange", refresh)
})
onUnmounted(() => {
  clearInterval(timer)
  clearInterval(clock)
  document.removeEventListener("visibilitychange", refresh)
})

const pct = (n?: number | null) => n == null ? "—" : (n > 0 ? "+" : "") + n.toFixed(2) + "%"
const tone = (n?: number | null) => !n ? "" : n > 0 ? "gain" : "loss"
const iso = (ms: number) => new Date(ms).toISOString().slice(0, 10)
const current = computed(() => page.value?.today.slice(0, 7) ?? "")
const choice = ref("")
const month = computed(() => choice.value || current.value)
const start = computed(() => Date.parse(month.value + "-01T00:00:00Z"))
function shift(delta: number) {
  const d = new Date(start.value)
  d.setUTCMonth(d.getUTCMonth() + delta)
  return iso(d.getTime()).slice(0, 7)
}
const date = ref("")
watch([month, () => bot.value?.name], () => { date.value = "" })
const days = computed(() => {
  const rows = new Map(bot.value?.daily?.map(d => [d.day, d]))
  const cells = []
  for (let ms = start.value; ms < Date.parse(shift(1) + "-01"); ms += 86400000) {
    const key = iso(ms)
    const row = rows.get(key)
    const future = key > page.value!.today
    const missing = !bot.value?.since || key < (bot.value.first ?? "")
    const label = future ? "" : missing ? "N/A" : row ? pct(row.pct) : "—"
    cells.push({ key, row, label, disabled: future || missing })
  }
  return cells
})
const active = computed(() => days.value.find(d => d.key === date.value))
const period = ref(0)
const periods = [7, 30, 90, 365, 0]
const rangeName = (n: number) => n === 365 ? "1Y" : n ? n + "D" : "All"
const stats = computed(() => bot.value && !expired(bot.value) ? bot.value.ranges?.[period.value] : undefined)
const cards = computed(() => stats.value?.cards)
const trading = computed(() => stats.value?.trading)
const risk = computed(() => stats.value?.risk)
const rate = (v?: Value) => v == null ? "—" : v.toFixed(1) + "%"
function duration(hours: Value) {
  if (hours == null) return "—"
  const minutes = Math.round(hours * 60)
  if (minutes >= 2880) return Math.floor(minutes / 1440) + "d " + Math.floor(minutes % 1440 / 60) + "h"
  return minutes >= 60 ? Math.floor(minutes / 60) + "h " + minutes % 60 + "m" : minutes + "m"
}
const monthNames = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ")
const years = computed(() => {
  if (!bot.value?.since || !bot.value.months) return []
  const last = Number(current.value.slice(0, 4))
  return Array.from({length: last - Number(bot.value.since.slice(0, 4)) + 1}, (_, i) => String(last - i))
})
const monthKey = (year: string, i: number) => year + "-" + String(i + 1).padStart(2, "0")
const calendar = ref<HTMLElement>()
function openMonth(key: string) {
  choice.value = key
  calendar.value?.scrollIntoView({block:"start"})
}
function monthly(key: string) {
  const b = bot.value
  if (!b?.since || key < b.since.slice(0, 7) || key > current.value) return null
  const totals = b.months ?? b.calendarTotals ?? {}
  return key in totals ? totals[key] : 0
}
const monthStats = computed(() => {
  let run = 0, longest = 0, trades = 0
  const returns: number[] = []
  for (const { row } of days.value) {
    trades += row?.trades ?? 0
    if (row?.pct != null) returns.push(row.pct)
    run = (row?.pct ?? 0) > 0 ? run + 1 : 0
    longest = Math.max(run, longest)
  }
  return { trades, longest, flat: returns.filter(n => n === 0).length, best: returns.length ? Math.max(...returns) : null, worst: returns.length ? Math.min(...returns) : null }
})
function series(range: RangeStats | undefined, key: "equity" | "drawdown"): Point[] {
  return range?.[key]?.map((v, i) => [range.times![i], v]) ?? []
}
const points = computed(() => series(stats.value, "equity"))
const declines = computed(() => series(stats.value, "drawdown"))
const hover = ref<number>()
watch([period, () => bot.value?.name], () => { hover.value = undefined })
const cursor = computed(() => Math.min(hover.value ?? Infinity, (stats.value?.times?.length ?? 0) - 1))
function line(data: Point[], limits = data) {
  if (!data.length) return ""
  const values = limits.map(p => p[1])
  const low = Math.min(...values), span = Math.max(...values) - low
  const duration = data[data.length - 1][0] - data[0][0]
  return data.map(([t, v]) => [duration ? (t - data[0][0]) / duration * 500 : 0, span ? 96 - (v - low) / span * 92 : 50].map(n => n.toFixed(1)).join(",")).join(" ")
}
const marker = computed(() => {
  const times = stats.value?.times ?? []
  return 500 * (times[cursor.value] - times[0]) / (times[times.length - 1] - times[0] || 1)
})
const seriesColor = (i: number) => `light-dark(hsl(${155 + i*137} 65% 34%), hsl(${155 + i*137} 72% 71%))`
const comparison = computed(() => {
  const rows = (page.value?.bots ?? []).flatMap(b => {
    if (expired(b)) return []
    const range = b.ranges?.[period.value]
    return range?.compare ? [{ bot: b, summary: range.compare, points: series(range, "equity") }] : []
  })
  const from = Math.max(...rows.map(r => r.points[0]?.[0] ?? 0))
  for (const row of rows) {
    const base = row.points.filter(p => p[0] <= from).at(-1)?.[1]
    if (!base) continue
    row.points = [[from, 100], ...row.points.filter(p => p[0] > from).map(([t, v]): Point => [t, v / base * 100])]
  }
  const limits = rows.flatMap(r => r.points)
  return { rows: rows.map(r => ({ ...r, line: line(r.points, limits) })), from }
})
</script>

<template>
  <main class="public-page" :data-mode="theme">
    <div class="wrap">
      <header>
        <h1>{{ page?.title || "Bot performance" }}</h1>
        <select v-model="theme" aria-label="Appearance">
          <option value="system">System</option><option value="light">Light</option><option value="dark">Dark</option>
        </select>
      </header>
      <p v-if="page?.description">{{ page.description }}</p>
      <p role="status" :class="{ loss: error }">{{ error || (!page ? "Loading results…" : !bot ? "No results available" : "") }}</p>
      <template v-if="bot && page">
        <nav v-if="page.bots.length > 1" aria-label="Select a bot">
          <button v-for="b in page.bots" :key="b.name" :aria-pressed="b === bot" @click="selected = b.name">{{ b.name }}{{ (expired(b) || b.unavailable) ? ' · unavailable' : !b.connected ? ' · offline' : ageOf(b) >= 120 ? ' · delayed' : '' }}</button>
        </nav>
        <header><h2>{{ bot.name }}</h2><b class="badge">{{ bot.mode }}</b></header>
        <p>{{ bot.description }}</p>
        <p v-if="bot.updated && !bot.unavailable" class="meta" role="status" :class="{ loss: !bot.connected || age >= 120 }">
          {{ !bot.connected ? "Offline · last sync" : !bot.updated ? "Waiting" : age >= 120 ? "Delayed · last sync" : "Updated" }}
          {{ bot.updated ? (age < 60 ? "just now" : Math.floor(age / 60) + " min ago") : "" }} · {{ preview ? "Private preview" : "Refreshes every 60s" }}
        </p>
        <nav class="controls ranges" v-if="stats && Object.keys(stats).length" aria-label="Performance period">
          <button v-for="n in periods" :key="n" :aria-pressed="period === n" @click="period = n">{{ rangeName(n) }}</button>
        </nav>
        <p class="meta" v-if="page.delay">Results delayed by {{ page.delay }} minutes · through {{ page.today }} UTC</p>
        <p v-if="bot.unavailable" role="status">Results temporarily unavailable. Retrying automatically.</p>
        <p v-else-if="expired(bot)" role="status">Waiting for fresh trade history. Results are hidden until the next successful sync.</p>
        <p v-else-if="!stats">Trade history or starting equity unavailable.</p>
        <template v-else>
          <section class="cards" v-if="cards">
            <article class="hero">
              <svg class="wallet" viewBox="0 0 100 90" aria-hidden="true">
                <g transform="rotate(-12 50 46)">
                  <rect x="8" y="24" width="79" height="58" rx="12" fill="#113d35"/>
                  <path d="M17 32 26 9l48 14-6 18" fill="#84c5f4" stroke="#fff" stroke-width="3"/>
                  <rect x="8" y="32" width="79" height="46" rx="10" fill="#278669"/>
                  <rect x="64" y="45" width="29" height="18" rx="7" fill="#114c40"/>
                  <circle cx="73" cy="54" r="4" fill="#fff"/>
                  <circle cx="76" cy="19" r="15" fill="#e1962a"/>
                  <circle cx="76" cy="16" r="14" fill="#ffcf54"/>
                  <path d="M71 21l10-10m-9 0h9v9" stroke="#895313" stroke-width="3" fill="none"/>
                </g>
              </svg>
              Realised return · {{ rangeName(period) }}
              <strong>{{ pct(cards.return) }}</strong>
              <small>{{ bot.since ? "Tracking since " + bot.since : "No closed trades" }}</small>
              <svg v-if="points.length" viewBox="0 0 500 100" preserveAspectRatio="none" aria-hidden="true"><polyline :points="line(points)" /></svg>
            </article>
            <article class="sky">Win rate<strong>{{ rate(cards.won) }}</strong><small>{{ cards.wins }} of {{ cards.trades }} closed</small></article>
            <article class="peach">Max drawdown<strong>{{ pct(cards.deepest) }}</strong></article>
            <article class="lilac">Profit factor<strong>{{ cards.profit_factor ?? '—' }}</strong></article>
            <article class="sand">Avg held<strong>{{ duration(cards.hours) }}</strong></article>
          </section>
          <section class="facts" v-if="bot.recent">
            <div>Today<b>{{ pct(bot.recent.today) }}</b></div>
            <div>7 days<b>{{ pct(bot.ranges?.[7]?.cards?.return) }}</b></div>
            <div>30 days<b>{{ pct(bot.ranges?.[30]?.cards?.return) }}</b></div>
            <div>This month<b>{{ pct(bot.recent.month) }}</b></div>
            <div>{{ bot.since?.startsWith(page.today.slice(0,4)) ? "Since start" : "Year to date" }}<b>{{ pct(bot.recent.year) }}</b></div>
          </section>
          <section class="box" v-if="stats.times && cursor >= 0">
            <header><h2>Performance</h2><b>{{ iso(stats.times[cursor]) }} · UTC</b></header>
            <template v-if="stats.equity">
              <p>Realised equity · base 100 <b class="gain">{{ stats.equity[cursor].toFixed(2) }}</b></p>
              <svg viewBox="0 0 500 100" preserveAspectRatio="none" aria-hidden="true">
                <polyline :points="line(points)" /><line :x1="marker" :x2="marker" y2="100" />
              </svg>
            </template>
            <template v-if="stats.drawdown">
              <p>Drawdown <b class="loss">{{ pct(stats.drawdown[cursor]) }}</b></p>
              <svg class="loss decline" viewBox="0 0 500 100" preserveAspectRatio="none" aria-hidden="true">
                <polyline :points="line(declines)" /><line :x1="marker" :x2="marker" y2="100" />
              </svg>
            </template>
            <input type="range" aria-label="Inspect performance history" min="0" :max="stats.times.length-1" :value="cursor" @input="hover = Number(($event.target as HTMLInputElement).value)" />
            <header class="meta"><span>{{ iso(stats.times[0]) }}</span><span>{{ page.today }}</span></header>
          </section>
          <section v-if="bot.daily && bot.first" ref="calendar" class="box">
            <header>
              <h2>{{ new Date(start).toLocaleString("en", { month: "long", year: "numeric", timeZone: "UTC" }) }}</h2>
              <div class="controls">
                <button aria-label="Previous month" :disabled="month <= bot.first.slice(0,7)" @click="choice = shift(-1)">‹</button>
                <button @click="choice = ''">Today</button>
                <button aria-label="Next month" :disabled="month >= current" @click="choice = shift(1)">›</button>
              </div>
            </header>
            <p><b :class="tone(monthly(month))">{{ monthly(month) == null ? "Incomplete history" : pct(monthly(month)) }}</b>
              · {{ days.filter(d => (d.row?.pct ?? 0) > 0).length }} up · {{ days.filter(d => (d.row?.pct ?? 0) < 0).length }} down · {{ monthStats.flat }} flat · UTC</p>
            <p class="meta" v-if="bot.first > month + '-01' || month === current">Partial calendar · available dates only</p>
            <div class="grid-days">
              <span v-for="day in ['Mon','Tue','Wed','Thu','Fri','Sat','Sun']" :key="day">{{ day }}</span>
              <button v-for="(d,i) in days" :key="d.key" :disabled="d.disabled"
                :class="[tone(d.row?.pct), { today: d.key === page.today }]" :aria-pressed="date === d.key"
                :style="{ gridColumnStart: i ? undefined : (new Date(start).getUTCDay()+6)%7+1, '--heat': Math.min(34, 9 + Math.abs(d.row?.pct ?? 0)*12) + '%' }"
                :aria-label="d.key + ' ' + d.label" @click="date = d.key">
                {{ i + 1 }}<b>{{ d.label }}</b><small v-if="d.row">{{ d.row.trades }} closed</small>
              </button>
            </div>
            <p aria-live="polite" class="meta">{{ active ? active.key + ' · ' + active.label + ' · ' + (active.row?.trades || 0) + (active.row?.trades === 1 ? ' closed trade' : ' closed trades') : 'Select a date for details · — no closes · N/A unavailable' }}</p>
            <div v-if="active?.row && (active.row.wins != null || active.row.hours != null)" class="facts inset">
              <template v-if="active.row.wins != null && active.row.losses != null">
              <div>Wins / losses<b>{{ active.row.wins }} / {{ active.row.losses }}</b></div>
              <div>Flat trades<b>{{ active.row.trades - active.row.wins - active.row.losses }}</b></div>
              <div>Win rate<b>{{ rate(active.row.wins / active.row.trades * 100) }}</b></div>
              </template>
              <div v-if="active.row.hours != null">Avg held<b>{{ duration(active.row.hours) }}</b></div>
            </div>
            <div class="facts">
              <div>Closed trades<b>{{ monthStats.trades }}</b></div>
              <div>Best day<b>{{ pct(monthStats.best) }}</b></div>
              <div>Worst day<b>{{ pct(monthStats.worst) }}</b></div>
              <div>Longest winning run<b>{{ monthStats.longest }} days</b></div>
            </div>
          </section>

          <section class="box" v-if="years.length">
            <h2>Monthly returns</h2>
            <div v-for="year in years" :key="year">
              <header class="year"><b>{{ year }}</b>
                <span>{{ year === page.today.slice(0,4) ? 'Year to date' : 'Year' }} {{ pct(bot.years?.[year] ?? 0) }}
                  {{ bot.since?.startsWith(year) && !bot.since.endsWith('01-01') ? ' · partial' : '' }}</span>
              </header>
              <div class="months">
                <button v-for="(name,i) in monthNames" :key="name" :class="tone(monthly(monthKey(year,i)))"
                  :disabled="!bot.first || monthKey(year,i) < bot.first.slice(0,7) || monthKey(year,i) > current"
                  @click="openMonth(monthKey(year,i))">
                  {{ name }}{{ monthKey(year,i) === current || (bot.since?.slice(0,7) === monthKey(year,i) && !bot.since.endsWith('-01')) ? '*' : '' }}
                  <b>{{ pct(monthly(monthKey(year,i))) }}</b>
                </button>
              </div>
            </div>
            <p class="meta">* Partial month. {{ bot.daily ? 'Select a recent month to open its calendar.' : '' }}</p>
          </section>

          <section v-if="trading" class="box">
            <header><h2>Trade quality</h2><b>{{ rangeName(period) }} · {{ trading.trades }} closed</b></header>
            <div class="distribution" v-if="trading.trades">
              <span :style="{width: trading.wins/trading.trades*100+'%'}"></span>
              <span :style="{width: trading.losses/trading.trades*100+'%'}"></span>
            </div>
            <header><b class="gain">{{ trading.wins }} wins · {{ rate(trading.won) }}</b>
              <span>{{ trading.trades - trading.wins - trading.losses }} flat</span><b class="loss">{{ trading.losses }} losses</b></header>
            <div class="facts">
              <div>Avg win<b>{{ pct(trading.avgWin) }}</b></div>
              <div>Avg loss<b>{{ pct(trading.avgLoss) }}</b></div>
              <div>Loss / win size<b>{{ trading.ratio == null ? '—' : trading.ratio + '×' }}</b></div>
              <div>Expectancy<b>{{ pct(trading.expectancy) }}</b></div>
              <div>Profit factor<b>{{ trading.profit_factor ?? '—' }}</b></div>
              <div>Avg held<b>{{ duration(trading.hours) }}</b></div>
              <div>Longest win streak<b>{{ trading.winRun }}</b></div>
              <div>Longest loss streak<b>{{ trading.lossRun }}</b></div>
            </div>
            <p class="meta">Average win, loss and expectancy are per trade as a share of period opening equity.</p>
          </section>

          <section v-if="risk" class="box">
            <header><h2>Risk &amp; consistency</h2><b>{{ rangeName(period) }}</b></header>
            <div class="facts">
              <div>Current drawdown<b>{{ pct(risk.current) }}</b></div>
              <div>Max drawdown<b>{{ pct(risk.deepest) }}</b></div>
              <div>Below peak now<b>{{ duration(risk.under/3600) }}</b></div>
              <div>Longest drawdown<b>{{ duration(risk.longest/3600) }}</b></div>
              <div>Longest recovery<b>{{ duration(risk.recovery == null ? null : risk.recovery/3600) }}</b></div>
              <div>Best / worst day<b>{{ pct(risk.best) }} / {{ pct(risk.worst) }}</b></div>
              <div>Profitable days<b>{{ rate(risk.profitable) }}</b></div>
              <div>Trades / active day<b>{{ risk.frequency ?? '—' }}</b></div>
            </div>
          </section>

          <section v-if="stats.direction && Object.keys(stats.direction).length" class="box">
            <header><h2>Long &amp; short</h2><b>{{ rangeName(period) }}</b></header>
            <div v-for="(side,name) in stats.direction" :key="name" class="inset">
              <header><b>{{ name }} · {{ side.trades }} trades</b><b :class="tone(side.return)">{{ pct(side.return) }} contribution</b></header>
              <p>Win rate {{ rate(side.won) }} · Profit factor {{ side.profit_factor ?? '—' }} · Avg held {{ duration(side.hours) }}</p>
            </div>
          </section>
        </template>
        <p v-if="comparison.rows.length === 1 && stats?.compare && Object.keys(stats).length === 1" role="status">Waiting for a second bot to compare.</p>
        <section v-if="comparison.rows.length > 1" class="box">
          <header><h2>Bot comparison</h2><b>{{ rangeName(period) }}</b></header>
          <template v-if="comparison.from">
            <p class="meta">Base 100 from {{ iso(comparison.from) }} · figures below use each bot’s selected period</p>
            <svg viewBox="0 0 500 100" preserveAspectRatio="none" aria-hidden="true">
              <polyline v-for="(r,i) in comparison.rows" :key="r.bot.name" :points="r.line" :style="{color: seriesColor(i)}" />
            </svg>
          </template>
          <div v-for="(r,i) in comparison.rows" :key="r.bot.name" class="inset">
            <header><button :style="{borderLeft: '5px solid '+seriesColor(i)}" @click="selected = r.bot.name">{{ r.bot.name }}</button>
              <span>{{ r.bot.mode }} · {{ r.summary.trades }} closed{{ !r.bot.connected ? " · offline" : ageOf(r.bot) >= 120 ? " · delayed" : "" }}</span></header>
            <div class="facts">
              <div>Return<b>{{ pct(r.summary.return) }}</b></div>
              <div>Win rate<b>{{ rate(r.summary.won) }}</b></div>
              <div>Max drawdown<b>{{ pct(r.summary.deepest) }}</b></div>
              <div>Profit factor<b>{{ r.summary.profit_factor ?? '—' }}</b></div>
            </div>
          </div>
        </section>
        <details><summary>How results are calculated</summary>
          Returns use closed profit divided by opening realised equity, assuming no deposits or withdrawals.
          Periods include today in UTC and start no earlier than the first recorded trade. Drawdown is measured from the highest realised equity within that period.
          Charts show sampled daily closes. Risk metrics include intraday closes grouped by second. Active days have at least one close.
          Open gains and losses are excluded. Win rate counts profitable closes. Profit factor divides gross gains by gross losses.
          Paper trading is simulated. Past results do not guarantee future returns.
        </details>
      </template>
    </div>
  </main>
</template>

<style scoped>
.public-page {
  color-scheme: light dark;
  --paper: light-dark(#fff,#121918);
  --ink: light-dark(#102622,#edf6f0);
  --muted: light-dark(#546862,#a5b8b2);
  --soft: light-dark(#f2f5f4,#202c2a);
  --green: light-dark(#086044,#8ff2bd);
  --red: light-dark(#a02b33,#ffa7a4);
  background:var(--paper); color:var(--ink); min-height:100%; font-size:15px; font-variant-numeric:tabular-nums;
  container-type:inline-size; overflow-wrap:anywhere;
}
[data-mode=light] { color-scheme: light }
[data-mode=dark] { color-scheme: dark }
.wrap { max-width:960px; margin:auto; padding:clamp(14px,4cqw,40px) }
header, nav, .controls { display:flex; flex-wrap:wrap; align-items:center; gap:8px }
header { justify-content:space-between }
.wrap > header:first-child { margin-bottom:24px }
h1,h2,strong { font-weight:600; letter-spacing:-.035em; line-height:1.15 }
h1 { font-size:clamp(23px,4cqw,34px) }
h2 { font-size:clamp(19px,3cqw,25px) }
p { margin-top:6px }
.meta, details, small { font-size:13px; color:var(--muted) }
nav { margin-bottom:20px }
button,select,.badge { background:var(--soft); color:inherit; border-radius:30px; padding:8px 14px; font-size:13px }
button,select,summary { cursor:pointer }
button:hover:not(:disabled), button[aria-pressed=true] { background:var(--ink); color:var(--paper) }
:disabled { opacity:.55; cursor:default }
.cards,.facts { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:12px; margin:22px 0 }
article,.box { border-radius:24px; padding:clamp(15px,2.4cqw,24px); background:var(--soft); font-weight:600; font-size:14px }
strong { display:block; font-size:clamp(24px,3.5cqw,34px); margin-top:7px }
.hero { position:relative; grid-area:1/1/3/3; background:light-dark(#bce598,#204932); display:flex; flex-direction:column }
.hero strong { font-size:clamp(34px,5.8cqw,56px); max-width:75% }
.hero svg.wallet { position:absolute; top:8%; right:5%; width:21%; padding:0; height:auto }
small { color:inherit }
.sky { background:light-dark(#bfdeff,#1e405d) }
.peach { background:light-dark(#ffd1b3,#563321) }
.box { background:var(--paper); border:1px solid var(--soft); box-shadow:0 5px 24px #0718150a; margin-top:18px; font-weight:400 }
.grid-days { display:grid; grid-template-columns:repeat(7,minmax(0,1fr)); gap:6px; text-align:center; margin:18px 0 10px }
.grid-days span { color:var(--muted); font-size:12px }
.grid-days button { border-radius:12px; padding:10px 0; font-size:13px; background:var(--soft); color:var(--muted) }
.grid-days button:is(.gain,.loss) { background:color-mix(in srgb,currentColor var(--heat),var(--paper)) }
.grid-days button.today { box-shadow:inset 0 0 0 2px var(--ink) }
.grid-days button[aria-pressed=true],.grid-days button:hover:enabled { outline:2px solid var(--ink); outline-offset:1px }
.gain, .grid-days button.gain { color:var(--green) }
.loss, .grid-days button.loss { color:var(--red) }
.grid-days b { display:block; font-size:clamp(10px,1.8cqw,16px) }
svg { width:100%; height:150px; color:var(--green); margin-top:14px }
.hero svg { height:62px; margin-top:auto; padding-top:12px }
polyline { fill:none; stroke:currentColor; stroke-width:2.5; stroke-linejoin:round; vector-effect:non-scaling-stroke }
input { width:100%; accent-color:var(--green) }
.facts { text-align:center; color:var(--muted); font-size:13px }
.facts b { display:block; font-size:21px; color:var(--ink) }
.lilac { background:light-dark(#e5dafa,#413356) }
.sand { background:light-dark(#ffebbf,#473e25) }
.ranges { margin:18px 0 0 }
.ranges button { flex:1; max-width:78px }
.facts:has(>div:nth-child(5):last-child) { grid-template-columns:repeat(5,minmax(0,1fr)) }
.box .facts b { font-size:17px }
.inset { background:var(--soft); border-radius:15px; margin-top:12px; padding:14px }
.inset .facts { margin-bottom:0 }
.distribution { display:flex; justify-content:space-between; height:12px; background:var(--soft); border-radius:12px; overflow:hidden; margin:16px 0 }
.distribution span:first-child { background:var(--green) }
.distribution span:last-child { background:var(--red) }
.year { margin:18px 0 8px }
.months { display:grid; grid-template-columns:repeat(6,minmax(0,1fr)); gap:6px }
.months button { padding:8px 1px; border-radius:12px }
.months button:disabled { opacity:1; cursor:default }
.months button:is(.gain,.loss):not(:hover:enabled) { background:color-mix(in srgb,currentColor 12%,var(--paper)) }
.months b { display:block }
.decline { height:80px }
line { stroke:currentColor; stroke-dasharray:3 3; vector-effect:non-scaling-stroke }
details { margin-top:24px }
@container (max-width:700px) {
  .cards,.facts { grid-template-columns:repeat(2,minmax(0,1fr)); gap:9px }
  .facts:has(>div:nth-child(5):last-child) { grid-template-columns:repeat(3,minmax(0,1fr)) }
  .facts b { font-size:17px }
  .months { grid-template-columns:repeat(3,minmax(0,1fr)) }
  .grid-days small { display:none }
  .hero { grid-row:1 }
  article { display:flex; flex-direction:column; justify-content:space-between }
  .hero strong { font-size:clamp(36px,10cqw,50px) }
  .grid-days { gap:3px }
  .grid-days button { border-radius:8px }
  .box { padding:12px 6px }
  .controls { gap:3px }
  button,select { padding:8px 10px }
}
@container (max-width:460px) {
  .grid-days b { font-size:clamp(9px,2.8cqw,11px); overflow:hidden; text-overflow:ellipsis }
}
</style>
