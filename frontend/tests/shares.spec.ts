import { expect, test } from "@playwright/test"

for (const [width, height] of [[390, 844], [1366, 768]]) {
  for (const palette of ["light", "dark"] as const) {
    test(`share actions at ${width}x${height} in ${palette}`, async ({ page, context, baseURL }) => {
      await page.setViewportSize({ width, height })
      await page.emulateMedia({ colorScheme: palette })
      await context.grantPermissions(["clipboard-read", "clipboard-write"])
      const row = { id: 1, name: "Atlas", bots: ["Demo"], opts: {}, opens: 0, recoverable: true }
      let reads = 0
      await page.route("**/api/**", route => {
        switch (new URL(route.request().url()).pathname) {
          case "/api/auth/status": return route.fulfill({ json: { user: { username: "demo", role: "admin" } } })
          case "/api/manage/shares": return route.fulfill({ json: [
            row, { ...row, id: 2, name: "Legacy", recoverable: false }, { ...row, id: 3, name: "Expired", expires: 1 },
          ] })
          case "/api/manage/shares/1/link":
            reads++
            return route.fulfill({ json: { path: "/s/example" } })
          default: return route.fulfill({ status: 404, json: {} })
        }
      })
      await page.goto("/settings/sharing")
      // Settings is dark-only. Exercise its inherited tokens with the live page's light palette too.
      if (palette === "light") await page.addStyleTag({ content:
        ":root { --panel:#fff; --text:#102622; --text-dim:#546862; --panel-hover:#f2f5f4; --green:#086044 }",
      })
      const copy = page.getByRole("button", { name: "Copy link for Atlas" })
      const open = page.getByRole("button", { name: "Open link for Atlas in new tab" })
      await expect(page.getByRole("button", { name: "Copy link for Legacy" })).toBeDisabled()
      await expect(page.getByRole("button", { name: /Open link for Expired/ })).toBeDisabled()
      await copy.scrollIntoViewIfNeeded()
      await expect(open.locator("svg")).toBeInViewport()
      expect(reads).toBe(0)
      await copy.click()
      await expect(copy.getByRole("status")).toHaveText("Copied")
      expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(baseURL + "/s/example")
      const popup = context.waitForEvent("page")
      await open.click()
      const tab = await popup
      await expect(tab).toHaveURL(baseURL + "/s/example")
      expect(await tab.evaluate(() => window.opener === null)).toBe(true)
      expect(reads).toBe(2)
      await tab.close()
      await page.evaluate(() => { navigator.clipboard.writeText = async () => { throw Error("denied") } })
      await copy.click()
      await expect(page.getByText(/Clipboard unavailable/)).toBeVisible()
      await expect(page.locator(".shares").locator("..").locator("..").locator("input[readonly]")).toHaveValue(baseURL + "/s/example")
    })
  }
}
