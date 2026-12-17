<template>
  <p
    class="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-line px-5 py-3 text-[13px] text-muted"
  >
    <span v-if="rules" class="tabular">
      slskd ·
      <span class="text-fg">{{
        t('maintenance.slskdNeeds', { kbps: rules.kbps })
      }}</span>
      ·
      <RouterLink
        :to="{ name: 'Settings', params: { section: 'files' } }"
        class="underline hover:text-fg"
        >{{
          t('maintenance.slskdAvoid', {
            formats: rules.avoid.length
              ? rules.avoid.join(', ')
              : t('maintenance.slskdAvoidNone'),
          })
        }}</RouterLink
      >
      ·
      {{
        t('maintenance.slskdLength', {
          seconds: rules.seconds,
          percent: rules.percent,
        })
      }}
    </span>
    <RouterLink
      :to="{
        name: 'Settings',
        params: { section: 'files' },
        hash: '#slskd-quality',
      }"
      class="text-accent underline"
      >{{ t('maintenance.slskdQualitySettings') }}</RouterLink
    >
  </p>
</template>

<script setup>
// The rules the YouTube upgrade and Low-bitrate jobs pick slskd copies
// by (see slskdLine.js), read from the server settings, and where to
// change them: Formats to avoid under Downloads & files, the length
// tolerances under Audio sources. These jobs keep their own rules; the
// link goes to the everyday slskd quality ladder (Downloads & files >
// slskd quality), which they don't use.
import { computed, onMounted, ref } from 'vue'
import API from '/src/model/api'
import { useI18n } from '/src/i18n'
import { slskdRules } from '/src/components/maintenance/slskdLine'

const { t } = useI18n()
const settings = ref(null)

const rules = computed(() => slskdRules(settings.value))

onMounted(async () => {
  try {
    settings.value = (await API.getSettings()).data || null
  } catch {
    // Only the link is shown.
  }
})
</script>
