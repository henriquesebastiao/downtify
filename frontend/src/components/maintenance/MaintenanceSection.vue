<template>
  <section
    :id="id"
    class="flex scroll-mt-20 flex-col rounded-panel border border-line-2 bg-surface md:scroll-mt-24"
  >
    <!-- The hover colour sits on the whole header row, with corners one
         border-width tighter than the panel, so it fills the header edge to
         edge (and keeps square bottom corners while the section is open). -->
    <div
      class="flex items-center gap-2 rounded-[calc(var(--radius-panel)-1px)] pr-4 has-[>button:hover]:bg-surface-2"
      :class="{ 'rounded-b-none': open }"
    >
      <button
        type="button"
        class="flex min-w-0 flex-1 items-center gap-3 rounded-[calc(var(--radius-panel)-1px)] px-5 py-4 text-left"
        :aria-expanded="open"
        :aria-controls="`${id}-body`"
        @click="toggle"
      >
        <span
          class="text-display min-w-0 flex-1 text-base font-semibold text-fg"
        >
          {{ title }}
        </span>
        <AppIcon
          v-if="busy"
          name="refresh"
          :size="14"
          class="shrink-0 animate-spin text-muted"
        />
        <UiBadge v-if="summary" :tone="tone">{{ summary }}</UiBadge>
        <AppIcon
          :name="open ? 'chevron-up' : 'chevron-down'"
          :size="16"
          class="shrink-0 text-muted"
        />
      </button>
      <slot name="actions" />
    </div>
    <div
      v-if="open"
      :id="`${id}-body`"
      class="flex flex-col border-t border-line"
    >
      <slot />
    </div>
  </section>
</template>

<script setup>
import { computed } from 'vue'

import AppIcon from '/src/components/ui/AppIcon.vue'
import UiBadge from '/src/components/ui/UiBadge.vue'
import { isOpen, setOpen } from '/src/model/maintenanceSections'

const props = defineProps({
  id: { type: String, required: true },
  title: { type: String, default: '' },
  /** Header line shown open or closed, e.g. "3 to merge". */
  summary: { type: String, default: '' },
  tone: {
    type: String,
    default: 'neutral',
    validator: (v) => ['neutral', 'accent', 'warn', 'danger'].includes(v),
  },
  busy: { type: Boolean, default: false },
})

const open = computed(() => isOpen(props.id))

function toggle() {
  setOpen(props.id, !open.value)
}
</script>
