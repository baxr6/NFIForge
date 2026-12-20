<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue"
import { useLive } from "@/stores/live"
import LiveView, { type Snapshot } from "@/views/LiveView.vue"

type Entry = { bot: string; name: string; description: string }
const live = useLive()
const title = ref("")
const description = ref("")
const publicUrl = ref("")
const publishedUrl = ref("")
const theme = ref("system")
const labels = { cards: "Performance cards", equity: "Equity chart", drawdown: "Drawdown chart", calendar: "Daily calendar",
  months: "Monthly history", trading: "Trade statistics", risk: "Risk and consistency", compare: "Bot comparison", direction: "Long / short breakdown" }
const defaults = Object.keys(labels).filter(key => key !== "direction")
const sections = ref(defaults)
const dailyOutcomes = ref(false)
const dailyHours = ref(false)
const delay = ref(0)
const suspension = ref("")
let stamp = ""
const entries = ref<Entry[]>([])
const available = computed(() => Object.keys(live.bots).filter(bot => !entries.value.some(e => e.bot === bot)))
const enabled = ref(false)
const busy = ref(false)
const preview = ref<Snapshot>()
const message = ref("")
// synced bots the page can't show: without a starting balance above 0 there are no percentages
const noStart = computed(() => (preview.value?.bots ?? []).flatMap((row, i) =>
  row.updated && !row.unavailable && !row.ranges && preview.value!.generated - row.updated < preview.value!.maxAge ? [entries.value[i].bot] : []))
const path = "/api/manage/live"
watch([entries, title, publicUrl, description, theme, sections, dailyOutcomes, dailyHours, delay], () => { preview.value = undefined; message.value = "" }, { deep: true })

async function update(action: "load" | "preview" | "publish" | "remove") {
  busy.value = true
  message.value = ""
  const write = action === "publish" || action === "preview"
  try {
    const response = await fetch(path + (action === "preview" ? "?preview=true" : ""), write ? {
      method: "POST", headers: { "Content-Type": "application/json", "X-Dashboard-Preview": stamp },
      body: JSON.stringify({ title: title.value, public_url: publicUrl.value, bots: entries.value, description: description.value, theme: theme.value,
        sections: sections.value, delay_minutes: delay.value, daily_outcomes: sections.value.includes("calendar") && dailyOutcomes.value,
        daily_hours: sections.value.includes("calendar") && dailyHours.value }),
    } : { method: action === "load" ? "GET" : "DELETE" })
    const result = await response.json()
    if (!response.ok) {
      message.value = result.detail?.[0]?.loc?.includes("public_url") ? "Use an HTTPS URL ending in /live without credentials, query or fragment." : typeof result.detail === "string" ? result.detail : "Check the title and bot names."
      return
    }
    if (action === "preview") {
      stamp = response.headers.get("X-Dashboard-Preview") ?? ""
      preview.value = result
    }
    else {
      publishedUrl.value = result.public_url || "/live"
      enabled.value = result.enabled
      suspension.value = result.suspended ? result.reason || "Check the selected bots and sections." : ""
      preview.value = undefined
      if (action === "load") {
        publicUrl.value = result.public_url ?? ""
        title.value = result.title
        entries.value = result.bots
        description.value = result.description ?? ""
        theme.value = result.theme ?? "system"
        sections.value = result.sections ?? defaults
        dailyOutcomes.value = result.daily_outcomes ?? false
        dailyHours.value = result.daily_hours ?? false
        delay.value = result.delay_minutes ?? 0
      } else message.value = enabled.value ? "Dashboard published." : "Dashboard unpublished."
    }
  } catch {
    message.value = "Could not reach NFIForge."
  } finally { busy.value = false }
}
onMounted(() => update("load"))
</script>

<template>
  <section class="panel p-4 text-sm">
    <div class="panel-title">Public dashboard</div>
    <p class="text-xs text-dim my-2">Anyone can see the published names, descriptions and performance at /live. Balances, prices and orders stay private. Daily returns and counts can reveal the impact of a single close. Preview and publish to save changes. Changing a published bot’s identity suspends publication.</p>
    <div class="flex items-center gap-4 mb-3">
      <template v-if="enabled">
        <a :href="publishedUrl" target="_blank" rel="noopener noreferrer" class="underline">Open /live ↗</a>
        <button :disabled="busy" class="text-down" @click="update('remove')">Unpublish</button>
      </template>
      <span v-else-if="suspension" class="text-warn">Publication suspended. {{ suspension }}. Review the selection, preview and publish again.</span>
      <span v-else>Unpublished</span>
    </div>
    <form @submit.prevent="update('preview')">
      <fieldset :disabled="busy" class="space-y-3">
        <label>Page title<input v-model.trim="title" required maxlength="80" /></label>
        <label>Public URL (optional)<input type="url" v-model.trim="publicUrl" placeholder="https://results.example.com/live" /></label>
        <p class="text-xs text-dim">Sets the admin shortcut only. Leave blank to use /live on this host.</p>
        <label>Page description<input v-model="description" maxlength="240" /></label>
        <label>Default theme
          <select v-model="theme" class="rounded-md bg-raised p-2"><option value="system">System</option><option value="light">Light</option><option value="dark">Dark</option></select>
        </label>
        <fieldset>
          <legend>Visible sections</legend>
          <div class="grid sm:grid-cols-3 gap-2 mt-2">
            <label v-for="(label,key) in labels" :key="key"><input type="checkbox" v-model="sections" :value="key" /> {{ label }}</label>
          </div>
          <p class="text-xs text-dim mt-2">Comparison needs two bots. The direction breakdown publishes grouped results only.</p>
        </fieldset>
        <fieldset v-if="sections.includes('calendar')" class="space-y-1">
          <legend>Optional daily details</legend>
          <label><input type="checkbox" v-model="dailyOutcomes" /> Show daily wins, losses and win rate</label>
          <label><input type="checkbox" v-model="dailyHours" /> Show daily average holding time</label>
          <p class="text-xs text-dim">These details require at least three closes. Holding time also requires three valid durations.</p>
        </fieldset>
        <label>Delay results by minutes (0–1440)
          <input type="number" min="0" max="1440" required v-model.number="delay" />
        </label>
        <div v-for="(entry,i) in entries" :key="entry.bot" class="rounded-lg border border-line p-3 space-y-2">
          <div class="flex flex-wrap items-center gap-3">
            <b>{{ entry.bot }}</b>
            <button v-if="i" type="button" @click="entries.splice(i-1,0,...entries.splice(i,1))">Move up ↑</button>
            <button type="button" class="text-down" @click="entries.splice(i,1)">Remove</button>
          </div>
          <label>Public name<input v-model.trim="entry.name" required maxlength="60" /></label>
          <label>Description<input v-model="entry.description" maxlength="240" /></label>
        </div>
        <div class="flex flex-wrap gap-2">
          <button v-for="bot in available" :key="bot" type="button" @click="entries.push({ bot, name: '', description: '' })">+ {{ bot }}</button>
        </div>
        <button :disabled="!entries.length || !sections.length || (entries.length === 1 && sections.length === 1 && sections[0] === 'compare')">Preview privately</button>
        <button v-if="preview" type="button" class="ml-2 text-up" @click="update('publish')">{{ enabled ? 'Publish changes' : 'Publish publicly' }}</button>
      </fieldset>
    </form>
    <p role="status">{{ message }}</p>
    <p v-if="noStart.length" class="text-warn mt-2">No results for {{ noStart.join(", ") }}: freqtrade reports no usable starting balance, usually because money was moved in or out. Set <b>Starting balance</b> in Manage Bots, or <span class="num">starting_balance:</span> under the bot in config.yaml and restart, then preview again.</p>
    <LiveView v-if="preview" class="mt-4 rounded-xl" :preview="preview" />
  </section>
</template>

<style scoped>
label { display:block }
input:not([type=checkbox]),button { border:1px solid var(--line); border-radius:8px; padding:6px 10px }
input:not([type=checkbox]) { display:block; width:100%; margin-top:4px; background:var(--raised) }
button:disabled { opacity:.5 }
</style>
