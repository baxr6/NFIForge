import { ref, watch } from "vue"
import type { Settings } from "@/stores/settings"

// themes from the server (themes.py): hex colours for the css variables, applied one by one on <html>, and
// optional logo / background / tab icon images that the server itself serves
export type Colours = Record<string, string>
export type Mode = "dark" | "light"
export type Slot = "logo" | "background" | "background-dark" | "icon"
export type Images = Partial<Record<Slot, string>>
export type Theme = {
  id: string; name: string; author: string; license: string; description: string; builtin: boolean; file?: string
  radius: number | null; backgroundShade: number | null; modes: Partial<Record<Mode, Colours>>
  colorBlind: Partial<Record<Mode, Colours>>; images: Images; warnings: string[]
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
// only the server's own image addresses (themes.py), so a theme can never point the page anywhere else
const IMAGE = /^\/api\/themes\/[a-z0-9][a-z0-9-]{0,39}\/(?:logo|background|background-dark|icon)\?v=\d+$/
const image = (images: Images | undefined, slot: Slot) => (IMAGE.test(images?.[slot] ?? "") ? images![slot]! : "")
// the look on this page now, at first the one theme-boot.js put there. kept here, not read back from storage: every tab
// saves there, so another tab's change would look like it was already on this page
let onPage = document.documentElement.dataset.painted ? localStorage.getItem(SAVED) ?? "" : ""
// the sidebar's logo: the theme's, else the standard one
export const logo = ref(image(JSON.parse(onPage || "{}").images, "logo") || "/logo.png")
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

function apply(colours: Colours, scheme: Mode, radius: number | null, images: Images, shade: number | null) {
  const look = JSON.stringify({ colours, scheme, radius, images, shade })
  if (look === onPage) return
  onPage = look
  const root = document.documentElement
  for (const [token, value] of Object.entries(colours)) {
    if (TOKEN.test(token) && HEX.test(value)) root.style.setProperty(`--${token}`, value)
  }
  if (Number.isInteger(radius)) root.style.setProperty("--radius", `${radius}px`)
  else root.style.removeProperty("--radius")
  root.style.colorScheme = scheme
  // a background picture under a veil of the page colour (backgroundShade, 0.75 when not set) so text stays readable
  // the dark look's own picture when the theme has one, else the one background for both
  const background = (scheme === "dark" && image(images, "background-dark")) || image(images, "background")
  const veil = (colours.void ?? "") + Math.round((shade ?? 0.75) * 255).toString(16).padStart(2, "0")
  if (background && HEX.test(veil)) root.style.setProperty("--bg-image", `linear-gradient(${veil}, ${veil}), url("${background}")`)
  else root.style.removeProperty("--bg-image")
  logo.value = image(images, "logo") || "/logo.png"
  document.querySelector('link[rel="icon"]')?.setAttribute("href", image(images, "icon") || "/favicon.png")
  if (HEX.test(colours.panel ?? "")) document.querySelector('meta[name="theme-color"]')?.setAttribute("content", colours.panel!)
  try { localStorage.setItem(SAVED, look) } catch { /* storage blocked: the standard look shows for a moment on the next load */ }
  paint.value++
}

// the settings' theme, mode and colour-blind switch, kept on the page as they change (here or on another device)
export function watchTheme(settings: () => Settings | null) {
  let asked = ""  // a theme not on the list: maybe added on another device since, so the list is fetched again, once
  watch([() => settings()?.theme, () => settings()?.mode, () => settings()?.colorblind, themes, systemLight], () => {
    const s = settings()
    if (!s || !themes.value.length) return
    const picked = themes.value.find((one) => one.id === s.theme)
    if (!picked && s.theme && s.theme !== asked) {
      asked = s.theme
      loadThemes()
      return
    }
    if (picked) asked = ""
    const theme = picked ?? themes.value.find((one) => one.id === STANDARD)
    if (!theme) return
    const mode = modeOf(theme, s.mode)
    const colours = { ...theme.modes[mode], ...(s.colorblind ? theme.colorBlind[mode] : {}) }
    apply(colours, mode, theme.radius, theme.images ?? {}, theme.backgroundShade ?? null)
  }, { immediate: true })
}
