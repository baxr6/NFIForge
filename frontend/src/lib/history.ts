import { computed, ref, shallowRef, watch } from "vue"
import { once } from "@/lib/shared"
import type { Trade } from "@/lib/trades"
import { useLive, type BotState } from "@/stores/live"

// closed trades of every bot, shared by the History and Analytics pages and the charts' trade marks: read once, closes
// since then added from the live state
export type Row = Trade & { _bot: string; _nfi: boolean }

export const useHistory = once(() => {
  const live = useLive()
  // thousands of trades, only ever replaced whole: no deep reactivity
  const read = shallowRef<{ bots: string[]; rows: Row[] }>({ bots: [], rows: [] })
  const loading = ref(false)
  let asked = 0
  const row = (trade: Trade, bot: BotState): Row => ({ ...trade, _bot: bot.name, _nfi: !!bot.is_nfi })
  const id = (trade: Row) => `${trade._bot}|${trade.trade_id}|${trade.open_timestamp}`  // ids start again on a fresh database

  async function load() {
    const ticket = ++asked
    loading.value = true
    // every bot at once
    const lists = await Promise.all(Object.values(live.bots).map(async (bot) => {
      const response = await fetch(`/api/bots/${encodeURIComponent(bot.name)}/history`).catch(() => null)
      return { bot: bot.name, rows: response?.ok ? ((await response.json()) as Trade[]).map((trade) => row(trade, bot)) : null }
    }))
    if (ticket !== asked) return  // asked again meanwhile
    read.value = { bots: lists.filter((list) => list.rows).map((list) => list.bot), rows: lists.flatMap((list) => list.rows ?? []) }
    loading.value = false
  }
  // again when a bot is added or removed, or its trades are first known (it was down, NFIForge just started)
  watch(() => Object.values(live.bots).filter((bot) => bot.trades).map((bot) => bot.name).join(), load, { immediate: true })

  const all = computed(() => {
    const known = new Set(read.value.rows.map(id))
    const since = Object.values(live.bots).filter((bot) => read.value.bots.includes(bot.name))
      .flatMap((bot) => ((bot.trades?.trades ?? []) as Trade[]).filter((trade) => !trade.is_open).map((trade) => row(trade, bot)))
      .filter((trade) => !known.has(id(trade)))
    return [...since, ...read.value.rows].sort((left, right) => (right.close_timestamp ?? 0) - (left.close_timestamp ?? 0))
  })
  return { all, loading, load }
})
