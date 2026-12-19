import { createApp } from "vue"
import "@fontsource/ibm-plex-sans/400.css"
import "@fontsource/ibm-plex-sans/600.css"
import "./styles/theme.css"

// Public visitors need neither the private stores and router nor the trading charts.
if (/^\/live\/?$/.test(location.pathname)) {
  import("./views/LiveView.vue").then(({ default: LiveView }) => createApp(LiveView).mount("#app"))
} else {
  import("./private")
}
