// nfi's grind entry conditions: what its own code calls each one, [long, short]. newer ones have no name there
const GRIND_CONDITIONS: Record<string, [string, string]> = {
  g0: ["the entry signal itself", "the entry signal itself"],
  g1: ["AROONU dip + EMA_16 drop", "AROONU rally + EMA_16 rise"],
  g2: ["EMA 26/12 divergence + BBL", "EMA 12/26 divergence + BBU"],
  g3: ["AROONU_15m dip + EMA_12 drop", "AROONU_15m rally + EMA_12 rise"],
  g4: ["multi-TF RSI + EMA_26 + BBL", "multi-TF RSI + EMA_26 + BBU"],
  g5: ["deep dip + EMA 9/20", "rally top + EMA 9/20"],
  g6: ["RSI_20 falling + SMA_16 drop", "RSI_20 rising + SMA_16 rise"],
  g7: ["WILLR deep + BBB wide", "WILLR overbought + BBB wide"],
  g8: ["EMA 26/12 gap wide + 1h low", "EMA 12/26 gap wide + 1h high"],
  g9: ["pullback recovery", "pullback fade"],
  g10: ["RSI_14 divergence vs 1h", "RSI_14 divergence vs 1h"],
  g11: ["multi-TF RSI + SMA_30 + BBL", "multi-TF RSI + SMA_30 + BBU"],
  g12: ["EMA 26/12 divergence + close_max_48", "EMA 12/26 divergence + close_min_48"],
  g13: ["SMA 9/21 cross + EMA_100 drop", "SMA 9/21 cross down + EMA_100 rise"],
  g14: ["SMA 9/21 cross + 4h uptrend", "SMA 9/21 cross down + 4h downtrend"],
  g15: ["deep loss recovery", "deep loss recovery"],
  g16: ["EMA_12 drop + BBL", "EMA_12 rise + BBU"],
  g17: ["StochRSI + EMA_20 drop", "StochRSI + EMA_20 rise"],
  g18: ["moderate loss recovery", "moderate loss recovery"],
  g19: ["EMA 26/12 wide gap", "EMA 12/26 wide gap"],
  g4_fb1: ["fallback", "fallback"],
  g4_fb2: ["fallback", "fallback"],
  g5_fb1: ["fallback", "fallback"],
  g5_liq1: ["price near liquidation", "price near liquidation"],
  g5_liq2: ["price near liquidation", "price near liquidation"],
  g_pre_derisk: ["buy ahead of a de-risk", "sell ahead of a de-risk"],
}
export const grindCondition = (reason: string, short: boolean) => GRIND_CONDITIONS[reason]?.[short ? 1 : 0] ?? ""

// nfi entry tag -> mode name; shorts are the long ranges + 500
const LONG_MODES: [number, number, string][] = [
  [1, 13, "normal"], [21, 26, "pump"], [41, 53, "quick"], [61, 68, "rebuy"], [81, 82, "high profit"],
  [101, 110, "rapid"], [120, 120, "grind"], [121, 121, "btc"], [141, 145, "top coins"], [161, 173, "scalp"],
]

export function nfiMode(tag: string | null | undefined): string | null {
  const first = Number((tag ?? "").trim().split(/\s+/)[0])
  if (!Number.isFinite(first) || first <= 0) return null
  const base = first > 500 ? first - 500 : first
  return LONG_MODES.find(([low, high]) => base >= low && base <= high)?.[2] ?? null
}
