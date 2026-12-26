// the colours this browser used last, put on the page before the app loads so it opens without a flash of the
// standard look; same checks as lib/theme.ts (a token name and a hex colour, nothing else)
try {
  const saved = JSON.parse(localStorage.getItem("nfiforge-colours") || "null")
  if (saved && saved.colours) {
    const root = document.documentElement
    for (const [token, value] of Object.entries(saved.colours)) {
      if (/^[a-z][a-z-]*$/.test(token) && /^#[0-9a-f]{6}(?:[0-9a-f]{2})?$/.test(value)) root.style.setProperty("--" + token, value)
    }
    if (Number.isInteger(saved.radius)) root.style.setProperty("--radius", saved.radius + "px")
    root.style.colorScheme = saved.scheme === "light" ? "light" : "dark"
    const image = (slot) => {
      const path = saved.images && saved.images[slot]
      return typeof path === "string" && /^\/api\/themes\/[a-z0-9][a-z0-9-]{0,39}\/(?:logo|background|background-dark|icon)\?v=\d+$/.test(path) ? path : ""
    }
    const shade = typeof saved.shade === "number" && saved.shade >= 0.5 && saved.shade <= 1 ? saved.shade : 0.75
    const veil = (saved.colours.void || "") + Math.round(shade * 255).toString(16).padStart(2, "0")
    const background = (saved.scheme === "dark" && image("background-dark")) || image("background")
    if (background && /^#[0-9a-f]{8}$/.test(veil)) {
      root.style.setProperty("--bg-image", "linear-gradient(" + veil + ", " + veil + "), url(\"" + background + "\")")
    }
    // the phone's browser bar in the panel colour; lib/theme.ts skips this when nothing changed since last time
    const bar = document.querySelector('meta[name="theme-color"]')
    if (bar && /^#[0-9a-f]{6}$/.test(saved.colours.panel)) bar.setAttribute("content", saved.colours.panel)
    const icon = document.querySelector('link[rel="icon"]')
    if (icon && image("icon")) icon.setAttribute("href", image("icon"))
    root.dataset.painted = "1"
  }
} catch {
  // nothing saved, or saved by something else: the standard look
}
