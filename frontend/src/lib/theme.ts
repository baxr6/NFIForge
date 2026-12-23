import { ref, watch } from "vue"
import type { Settings } from "@/stores/settings"

// colour themes from the server (themes.py): hex colours for the css variables, applied one by one on <html>
export type Colours = Record<string, string>
export type Mode = "dark" | "light"
export type Theme = {
  id: string; name: string; author: string; license: string; description: string; builtin: boolean; file?: string
  radius: number | null; modes: Partial<Record<Mode, Colours>>; colorBlind: Partial<Record<Mode, Colours>>; warnings: string[]
}

export const STANDARD = "nfiforge-dark"
export const themes = ref<Theme[]>([])
export const problems = ref<{ file: string; reason: string }[]>([])
export const loadError = ref("")
// goes up when the colours change, so open charts (which read the colours once) are drawn again
export const paint = ref(0)

// same checks as theme-boot.js: a token name and a hex colour, nothing else reaches the page
const TOKEN = /^[a-z][a-z-]*$/
const HEX = /^#[0-9a-f]{6}(?:[0-9a-f]{2})?$/
const SAVED = "nfiforge-colours"
const light = matchMedia("(prefers-color-scheme: light)")
const systemLight = ref(light.matches)
light.addEventListener("change", (event) => { systemLight.value = event.matches })

export async function loadThemes() {
  try {
    const response = await fetch("/api/themes")
    if (!response.ok) throw new Error(`could not load themes (${response.status})`)
    const body: { themes: Theme[]; problems: { file: string; reason: string }[] } = await response.json()
    themes.value = body.themes
    problems.value = body.problems
    loadError.value = ""
  } catch (error) {
    loadError.value = error instanceof Error ? error.message : "could not load themes"
  }
}

// the mode a theme is shown in: the setting (system = the device's), or the only one the theme has
export function modeOf(theme: Theme, setting: Settings["mode"]): Mode {
  const want: Mode = setting === "system" ? (systemLight.value ? "light" : "dark") : setting ?? "dark"
  return theme.modes[want] ? want : theme.modes.dark ? "dark" : "light"
}

function apply(colours: Colours, scheme: Mode, radius: number | null) {
  const saved = JSON.stringify({ colours, scheme, radius })
  if (saved === localStorage.getItem(SAVED) && document.documentElement.dataset.painted) return
  const root = document.documentElement
  for (const [token, value] of Object.entries(colours)) {
    if (TOKEN.test(token) && HEX.test(value)) root.style.setProperty(`--${token}`, value)
  }
  if (Number.isInteger(radius)) root.style.setProperty("--radius", `${radius}px`)
  else root.style.removeProperty("--radius")
  root.style.colorScheme = scheme
  root.dataset.painted = "1"
  if (HEX.test(colours.panel ?? "")) document.querySelector('meta[name="theme-color"]')?.setAttribute("content", colours.panel!)
  localStorage.setItem(SAVED, saved)
  paint.value++
}

// the settings' theme, mode and colour-blind switch, kept on the page as they change (here or on another device)
export function watchTheme(settings: () => Settings | null) {
  watch([() => settings()?.theme, () => settings()?.mode, () => settings()?.colorblind, themes, systemLight], () => {
    const s = settings()
    if (!s || !themes.value.length) return
    const theme = themes.value.find((one) => one.id === s.theme) ?? themes.value.find((one) => one.id === STANDARD)
    if (!theme) return
    const mode = modeOf(theme, s.mode)
    apply({ ...theme.modes[mode], ...(s.colorblind ? theme.colorBlind[mode] : {}) }, mode, theme.radius)
  }, { immediate: true })
}

// a theme as a file someone else can import (the server's own format)
export function exportFile(theme: Theme): string {
  const text = Object.fromEntries((["name", "author", "license", "description"] as const).filter((key) => theme[key]).map((key) => [key, theme[key]]))
  const id = theme.builtin ? `my-${theme.id.replace(/^nfiforge-/, "")}` : theme.id
  return JSON.stringify({ nfiforgeTheme: 1, id, ...text, modes: theme.modes, colorBlind: theme.colorBlind, ...(theme.radius == null ? {} : { radius: theme.radius }) }, null, 2) + "\n"
}
