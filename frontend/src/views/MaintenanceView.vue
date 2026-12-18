<template>
  <div
    ref="pageRoot"
    class="mx-auto flex max-w-[1180px] flex-col gap-6 px-4 pt-6 pb-10 sm:px-6 md:pt-8 lg:px-10"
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

    <SectionChips v-if="auth.isAdmin.value" />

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
        <QueueBoard
          id="queue"
          class="scroll-mt-20 md:scroll-mt-24"
          :view="view"
          :busy="busy"
          :focus-busy="focusBusy"
          @move="move"
          @remove="drop"
          @stop="stop"
          @pause="pause"
          @focus="switchFocus"
        />

        <MaintenanceSection id="memory" :title="t('maintenance.memoryTitle')">
          <MemoryPanel
            :memory="view.memory"
            :recommendation="view.recommendation"
            :usage="view.usage || []"
            :saving="saving"
            @save="saveBudget"
          />
        </MaintenanceSection>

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

        <MaintenanceSection
          v-for="section in sections"
          :id="section.id"
          :key="section.id"
          :title="t(section.title)"
          :summary="summaryOf(section.id)"
          :tone="toneOf(section.id)"
          :busy="busyOf(section.id)"
        >
          <SlskdSettingsLine v-if="section.slskd" />
          <component :is="section.component" />
        </MaintenanceSection>

        <RecentList :history="view.history" />
      </template>
    </template>
  </div>
</template>

<script setup>
import { defineAsyncComponent, nextTick, onUnmounted, ref, watch } from 'vue'
import {
  isNavigationFailure,
  NavigationFailureType,
  useRoute,
  useRouter,
} from 'vue-router'
import PageHeader from '/src/components/library/PageHeader.vue'
import MaintenanceSection from '/src/components/maintenance/MaintenanceSection.vue'
import SlskdSettingsLine from '/src/components/maintenance/SlskdSettingsLine.vue'
import MemoryPanel from '/src/components/maintenance/MemoryPanel.vue'
import QueueBoard from '/src/components/maintenance/QueueBoard.vue'
import RecentList from '/src/components/maintenance/RecentList.vue'
import SectionChips from '/src/components/maintenance/SectionChips.vue'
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
import {
  autoOpen,
  openFromHash,
  sectionStatus,
} from '/src/model/maintenanceSections'
import { useUi } from '/src/model/ui'

const { t } = useI18n()
const auth = useAuth()
const ui = useUi()
const route = useRoute()
const router = useRouter()
const pageRoot = ref(null)
// Reads every 3 s while this page is open, and stops when it closes.
const {
  view,
  loading,
  failed,
  load,
  start,
  remove,
  moveRun,
  stopRun,
  setPaused,
  setFocus,
} = useMaintenance({ fast: true })

// The moved pages, folded: each body mounts (and polls) only while open,
// and its code (with its model and WebSocket handler) loads the first
// time it opens.
const UpgradeSection = defineAsyncComponent(
  () => import('/src/components/maintenance/sections/UpgradeSection.vue')
)
const YoutubeUpgradeSection = defineAsyncComponent(
  () => import('/src/components/maintenance/sections/YoutubeUpgradeSection.vue')
)
const LowBitrateSection = defineAsyncComponent(
  () => import('/src/components/maintenance/sections/LowBitrateSection.vue')
)
const DoctorChecks = defineAsyncComponent(
  () => import('/src/components/maintenance/sections/DoctorChecks.vue')
)
const LoudnessSection = defineAsyncComponent(
  () => import('/src/components/maintenance/sections/LoudnessSection.vue')
)
const RatingsPanel = defineAsyncComponent(
  () => import('/src/components/maintenance/RatingsPanel.vue')
)
const ArtistPicturesSection = defineAsyncComponent(
  () => import('/src/components/maintenance/sections/ArtistPicturesSection.vue')
)
const AiHelperSection = defineAsyncComponent(
  () => import('/src/components/maintenance/sections/AiHelperSection.vue')
)
const sections = [
  {
    id: 'library-upgrade',
    title: 'upgrade.title',
    component: UpgradeSection,
    count: 'maintenance.sectionUpgradeCount',
  },
  {
    id: 'youtube-upgrade',
    title: 'youtubeUpgrade.title',
    component: YoutubeUpgradeSection,
    count: 'maintenance.sectionYoutubeCount',
    slskd: true,
  },
  {
    id: 'low-bitrate',
    title: 'lowBitrate.title',
    component: LowBitrateSection,
    count: 'maintenance.sectionLowBitrateCount',
    slskd: true,
  },
  {
    id: 'doctor',
    title: 'doctor.title',
    component: DoctorChecks,
    count: 'maintenance.sectionDoctorCount',
  },
  {
    id: 'loudness',
    title: 'maintenance.sectionLoudness',
    component: LoudnessSection,
  },
  {
    id: 'ratings',
    title: 'maintenance.sectionRatings',
    component: RatingsPanel,
  },
  {
    id: 'artist-pictures',
    title: 'maintenance.sectionArtistPictures',
    component: ArtistPicturesSection,
  },
  // Always the last section: not a job, a helper that is on or off.
  {
    id: 'ai-helper',
    title: 'maintenance.sectionAiHelper',
    component: AiHelperSection,
  },
]

// The AI helper runs no job: its header says Running while it is on.
const helperOn = () => Boolean(view.value?.sections?.['ai-helper']?.running)
const statusOf = (id) =>
  id === 'ai-helper'
    ? helperOn()
      ? { state: 'running', percent: null }
      : null
    : sectionStatus(view.value, id)
// Only a running job spins; the helper just being on doesn't.
const busyOf = (id) => id !== 'ai-helper' && statusOf(id)?.state === 'running'

function summaryOf(id) {
  const status = statusOf(id)
  if (status?.state === 'running') {
    return status.percent === null
      ? t('maintenance.startRunning')
      : t('maintenance.sectionRunning', { percent: status.percent })
  }
  if (status?.state === 'paused') {
    return status.percent === null
      ? t('maintenance.sectionPausedShort')
      : t('maintenance.sectionPaused', { percent: status.percent })
  }
  if (status?.state === 'waiting') {
    return t('maintenance.sectionQueued', { position: status.position })
  }
  if (status?.state === 'count') {
    const key = sections.find((section) => section.id === id).count
    return t(key, { count: status.count })
  }
  return ''
}

const TONES = { running: 'accent', paused: 'warn' }
const toneOf = (id) => TONES[statusOf(id)?.state] || 'neutral'

// A job that starts running opens its section, once per run.
watch(
  view,
  (current) => autoOpen((current?.running || []).filter((run) => run.section)),
  { immediate: true }
)

// A link to a section (#low-bitrate, or an old page's address) opens it
// and scrolls to it, once the page has loaded and the section is there.
async function openHashSection() {
  if (!auth.isAdmin.value || !view.value) return
  const id = openFromHash(route.hash)
  if (!id) return
  await nextTick()
  const target = document.getElementById(id)
  if (!target) return
  target.scrollIntoView({ block: 'start', behavior: 'smooth' })
  keepInPlace(target)
}

// Open sections above the target may still be loading and growing after
// that scroll (a cold load of an old page's address): keep the target in
// place while the page settles, for up to 3 s, or until the reader
// scrolls, touches or types.
const SETTLE_MS = 3000
const READER_EVENTS = ['wheel', 'touchstart', 'pointerdown', 'keydown']
let stopSettling = () => {}
function keepInPlace(target) {
  stopSettling()
  if (typeof ResizeObserver === 'undefined' || typeof window === 'undefined') {
    return
  }
  // The first report comes on observe, before anything moved: let the
  // smooth scroll run.
  let first = true
  const observer = new ResizeObserver(() => {
    if (first) first = false
    else target.scrollIntoView({ block: 'start' })
  })
  const timer = setTimeout(stop, SETTLE_MS)
  function stop() {
    observer.disconnect()
    clearTimeout(timer)
    for (const type of READER_EVENTS) window.removeEventListener(type, stop)
    stopSettling = () => {}
  }
  for (const type of READER_EVENTS) {
    window.addEventListener(type, stop, { passive: true })
  }
  observer.observe(pageRoot.value || document.body)
  stopSettling = stop
}
onUnmounted(() => stopSettling())
let firstLoad = true
watch(
  view,
  (current) => {
    if (!current || !firstLoad) return
    firstLoad = false
    openHashSection()
  },
  { immediate: true }
)
watch(() => route.hash, openHashSection)
// A link to the hash the page is already on (the board's Details, an Open
// button) is a duplicated navigation: the hash doesn't change, so open and
// scroll from here.
const stopDuplicates = router.afterEach((to, _from, failure) => {
  if (
    to.name === 'Maintenance' &&
    isNavigationFailure(failure, NavigationFailureType.duplicated)
  ) {
    openHashSection()
  }
})
onUnmounted(stopDuplicates)

const saving = ref(false)
const starting = ref('')
// What the board is changing: 'pause', or the run being moved/removed.
const busy = ref('')
// Focus mode is being saved. On its own: a move that ends meanwhile must
// not unlock the switch.
const focusBusy = ref(false)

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

async function stop(job) {
  busy.value = job.run_id
  try {
    await stopRun(job.run_id)
    ui.toast(t('maintenance.stopping'), { kind: 'success' })
  } catch {
    ui.toast(t('maintenance.stopFailed'), { kind: 'error' })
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

async function switchFocus(on) {
  focusBusy.value = true
  try {
    await setFocus(on)
  } catch {
    ui.toast(t('maintenance.focusFailed'), { kind: 'error' })
  } finally {
    focusBusy.value = false
  }
}
</script>
