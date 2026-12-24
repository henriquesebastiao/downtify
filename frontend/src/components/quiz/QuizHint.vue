<template>
  <!-- A name coming into focus. The blur is a measurement of the time left,
       like the ring: set on every tick, paused with the game, no CSS
       transition. With reduced motion it sharpens in a few steps. Hidden
       from screen readers, which would read it out at once. -->
  <p
    v-if="hint"
    aria-hidden="true"
    class="max-w-full truncate px-[0.5em] py-[0.15em]"
    :style="{
      opacity: Math.min(1, shown * 2),
      filter: `blur(${((1 - shown) * MAX_BLUR_EM).toFixed(3)}em)`,
    }"
  >
    {{ hint.text }}
  </p>
</template>

<script setup>
import { computed } from 'vue'
import { useReducedMotion } from '/src/lib/motion'

const MAX_BLUR_EM = 0.5
const STEPS = 4

const props = defineProps({
  // `{ text, progress }` (0 to 1), or null before its moment.
  hint: { type: Object, default: null },
})
const reduced = useReducedMotion()
const shown = computed(() => {
  const progress = props.hint?.progress || 0
  return reduced.value ? Math.floor(progress * STEPS) / STEPS : progress
})
</script>
