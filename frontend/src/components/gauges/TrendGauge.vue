<script setup lang="ts">
import { computed } from "vue"
import ChromeBezel from "./ChromeBezel.vue"
import { clamp, uid, zoneColor } from "./geometry"
import { STEP_S, WINDOW_S, type Point } from "@/lib/gaugeTrend"

// trend gauge: big readout over a small chart of the last hour, warn/danger levels as dashed lines
const props = withDefaults(defineProps<{
  value: number
  points: Point[]
  min?: number
  max?: number
  label: string
  unit?: string
  decimals?: number
  palette?: "rising" | "risk"
  warn?: number | null
  danger?: number | null
  lowIsBad?: boolean
  size?: number
}>(), { min: 0, max: 100, unit: "", decimals: 1, palette: "rising", warn: null, danger: null, lowIsBad: false, size: 200 })

const id = uid("tg")
// chart area inside the recessed screen
const X0 = 44, X1 = 156, Y0 = 107, Y1 = 143
const GAP_S = STEP_S * 3

const color = computed(() => zoneColor(clamp((props.value - props.min) / (props.max - props.min), 0, 1), props))
const text = computed(() => props.value.toFixed(props.decimals))

// y range fits the readings, at least 5% of the gauge's scale so small wobbles stay small
const range = computed(() => {
  const values = props.points.map(([, value]) => value)
  let low = Math.min(...values), high = Math.max(...values)
  const least = (props.max - props.min) * 0.05
  if (high - low < least) { const mid = (high + low) / 2; low = mid - least / 2; high = mid + least / 2 }
  const pad = (high - low) * 0.12
  return { low: low - pad, high: high + pad }
})
// the chart spans the history there is (5 minutes at least, the hour at most), newest at the right edge
const span = computed(() => clamp(props.points.length ? props.points.at(-1)![0] - props.points[0][0] : 0, 300, WINDOW_S))
const x = (ts: number) => X1 - ((props.points.at(-1)![0] - ts) / span.value) * (X1 - X0)
const y = (value: number) => Y1 - ((value - range.value.low) / (range.value.high - range.value.low)) * (Y1 - Y0)

// one line per unbroken run: time the gauge was off screen shows as a gap, not a straight jump
const runs = computed(() => {
  const out: Point[][] = []
  for (const point of props.points) {
    const run = out.at(-1)
    if (run && point[0] - run.at(-1)![0] <= GAP_S) run.push(point)
    else out.push([point])
  }
  return out.map((run) => {
    const line = run.map(([ts, value], i) => `${i ? "L" : "M"} ${x(ts).toFixed(1)} ${y(value).toFixed(1)}`).join(" ")
    return { line, area: `${line} L ${x(run.at(-1)![0]).toFixed(1)} ${Y1} L ${x(run[0][0]).toFixed(1)} ${Y1} Z` }
  })
})
const end = computed(() => props.points.length ? { cx: x(props.points.at(-1)![0]), cy: y(props.points.at(-1)![1]) } : null)
const levels = computed(() => [{ value: props.warn, color: "var(--amber)" }, { value: props.danger, color: "var(--red)" }]
  .filter((level): level is { value: number; color: string } => level.value != null && level.value > range.value.low && level.value < range.value.high)
  .map((level) => ({ y: y(level.value), color: level.color })))

// change over the time shown, e.g. "+0.4 in 23m"
const change = computed(() => {
  const first = props.points[0], last = props.points.at(-1)
  if (!first || !last || last[0] - first[0] < 60) return "collecting"
  const rounded = Number((last[1] - first[1]).toFixed(props.decimals))
  const minutes = Math.round((last[0] - first[0]) / 60)
  return `${rounded > 0 ? "+" : ""}${rounded.toFixed(props.decimals)} in ${minutes >= 60 ? "1h" : `${minutes}m`}`
})
</script>

<template>
  <svg :width="size" :height="size" viewBox="0 0 200 200" class="select-none" role="img" :aria-label="`${label} ${text} ${unit}, ${change}`">
    <defs>
      <radialGradient :id="`${id}f`" cx="0.5" cy="0.4" r="0.65">
        <stop offset="0" style="stop-color: var(--gauge-face)" stop-opacity="0.75" />
        <stop offset="1" style="stop-color: var(--gauge-face)" stop-opacity="0" />
      </radialGradient>
      <filter :id="`${id}g`" x="-30%" y="-30%" width="160%" height="160%">
        <feGaussianBlur stdDeviation="2" result="b" />
        <feMerge><feMergeNode in="b" /><feMergeNode in="SourceGraphic" /></feMerge>
      </filter>
      <linearGradient :id="`${id}w`" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" style="stop-color: var(--gauge-edge)" />
        <stop offset="1" style="stop-color: var(--gauge-face)" stop-opacity="0.55" />
      </linearGradient>
      <linearGradient :id="`${id}a`" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" :style="{ stopColor: color }" stop-opacity="0.38" />
        <stop offset="1" :style="{ stopColor: color }" stop-opacity="0" />
      </linearGradient>
      <clipPath :id="`${id}c`"><rect :x="X0 - 2" :y="Y0 - 3" :width="X1 - X0 + 4" :height="Y1 - Y0 + 3" /></clipPath>
    </defs>

    <ChromeBezel layer="back" />
    <circle cx="100" cy="100" r="85" fill="var(--gauge-edge)" />
    <circle cx="100" cy="100" r="85" :fill="`url(#${id}f)`" />

    <text x="100" y="60" text-anchor="middle" fill="var(--gauge-ink)" font-family="IBM Plex Sans" font-weight="600" font-size="11" letter-spacing="1.5">{{ label.toUpperCase() }}</text>
    <text x="100" y="94" text-anchor="middle" font-family="IBM Plex Mono" font-weight="600" :filter="`url(#${id}g)`">
      <tspan :fill="color" font-size="26">{{ text }}</tspan><tspan fill="var(--gauge-ink)" fill-opacity="0.55" font-size="9" dx="3">{{ unit }}</tspan>
    </text>

    <rect x="40" y="103" width="120" height="44" rx="5" fill="var(--gauge-edge)" />
    <rect x="40" y="103" width="120" height="44" rx="5" :fill="`url(#${id}w)`" stroke="var(--gauge-ink)" stroke-opacity="0.12" stroke-width="1.2" />
    <rect x="41" y="104" width="118" height="3" rx="2" fill="#000" opacity="0.6" />
    <line :x1="X0" :x2="X1" :y1="(Y0 + Y1) / 2" :y2="(Y0 + Y1) / 2" stroke="var(--gauge-ink)" stroke-opacity="0.12" stroke-width="0.6" />
    <line v-for="level in levels" :key="level.color" :x1="X0" :x2="X1" :y1="level.y" :y2="level.y" :stroke="level.color" stroke-opacity="0.6" stroke-width="0.8" stroke-dasharray="2 2" />
    <g :clip-path="`url(#${id}c)`">
      <template v-for="(run, i) in runs" :key="i">
        <path :d="run.area" :fill="`url(#${id}a)`" />
        <path :d="run.line" fill="none" :stroke="color" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round" :filter="`url(#${id}g)`" />
      </template>
      <circle v-if="end" :cx="end.cx" :cy="end.cy" r="2.2" :fill="color" :filter="`url(#${id}g)`" />
    </g>

    <text x="100" y="164" text-anchor="middle" fill="var(--gauge-ink)" fill-opacity="0.55" font-family="IBM Plex Mono" font-size="10">{{ change }}</text>

    <ChromeBezel layer="glass" />
  </svg>
</template>
