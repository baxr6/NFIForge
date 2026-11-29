<script setup lang="ts">
import { computed, onMounted, ref } from "vue"
import { useSettings } from "@/stores/settings"

// admins: every change made through NFIForge, by whom and from where (sign-ins, users, bots, settings, share links,
// trade actions). kept as long as notifications; the same change repeated within 2 minutes is one row
type Row = { id: number; ts: number; user: string; ip: string; action: string; target: string; status: number; count: number }
const settings = useSettings()
const utc = computed(() => settings.s?.timezone !== "local")
const rows = ref<Row[]>([])
const more = ref(true)
const open = ref(false)

async function load(older = false) {
  const before = older ? rows.value[rows.value.length - 1]?.ts : undefined
  const response = await fetch(`/api/audit${before ? `?before=${before}` : ""}`).catch(() => null)
  if (!response?.ok) return
  const page = (await response.json()) as Row[]
  rows.value = older ? [...rows.value, ...page] : page
  more.value = page.length === 200
}
onMounted(() => load())

const shown = computed(() => (open.value ? rows.value : rows.value.slice(0, 10)))
const when = (ts: number) => new Date(ts * 1000).toLocaleString("en-GB", { timeZone: utc.value ? "UTC" : undefined, hour12: false, dateStyle: "short", timeStyle: "medium" })
const result = (status: number) => (status < 400 ? "ok" : status === 401 ? "wrong password" : status === 403 ? "refused" : `failed (${status})`)
</script>

<template>
  <section class="panel p-4">
    <div class="flex items-center gap-3">
      <div class="panel-title">Audit log</div>
      <button class="ml-auto text-xs text-dim hover:text-ink" @click="load()">refresh</button>
    </div>
    <p class="text-xs text-dim mt-1 mb-3">every change made here: sign-ins, users, bots, settings, share links and trade actions, with who and from
      which address. Passwords are never recorded.</p>
    <div v-if="!rows.length" class="text-sm text-dim">nothing yet</div>
    <div v-else class="overflow-auto">
      <table class="w-full text-sm">
        <thead class="text-xs text-faint text-left"><tr><th class="py-1">When</th><th>Who</th><th>What</th><th>Result</th><th>From</th></tr></thead>
        <tbody>
          <tr v-for="row in shown" :key="row.id" class="border-t border-line align-top">
            <td class="py-1.5 pr-3 text-dim text-xs num whitespace-nowrap">{{ when(row.ts) }}</td>
            <td class="pr-3 whitespace-nowrap">{{ row.user }}</td>
            <td class="pr-3">{{ row.action }}<span v-if="row.target" class="text-dim"> · {{ row.target }}</span><span v-if="row.count > 1" class="text-faint text-xs num"> ×{{ row.count }}</span></td>
            <td class="pr-3 text-xs whitespace-nowrap" :class="row.status < 400 ? 'text-dim' : 'text-down'">{{ result(row.status) }}</td>
            <td class="text-dim text-xs num whitespace-nowrap">{{ row.ip }}</td>
          </tr>
        </tbody>
      </table>
      <div class="flex gap-4 mt-2 text-xs">
        <button v-if="rows.length > 10" class="text-dim hover:text-ink" @click="open = !open">{{ open ? "show less" : `show all ${rows.length}` }}</button>
        <button v-if="open && more" class="text-dim hover:text-ink" @click="load(true)">older</button>
      </div>
    </div>
  </section>
</template>
