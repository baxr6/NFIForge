import { expect, test, type Page } from "@playwright/test"

const today = "2026-12-19"
const start = Date.parse(today) / 1000

function bot(name: string, updated: number, profit: number) {
  const cards = { return: profit, won: 50, wins: 1, trades: 2, deepest: -1, profit_factor: 1, hours: null }
  return {
    name, updated, connected: true, mode: "Paper trading", since: today, first: today,
    ranges: { 0: { cards, compare: cards } },
    daily: [{ day: today, pct: profit, trades: 2 }],
  }
}

async function openLive(page: Page) {
  let polls = 0
  const requests: string[] = []
  await page.clock.install()
  await page.route("**/api/**", route => {
    const path = new URL(route.request().url()).pathname
    requests.push(path)
    if (path !== "/api/live") return route.abort()
    const generated = start + polls++ * 60
    return route.fulfill({ json: {
      title: "Results", theme: "system", today, generated, maxAge: 180,
      bots: [bot("Atlas", generated, 4), bot("Harbor", generated, 2),
        bot("Phoenix", polls <= 4 ? start : generated, -3)],
    } })
  })
  await page.goto("/live")
  await expect(page.getByRole("heading", { name: "Bot comparison" })).toBeVisible()
  return requests
}

test("only stale results expire and the selected bot recovers without reload", async ({ page }) => {
  const requests = await openLive(page)
  const tabs = page.getByRole("navigation", { name: "Select a bot" })
  await tabs.getByText("Phoenix").click()
  const compare = page.locator("section").filter({ has: page.getByRole("heading", { name: "Bot comparison" }) })
  for (const state of ["Phoenix", "Phoenix · delayed", "Phoenix · unavailable", "Phoenix"]) {
    const response = page.waitForResponse("**/api/live")
    await page.clock.runFor(60000)
    await response
    await expect(tabs.getByText(state, { exact: true })).toHaveAttribute("aria-pressed", "true")
    if (state.includes("unavailable")) {
      await expect(page.getByText(/Waiting for fresh trade history/)).toBeVisible()
      await expect(page.getByText(/Realised return/)).toHaveCount(0)
      await expect(compare.getByRole("button")).toHaveText(["Atlas", "Harbor"])
    }
  }
  await expect(page.locator(".hero")).toContainText("-3.00%")
  await expect(compare.getByRole("button")).toHaveText(["Atlas", "Harbor", "Phoenix"])
  expect(requests).toEqual(Array(5).fill("/api/live"))
})

test("pending and failed bots leave healthy cards available", async ({ page }) => {
  await openLive(page)
  await page.route("**/api/live", route => route.fulfill({ json: {
    title: "Results", today, generated: start, maxAge: 180,
    bots: [bot("Atlas", start, 4),
      { name: "Harbor", mode: "Waiting for sync", updated: null, connected: false },
      { name: "Phoenix", mode: "Paper trading", updated: start, connected: true, unavailable: true }],
  } }))
  await page.clock.runFor(60000)
  await page.getByText("Harbor · unavailable").click()
  await expect(page.getByText(/Waiting for fresh trade history/)).toBeVisible()
  await page.getByText("Phoenix · unavailable").click()
  await expect(page.getByText(/Results temporarily unavailable/)).toBeVisible()
  await page.getByRole("navigation", { name: "Select a bot" }).getByText("Atlas").click()
  await expect(page.locator(".hero")).toContainText("+4.00%")
  await expect(page.getByRole("heading", { name: "Bot comparison" })).toHaveCount(0)
})

test("publication withdrawal clears results on the next poll", async ({ page }) => {
  await openLive(page)
  await page.route("**/api/live", route => route.fulfill({ status: 404 }))
  await page.clock.runFor(60000)
  await expect(page.getByText("Dashboard unavailable")).toBeVisible()
  await expect(page.getByText("Atlas")).toHaveCount(0)
})

for (const [width, height] of [[390, 844], [1366, 768]]) {
  test(`calendar, switching and themes at ${width}x${height}`, async ({ page }) => {
    await page.setViewportSize({ width, height })
    await openLive(page)
    for (const theme of ["dark", "light"]) {
      await page.getByLabel("Appearance").selectOption(theme)
      await expect(page.getByRole("main")).toHaveAttribute("data-mode", theme)
      for (const [name, value] of [["Atlas", "+4.00%"], ["Phoenix", "-3.00%"]]) {
        await page.getByRole("navigation", { name: "Select a bot" }).getByText(name).click()
        await page.getByRole("button", { name: today + " " + value }).click()
        await expect(page.getByText(today + " · " + value + " · 2 closed trades")).toBeVisible()
        expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
      }
    }
  })
}
