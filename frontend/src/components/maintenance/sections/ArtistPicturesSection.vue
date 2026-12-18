<template>
  <div class="flex flex-col gap-4 p-5">
    <p class="text-[13px] text-pretty text-muted">
      {{ t('maintenance.sharpenHint') }}
    </p>

    <p class="text-sm text-fg" data-last-sharpen role="status">
      {{ lastLine }}
    </p>
    <p v-if="last?.error" class="text-[13px] text-danger">{{ last.error }}</p>

    <!-- The pass running now (or the last one): how far it got. -->
    <div v-if="pass" class="flex flex-col gap-2" data-sharpen-progress>
      <UiProgress
        v-if="pass.active"
        :value="passPercent ?? 0"
        :indeterminate="passPercent === null"
        :height="6"
      />
      <p class="tabular text-[13px] text-muted" role="status">
        {{
          t(
            pass.active
              ? 'maintenance.sharpenCounting'
              : 'maintenance.sharpenCounted',
            {
              done: (pass.done || 0).toLocaleString(),
              total: (pass.total || 0).toLocaleString(),
            }
          )
        }}
        ·
        {{
          t('maintenance.sharpenCounts', {
            replaced: (pass.replaced || 0).toLocaleString(),
            kept: (pass.kept || 0).toLocaleString(),
            skipped: (pass.skipped || 0).toLocaleString(),
          })
        }}
      </p>
      <p v-if="!pass.active && stoppedText" class="text-[13px] text-muted">
        {{ stoppedText }}
      </p>
    </div>

    <div class="flex flex-wrap items-center gap-3">
      <UiButton
        v-if="runningRun"
        data-stop
        variant="secondary"
        size="sm"
        icon="x"
        :loading="stopping"
        @click="stopPass"
      >
        {{ t('maintenance.stop') }}
      </UiButton>
      <UiButton
        v-else-if="queueState(view, KIND)"
        variant="secondary"
        size="sm"
        disabled
      >
        {{
          queueState(view, KIND) === 'running'
            ? t('maintenance.startRunning')
            : t('maintenance.startWaiting')
        }}
      </UiButton>
      <UiButton
        v-else
        variant="secondary"
        size="sm"
        :loading="starting"
        @click="sharpen"
      >
        {{ t('maintenance.sharpenNow') }}
      </UiButton>
      <p class="text-[13px] text-muted">{{ t('maintenance.sharpenDaily') }}</p>
    </div>

    <p
      class="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-line pt-4 text-[13px] text-muted"
    >
      <span class="tabular">
        {{ t('settings.artistCover') }}:
        <span class="text-fg" data-photos>{{ onOff(photos) }}</span>
      </span>
      <span class="tabular">
        {{ t('settings.artistCoverBanner') }}:
        <span class="text-fg" data-banners>{{ onOff(banners) }}</span>
      </span>
      <RouterLink
        :to="{
          name: 'Settings',
          params: { section: 'files' },
          hash: '#artist-photos',
        }"
        class="text-accent underline"
        >{{ t('maintenance.editInSettings') }}</RouterLink
      >
    </p>
  </div>
</template>

<script setup>
// What the daily artist picture sharpening did last, a button to run it
// now, and the two download settings it depends on (read only: they live
// in Settings → Downloads & files).
import { computed, onMounted, ref } from 'vue'
import UiButton from '/src/components/ui/UiButton.vue'
import UiProgress from '/src/components/ui/UiProgress.vue'
import { useI18n } from '/src/i18n'
import API from '/src/model/api'
import {
  isWaiting,
  notifyWaiting,
  queueState,
  useMaintenance,
} from '/src/model/maintenance'
import { useUi } from '/src/model/ui'

const KIND = 'artist_art_sharpen'
const { t } = useI18n()
const ui = useUi()
const { view, start, stopRun } = useMaintenance()
const starting = ref(false)
const stopping = ref(false)

// GET /api/maintenance sections['artist-pictures']: the latest pass.
const pass = computed(() => view.value?.sections?.['artist-pictures'] || null)
const passPercent = computed(() => {
  const { done, total } = pass.value || {}
  if (!total) return null
  return Math.min(100, Math.round((done / total) * 100))
})
const STOPPED = {
  asked: 'maintenance.sharpenStoppedAsked',
  settings_off: 'maintenance.sharpenStoppedSettings',
  step_aside: 'maintenance.sharpenSteppedAside',
}
const stoppedText = computed(() => {
  const key = STOPPED[pass.value?.stopped]
  return key ? t(key) : ''
})
// The queue's run of it, while it runs: what Stop stops.
const runningRun = computed(
  () =>
    (view.value?.running || []).find(
      (run) => run.kind === KIND && run.run_id && run.stoppable
    ) || null
)

async function stopPass() {
  if (!runningRun.value) return
  stopping.value = true
  try {
    await stopRun(runningRun.value.run_id)
    ui.toast(t('maintenance.stopping'), { kind: 'success' })
  } catch {
    ui.toast(t('maintenance.stopFailed'), { kind: 'error' })
  } finally {
    stopping.value = false
  }
}
const photos = ref(null)
const banners = ref(null)

const STATES = {
  done: 'maintenance.stateDone',
  stopped: 'maintenance.stateStopped',
  failed: 'maintenance.stateFailed',
  skipped: 'maintenance.stateSkipped',
  interrupted: 'maintenance.stateInterrupted',
}

const last = computed(
  () => (view.value?.history || []).find((run) => run.kind === KIND) || null
)
const lastLine = computed(() => {
  if (!last.value) return t('maintenance.sharpenNever')
  const date = new Date(last.value.finished_at || last.value.started_at)
  return t('maintenance.sharpenLast', {
    when: Number.isNaN(date.getTime()) ? '' : date.toLocaleString(),
    state: t(STATES[last.value.state] || 'maintenance.stateDone'),
  })
})

const onOff = (value) =>
  value === null
    ? '—'
    : value
      ? t('maintenance.settingOn')
      : t('maintenance.settingOff')

async function sharpen() {
  starting.value = true
  try {
    const res = await start(KIND)
    if (isWaiting(res)) notifyWaiting(res)
    else ui.toast(t('maintenance.started'), { kind: 'success' })
  } catch (err) {
    const detail = err?.response?.data?.detail
    ui.toast(
      typeof detail === 'string' ? detail : t('maintenance.startFailed'),
      {
        kind: 'error',
      }
    )
  } finally {
    starting.value = false
  }
}

onMounted(async () => {
  try {
    const data = (await API.getSettings()).data
    photos.value = Boolean(data?.download_cover_art_artist)
    banners.value = Boolean(data?.download_cover_art_artist_banner)
  } catch {
    // Only the link is shown.
  }
})
</script>
