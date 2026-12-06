<template>
  <div class="flex flex-col gap-2 py-3">
    <div class="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
      <div class="min-w-0">
        <p class="truncate text-sm font-semibold text-fg">{{ job.title }}</p>
        <p v-if="job.step" class="truncate text-[13px] text-muted">
          {{ job.step }}
        </p>
      </div>
      <div class="flex flex-wrap items-center gap-2">
        <UiButton
          variant="ghost"
          size="sm"
          :to="{ name: job.screen }"
          icon-right="arrow-up-right"
        >
          {{ t('maintenance.details') }}
        </UiButton>
        <UiButton variant="plain" size="sm" :to="{ name: job.screen }">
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
import { timeLeft } from '/src/model/maintenance'

const props = defineProps({
  job: { type: Object, required: true },
})
const { t } = useI18n()

const percent = computed(() => {
  const { done, total } = props.job
  if (!total) return null
  return Math.min(100, Math.round((done / total) * 100))
})
const left = computed(() =>
  props.job.eta_seconds == null ? '' : timeLeft(props.job.eta_seconds, t)
)
</script>
