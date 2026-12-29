import { onBeforeUnmount, onMounted, ref, watch, computed } from "vue"
import { storeToRefs } from "pinia"
import { pair } from "@/lib/orderflowState"
import { useLive } from "@/stores/live"

// the latest book sample (dom, depth chart) and trades (tape) of the Order Flow pair, polled every second while a panel
// shows them
export type BookNow = {
  pending: boolean
  stale?: boolean
  step?: number
  book?: { ts: number; bids: [number, number][]; asks: [number, number][]; wall_usd: number; step: number } | null
  traded?: [number, number, number][]  // stored row, bought, sold today (utc)
  last?: [number, number, number, boolean] | null  // the latest trade: ms, price, amount, taker bought
}

export type TapeNow = {
  pending: boolean
  trades?: [number, number, number, boolean][]  // ms, price, amount, taker bought; oldest first
  big_usd?: number
  step?: number  // price row size (sets the decimals)
}

export const useBookNow = () => usePairPoll<BookNow>("book")
export const useTape = () => usePairPoll<TapeNow>("tape")

function usePairPoll<T>(what: "book" | "tape") {
  const live = useLive()
  const { picked } = storeToRefs(live)
  const bot = computed(() => live.bots[picked.value ?? ""] ?? Object.values(live.bots)[0])
  const data = ref<T | null>(null)
  const error = ref("")
  const source = () => `${bot.value?.name}|${pair.value}`
  let timer = 0, asking = ""
  async function load() {
    const asked = source()
    if (!bot.value || !pair.value || asked === asking) return
    asking = asked
    try {
      const query = new URLSearchParams({ bot: bot.value.name, pair: pair.value })
      const response = await fetch(`/api/orderflow/${what}?${query}`)
      if (!response.ok) throw new Error((await response.json().catch(() => ({}))).detail ?? response.statusText)
      const body = await response.json()
      if (asked !== source()) return  // another pair by now
      data.value = body
      error.value = ""
    } catch (e) {
      if (asked === source()) error.value = String((e as Error).message ?? e)
    } finally {
      if (asked === asking) asking = ""
    }
  }
  watch([() => bot.value?.name, pair], () => { data.value = null; load() })
  onMounted(() => { load(); timer = window.setInterval(load, 1000) })
  onBeforeUnmount(() => clearInterval(timer))
  return { data, error }
}
