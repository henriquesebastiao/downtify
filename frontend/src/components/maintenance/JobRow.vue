<template>
  <div class="flex flex-col gap-2 py-3">
    <div class="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
      <div class="min-w-0">
        <p
          class="text-sm font-semibold break-words text-fg max-sm:line-clamp-2 sm:truncate"
        >
          {{ job.title }}
        </p>
        <p v-if="step" class="truncate text-[13px] text-muted">
          {{ step }}
        </p>
      </div>
      <div class="flex flex-wrap items-center gap-2">
        <UiButton
          variant="ghost"
          size="sm"
          :to="jobLink(job)"
          icon-right="arrow-up-right"
        >
          {{ t('maintenance.details') }}
        </UiButton>
        <!-- Stops it here; a job the board can't stop links to its section,
             where its own controls are. -->
        <UiButton
          v-if="job.stoppable"
          data-stop
          variant="secondary"
          size="sm"
          icon="x"
          :loading="busy"
          @click="emit('stop')"
        >
          {{ t('maintenance.stop') }}
        </UiButton>
        <UiButton v-else variant="plain" size="sm" :to="jobLink(job)">
          {{ t('maintenance.pauseStop') }}
        </UiButton>
      </div>
    </div>
    <UiProgress
      :value="percent ?? 0"
      :indeterminate="percent === null"
      :height="6"
    />
    <p class="tabular flex flex-wrap gap-x-3 text-[12px] text-muted">
      <span v-if="percent !== null">
        {{ job.done.toLocaleString() }} / {{ job.total.toLocaleString() }} ·
        {{ percent }}%
      </span>
      <span v-if="left">{{ left }}</span>
    </p>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import UiButton from '/src/components/ui/UiButton.vue'
import UiProgress from '/src/components/ui/UiProgress.vue'
import { useI18n } from '/src/i18n'
import { jobLink } from '/src/lib/jobLink'
import { stepText, timeLeft } from '/src/model/maintenance'

const props = defineProps({
  job: { type: Object, required: true },
  // Its Stop is being sent.
  busy: { type: Boolean, default: false },
})
const emit = defineEmits(['stop'])
const { t } = useI18n()

const percent = computed(() => {
  const { done, total } = props.job
  if (!total) return null
  return Math.min(100, Math.round((done / total) * 100))
})
// The Doctor's steps come as keys: said in the reader's language.
const step = computed(() => stepText(props.job, t))
const left = computed(() =>
  props.job.eta_seconds == null ? '' : timeLeft(props.job.eta_seconds, t)
)
</script>
