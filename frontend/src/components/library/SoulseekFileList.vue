<template>
  <div class="flex flex-col gap-1">
    <ul
      class="flex animate-reveal flex-col gap-1"
      role="radiogroup"
      :aria-label="t('replace.results')"
    >
      <li v-for="item in shown" :key="item.id">
        <div
          role="radio"
          tabindex="0"
          :aria-checked="modelValue === item.id"
          class="flex cursor-pointer flex-col gap-1 rounded-control border px-2.5 py-2 transition-colors"
          :class="
            modelValue === item.id
              ? 'border-accent bg-accent/8'
              : 'border-transparent hover:bg-surface-2'
          "
          @click="$emit('update:modelValue', item.id)"
          @keydown.enter.prevent="$emit('update:modelValue', item.id)"
          @keydown.space.prevent="$emit('update:modelValue', item.id)"
        >
          <span class="text-sm font-medium [overflow-wrap:anywhere]">
            {{ item.name }}
          </span>
          <span v-if="item.folder" class="truncate text-[12px] text-muted">
            {{ item.folder }}
          </span>
          <span
            class="flex flex-wrap items-center gap-x-2 gap-y-1 text-[12px] text-muted"
          >
            <UiBadge v-if="item.matches" tone="accent">
              {{ t('replace.goodMatch') }}
            </UiBadge>
            <span class="font-medium text-fg-3">
              {{ qualityLabel(item, t) }}
              <template v-if="converted(item)">→ {{ ownFormat }}</template>
            </span>
            <span
              v-if="item.duration"
              class="tabular"
              :class="sameLength(item.duration_diff) ? 'text-accent' : ''"
            >
              {{ formatDuration(item.duration) }}
              <template v-if="lengthDiff(item.duration_diff)">
                ({{ lengthDiff(item.duration_diff) }})
              </template>
            </span>
            <span class="tabular">{{ formatBytes(item.size) }}</span>
            <span class="[overflow-wrap:anywhere]">
              {{ t('lowBitrate.peer', { name: item.username }) }}
              <template v-if="!item.free_slot">
                · {{ t('lowBitrate.queued', { count: item.queue }) }}
              </template>
            </span>
          </span>
        </div>
      </li>
    </ul>
    <UiButton
      v-if="files.length > shown.length"
      class="self-start"
      size="sm"
      variant="ghost"
      @click="all = true"
    >
      {{ t('lowBitrate.showMore', { count: files.length - shown.length }) }}
    </UiButton>
  </div>
</template>

<script setup>
// The Soulseek files a search found for "Replace audio", to pick one from.
import { computed, ref, watch } from 'vue'
import UiBadge from '../ui/UiBadge.vue'
import UiButton from '../ui/UiButton.vue'
import { formatBytes, formatDuration } from '/src/lib/format'
import { qualityLabel } from '/src/lib/lowBitrate'
import { lengthDiff, sameLength } from '/src/lib/replaceAudio'
import { useI18n } from '/src/i18n'

/** Files shown before "Show more". */
const FIRST = 10

const props = defineProps({
  files: { type: Array, required: true },
  modelValue: { type: String, default: '' },
  // The track's own format ('MP3'): other formats are converted to it.
  ownFormat: { type: String, default: '' },
})
defineEmits(['update:modelValue'])

const { t } = useI18n()
const all = ref(false)
const shown = computed(() =>
  all.value ? props.files : props.files.slice(0, FIRST)
)
const converted = (item) =>
  Boolean(props.ownFormat) && item.format.toUpperCase() !== props.ownFormat

watch(
  () => props.files,
  () => {
    all.value = false
  }
)
</script>
