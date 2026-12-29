import { defineStore } from "pinia"
import { ref, watch } from "vue"
import { useAuth } from "./auth"
import { useSettings } from "./settings"

export type BotState = Record<string, any> & { name: string; connected: boolean }
export type LiveEvent = { ts: number; type: string; data: any }
export type Note = { id: number; ts: number; bot: string; kind: "alert" | "trade" | "action" | "signal"; level: "bad" | "warn" | "info" | "ok"; key: string; title: string; detail: string; cleared: number | null }

// one websocket to the backend: snapshot on connect, then state diffs and events
// the entry for a bot name, made when missing. `??=` read inherited names ("constructor", "toString") as already there
function entry<T>(record: Record<string, T>, name: string, make: () => T): T {
  if (!Object.hasOwn(record, name)) record[name] = make()
  return record[name]
}

export const useLive = defineStore("live", () => {
  const bots = ref<Record<string, BotState>>({})
  const events = ref<Record<string, LiveEvent[]>>({})
  const online = ref(false)
  const host = ref<Record<string, any>>({})
  // the bot picked on Trading / Chart / Logs / Pairs, the same on every page, remembered in this browser
  const picked = ref<string | null>(null)
  try { picked.value = localStorage.getItem("nfiforge.bot") } catch { /* storage blocked */ }
  watch(picked, (name) => { try { if (name) localStorage.setItem("nfiforge.bot", name) } catch { /* not saved */ } })
  watch(() => Object.keys(bots.value).join(), () => {
    const names = Object.keys(bots.value)
    if (names.length && (!picked.value || !names.includes(picked.value))) picked.value = names[0]
  })
  // notifications: unread count for the sidebar, the newest ones for the page, pop-ups for alerts if allowed
  const unread = ref(0)
  const notes = ref<Note[]>([])
  async function loadNotes() {
    if (!useAuth().can("notifications")) return
    const response = await fetch("/api/notifications?limit=200").catch(() => null)
    if (!response?.ok) return
    const data = await response.json()
    // the older ones already here stay, unless the newest 200 don't reach back to them
    const oldest = notes.value.findIndex((note) => note.id === data.items[data.items.length - 1]?.id)
    notes.value = oldest < 0 ? data.items : [...data.items, ...notes.value.slice(oldest + 1)]
    unread.value = data.unread
  }
  function popup(note: Note) {
    try { new Notification(note.title, { body: note.detail, tag: `${note.bot}:${note.key}` }) } catch { /* android: only pushes show */ }
  }
  function onNote(note: Note) {
    notes.value = [note, ...notes.value].slice(0, 1000)
    unread.value++
    const alerts = useSettings().s?.alerts
    if (alerts?.browser && note.kind === "alert" && "Notification" in window && Notification.permission === "granted") popup(note)
  }
  let socket: WebSocket | null = null
  let retry = 1000, timer = 0, heard = 0

  function connect() {
    clearTimeout(timer)
    const proto = location.protocol === "https:" ? "wss" : "ws"
    const mine = socket = new WebSocket(`${proto}://${location.host}/ws`)
    heard = Date.now() + 120000  // the first answer is everything at once: more time on a slow link
    // settings too: changed on another device while this one was away, the next edit here would undo them
    mine.onopen = () => { online.value = true; retry = 1000; loadNotes(); useSettings().load() }
    mine.onclose = async () => {
      if (mine !== socket) return  // replaced by check()
      online.value = false
      timer = window.setTimeout(connect, retry)
      retry = Math.min(retry * 2, 30000)
      // signed out elsewhere or percent-only now: App.vue shows that page instead of old numbers
      const auth = useAuth()
      await auth.status()
      if (!auth.user || auth.percent) { clearTimeout(timer); socket = null }
    }
    mine.onmessage = (message) => {
      heard = Date.now()
      const msg = JSON.parse(message.data)
      if (msg.type === "snapshot") { bots.value = msg.data; events.value = msg.events ?? {} }
      else if (msg.type === "settings") useSettings().adopt(msg.data)
      else if (msg.type === "host") host.value = msg.data
      else if (msg.type === "state_diff" && msg.bot !== "__proto__") Object.assign(entry(bots.value, msg.bot, () => ({ name: msg.bot, connected: false }) as BotState), msg.data)
      else if (msg.type === "bot_removed") { delete bots.value[msg.bot]; delete events.value[msg.bot] }
      else if (msg.type === "notification") onNote(msg.data)
      else if (msg.type === "notifications_read") unread.value = msg.data.unread
      else if (msg.type === "event") {
        if (msg.bot === "__proto__") return
        const list = entry(events.value, msg.bot, () => [])
        list.push(msg.data)
        if (list.length > 500) list.splice(0, list.length - 500)
      }
    }
  }
  // the server says something at least every 20 s: a minute of silence is a dead connection the browser hasn't noticed
  // (a phone woken up, another network), which would leave old numbers on screen
  function check() {
    if (!socket || Date.now() - heard < 60000) return
    online.value = false
    const dead = socket
    connect()
    dead.close()
  }
  setInterval(check, 10000)
  document.addEventListener("visibilitychange", check)

  return { bots, events, online, host, picked, connect, unread, notes, loadNotes }
})
