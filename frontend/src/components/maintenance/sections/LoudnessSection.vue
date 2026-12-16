<template>
  <div class="flex flex-col gap-3 p-5">
    <p class="text-[13px] text-pretty text-muted">
      {{ t('normalization.analysisHint') }}
    </p>
    <p v-if="status" class="text-sm" role="status">
      {{
        t('normalization.progress', {
          done: status.done,
          total: status.total,
          failed: status.failed,
        })
      }}
    </p>
    <div class="flex flex-wrap gap-2">
      <UiButton :disabled="busy || status?.active" @click="control('start')">{{
        t('normalization.analyze')
      }}</UiButton>
      <UiButton
        v-if="status?.active"
        variant="ghost"
        :disabled="busy || status.pause_requested"
        @click="control('pause')"
        >{{ t('normalization.pause') }}</UiButton
      >
      <UiButton
        v-if="!status?.active && status?.pending"
        variant="ghost"
        :disabled="busy"
        @click="control('resume')"
        >{{ t('normalization.resume') }}</UiButton
      >
    </div>
    <p
      v-if="status?.pause_requested && status?.active"
      class="text-sm text-muted"
    >
      {{ t('normalization.pausing') }}
    </p>
    <p v-if="error" class="text-sm text-danger" role="alert">{{ error }}</p>
  </div>
</template>

<script setup>
// The loudness analysis, moved here from Settings → General (volume
// normalization). It polls every 3 s while an analysis runs, and stops
// when the section closes. A run that starts or ends elsewhere (the queue
// board, the schedule, a turn in line) shows in the page's view first:
// the body reads again then, so it agrees with the header.
import { onMounted, onUnmounted, ref, watch } from 'vue'
import UiButton from '/src/components/ui/UiButton.vue'
import API from '/src/model/api'
import { applyUnlessWaiting, useMaintenance } from '/src/model/maintenance'
import { sectionStatus } from '/src/model/maintenanceSections'
import { useAuth } from '/src/model/auth'
import { useI18n } from '/src/i18n'

const { t } = useI18n()
const auth = useAuth()
const status = ref(null)
const error = ref('')
const busy = ref(false)
let timer
let unmounted = false

// Polled only while an analysis runs.
function schedule() {
  clearTimeout(timer)
  if (!unmounted && status.value?.active) timer = setTimeout(refresh, 3000)
}
async function refresh() {
  if (!auth.isAdmin.value) return
  try {
    status.value = (await API.getLoudnessStatus()).data
  } catch {
    error.value = t('normalization.states.unavailable')
  }
  schedule()
}
async function control(action) {
  busy.value = true
  error.value = ''
  try {
    const res = await API.controlLoudness(action)
    // Waiting in line: the answer is not the analysis status.
    applyUnlessWaiting(res, (data) => (status.value = data))
  } catch (err) {
    error.value = err?.response?.data?.detail || t('toast.actionFailed')
  } finally {
    busy.value = false
  }
  schedule()
}
const { view } = useMaintenance()
watch(
  () => sectionStatus(view.value, 'loudness')?.state,
  () => {
    if (!unmounted) refresh()
  }
)
onMounted(refresh)
onUnmounted(() => {
  unmounted = true
  clearTimeout(timer)
})
</script>
