<template>
  <!-- A watch's songs as one ring: downloaded (green), still to go
       (yellow), failed (red). See lib/watchProgress.js. -->
  <span
    class="relative inline-flex shrink-0 items-center justify-center"
    :style="{ width: `${size}px`, height: `${size}px` }"
    role="img"
    :aria-label="label"
  >
    <svg
      :width="size"
      :height="size"
      :viewBox="`0 0 ${size} ${size}`"
      class="-rotate-90"
      aria-hidden="true"
    >
      <circle
        :cx="size / 2"
        :cy="size / 2"
        :r="radius"
        fill="none"
        class="text-raised"
        stroke="currentColor"
        :stroke-width="stroke"
      />
      <circle
        v-for="arc in arcs"
        :key="arc.key"
        :cx="size / 2"
        :cy="size / 2"
        :r="radius"
        fill="none"
        :class="arc.tone"
        stroke="currentColor"
        :stroke-width="stroke"
        :stroke-dasharray="`${arc.length} ${circumference}`"
        :stroke-dashoffset="arc.offset"
      />
    </svg>
    <span
      v-if="showPercent"
      class="tabular absolute inset-0 flex items-center justify-center font-semibold"
      :class="percentClass"
    >
      {{ percent === null ? '—' : `${percent}%` }}
    </span>
  </span>
</template>

<script setup>
import { computed } from 'vue'
import { percentDone, ringArcs } from '/src/lib/watchProgress'

const props = defineProps({
  // {done, to_go, failed, total}
  part: { type: Object, default: null },
  size: { type: Number, default: 28 },
  stroke: { type: Number, default: 4 },
  showPercent: { type: Boolean, default: false },
  percentClass: { type: String, default: 'text-[13px]' },
  label: { type: String, default: '' },
})

const radius = computed(() => (props.size - props.stroke) / 2)
const circumference = computed(() => 2 * Math.PI * radius.value)
const arcs = computed(() => ringArcs(props.part, circumference.value))
const percent = computed(() => percentDone(props.part))
</script>
