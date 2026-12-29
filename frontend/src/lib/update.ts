import { defineAsyncComponent, ref, type Component } from "vue"

// newer release notice for admins (the backend asks github at most every 6 hours); shown in the sidebar and as a dot on
// the phone tab bar's More. button: this install can update itself from the page (pipx + systemd, not docker)
export const update = ref<{ latest: string; url: string; how: string; button: boolean } | null>(null)
// the page's update run: updating until the new version answers (then the page reloads), failed with the job's log
export const updating = ref<{ state: "updating" | "failed"; log: string[] } | null>(null)
let timer = 0

async function check() {
  const response = await fetch("/api/update").catch(() => null)
  const release = response?.ok ? await response.json() : null
  update.value = release?.newer ? { latest: release.latest, url: release.url, how: release.how, button: !!release.button } : null
}

export function watchUpdates(on: boolean) {
  clearInterval(timer)
  update.value = null
  if (!on) return
  check()
  timer = window.setInterval(check, 3600 * 1000)
}

async function json(url: string) {
  const response = await fetch(url).catch(() => null)
  return response?.ok ? response.json() : null
}

export async function startUpdate() {
  const target = update.value?.latest
  if (!target || updating.value?.state === "updating") return
  if (!confirm(`Update NFIForge to v${target}? It restarts, so the page is gone for about a minute.`)) return
  updating.value = { state: "updating", log: [] }
  const response = await fetch("/api/update", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" }).catch(() => null)
  const body = await response?.json().catch(() => null)
  if (!response?.ok) {
    updating.value = { state: "failed", log: [body?.detail ?? "didn't start"] }
    return
  }
  // poll: the new version answering = done; the job gone while the old one still answers = failed. 10 min at most
  const isNew = async () => (await json("/api/health"))?.version === target
  const jobUrl = `/api/update/job?since=${body.started}`
  const deadline = Date.now() + 600 * 1000
  while (Date.now() < deadline) {
    await new Promise((resolve) => setTimeout(resolve, 5000))
    if (await isNew()) return location.reload()
    const job = await json(jobUrl) // null while restarting
    if (job && !job.running) {
      if (await isNew()) return location.reload() // it finished between the two calls
      updating.value = { state: "failed", log: job.log.length ? job.log : ["the update stopped without output"] }
      return
    }
  }
  const job = await json(jobUrl)
  updating.value = { state: "failed", log: job?.log?.length ? job.log : ["no new version after 10 minutes"] }
}

export function resetUpdate() {
  updating.value = null
}

// a page file didn't load: after an update this tab asks for files the new version no longer has, so load the page
// again (or the one asked for). the same version still served means the server is only away for a moment
export async function missingFile(path?: string) {
  const served = await fetch("/", { cache: "no-store" }).then((response) => response.text()).catch(() => "")
  const mine = document.querySelector("script[type=module][src]")?.getAttribute("src")
  if (!mine || !served.includes("<script") || served.includes(mine)) return
  if (path) location.assign(path)
  else location.reload()
}

export const lazy = (load: () => Promise<{ default: Component }>) =>
  defineAsyncComponent(() => load().catch((error) => { missingFile(); throw error }))
