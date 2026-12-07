<template>
  <!-- A device's own volume. Not the speaker beside it: that one adds or removes the device from the group's sound. -->
  <input
    type="range"
    min="0"
    max="100"
    step="1"
    :value="percent"
    :aria-label="t('sync.volumeOf', { device: name })"
    :aria-valuetext="t('sync.volumeValue', { percent })"
    class="h-6 min-w-0 cursor-pointer accent-accent"
    @input="$emit('input', levelFromPercent($event.target.value))"
    @change="$emit('commit')"
    @keyup.enter="$emit('commit')"
  />
</template>

<script setup>
import { computed } from 'vue'
import { levelFromPercent, volumePercent } from '/src/lib/volume'
import { useI18n } from '/src/i18n'

const props = defineProps({
  /** The device's name, for the screen reader. */
  name: { type: String, required: true },
  /** Its volume, 0 to 1. */
  level: { type: Number, required: true },
})
defineEmits(['input', 'commit'])

const { t } = useI18n()
const percent = computed(() => volumePercent(props.level))
</script>
