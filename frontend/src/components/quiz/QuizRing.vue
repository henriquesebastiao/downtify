<template>
  <!-- The countdown: a ring that empties, the seconds left in its middle.
       Sizes come from the caller. -->
  <div
    class="relative [container-type:size]"
    role="timer"
    :aria-label="t('quiz.secondsLeft', { count: seconds })"
  >
    <svg viewBox="0 0 100 100" class="size-full -rotate-90" aria-hidden="true">
      <circle
        cx="50"
        cy="50"
        r="45"
        fill="none"
        stroke="currentColor"
        stroke-width="6"
        class="text-white/15"
      />
      <!-- `stroke-dashoffset` is a measurement here, not an animation: it
           is set from the time left on every tick of the game, with no CSS
           transition. With reduced motion it moves once a second. -->
      <circle
        cx="50"
        cy="50"
        r="45"
        fill="none"
        stroke="currentColor"
        stroke-width="6"
        stroke-linecap="round"
        class="text-accent"
        data-ring
        :stroke-dasharray="LENGTH"
        :stroke-dashoffset="LENGTH * (1 - shown)"
      />
    </svg>
    <span
      class="absolute inset-0 flex items-center justify-center"
      aria-hidden="true"
    >
      <span
        :key="seconds"
        class="text-display tabular animate-reveal text-[38cqmin] leading-none font-bold"
        >{{ seconds }}</span
      >
    </span>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useI18n } from '/src/i18n'
import { useReducedMotion } from '/src/lib/motion'

const LENGTH = 2 * Math.PI * 45

const props = defineProps({
  // Both in ms.
  remaining: { type: Number, default: 0 },
  length: { type: Number, default: 0 },
})
const { t } = useI18n()
const reduced = useReducedMotion()
const seconds = computed(() => Math.ceil(props.remaining / 1000))
const shown = computed(() => {
  if (!(props.length > 0)) return 0
  const left = reduced.value ? seconds.value * 1000 : props.remaining
  return Math.min(1, Math.max(0, left / props.length))
})
</script>
