<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref } from "vue"
import Gauge from "@/components/gauges/Gauge.vue"
import { gaugeById } from "@/lib/gauges"
import { useTrading } from "@/lib/trading"
import { useSettings } from "@/stores/settings"

// gauge cluster for some gauge groups (Trading: risk + market, Bot Health: bot); each gauge follows its on/off switch
// in settings and all of them are sized to fit the box
const props = withDefaults(defineProps<{ groups?: string[] }>(), { groups: () => ["risk", "market"] })
const trading = reactive(useTrading())
const settings = useSettings()

const values = computed<Record<string, number>>(() => ({
  exchange_ms: trading.bot?.latency_ms ?? 0,
  loop_s: trading.bot?.loop_s ?? 0,
  btc_rsi: trading.pulse?.rsi_4h ?? 50,
  stake_used: trading.stakeUsed,
  slots_used: trading.slotsUsed,
  drawdown: trading.drawdown,
  liq_distance: trading.liqNearest?.dist ?? 60,
}))
// history key per gauge for the trend look: one per bot, BTC RSI shared; none until the bot has sent the figure
const trendKeys = computed<Record<string, string | null>>(() => {
  const bot = trading.bot
  const per = (id: string, ready: unknown) => (ready != null && trading.picked ? `${trading.picked}/${id}` : null)
  return {
    exchange_ms: per("exchange_ms", bot?.latency_ms),
    loop_s: per("loop_s", bot?.loop_s),
    btc_rsi: trading.pulse?.rsi_4h != null ? "btc_rsi" : null,
    stake_used: per("stake_used", bot?.balance && bot?.status),
    slots_used: per("slots_used", bot?.config && bot?.status),
    drawdown: per("drawdown", bot?.profit?.current_drawdown),
    liq_distance: per("liq_distance", bot?.status),
  }
})
const shown = computed(() => Object.keys(values.value).filter((id) => settings.gauge(id).enabled && props.groups.includes(gaugeById[id]?.group)))

// biggest gauge that fits n of them in w x h with a gap between them: squares, or half-height cards when all use the bar look
const box = ref<HTMLDivElement>()
const width = ref(0), height = ref(0)
const GAP = 12, MIN = 84, MAX = 230, MAX_BAR = 300
const tall = computed(() => (shown.value.every((id) => (settings.gauge(id).style ?? gaugeById[id].style) === "bar") ? 0.5 : 1))
const size = computed(() => {
  const count = shown.value.length
  if (!count || !width.value || !height.value) return 150
  let best = MIN
  for (let rows = 1; rows <= count; rows++) {
    const cols = Math.ceil(count / rows)
    const side = Math.min((width.value - GAP * (cols - 1)) / cols, (height.value - GAP * (rows - 1)) / rows / tall.value)
    best = Math.max(best, Math.floor(side))
  }
  return Math.min(tall.value < 1 ? MAX_BAR : MAX, best)
})

let resizeObserver: ResizeObserver | null = null
onMounted(() => {
  resizeObserver = new ResizeObserver(([entry]) => { width.value = entry.contentRect.width; height.value = entry.contentRect.height })
  resizeObserver.observe(box.value!)
})
onBeforeUnmount(() => resizeObserver?.disconnect())
</script>

<template>
  <div class="panel carbon p-3 h-full min-h-[180px] lg:min-h-0">
    <!-- bot gauges on Bot Health follow the bot picked on Trading: name it -->
    <div v-if="props.groups.includes('bot') && trading.picked" class="text-xs text-dim -mt-1 mb-1">{{ trading.picked }}</div>
    <div ref="box" class="h-full flex flex-wrap justify-center content-center" :style="{ gap: `${GAP}px` }">
      <Gauge v-for="id in shown" :key="id" :id="id" :value="values[id]" :size="size" :trend-key="trendKeys[id]" />
    </div>
  </div>
</template>
