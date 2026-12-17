<template>
  <div class="px-5 py-3" data-youtube-quality-info>
    <details
      class="rounded-[12px] border border-dashed border-line-3 px-3 py-2 text-[13px] text-muted"
    >
      <summary
        class="flex cursor-pointer list-none items-center gap-2 font-semibold text-fg-3 [&::-webkit-details-marker]:hidden"
      >
        <AppIcon name="info" :size="14" class="text-faint" />
        {{ t('settings.youtubeInfoTitle') }}
      </summary>
      <dl class="mt-2 flex flex-col gap-2 text-pretty">
        <div v-for="part in parts" :key="part.id" :data-info-part="part.id">
          <dt class="font-semibold text-fg-3">{{ t(part.label) }}</dt>
          <dd>{{ t(part.text) }}</dd>
        </div>
      </dl>
    </details>
  </div>
</template>

<script setup>
import AppIcon from '/src/components/ui/AppIcon.vue'
import { useI18n } from '/src/i18n'

const { t } = useI18n()

// The four parts: what YouTube serves, what the MP3 conversion does to it,
// the upshot, and what keeping the original means for players.
const parts = [
  {
    id: 'what',
    label: 'settings.youtubeInfoWhatLabel',
    text: 'settings.youtubeInfoWhat',
  },
  {
    id: 'after',
    label: 'settings.youtubeInfoAfterLabel',
    text: 'settings.youtubeInfoAfter',
  },
  {
    id: 'so',
    label: 'settings.youtubeInfoSoLabel',
    text: 'settings.youtubeInfoSo',
  },
  {
    id: 'keep',
    label: 'settings.youtubeInfoKeepLabel',
    text: 'settings.youtubeInfoKeep',
  },
]
</script>
