import { filledOrders, isEntry, type Order, type Trade } from "@/lib/trades"

// ===========================================================================
// SHOCK: what the open book does if every coin moves m (0.1 = +10 %) from here. a trade that crosses its
// liquidation price loses all the margin left in it; fees and funding left out
// ===========================================================================
export function shock(open: Trade[], move: number) {
  let change = 0
  const liquidated: string[] = []
  for (const trade of open) {
    const price = trade.current_rate, amount = trade.amount
    if (!price || !amount) continue
    const dir = trade.is_short ? -1 : 1
    const shockedPrice = price * (1 + move)
    const liq = trade.liquidation_price
    if (liq && (dir > 0 ? shockedPrice <= liq : shockedPrice >= liq)) {
      change -= (trade.stake_amount ?? 0) + (trade.profit_abs ?? 0)
      liquidated.push(trade.pair.split("/")[0])
    } else change += dir * amount * (shockedPrice - price)
  }
  return { change, liquidated }
}

// ===========================================================================
// LADDER: a trade's filled orders grouped by the level they belong to (nfi grind tags, manual adds), with the
// margin put in and taken out at each
// ===========================================================================
export type Level = { level: string; buys: number; marginIn: number; sells: number; marginOut: number }

function levelOf(order: Order, entry: boolean, first: boolean): string {
  if (first) return "first entry"
  // nfi exit tags carry extra numbers after the tag ("grind_2_exit 53")
  const tag = String(order.ft_order_tag ?? "").trim().split(/\s+/)[0]
  const grind = /^grind_(\d+)_(entry|exit)$/.exec(tag)
  if (grind) return `grind_${grind[1]}`
  const derisk = /^derisk_level_(\d+)$/.exec(tag)
  if (derisk) return `derisk ${derisk[1]}`
  if (tag === "buyback_1_entry" || tag === "buyback_1_exit") return "buyback_1"
  if (tag === "rebuy_entry") return "rebuy"
  if (tag === "force_entry") return "manual add"
  if (tag === "force_exit") return "manual exit"
  return entry ? "add" : tag ? `exit ${tag}` : "partial exit"
}

export function ladder(trade: Trade): Level[] {
  const lev = trade.leverage || 1
  const out = new Map<string, Level>()
  const orders = filledOrders(trade)
  orders.forEach((order, index) => {
    const entry = isEntry(trade, order)
    // the closing order of a closed trade isn't a level
    if (!entry && !trade.is_open && index === orders.length - 1) return
    const name = levelOf(order, entry, index === 0)
    const level = out.get(name) ?? { level: name, buys: 0, marginIn: 0, sells: 0, marginOut: 0 }
    const margin = ((order.filled ?? order.amount ?? 0) * (order.safe_price ?? 0)) / lev
    if (entry) { level.buys++; level.marginIn += margin } else { level.sells++; level.marginOut += margin }
    out.set(name, level)
  })
  return [...out.values()]
}

// nfi's grind buys, and which still hold coins, kept the way nfi keeps them: orders in id order, each entry joins its
// level; an exit or derisk tagged with entry ids ("grind_1_derisk 1029 1022") sells that many of the level's oldest
// entries (the api has no order ids, nfi's all / oldest / keep_latest modes all sell the oldest), an untagged one sells
// the level, derisk_global sells every level. system_v4_1 counts the first entry as grind_1
export type GrindBuy = { level: string; order: Order; held: boolean }
export type OpenGrind = { level: string; amount: number; price: number }
const LEVEL = /^(grind_\d+|buyback_\d+|rebuy)_(entry|exit|derisk)$/
export function grindBuys(trade: Trade, firstIsGrind = false): GrindBuy[] {
  const buys: GrindBuy[] = []
  // freqtrade's filled orders: closed, or cancelled after a part fill
  const orders = ((trade.orders ?? []) as Order[]).filter((order) => !order.is_open && (order.filled ?? 0) > 0)
  orders.forEach((order, index) => {
    const tag = String(order.ft_order_tag ?? "")
    if (isEntry(trade, order)) {
      // an entry tag can carry a suffix after the level ("grind_1_entry g28")
      const match = LEVEL.exec(tag.split(" ")[0])
      const level = index === 0 ? (firstIsGrind ? "grind_1" : "") : match?.[2] === "entry" ? match[1] : ""
      if (level) buys.push({ level, order, held: true })
      return
    }
    const [first, ...ids] = tag.split(" ")
    const match = LEVEL.exec(first)
    if (first !== "derisk_global" && (!match || match[2] === "entry")) return
    const open = buys.filter((buy) => buy.held && (!match || buy.level === match[1]))
    const sold = match && ids.length && ids.every((id) => /^[1-9]\d*$/.test(id)) ? ids.length : Infinity
    open.slice(0, sold).forEach((buy) => { buy.held = false })
  })
  // a closed trade holds nothing (its closing exit isn't a grind's)
  if (trade.is_open === false) buys.forEach((buy) => { buy.held = false })
  return buys
}

// the levels still holding coins: amount and average buy price
export function openGrinds(trade: Trade, firstIsGrind = false): OpenGrind[] {
  const out = new Map<string, { amount: number; cost: number }>()
  for (const { level, order, held } of grindBuys(trade, firstIsGrind)) {
    if (!held) continue
    const sum = out.get(level) ?? { amount: 0, cost: 0 }
    sum.amount += order.filled ?? 0
    sum.cost += (order.filled ?? 0) * (order.safe_price ?? 0)
    out.set(level, sum)
  }
  return [...out].map(([level, { amount, cost }]) => ({ level, amount, price: cost / amount }))
}

// why nfi made a grind buy: the last reason it logged for that level in the 2 minutes before the order (the log line
// comes just before it); rows = /grind-reasons, oldest first
export type GrindReason = [ts: number, level: string, reason: string]
export function grindReason(buy: GrindBuy, rows: GrindReason[]): string {
  const placed = (buy.order.order_timestamp ?? 0) / 1000
  return rows.filter(([ts, level]) => level === buy.level && ts <= placed + 5 && ts > placed - 120).at(-1)?.[2] ?? ""
}

// one open grind's profit at a price, as NFI's "Grind profit": vs the grind's own buy price, no fees, no leverage
export function grindProfit(trade: Trade, held: { price: number }, price: number): number | null {
  if (!held.price || !price) return null
  return ((trade.is_short ? -1 : 1) * (price - held.price) / held.price) * 100
}

// short form for a table cell: "grind_1×2 · grind_3"
export function ladderShort(trade: Trade): string {
  return ladder(trade)
    .filter((level) => level.buys && level.level !== "first entry")
    .map((level) => `${level.level}${level.buys > 1 ? `×${level.buys}` : ""}`)
    .join(" · ")
}
