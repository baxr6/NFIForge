<script setup lang="ts">
import { onMounted, ref, watch } from "vue"
import { useRoute, useRouter } from "vue-router"
import Sidebar from "@/components/layout/Sidebar.vue"
import LoginGate from "@/components/layout/LoginGate.vue"
import BottomNav from "@/components/layout/BottomNav.vue"
import { provideTrading } from "@/lib/trading"
import { loadThemes, paint, watchTheme } from "@/lib/theme"
import { watchUpdates } from "@/lib/update"
import { wide } from "@/lib/viewport"
import { storeToRefs } from "pinia"
import { useAuth } from "@/stores/auth"
import { useLive } from "@/stores/live"
import { useSettings } from "@/stores/settings"
import ShareView from "@/views/ShareView.vue"

const live = useLive()
// trading data shared by every page, so trading panels can be placed anywhere
provideTrading(storeToRefs(live).picked)
const settings = useSettings()
const route = useRoute()
const router = useRouter()
const menuOpen = ref(false)
const mobileMenu = ref<HTMLDialogElement | null>(null)
let pressedBackdrop = false
const auth = useAuth()
const pairNote = ref("")

function openMenu() {
  if (!mobileMenu.value) return
  mobileMenu.value.showModal()
  menuOpen.value = true
}

function closeMenu() {
  mobileMenu.value?.close()
  menuOpen.value = false
  pressedBackdrop = false
}

// A drag from inside the menu can dispatch its click on the dialog itself.
function onMenuPointerDown(event: PointerEvent) {
  pressedBackdrop = event.target === mobileMenu.value
}

function onMenuClick(event: MouseEvent) {
  if (pressedBackdrop && event.target === mobileMenu.value) closeMenu()
  pressedBackdrop = false
}

// a share link (/s/<code>) opens without an account, and with nothing else of NFIForge
const shareCode = location.pathname.match(/^\/s\/([^/]+)/)?.[1]
// a phone link signs in by itself; otherwise sign in first
onMounted(async () => {
  if (shareCode) return
  pairNote.value = await auth.claimPairCode()
  if (!auth.user) await auth.status()
  if (!auth.user || auth.percent) return  // percent-only accounts get the percent view, no live state
  settings.load()
  loadThemes()
  live.connect()
})
// colour-blind safe up / down colours (settings); the theme's colours, the switch included, go on the page too
watch(() => settings.s?.colorblind, (on) => document.documentElement.classList.toggle("cb", !!on), { immediate: true })
watchTheme(() => settings.s)
// newer release notice: admins only (they're the ones who can update)
watch(() => auth.isAdmin, (admin) => watchUpdates(admin), { immediate: true })
watch(() => route.path, closeMenu)
watch(wide, (isWide) => { if (isWide) closeMenu() })
// a page this account may not open (an old link, a bookmark) goes to Trading
watch([() => route.meta.section, () => auth.user], ([section]) => { if (auth.user && !auth.can(section as string | undefined)) router.replace("/trading") })
</script>

<template>
  <ShareView v-if="shareCode" :src="`/api/share/${encodeURIComponent(shareCode)}`" />
  <div v-else-if="!auth.user && !auth.checked" class="h-full" />
  <LoginGate v-else-if="!auth.user" :note="pairNote" />
  <ShareView v-else-if="auth.percent" src="/api/view" :user="auth.user.username" @sign-out="auth.logout()" />
  <div v-else class="flex h-full">
    <!-- desktop: fixed sidebar; phone/narrow: slide-in menu, opened from the tab bar's More -->
    <Sidebar class="hidden border-r lg:flex" />
    <dialog id="mobile-menu" ref="mobileMenu" aria-label="More pages"
      class="mobile-menu fixed inset-y-0 right-0 left-auto m-0 h-full max-h-none max-w-full bg-transparent p-0 text-ink shadow-2xl"
      @pointerdown="onMenuPointerDown" @click="onMenuClick" @cancel.prevent="closeMenu">
      <Sidebar class="flex h-full w-full border-l safe-y pr-[env(safe-area-inset-right)]" @navigate="closeMenu">
        <template #header-action>
          <button type="button" autofocus aria-label="Close menu"
            class="ml-auto grid size-11 shrink-0 place-items-center rounded-md text-2xl leading-none text-dim hover:bg-hover hover:text-ink"
            @click="closeMenu">×</button>
        </template>
      </Sidebar>
    </dialog>

    <div class="flex-1 flex flex-col min-w-0">
      <header class="lg:hidden flex items-center gap-3 px-3 py-2 border-b border-line bg-panel">
        <span class="font-semibold">{{ route.meta.label ?? "NFIForge" }}</span>
        <span class="ml-auto h-2 w-2 rounded-full" :style="{ background: live.online ? 'var(--green)' : 'var(--red)' }" />
      </header>
      <main class="flex-1 overflow-auto p-3 sm:p-4 2xl:p-6">
        <!-- new colours: pages are drawn again so charts take them, except settings, where they're picked -->
        <RouterView :key="route.path.startsWith('/settings') ? 'settings' : paint" />
      </main>
      <BottomNav class="lg:hidden" :menu-open="menuOpen" @more="openMenu" />
    </div>
  </div>
</template>

<style scoped>
.mobile-menu { width: calc(14rem + env(safe-area-inset-right)); }
.mobile-menu::backdrop { background: rgb(0 0 0 / 60%); }

@media (prefers-reduced-motion: no-preference) {
  .mobile-menu {
    transform: translateX(100%);
    transition: transform 180ms ease-out, display 180ms allow-discrete, overlay 180ms allow-discrete;
  }
  .mobile-menu[open] { transform: translateX(0); }
  @starting-style {
    .mobile-menu[open] { transform: translateX(100%); }
  }
}
</style>
