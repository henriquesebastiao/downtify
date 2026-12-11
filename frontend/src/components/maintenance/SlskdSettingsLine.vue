<template>
  <p
    class="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-line px-5 py-3 text-[13px] text-muted"
  >
    <span v-if="slskd" class="tabular">
      slskd · {{ t('settings.slskdFormats') }}:
      <span class="text-fg">{{ formats || '—' }}</span>
      <template v-if="slskd.min_bitrate">
        · {{ t('settings.slskdMinBitrate') }}:
        <span class="text-fg">{{ slskd.min_bitrate }} kbps</span>
      </template>
    </span>
    <RouterLink
      :to="{ name: 'Settings', params: { section: 'sources' } }"
      class="text-accent underline"
      >{{ t('maintenance.editInSettings') }}</RouterLink
    >
  </p>
</template>

<script setup>
// The slskd quality settings the YouTube and low-bitrate jobs search
// with, read from the server settings, and where to change them.
import { computed, onMounted, ref } from 'vue'
import API from '/src/model/api'
import { useI18n } from '/src/i18n'

const { t } = useI18n()
const slskd = ref(null)

const formats = computed(() => (slskd.value?.extensions || []).join(', '))

onMounted(async () => {
  try {
    slskd.value = (await API.getSettings()).data?.slskd || null
  } catch {
    // Only the link is shown.
  }
})
</script>
