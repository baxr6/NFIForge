<script setup lang="ts">
import { computed } from "vue"
import { navGroups } from "@/router"
import { features } from "@/lib/features"
import { logo } from "@/lib/theme"
import { resetUpdate, startUpdate, update, updating } from "@/lib/update"
import { useAuth } from "@/stores/auth"
import { useLive } from "@/stores/live"

const emit = defineEmits<{ navigate: [] }>()

function onLinkClick(event: MouseEvent) {
  if (event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey) emit("navigate")
}

const live = useLive()
const auth = useAuth()
const featureOn = (item: object) => !("feature" in item) || (features as Record<string, boolean>)[item.feature as string]
const version = __APP_VERSION__

const botsUp = computed(() => Object.values(live.bots).filter((bot) => bot.connected).length)
const botsAll = computed(() => Object.keys(live.bots).length)
</script>

<template>
  <aside class="w-56 shrink-0 border-line bg-panel flex-col">
    <div class="px-4 py-4 flex items-center gap-2">
      <img :src="logo" alt="" class="h-6 w-6 object-contain" style="filter: drop-shadow(0 0 6px var(--brand-glow))" />
      <span class="font-semibold tracking-wide">NFIForge</span>
      <span class="text-[10px] num text-faint mt-0.5">v{{ version }}</span>
      <slot name="header-action" />
    </div>
    <div v-if="update" class="mx-4 -mt-2 mb-2 text-[11px] text-warn">
      <a :href="update.url" target="_blank" rel="noopener" class="hover:underline">↑ v{{ update.latest }} available</a>
      <template v-if="!update.button"> · {{ update.how }}</template>
      <button v-else-if="!updating" class="ml-1 px-1.5 rounded border border-warn hover:bg-hover" @click="startUpdate">update now</button>
      <span v-else-if="updating.state === 'updating'" class="ml-1 text-dim">updating…</span>
      <div v-else class="mt-1">
        update failed · <button class="underline" @click="resetUpdate">retry</button>
        <pre class="mt-1 max-h-40 overflow-auto whitespace-pre-wrap text-[10px] text-dim bg-raised rounded p-1">{{ updating.log.join("\n") }}</pre>
      </div>
    </div>
    <nav class="flex-1 overflow-auto px-2">
      <div v-for="group in navGroups" :key="group.title" class="mb-4">
        <div class="px-2 mb-1 text-[11px] font-semibold tracking-widest text-faint">{{ group.title }}</div>
        <RouterLink v-for="item in group.items.filter((item) => (auth.isAdmin || !('admin' in item)) && featureOn(item) && auth.can('section' in item ? item.section : undefined))" :key="item.name" :to="item.path"
          class="block rounded-md px-2 py-1.5 text-sm text-dim hover:bg-hover hover:text-ink"
          active-class="!text-ink bg-hover nav-active" @click="onLinkClick">{{ item.label }}<span v-if="item.name === 'notifications' && live.unread"
            class="float-right num text-[10px] px-1.5 rounded-full bg-down text-ink mt-0.5">{{ live.unread > 99 ? "99+" : live.unread }}</span></RouterLink>
      </div>
    </nav>
    <div class="px-4 pt-3 text-xs flex items-center gap-2">
      <RouterLink to="/settings/account" class="truncate text-dim hover:text-ink" @click="onLinkClick">{{ auth.user?.username }}</RouterLink>
      <span class="text-faint">{{ auth.user?.role }}</span>
      <button class="ml-auto text-dim hover:text-ink" @click="auth.logout()">Sign out</button>
    </div>
    <div class="px-4 py-3 mt-3 border-t border-line text-xs flex items-center gap-2">
      <span class="h-2 w-2 rounded-full" :style="{ background: live.online ? 'var(--green)' : 'var(--red)', boxShadow: live.online ? '0 0 8px var(--green)' : 'none' }" />
      <span class="text-dim">{{ live.online ? "backend live" : "backend offline" }}</span>
      <span class="ml-auto num text-dim">{{ botsUp }}/{{ botsAll }} bots</span>
    </div>
  </aside>
</template>

<style scoped>
/* active page gets the brand gradient edge */
.nav-active { box-shadow: inset 2px 0 0 var(--brand-b); }
</style>
