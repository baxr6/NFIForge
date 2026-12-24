<script setup lang="ts">
import { computed, toRef } from "vue"
import { clamp, zoneColor } from "./geometry"
import { useSpring } from "./useSpring"

// bar gauge: a flat card, the reading over a thin progress bar, warn/danger levels as ticks on the bar; half as tall as wide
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

const at = (value: number) => clamp((value - props.min) / (props.max - props.min), 0, 1)
const shown = useSpring(toRef(props, "value"), 90, 14)
const color = computed(() => zoneColor(at(props.value), props))
// the reading stays in the text colour while all is well and takes the bar's colour at amber or red
const alarm = computed(() => color.value === "var(--amber)" || color.value === "var(--red)")
const text = computed(() => props.value.toFixed(props.decimals))
const ticks = computed(() => [{ value: props.warn, color: "var(--amber)" }, { value: props.danger, color: "var(--red)" }]
  .filter((tick): tick is { value: number; color: string } => tick.value != null && tick.value > props.min && tick.value < props.max)
  .map((tick) => ({ left: `${at(tick.value) * 100}%`, color: tick.color })))
// sizes on a 200-wide card, scaled to the size asked for
const px = (n: number) => `${(n * props.size) / 200}px`
</script>

<template>
  <div class="flex flex-col justify-center bg-raised border border-line select-none" role="img" :aria-label="`${label} ${text} ${unit}`"
    :style="{ width: px(200), height: px(100), padding: `0 ${px(14)}`, borderRadius: 'var(--radius)' }">
    <div class="text-dim truncate" :style="{ fontSize: px(13), lineHeight: 1.2 }">{{ label }}</div>
    <div class="num font-semibold whitespace-nowrap" :style="{ fontSize: px(30), lineHeight: 1.15, marginTop: px(2), color: alarm ? color : 'var(--text)' }">
      {{ text }}<span class="text-dim font-normal" :style="{ fontSize: px(13), marginLeft: px(4) }">{{ unit }}</span>
    </div>
    <div class="relative" :style="{ height: px(6), marginTop: px(10) }">
      <div class="absolute inset-0 rounded-full" style="background: var(--line)" />
      <div class="absolute inset-y-0 left-0 rounded-full" :style="{ width: `${at(shown) * 100}%`, background: color }" />
      <div v-for="tick in ticks" :key="tick.color" class="absolute" :style="{ left: tick.left, top: px(-4), bottom: px(-4), width: px(1.5), background: tick.color }" />
    </div>
  </div>
</template>
