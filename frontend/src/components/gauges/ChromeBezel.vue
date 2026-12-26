<script setup lang="ts">
import { uid } from "./geometry"

// shared metal ring + glass highlight, drawn behind / over each gauge face; the theme's gauge-rim shaded toward
// gauge-edge by opacity, so the standard silver comes out the same
defineProps<{ layer: "back" | "glass" }>()
const id = uid("bz")
// bright and dark bands of the metal: offset, how much rim shows over the edge colour
const OUTER = [[0, 1], [0.22, 0.62], [0.45, 0.95], [0.62, 0.42], [0.82, 0.86], [1, 0.5]]
const INNER = [[0, 0.97], [0.5, 0.48], [1, 0.89]]
</script>

<template>
  <g v-if="layer === 'back'">
    <defs>
      <linearGradient :id="`${id}o`" x1="0" y1="0" x2="1" y2="1">
        <stop v-for="[at, op] in OUTER" :key="at" :offset="at" style="stop-color: var(--gauge-rim)" :stop-opacity="op" />
      </linearGradient>
      <linearGradient :id="`${id}i`" x1="1" y1="1" x2="0" y2="0">
        <stop v-for="[at, op] in INNER" :key="at" :offset="at" style="stop-color: var(--gauge-rim)" :stop-opacity="op" />
      </linearGradient>
      <filter :id="`${id}s`" x="-20%" y="-20%" width="140%" height="140%">
        <feDropShadow dx="0" dy="3" stdDeviation="3" flood-color="#000" flood-opacity="0.6" />
      </filter>
    </defs>
    <circle cx="100" cy="100" r="98" fill="var(--gauge-edge)" :filter="`url(#${id}s)`" />
    <circle cx="100" cy="100" r="98" :fill="`url(#${id}o)`" />
    <circle cx="100" cy="100" r="91" fill="var(--gauge-edge)" />
    <circle cx="100" cy="100" r="91" :fill="`url(#${id}i)`" />
    <circle cx="100" cy="100" r="86.5" fill="var(--gauge-edge)" />
  </g>
  <g v-else pointer-events="none">
    <defs>
      <linearGradient :id="`${id}g`" x1="0" y1="0" x2="0.7" y2="0.8">
        <stop offset="0" stop-color="#fff" stop-opacity="0.13" />
        <stop offset="0.45" stop-color="#fff" stop-opacity="0.03" />
        <stop offset="0.46" stop-color="#fff" stop-opacity="0" />
      </linearGradient>
    </defs>
    <circle cx="100" cy="100" r="85" :fill="`url(#${id}g)`" />
  </g>
</template>
