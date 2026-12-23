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
    root.dataset.painted = "1"
  }
} catch {
  // nothing saved, or saved by something else: the standard look
}
