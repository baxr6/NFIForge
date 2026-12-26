<script setup lang="ts">
import { computed, onMounted, ref } from "vue"
import { loadError, loadThemes, modeOf, problems, STANDARD, themes, type Theme } from "@/lib/theme"
import { useAuth } from "@/stores/auth"
import { useSettings } from "@/stores/settings"

// theme, light / dark and colour-blind colours: settings like the rest, so the same on every device
const settings = useSettings()
const auth = useAuth()
const picked = computed(() => themes.value.find((theme) => theme.id === settings.s?.theme) ?? themes.value.find((theme) => theme.id === STANDARD))
const missing = computed(() => !!settings.s?.theme && themes.value.length > 0 && !themes.value.some((theme) => theme.id === settings.s?.theme))
const oneMode = computed(() => picked.value && Object.keys(picked.value.modes).length === 1 ? (Object.keys(picked.value.modes)[0] as string) : "")
const shown = computed(() => picked.value && settings.s ? modeOf(picked.value, settings.s.mode) : "dark")
const own = computed(() => themes.value.filter((theme) => !theme.builtin))
// again on opening, so files put in the themes folder show up
onMounted(loadThemes)

const pasted = ref("")
const zip = ref<{ name: string; data: string } | null>(null)  // a chosen .zip, base64, sent as {"zip": ...}
const busy = ref(false)
const message = ref("")
const failed = ref(false)

async function readFile(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  // cleared so choosing the same file again (after editing it) reads it again
  input.value = ""
  if (!file.name.toLowerCase().endsWith(".zip")) {
    zip.value = null
    pasted.value = await file.text()
    return
  }
  const bytes = new Uint8Array(await file.arrayBuffer())
  let binary = ""
  for (let start = 0; start < bytes.length; start += 0x8000) binary += String.fromCharCode(...bytes.subarray(start, start + 0x8000))
  zip.value = { name: file.name, data: btoa(binary) }
  pasted.value = ""
}

async function add() {
  busy.value = true
  message.value = ""
  try {
    const body = zip.value ? JSON.stringify({ zip: zip.value.data }) : pasted.value
    const response = await fetch("/api/manage/themes", { method: "POST", headers: { "Content-Type": "application/json" }, body })
    const answer = await response.json().catch(() => ({}))
    failed.value = !response.ok
    if (!response.ok) {
      message.value = typeof answer.detail === "string" ? answer.detail : `not added (${response.status})`
      return
    }
    message.value = `${answer.replaced ? "Replaced" : "Added"} ${answer.name}.` + (answer.warnings.length ? ` ${answer.warnings.length} warning(s) below.` : "")
    pasted.value = ""
    zip.value = null
    await loadThemes()
  } catch {
    failed.value = true
    message.value = "not added: backend not reachable"
  } finally {
    busy.value = false
  }
}

async function remove(theme: Theme) {
  if (!confirm(`Remove the theme ${theme.name}? Its file is deleted.`)) return
  const response = await fetch(`/api/manage/themes/${encodeURIComponent(theme.id)}`, { method: "DELETE" }).catch(() => null)
  failed.value = !response?.ok
  message.value = response?.ok ? `Removed ${theme.name}.` : `not removed: ${response ? response.status : "backend not reachable"}`
  await loadThemes()
}

</script>

<template>
  <section v-if="settings.s" class="panel p-4 text-sm">
    <div class="panel-title mb-3">Appearance</div>
    <p v-if="loadError" class="text-down mb-2">{{ loadError }}</p>
    <div class="grid gap-4 sm:grid-cols-2">
      <label class="text-dim">Theme
        <select v-model="settings.s.theme" class="mt-1 w-full rounded-md bg-raised border border-line px-2 py-1.5 text-ink">
          <option v-if="missing" :value="settings.s.theme">{{ settings.s.theme }} (gone: showing the standard look)</option>
          <option v-for="theme in themes" :key="theme.id" :value="theme.id">{{ theme.name }}</option>
        </select>
        <span v-if="picked" class="block text-xs text-faint mt-1">
          {{ picked.description || "No description" }}<template v-if="picked.author"> · by {{ picked.author }}</template>
        </span>
      </label>
      <label class="text-dim">Light or dark
        <select v-if="oneMode" disabled class="mt-1 w-full rounded-md bg-raised border border-line px-2 py-1.5 text-ink opacity-60">
          <option>{{ oneMode === "light" ? "Light" : "Dark" }}</option>
        </select>
        <select v-else v-model="settings.s.mode" class="mt-1 w-full rounded-md bg-raised border border-line px-2 py-1.5 text-ink">
          <option value="dark">Dark</option><option value="light">Light</option><option value="system">Follow the device</option>
        </select>
        <span class="block text-xs text-faint mt-1">
          {{ oneMode ? `This theme only has a ${oneMode} look.` : `Showing the ${shown} look.` }}
        </span>
      </label>
    </div>
    <div class="mt-4 flex items-center gap-3">
      <button type="button" role="switch" :aria-checked="!!settings.s.colorblind" class="toggle" :class="{ on: settings.s.colorblind }"
        @click="settings.s.colorblind = !settings.s.colorblind"><span /></button>
      <div>Colour-blind safe colours <span class="text-xs text-dim">up / down in blue / orange instead of green / red</span></div>
    </div>
    <p class="text-xs text-dim mt-3">Sign-in and the trade confirm step always keep the standard colours.</p>

    <template v-if="auth.isAdmin">
      <div class="panel-title mt-5 mb-1">Add a theme</div>
      <p class="text-xs text-dim mb-2">
        A theme is a .json file of colours, or a .zip of a folder with that file and a logo, background and tab icon
        (Help, Themes). Choose a file or paste the .json, or put them in the <span class="num">themes</span> folder inside
        NFIForge's data folder. Download any theme below to start your own.
      </p>
      <div class="flex flex-wrap items-center gap-3">
        <input type="file" accept=".json,.zip,application/json,application/zip" class="text-xs text-dim" aria-label="Theme file" @change="readFile">
        <span v-if="zip" class="text-xs text-ink">{{ zip.name }} ready to add</span>
      </div>
      <textarea v-model="pasted" rows="4" spellcheck="false" aria-label="Theme json" @input="zip = null"
        class="num mt-2 w-full rounded-md bg-raised border border-line px-2 py-1.5 text-xs text-ink" placeholder='{ "nfiforgeTheme": 1, "id": "my-theme", ... }' />
      <div class="mt-2 flex flex-wrap items-center gap-3">
        <button type="button" class="rounded-md bg-raised border border-line px-3 py-1.5 text-ink hover:bg-hover disabled:opacity-50"
          :disabled="busy || (!pasted.trim() && !zip)" @click="add">Add theme</button>
        <span v-if="message" :class="failed ? 'text-down' : 'text-up'">{{ message }}</span>
      </div>

      <div class="panel-title mt-5 mb-2">Themes</div>
      <ul class="space-y-2">
        <li v-for="theme in themes" :key="theme.id" class="rounded-md border border-line p-2">
          <div class="flex flex-wrap items-center gap-x-3 gap-y-1">
            <span class="font-semibold text-ink">{{ theme.name }}</span>
            <span class="text-xs text-faint">{{ theme.builtin ? "built in" : theme.file }} · {{ Object.keys(theme.modes).join(" + ") }}<template
              v-if="Object.keys(theme.images ?? {}).length"> · {{ Object.keys(theme.images).join(", ") }}</template></span>
            <img v-if="theme.images?.logo" :src="theme.images.logo" alt="" class="h-5 w-5 object-contain">
            <span class="ml-auto flex gap-3">
              <a :href="`/api/manage/themes/${encodeURIComponent(theme.id)}/download`" download class="text-brand-b">Download</a>
              <button v-if="!theme.builtin" type="button" class="text-down" @click="remove(theme)">Remove</button>
            </span>
          </div>
          <ul v-if="theme.warnings.length" class="mt-1 text-xs text-warn list-disc pl-4">
            <li v-for="warning in theme.warnings" :key="warning">{{ warning }}</li>
          </ul>
        </li>
      </ul>
      <p v-if="!own.length" class="text-xs text-dim mt-2">No themes of your own yet.</p>
      <div v-if="problems.length" class="mt-3">
        <div class="text-warn">Files that couldn't be used</div>
        <ul class="text-xs text-dim list-disc pl-4 mt-1">
          <li v-for="problem in problems" :key="problem.file"><span class="num">{{ problem.file }}</span>: {{ problem.reason }}</li>
        </ul>
      </div>
    </template>
  </section>
</template>
