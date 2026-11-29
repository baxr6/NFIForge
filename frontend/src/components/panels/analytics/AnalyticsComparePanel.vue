<script setup lang="ts">
import PanelCard from "@/components/layout/PanelCard.vue"
import { signed, tone } from "@/lib/format"
import { useAnalytics } from "@/lib/state/analytics"

const { compare, cmpCols, cmpKey, cmpDesc, cmpSort, pctRange, hold, quote } = useAnalytics()
const pct = (value: number | null) => (value == null ? "–" : `${value >= 0 ? "+" : ""}${value.toFixed(1)}%`)
</script>

<template>
  <PanelCard :pad="false">
    <template #actions>
      <span class="text-xs text-faint">every bot on the side and range picked above; % uses each bot's own starting capital</span>
    </template>
    <div v-if="compare.length < 2" class="px-3 py-2 text-xs text-faint">Needs closed trades from two or more bots in this range.</div>
    <table v-if="compare.length" class="w-full text-sm num whitespace-nowrap">
      <thead class="text-xs text-dim text-left border-b border-line sticky top-0 bg-panel">
        <tr>
          <th v-for="[key, label] in cmpCols" :key="key" class="px-3 py-2 font-normal cursor-pointer select-none hover:text-ink" :class="key !== 'bot' && 'text-right'" @click="cmpSort(key)">
            {{ label }}<span v-if="cmpKey === key" class="text-brand-b">{{ cmpDesc ? " ↓" : " ↑" }}</span></th>
          <th class="px-3 py-2 font-normal">best entry tag</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in compare" :key="row.bot" class="border-b border-line last:border-0 hover:bg-hover">
          <td class="px-3 py-1.5 font-semibold">{{ row.bot }}</td>
          <td class="px-3 py-1.5 text-right">{{ row.n }}</td>
          <td class="px-3 py-1.5 text-right">{{ (row.win * 100).toFixed(0) }}% <span class="text-faint text-xs">{{ pctRange(row.winCi) }}</span></td>
          <td class="px-3 py-1.5 text-right" :class="tone(row.total)">{{ signed(row.total) }} <span class="text-faint text-xs">{{ quote }}</span></td>
          <td class="px-3 py-1.5 text-right" :class="tone(row.pct)">{{ pct(row.pct) }}</td>
          <td class="px-3 py-1.5 text-right" :class="tone(row.avg)">{{ signed(row.avg) }}</td>
          <td class="px-3 py-1.5 text-right">{{ row.pf == null ? "–" : row.pf.toFixed(2) }}</td>
          <td class="px-3 py-1.5 text-right"><span :class="tone(row.dd)">{{ signed(row.dd) }}</span>
            <span v-if="row.ddPct != null" class="text-faint text-xs"> {{ row.ddPct.toFixed(1) }}%</span></td>
          <td class="px-3 py-1.5 text-right text-dim">{{ hold(row.holdH) }}</td>
          <td class="px-3 py-1.5 text-right" :class="tone(row.funding)">{{ signed(row.funding) }}</td>
          <td class="px-3 py-1.5 text-dim">{{ row.tag ? `${row.tag.key} (${signed(row.tag.total)})` : "–" }}</td>
        </tr>
      </tbody>
    </table>
  </PanelCard>
</template>
