<template>
  <DoctorSection
    id="covers"
    :title="t('covers.doctorTitle')"
    :description="t('covers.hint')"
    :status="badge.text"
    :status-tone="badge.tone"
  >
    <div class="px-5 py-4">
      <CoverUpgradePanel compact @status="status = $event" />
    </div>
  </DoctorSection>
</template>

<script setup>
import { computed, ref } from 'vue'

import CoverUpgradePanel from '/src/components/covers/CoverUpgradePanel.vue'
import DoctorSection from '/src/components/maintenance/doctor/DoctorSection.vue'
import { useI18n } from '/src/i18n'

const { t } = useI18n()
const status = ref(null)

// The closed header's summary: what the last check found.
const badge = computed(() => {
  const s = status.value
  if (!s || s.state === 'idle') return { text: '', tone: 'neutral' }
  if (s.state === 'running')
    return { text: t('covers.badgeRunning'), tone: 'accent' }
  const c = s.counts || {}
  if (s.look_only && c.can_upgrade)
    return {
      text: t('covers.badgeCanUpgrade', { count: c.can_upgrade }),
      tone: 'warn',
    }
  return { text: t('covers.badgeFine'), tone: 'accent' }
})
</script>
