<script setup lang="ts">
import { computed, onBeforeUnmount, watch } from "vue"
import AnalogGauge from "./AnalogGauge.vue"
import RingGauge from "./RingGauge.vue"
import SegmentGauge from "./SegmentGauge.vue"
import TrendGauge from "./TrendGauge.vue"
import { gaugeById } from "@/lib/gauges"
import { STEP_S, record, trendOf } from "@/lib/gaugeTrend"
import { useSettings } from "@/stores/settings"

// any gauge by id: looks up its definition and the user's on/off + thresholds; renders nothing when switched off.
// trendKey names its history for the trend look (per bot where it differs); none until the value is real
const props = withDefaults(defineProps<{ id: string; value: number; size?: number; trendKey?: string | null }>(), { size: 200, trendKey: null })
const settings = useSettings()
const def = computed(() => gaugeById[props.id])
const cfg = computed(() => settings.gauge(props.id))
const style = computed(() => cfg.value.style ?? def.value?.style)
const palette = computed(() => def.value?.palette ?? (cfg.value.warn != null && !def.value?.lowIsBad ? "risk" : "rising"))
const points = computed(() => (props.trendKey ? trendOf(props.trendKey).value : []))

// every shown gauge keeps its history whatever its look, so switching to trend has a line straight away
function sample() {
  if (props.trendKey && def.value && cfg.value.enabled) record(props.trendKey, props.value)
}
watch(() => [props.trendKey, props.value], sample, { immediate: true })
const timer = setInterval(sample, STEP_S * 1000)
onBeforeUnmount(() => clearInterval(timer))
</script>

<template>
  <template v-if="def && cfg.enabled">
    <AnalogGauge v-if="style === 'analog'" :value="value" :min="def.min" :max="def.max" :label="def.label" :unit="def.unit"
      :decimals="def.decimals" :majors="def.majors ?? 6" :warn="cfg.warn" :danger="cfg.danger" :low-is-bad="def.lowIsBad" :size="size" />
    <TrendGauge v-else-if="style === 'trend'" :value="value" :points="points" :min="def.min" :max="def.max" :label="def.label" :unit="def.unit"
      :decimals="def.decimals" :palette="palette" :warn="cfg.warn" :danger="cfg.danger" :low-is-bad="def.lowIsBad" :size="size" />
    <RingGauge v-else-if="style === 'ring'" :value="value" :min="def.min" :max="def.max" :label="def.label" :unit="def.unit"
      :decimals="def.decimals" :palette="palette" :warn="cfg.warn" :danger="cfg.danger" :low-is-bad="def.lowIsBad" :size="size" />
    <SegmentGauge v-else :value="value" :min="def.min" :max="def.max" :label="def.label" :unit="def.unit"
      :decimals="def.decimals" :palette="palette" :warn="cfg.warn" :danger="cfg.danger" :low-is-bad="def.lowIsBad" :size="size" />
  </template>
</template>
