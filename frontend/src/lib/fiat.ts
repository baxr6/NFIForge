import { computed, effectScope, ref, watch } from "vue"
import { useSettings } from "@/stores/settings"

type Rate = { currency: string; rate: number; ts: number; source: string; reference_date?: string }
const names = new Intl.DisplayNames("en-US", { type: "currency", fallback: "none" })

function formatter(currency: string, signDisplay: "auto" | "always" = "auto") {
  return new Intl.NumberFormat("en-US", { style: "currency", currency, signDisplay })
}

export function currencyLabel(code: string) {
  const name = names.of(code)
  const symbol = formatter(code).formatToParts(0).find((part) => part.type === "currency")?.value
  return `${code}${name && name !== code ? ` — ${name}` : ""}${symbol && symbol !== code ? ` (${symbol})` : ""}`
}

const rate = ref<Rate | null>(null)
const now = ref(Date.now())
const loading = ref(false)
let started = false
let requestId = 0

async function load(cur: string | null | undefined) {
  const id = ++requestId
  if (rate.value?.currency !== cur) rate.value = null
  loading.value = !!cur
  if (!cur) return
  const data = await fetch(`/api/fx/${cur}`).then((response) => (response.ok ? response.json() : null)).catch(() => null)
  if (id !== requestId) return
  rate.value = data?.rate ?? null
  now.value = Date.now()
  loading.value = false
}

export function useFiat(quote: () => string) {
  const settings = useSettings()
  const cur = () => settings.s?.fiat
  if (!started) {
    started = true
    // detached so the watch outlives the card that first asked
    effectScope(true).run(() => watch(cur, load, { immediate: true }))
    setInterval(() => load(cur()), 60000)
  }
  const enabled = computed(() => quote() === "USDT" && !!cur())
  const active = computed(() => (enabled.value && rate.value?.currency === cur() ? rate.value : null))

  function convert(value: number | null | undefined, signed = false) {
    if (!active.value || value == null || !Number.isFinite(value)) return ""
    const { currency, rate } = active.value
    const parts = formatter(currency, signed ? "always" : "auto").formatToParts(value * rate)
    const text = parts.map((part) => part.value).join("")
    return parts.some((part) => part.type === "currency" && part.value === currency) ? text : `${text} ${currency}`
  }

  return {
    on: computed(() => !!active.value),
    unavailable: computed(() => enabled.value && !active.value && !loading.value),
    rate: computed(() => active.value),  // for files: the number, not the text
    amount: (value: number | null | undefined) => convert(value),
    change: (value: number | null | undefined) => convert(value, true),
    note: computed(() => {
      if (!active.value) return ""
      const { currency, rate, source, ts, reference_date } = active.value
      const ago = Math.max(0, Math.round((now.value - ts * 1000) / 1000))
      const shownRate = rate.toLocaleString("en-US", { maximumSignificantDigits: 10 })
      return `1 USDT ${reference_date ? "≈" : "="} ${shownRate} ${currency} · ${source} · ${ago < 90 ? `${ago}s` : `${Math.round(ago / 60)}m`} ago`
    }),
  }
}
