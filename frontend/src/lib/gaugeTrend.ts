import { shallowRef, type ShallowRef } from "vue"

// the last hour of each gauge's readings, for the trend look; kept in this browser tab only, so it starts empty after a reload
export const WINDOW_S = 3600
export const STEP_S = 15
export type Point = [ts: number, value: number]

const trends = new Map<string, ShallowRef<Point[]>>()

export function trendOf(key: string): ShallowRef<Point[]> {
  let points = trends.get(key)
  if (!points) trends.set(key, (points = shallowRef([])))
  return points
}

// one point per STEP_S: a reading inside the step updates the newest point; older than the window drops off
export function record(key: string, value: number, now = Date.now() / 1000) {
  if (!Number.isFinite(value)) return
  const points = trendOf(key)
  const kept = points.value.filter(([ts]) => ts > now - WINDOW_S)
  const last = kept.at(-1)
  if (last && now - last[0] < STEP_S) kept[kept.length - 1] = [last[0], value]
  else kept.push([now, value])
  points.value = kept
}
