<template>
  <UiPanel :title="t('maintenance.recentTitle')">
    <ul v-if="history.length" class="flex flex-col divide-y divide-line">
      <li
        v-for="job in history"
        :key="job.run_id"
        class="flex flex-wrap items-center justify-between gap-3 py-3"
      >
        <div class="min-w-0">
          <p class="text-sm font-medium text-fg">{{ job.title }}</p>
          <p class="text-[12px] text-muted">
            {{ when(job.finished_at) }}
          </p>
          <p
            v-if="job.error || job.cause_title"
            class="text-[12px]"
            :class="job.state === 'skipped' ? 'text-muted' : 'text-danger'"
          >
            {{
              job.state === 'skipped'
                ? t('maintenance.skippedBecause', { reason: reason(job) })
                : errorText(job, t)
            }}
          </p>
        </div>
        <UiBadge :tone="STATES[job.state]?.tone || 'accent'">
          {{ t(STATES[job.state]?.label || 'maintenance.stateDone') }}
        </UiBadge>
      </li>
    </ul>
    <p v-else class="text-sm text-muted">
      {{ t('maintenance.nothingRecent') }}
    </p>
  </UiPanel>
</template>

<script setup>
// Jobs that left the queue: finished, stopped, failed, skipped (a job
// it needed went wrong first) or stopped by a restart.
import UiBadge from '/src/components/ui/UiBadge.vue'
import UiPanel from '/src/components/ui/UiPanel.vue'
import { useI18n } from '/src/i18n'
import { errorText } from '/src/model/maintenance'

defineProps({
  history: { type: Array, required: true },
})
const { t } = useI18n()

const STATES = {
  done: { label: 'maintenance.stateDone', tone: 'accent' },
  stopped: { label: 'maintenance.stateStopped', tone: 'warn' },
  failed: { label: 'maintenance.stateFailed', tone: 'danger' },
  skipped: { label: 'maintenance.stateSkipped', tone: 'neutral' },
  interrupted: { label: 'maintenance.stateInterrupted', tone: 'warn' },
}

// Why a run was skipped, in the reader's language: the job it needed and
// how that ended. Older rows only have the server's English text.
function reason(job) {
  if (!job.cause_title || !job.cause_state) return job.error
  return job.cause_state === 'stopped'
    ? t('maintenance.causeStopped', { title: job.cause_title })
    : t('maintenance.causeFailed', { title: job.cause_title })
}

function when(iso) {
  if (!iso) return ''
  const date = new Date(iso)
  return Number.isNaN(date.getTime()) ? '' : date.toLocaleString()
}
</script>
