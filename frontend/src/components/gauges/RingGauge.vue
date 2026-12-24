<script setup lang="ts">
import { computed, toRef } from "vue"
import { clamp, pt, zoneColor } from "./geometry"
import { useSpring } from "./useSpring"

// ring gauge: a thick ring filling clockwise from the top round a solid disc of the same colour with the number on it;
// the rest of the ring thinner in the brand colour, warn/danger levels as ticks across the ring, the name underneath
const props = withDefaults(defineProps<{
  value: number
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

// filled ring: radius and width; the rest is thinner, flush with its outer edge; drawn round (100, 100), moved up for the name
const R = 72, W = 14, REST_W = 7, DISC = 54
const REST_R = R + (W - REST_W) / 2
const LEN = 2 * Math.PI * R, REST_LEN = 2 * Math.PI * REST_R

const at = (value: number) => clamp((value - props.min) / (props.max - props.min), 0, 1)
const shown = useSpring(toRef(props, "value"), 90, 14)
const fraction = computed(() => at(shown.value))
const color = computed(() => zoneColor(at(props.value), props))
const text = computed(() => props.value.toFixed(props.decimals))
const ticks = computed(() => [{ value: props.warn, color: "var(--amber)" }, { value: props.danger, color: "var(--red)" }]
  .filter((tick): tick is { value: number; color: string } => tick.value != null && tick.value > props.min && tick.value < props.max)
  .map((tick) => {
    const angle = at(tick.value) * 360
    const [x1, y1] = pt(angle, R - W / 2 - 3), [x2, y2] = pt(angle, R + W / 2 + 3)
    return { x1, y1, x2, y2, color: tick.color }
  }))
</script>

<template>
  <svg :width="size" :height="size" viewBox="0 0 200 200" class="select-none" role="img" :aria-label="`${label} ${text} ${unit}`">
    <g transform="translate(0 -8)">
      <circle cx="100" cy="100" :r="REST_R" fill="none" stroke="var(--brand-a)" stroke-opacity="0.55" :stroke-width="REST_W"
        :stroke-dasharray="`${(1 - fraction) * REST_LEN} ${REST_LEN}`" :stroke-dashoffset="-fraction * REST_LEN" transform="rotate(-90 100 100)" />
      <circle cx="100" cy="100" :r="R" fill="none" :stroke="color" :stroke-width="W"
        :stroke-dasharray="`${fraction * LEN} ${LEN}`" transform="rotate(-90 100 100)" />
      <template v-for="tick in ticks" :key="tick.color">
        <line :x1="tick.x1" :y1="tick.y1" :x2="tick.x2" :y2="tick.y2" stroke="var(--void)" stroke-width="5" />
        <line :x1="tick.x1" :y1="tick.y1" :x2="tick.x2" :y2="tick.y2" :stroke="tick.color" stroke-width="2.2" />
      </template>
      <circle cx="100" cy="100" :r="DISC" :fill="color" />
      <text x="100" :y="unit ? 104 : 111" text-anchor="middle" fill="var(--void)" font-family="IBM Plex Sans" font-weight="700"
        :font-size="text.length > 4 ? 25 : 31">{{ text }}</text>
      <text v-if="unit" x="100" y="123" text-anchor="middle" fill="var(--void)" fill-opacity="0.75" font-family="IBM Plex Sans"
        font-weight="600" font-size="12">{{ unit }}</text>
    </g>
    <text x="100" y="192" text-anchor="middle" fill="var(--text-dim)" font-family="IBM Plex Sans" font-size="13">{{ label }}</text>
  </svg>
</template>
