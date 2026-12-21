<script setup lang="ts">
import { features } from "@/lib/features"
import { computed, defineAsyncComponent, onMounted, ref } from "vue"
import { useAuth } from "@/stores/auth"
import { useLive } from "@/stores/live"

const PublicDashboard = defineAsyncComponent(() => import("./PublicDashboard.vue"))

// admins: share links. anyone with a link sees the chosen bots' results in percent only, without an account
const auth = useAuth()
type Opts = { positions: boolean; trades: boolean; tags: boolean; names: boolean }
type Row = { recoverable: boolean; id: number; name: string; bots: string[]; opts: Opts; created: number; expires: number | null; last_seen: number | null; opens: number }
const live = useLive()
const botNames = computed(() => Object.keys(live.bots))
const links = ref<Row[]>([])
const msg = ref("")
const made = ref("")
const madeId = ref(0)
const oneTime = ref(false)
const copied = ref(0)
let feedback: number
const expired = (link: Row) => link.expires !== null && link.expires * 1000 <= Date.now()
const unavailable = (link: Row) => expired(link) ? "Link expired" : link.recoverable ? "" : "Create a replacement to copy or open this link"
const form = ref({ name: "", bots: [] as string[], days: "" as string | number, positions: true, trades: true, tags: false, names: false })
const SWITCHES: [keyof Opts, string][] = [["positions", "open trades"], ["trades", "latest closed trades"], ["tags", "entry tags and exit reasons"], ["names", "bot names and exchange (else Bot 1, Bot 2)"]]

async function load() {
  const response = await fetch("/api/manage/shares").catch(() => null)
  if (response?.ok) links.value = await response.json()
}
onMounted(load)

async function add() {
  const draft = form.value
  const body = { ...draft, name: draft.name.trim(), bots: draft.bots.length ? draft.bots : botNames.value, days: draft.days === "" ? null : Number(draft.days) }
  const { ok, d: result, error } = await auth.post("/api/manage/shares", body)
  msg.value = error
  if (!ok) return
  made.value = location.origin + result.path
  madeId.value = result.id
  oneTime.value = !result.recoverable
  copied.value = 0
  form.value.name = ""
  load()
}
async function copy(url: string, id: number) {
  msg.value = ""
  try {
    await navigator.clipboard.writeText(url)
    copied.value = id
    window.clearTimeout(feedback)
    feedback = window.setTimeout(() => { copied.value = 0 }, 2000)
  } catch {
    if (id !== madeId.value) oneTime.value = false
    made.value = url
    madeId.value = id
    msg.value = "Clipboard unavailable. Select and copy the link manually."
  }
}
async function retrieve(link: Row, open = false) {
  // Reserve the tab during the click, before awaiting the admin request.
  const tab = open ? window.open("about:blank", "_blank") : null
  if (open && !tab) { msg.value = "Allow pop-ups to open this link."; return }
  if (tab) tab.opener = null
  const result = await auth.post(`/api/manage/shares/${link.id}/link`, {})
  msg.value = result.error
  if (!result.ok) {
    tab?.close()
    load()
    return
  }
  const url = location.origin + result.d.path
  if (tab) tab.location.replace(url)
  else await copy(url, link.id)
}
async function revoke(link: Row) {
  if (!confirm(`Revoke "${link.name}"? The link stops working straight away.`)) return
  const response = await fetch(`/api/manage/shares/${link.id}`, { method: "DELETE" }).catch(() => null)
  if (response?.ok && madeId.value === link.id) made.value = ""
  msg.value = response?.ok ? "" : "couldn't revoke it"
  load()
}
const day = (seconds: number | null) => (seconds ? new Date(seconds * 1000).toLocaleDateString("en-GB") : "")
const shows = (options: Opts) => SWITCHES.filter(([key]) => options[key]).map(([, label]) => label.split(" (")[0]).join(", ") || "summary only"
</script>

<template>
  <PublicDashboard v-if="features.dashboard" />
  <section class="panel p-4">
    <div class="panel-title">Share links</div>
    <p class="text-xs text-dim mt-1 mb-3">a page anyone with the link can open without an account: the chosen bots' results in percent only (no balances,
      amounts or prices). NFIForge must be reachable for them, e.g. through your reverse proxy or tunnel.</p>

    <div v-if="msg" role="alert" class="text-sm text-down mb-2">{{ msg }}</div>
    <div v-if="made" class="rounded-md border border-line bg-raised p-3 mb-3 text-sm space-y-2">
      <div v-if="oneTime" class="text-warn text-xs">copy it now: the link is shown only this once</div>
      <div class="flex flex-wrap items-center gap-2">
        <input :value="made" readonly class="flex-1 min-w-0 rounded-md bg-panel border border-line px-2 py-1.5 num text-xs text-ink" @focus="($event.target as HTMLInputElement).select()" />
        <button class="px-3 py-1.5 rounded-md border border-line hover:border-line-bright text-xs" @click="copy(made, madeId)">{{ copied === madeId ? "✓ copied" : "copy" }}</button>
        <a :href="made" target="_blank" rel="noopener noreferrer" class="text-xs text-dim hover:text-ink">open ↗</a>
        <button class="text-xs text-dim hover:text-ink" @click="made = ''">done</button>
      </div>
    </div>

    <div v-if="links.length" class="overflow-auto mb-4">
      <table class="shares w-full text-sm">
        <thead class="text-xs text-faint text-left"><tr><th class="py-1">Name</th><th>Bots</th><th>Shows</th><th>Expires</th><th>Opened</th><th /></tr></thead>
        <tbody>
          <tr v-for="link in links" :key="link.id" class="border-t border-line" :class="{ 'opacity-50': expired(link) }">
            <td class="py-2">{{ link.name }}</td>
            <td class="text-dim text-xs">{{ link.bots.join(", ") }}</td>
            <td class="text-dim text-xs">{{ shows(link.opts) }}</td>
            <td class="text-dim text-xs num"><span class="sm:hidden">Expires </span>{{ link.expires ? (expired(link) ? "expired" : day(link.expires)) : "never" }}</td>
            <td class="text-dim text-xs num"><span class="sm:hidden">Opened </span>{{ link.opens }}×<template v-if="link.last_seen">, last {{ day(link.last_seen) }}</template></td>
            <td class="actions text-xs">
              <div class="flex items-center justify-end" :title="unavailable(link)">
                <button class="icon" :disabled="!!unavailable(link)" :title="unavailable(link) || 'Copy link'"
                  :aria-label="'Copy link for ' + link.name" @click="retrieve(link)">
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    <path v-if="copied === link.id" class="text-up" d="m4 12 5 5L20 6" />
                    <g v-else><rect x="8" y="8" width="13" height="13" rx="2"/><path d="M15 5V3H3v12h2"/></g>
                  </svg>
                  <span role="status" class="sr-only">{{ copied === link.id ? "Copied" : "" }}</span>
                </button>
                <button class="icon" :disabled="!!unavailable(link)" :title="unavailable(link) || 'Open in new tab'"
                  :aria-label="'Open link for ' + link.name + ' in new tab'" @click="retrieve(link, true)">
                  <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M13 4H4v16h16v-9M10 14 21 3m-7 0h7v7"/></svg>
                </button>
                <button class="text-dim hover:text-down ml-2" @click="revoke(link)">revoke</button>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <form class="space-y-3 text-sm" @submit.prevent="add">
      <div class="grid gap-3 sm:grid-cols-[1fr_10rem_auto] items-end">
        <label class="text-dim">Name <span class="text-faint text-xs">for this list, and the page's title</span>
          <input v-model="form.name" maxlength="60" required class="mt-1 w-full rounded-md bg-raised border border-line px-2 py-1.5 text-ink" /></label>
        <label class="text-dim">Expires after (days)
          <input v-model="form.days" type="number" min="1" max="3650" placeholder="never" class="mt-1 w-full rounded-md bg-raised border border-line px-2 py-1.5 num text-ink" /></label>
        <button class="px-3 py-1.5 rounded-md border border-line hover:border-line-bright">Make link</button>
      </div>
      <div>
        <div class="text-xs text-faint mb-1">Bots <span class="text-dim">(none ticked = all of them)</span></div>
        <div class="flex flex-wrap gap-x-4 gap-y-1">
          <label v-for="name in botNames" :key="name" class="flex items-center gap-1.5"><input v-model="form.bots" type="checkbox" :value="name" /> {{ name }}</label>
        </div>
      </div>
      <div>
        <div class="text-xs text-faint mb-1">Besides the summary, growth line and daily calendar, show</div>
        <div class="flex flex-wrap gap-x-4 gap-y-1">
          <label v-for="[key, label] in SWITCHES" :key="key" class="flex items-center gap-1.5"><input v-model="form[key]" type="checkbox" /> {{ label }}</label>
        </div>
      </div>
    </form>
  </section>
</template>

<style scoped>
.icon { display: grid; place-items: center; width: 40px; height: 40px; color: var(--text-dim); border-radius: 6px; }
.icon:enabled:hover { color: var(--text); background: var(--panel-hover); }
.icon:disabled { opacity: .5; cursor: not-allowed; }
.icon svg { width: 17px; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linejoin: round; stroke-linecap: round; }
@media (max-width: 639px) {
  .shares, tbody, td { display: block; overflow-wrap: anywhere; }
  thead { display: none; }
  tr { display: grid; grid-template-columns: minmax(0, 1fr) auto; padding-bottom: 8px; }
  td { grid-column: 1 / -1; }
  td:first-child { grid-column: 1; }
  .actions { grid-area: 1 / 2; }
}
</style>
