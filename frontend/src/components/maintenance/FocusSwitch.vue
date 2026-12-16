<template>
  <div
    data-focus
    class="mb-4 rounded-control border border-line bg-surface-2 px-4 py-3"
  >
    <UiSwitch
      :model-value="shown"
      :label="t('maintenance.focusTitle')"
      :described-by="hintId"
      :disabled="busy"
      @update:model-value="change"
    />
    <p
      :id="hintId"
      role="status"
      class="mt-1 text-[13px] text-pretty text-muted"
    >
      {{ hint }}
      <template v-if="focus.on && focus.downloads_stay_paused">
        {{ t('maintenance.focusStaysPaused') }}
      </template>
    </p>
  </div>
</template>

<script setup>
// Focus mode: normal downloads wait while the maintenance queue works.
import { computed, ref, useId, watch } from 'vue'
import UiSwitch from '/src/components/ui/UiSwitch.vue'
import { useI18n } from '/src/i18n'

const props = defineProps({
  // `focus` of GET /api/maintenance.
  focus: { type: Object, required: true },
  // The queue is empty: no job of it runs or waits.
  idle: { type: Boolean, default: false },
  // A change is being saved.
  busy: { type: Boolean, default: false },
})
const emit = defineEmits(['change'])
const { t } = useI18n()
const hintId = `focus-hint-${useId()}`

// The switch shows the choice while it is saved, then what the server
// says: a refused change goes back.
const shown = ref(props.focus.on)
watch(
  () => [props.focus.on, props.busy],
  ([on, busy]) => {
    if (!busy) shown.value = on
  }
)
function change(on) {
  shown.value = on
  emit('change', on)
}

const hint = computed(() => {
  if (!props.focus.on) return t('maintenance.focusHint')
  return props.focus.waiting_for_job && props.idle
    ? t('maintenance.focusNoJob')
    : t('maintenance.focusOn')
})
</script>
