<template>
  <div
    class="mx-auto flex max-w-[960px] flex-col gap-6 px-4 pt-6 pb-10 sm:px-6 md:pt-8 lg:px-10"
  >
    <PageHeader
      :title="t('maintenance.title')"
      :subtitle="t('maintenance.subtitle')"
    >
      <UiButton
        v-if="auth.isAdmin.value"
        variant="ghost"
        icon="refresh"
        :loading="loading"
        @click="load"
      >
        <span class="max-sm:sr-only">{{ t('common.refresh') }}</span>
      </UiButton>
    </PageHeader>

    <UiEmpty
      v-if="!auth.isAdmin.value"
      icon="lock"
      :title="t('maintenance.adminOnly')"
      :body="t('maintenance.adminOnlyHint')"
    />

    <template v-else>
      <p v-if="failed" class="text-[13px] text-danger" role="alert">
        {{ t('maintenance.loadFailed') }}
      </p>

      <UiPanelSkeleton v-if="!view && !failed" />

      <template v-if="view">
        <MemoryPanel
          :memory="view.memory"
          :recommendation="view.recommendation"
          :saving="saving"
          @save="saveBudget"
        />

        <QueueBoard
          :view="view"
          :busy="busy"
          @move="move"
          @remove="drop"
          @pause="pause"
        />

        <UiPanel
          v-if="view.interrupted.length"
          :title="t('maintenance.interruptedTitle')"
          :description="t('maintenance.interruptedHint')"
        >
          <ul class="flex flex-col divide-y divide-line">
            <li
              v-for="job in view.interrupted"
              :key="job.run_id"
              class="flex flex-wrap items-center justify-between gap-3 py-3"
            >
              <p class="min-w-0 text-sm font-semibold text-fg">
                {{ job.title }}
              </p>
              <div class="flex items-center gap-2">
                <UiButton
                  v-if="job.can_start"
                  variant="primary"
                  size="sm"
                  :loading="starting === job.kind"
                  @click="begin(job.kind)"
                >
                  {{ t('maintenance.startAgain') }}
                </UiButton>
                <UiButton
                  v-else
                  variant="secondary"
                  size="sm"
                  :to="jobLink(job)"
                  icon-right="arrow-up-right"
                >
                  {{ t('maintenance.open') }}
                </UiButton>
                <UiButton variant="plain" size="sm" @click="drop(job)">
                  {{ t('maintenance.remove') }}
                </UiButton>
              </div>
            </li>
          </ul>
        </UiPanel>

        <UiPanel :title="t('maintenance.startTitle')">
          <ul class="flex flex-col divide-y divide-line">
            <li
              v-for="job in view.startable"
              :key="job.kind"
              class="flex flex-wrap items-center justify-between gap-3 py-3"
            >
              <p class="min-w-0 text-sm font-medium text-fg">{{ job.title }}</p>
              <UiButton
                v-if="job.can_start && queueState(view, job.kind)"
                data-start="busy"
                variant="secondary"
                size="sm"
                disabled
              >
                {{
                  queueState(view, job.kind) === 'running'
                    ? t('maintenance.startRunning')
                    : t('maintenance.startWaiting')
                }}
              </UiButton>
              <UiButton
                v-else-if="job.can_start"
                variant="secondary"
                size="sm"
                :loading="starting === job.kind"
                @click="begin(job.kind)"
              >
                {{ t('maintenance.start') }}
              </UiButton>
              <UiButton
                v-else
                variant="ghost"
                size="sm"
                :to="jobLink(job)"
                icon-right="arrow-up-right"
              >
                {{ t('maintenance.open') }}
              </UiButton>
            </li>
          </ul>
        </UiPanel>

        <RatingsPanel />

        <RecentList :history="view.history" />
      </template>
    </template>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import PageHeader from '/src/components/library/PageHeader.vue'
import MemoryPanel from '/src/components/maintenance/MemoryPanel.vue'
import QueueBoard from '/src/components/maintenance/QueueBoard.vue'
import RatingsPanel from '/src/components/maintenance/RatingsPanel.vue'
import RecentList from '/src/components/maintenance/RecentList.vue'
import UiButton from '/src/components/ui/UiButton.vue'
import UiEmpty from '/src/components/ui/UiEmpty.vue'
import UiPanel from '/src/components/ui/UiPanel.vue'
import UiPanelSkeleton from '/src/components/ui/UiPanelSkeleton.vue'
import { useI18n } from '/src/i18n'
import { jobLink } from '/src/lib/jobLink'
import API from '/src/model/api'
import { useAuth } from '/src/model/auth'
import {
  isWaiting,
  notifyWaiting,
  queueState,
  useMaintenance,
} from '/src/model/maintenance'
import { useUi } from '/src/model/ui'

const { t } = useI18n()
const auth = useAuth()
const ui = useUi()
// Reads every 3 s while this page is open, and stops when it closes.
const { view, loading, failed, load, start, remove, moveRun, setPaused } =
  useMaintenance({ fast: true })

const saving = ref(false)
const starting = ref('')
// What the board is changing: 'pause', or the run being moved/removed.
const busy = ref('')

async function saveBudget(gb) {
  saving.value = true
  try {
    await API.setSettings({ memory_budget_gb: gb })
    await load()
    ui.toast(t('maintenance.saved'), { kind: 'success' })
  } catch (err) {
    ui.toast(err?.response?.data?.detail || t('maintenance.saveFailed'), {
      kind: 'error',
    })
  } finally {
    saving.value = false
  }
}

async function begin(kind) {
  starting.value = kind
  try {
    const res = await start(kind)
    if (isWaiting(res)) notifyWaiting(res)
    else ui.toast(t('maintenance.started'), { kind: 'success' })
  } catch (err) {
    const detail = err?.response?.data?.detail
    const busy = detail?.code === 'doctor_busy'
    ui.toast(
      busy
        ? t('maintenance.doctorBusy')
        : typeof detail === 'string'
          ? detail
          : t('maintenance.startFailed'),
      { kind: 'error' }
    )
  } finally {
    starting.value = ''
  }
}

async function drop(job) {
  busy.value = job.run_id
  try {
    await remove(job.run_id)
  } catch {
    ui.toast(t('maintenance.removeFailed'), { kind: 'error' })
  } finally {
    busy.value = ''
  }
}

async function move(job, position) {
  busy.value = job.run_id
  try {
    await moveRun(job.run_id, position)
  } catch {
    // It started or was taken out since the page last looked.
    ui.toast(t('maintenance.moveFailed'), { kind: 'error' })
  } finally {
    busy.value = ''
  }
}

async function pause(paused) {
  busy.value = 'pause'
  try {
    await setPaused(paused)
  } catch {
    ui.toast(t('maintenance.pauseFailed'), { kind: 'error' })
  } finally {
    busy.value = ''
  }
}
</script>
