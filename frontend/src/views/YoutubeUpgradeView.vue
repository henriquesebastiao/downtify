<template>
  <div
    class="mx-auto flex max-w-[1180px] flex-col gap-6 px-4 pt-6 pb-10 sm:px-6 md:pt-8 lg:px-10"
  >
    <PageHeader
      :title="t('youtubeUpgrade.title')"
      :subtitle="t('youtubeUpgrade.subtitle')"
    >
      <UiButton variant="ghost" icon="wand" :to="{ name: 'Upgrade' }">
        <span class="max-sm:sr-only">
          {{ t('youtubeUpgrade.backToUpgrade') }}
        </span>
      </UiButton>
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
      :title="t('youtubeUpgrade.adminOnly')"
    />

    <template v-else>
      <!-- The true quality of YouTube files: why this page exists. -->
      <section
        class="rounded-panel border border-accent/30 bg-accent/6 px-4 py-3"
        :aria-label="t('youtubeUpgrade.trueQualityTitle')"
      >
        <p class="font-semibold text-fg">
          {{ t('youtubeUpgrade.trueQualityTitle') }}
        </p>
        <p class="mt-1 text-sm text-pretty text-fg">
          {{ t('youtubeUpgrade.trueQuality') }}
        </p>
      </section>

      <p class="text-sm text-pretty text-muted">
        {{ t('youtubeUpgrade.howItWorks') }}
      </p>

      <p
        v-for="note in notes"
        :key="note"
        class="rounded-panel border border-warn/40 bg-warn/8 px-4 py-3 text-sm text-fg"
        role="status"
      >
        {{ note }}
      </p>

      <div class="flex flex-wrap items-center gap-3">
        <UiButton
          v-if="!status?.running"
          variant="primary"
          icon="play"
          :disabled="!status || !status.slskd || !status.trash || busy"
          @click="start"
        >
          {{ t('youtubeUpgrade.start') }}
        </UiButton>
        <UiButton
          v-else
          variant="secondary"
          icon="pause"
          :disabled="busy || stopAsked"
          @click="stop"
        >
          {{ t('youtubeUpgrade.stop') }}
        </UiButton>
        <UiSwitch
          :model-value="Boolean(status?.nightly)"
          class="min-w-0 basis-72"
          :label="t('youtubeUpgrade.nightly')"
          :description="t('youtubeUpgrade.nightlyHint')"
          :disabled="!status || busy"
          @update:model-value="setNightly"
        />
      </div>

      <p v-if="error" class="text-[13px] text-danger" role="alert">
        {{ error }}
      </p>
      <p v-if="info" class="text-[13px] text-muted" role="status">
        {{ info }}
      </p>

      <UiPanel
        v-if="status"
        :title="
          status.running
            ? t('youtubeUpgrade.running')
            : t('youtubeUpgrade.idle')
        "
      >
        <div
          class="flex flex-col gap-2 text-[13px] text-muted"
          aria-live="polite"
        >
          <p v-if="status.running && status.current" class="truncate text-fg">
            {{ t('youtubeUpgrade.current', { file: status.current }) }}
          </p>
          <template v-if="analysingNow(status)">
            <UiProgress
              :value="
                (100 * status.analysing.done) /
                Math.max(1, status.analysing.total)
              "
              :height="6"
            />
            <p class="tabular">
              {{
                t('youtubeUpgrade.analysing', {
                  done: status.analysing.done,
                  total: status.analysing.total,
                })
              }}
            </p>
          </template>
          <p v-if="status.running && stopAsked">
            {{ t('youtubeUpgrade.stopping') }}
          </p>
        </div>
        <dl class="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
          <div
            v-for="tile in tiles"
            :key="tile.key"
            class="rounded-control border border-line-2 bg-surface px-3 py-2"
          >
            <dt class="text-[12px] text-muted">
              {{ t('youtubeUpgrade.counts.' + tile.key) }}
            </dt>
            <dd class="tabular text-lg font-semibold text-fg">
              {{ tile.count }}
            </dd>
          </div>
        </dl>
      </UiPanel>

      <UiEmpty
        v-if="status && !found && !status.running && !loading"
        icon="youtube"
        :title="t('youtubeUpgrade.empty')"
        :body="t('youtubeUpgrade.emptyHint')"
      />

      <UiPanel
        v-if="reasonGroups.length"
        :title="t('youtubeUpgrade.failedTitle')"
        :description="t('youtubeUpgrade.failedHint')"
      >
        <div class="mb-3">
          <UiButton
            size="sm"
            variant="secondary"
            icon="retry"
            :disabled="!reasonGroups.some((g) => canRetry(g.reason)) || busy"
            @click="retry(null)"
          >
            {{ t('youtubeUpgrade.tryAgainAll') }}
          </UiButton>
        </div>
        <ul
          class="flex flex-col divide-y divide-line-2 overflow-hidden rounded-panel border border-line-2"
        >
          <li
            v-for="group in reasonGroups"
            :key="group.reason"
            class="flex flex-col gap-2 px-4 py-3"
          >
            <div class="flex flex-wrap items-center gap-x-3 gap-y-1">
              <span class="font-semibold text-fg">
                {{ t(reasonLabel(group.reason)) }}
              </span>
              <UiBadge tone="neutral">
                {{ t('youtubeUpgrade.songs', { count: group.count }) }}
              </UiBadge>
              <span class="flex-1" />
              <UiButton
                size="sm"
                variant="ghost"
                @click="toggleGroup(group.reason)"
              >
                {{
                  open[group.reason]
                    ? t('youtubeUpgrade.hideSongs')
                    : t('youtubeUpgrade.showSongs')
                }}
              </UiButton>
              <UiButton
                size="sm"
                icon="retry"
                :disabled="busy"
                @click="retry([group.reason])"
              >
                {{ t('youtubeUpgrade.tryAgain') }}
              </UiButton>
            </div>
            <p class="text-[13px] text-pretty text-muted">
              {{ t(reasonHint(group.reason)) }}
            </p>
            <p v-if="!canRetry(group.reason)" class="text-[12px] text-faint">
              {{ t('youtubeUpgrade.noRetry') }}
            </p>
            <ul
              v-if="open[group.reason]"
              class="flex flex-col gap-0.5 text-[12px] text-faint"
            >
              <li
                v-for="row in failedFor(group.reason)"
                :key="row.file"
                class="truncate"
              >
                {{ row.file }}
                <template v-if="row.detail"> · {{ row.detail }}</template>
              </li>
            </ul>
          </li>
        </ul>
      </UiPanel>

      <UiPanel
        v-if="review.length"
        :title="t('youtubeUpgrade.reviewTitle')"
        :description="t('youtubeUpgrade.reviewHint')"
      >
        <ul
          class="flex flex-col divide-y divide-line-2 overflow-hidden rounded-panel border border-line-2"
        >
          <li
            v-for="row in review"
            :key="row.file"
            class="flex flex-wrap items-start gap-x-4 gap-y-2 px-4 py-3"
          >
            <div class="min-w-0 flex-1 basis-60">
              <p class="truncate font-semibold text-fg">{{ row.file }}</p>
              <p class="text-[13px] text-muted">
                {{ t(reviewKey(row.reason)) }}
              </p>
              <p
                v-if="reviewCandidate(row)"
                class="tabular mt-0.5 truncate text-[12px] text-faint"
              >
                {{ qualityLabel(reviewCandidate(row), t) }} ·
                {{ formatBytes(reviewCandidate(row).size) }} ·
                {{
                  t('lowBitrate.peer', { name: reviewCandidate(row).username })
                }}
                ·
                {{
                  t('youtubeUpgrade.match', {
                    score: reviewCandidate(row).score,
                  })
                }}
                · {{ reviewCandidate(row).name }}
              </p>
            </div>
            <div class="flex shrink-0 items-center gap-2">
              <UiButton
                size="sm"
                variant="ghost"
                icon="x"
                :disabled="busy"
                @click="decide(row.file, false)"
              >
                {{ t('youtubeUpgrade.reject') }}
              </UiButton>
              <UiButton
                size="sm"
                icon="check"
                :loading="deciding === row.file"
                :disabled="busy || !status?.trash"
                @click="decide(row.file, true)"
              >
                {{ t('youtubeUpgrade.accept') }}
              </UiButton>
            </div>
          </li>
        </ul>
      </UiPanel>

      <UiPanel
        v-if="upgraded.length"
        :title="t('youtubeUpgrade.upgradedTitle')"
        :description="t('youtubeUpgrade.upgradedHint')"
      >
        <ul class="flex flex-col gap-2 text-sm">
          <li
            v-for="row in upgraded"
            :key="row.file"
            class="flex flex-wrap items-center gap-x-3 gap-y-1"
          >
            <UiBadge tone="accent">
              {{ t('youtubeUpgrade.counts.upgraded') }}
            </UiBadge>
            <span class="min-w-0 truncate text-fg">{{ row.file }}</span>
            <span
              v-if="row.new_file"
              class="min-w-0 truncate text-[12px] text-muted"
            >
              {{ t('youtubeUpgrade.nowFile', { file: row.new_file }) }}
            </span>
          </li>
        </ul>
        <div class="mt-3">
          <UiButton
            size="sm"
            variant="ghost"
            icon="trash"
            :to="{ name: 'Trash' }"
          >
            {{ t('youtubeUpgrade.openTrash') }}
          </UiButton>
        </div>
      </UiPanel>
    </template>
  </div>
</template>

<script setup>
// "Upgrade YouTube downloads" (admins): songs that really came from
// YouTube are replaced by real Soulseek copies, in the background. Start
// runs it; nothing here changes a file by itself except Accept (a
// review) — and every replaced file goes to the music trash.
import { computed, onMounted, onUnmounted, reactive, ref } from 'vue'
import UiBadge from '/src/components/ui/UiBadge.vue'
import UiButton from '/src/components/ui/UiButton.vue'
import UiEmpty from '/src/components/ui/UiEmpty.vue'
import UiPanel from '/src/components/ui/UiPanel.vue'
import UiProgress from '/src/components/ui/UiProgress.vue'
import UiSwitch from '/src/components/ui/UiSwitch.vue'
import PageHeader from '/src/components/library/PageHeader.vue'
import API from '/src/model/api'
import { useAuth } from '/src/model/auth'
import { useLibrary } from '/src/model/library'
import { useUi } from '/src/model/ui'
import { formatBytes } from '/src/lib/format'
import { qualityLabel } from '/src/lib/lowBitrate'
import {
  analysingNow,
  canRetry,
  errorKey,
  foundCount,
  reasonHint,
  reasonLabel,
  reviewCandidate,
  reviewKey,
  sortReasons,
  stopKey,
} from '/src/lib/youtubeUpgrade'
import { useI18n } from '/src/i18n'

const POLL_MS = 3000
const RECENT = 20

const { t } = useI18n()
const auth = useAuth()
const ui = useUi()
const library = useLibrary()

const status = ref(null)
const review = ref([])
const upgraded = ref([])
const failed = ref(null)
const open = reactive({})
const loading = ref(false)
const busy = ref(false)
const deciding = ref('')
const stopAsked = ref(false)
const error = ref('')
const info = ref('')
let timer = null
let disposed = false
let wasRunning = false

const found = computed(() => foundCount(status.value?.counts))
const reasonGroups = computed(() => sortReasons(status.value?.reasons))
const tiles = computed(() => {
  const counts = status.value?.counts || {}
  const keys = ['waiting', 'upgraded', 'failed', 'review']
  // Shown only when there are some: they need nothing from anyone.
  for (const key of ['fine', 'missing']) if (counts[key]) keys.push(key)
  return [
    { key: 'found', count: found.value },
    ...keys.map((key) => ({ key, count: counts[key] || 0 })),
  ]
})
const notes = computed(() => {
  const s = status.value
  if (!s) return []
  const list = []
  if (!s.slskd) list.push(t('youtubeUpgrade.slskdOff'))
  if (!s.trash) list.push(t('youtubeUpgrade.trashOff'))
  if (s.analysis_off) list.push(t('youtubeUpgrade.analysisOff'))
  if (s.last_stop && !s.running) list.push(t(stopKey(s.last_stop.reason)))
  return list
})

function message(e) {
  const detail = e?.response?.data?.detail
  if (detail?.code) return t(errorKey(detail.code))
  return typeof detail === 'string' ? detail : t(errorKey('failed'))
}

function failedFor(reason) {
  return (failed.value || []).filter((row) => (row.reason || '') === reason)
}

async function loadLists() {
  const [inReview, done] = await Promise.all([
    API.youtubeUpgradeFiles('review', 1000),
    API.youtubeUpgradeFiles('upgraded', 1000),
  ])
  if (disposed) return
  review.value = inReview.data.files
  upgraded.value = [...done.data.files]
    .sort((a, b) => String(b.tried_at || '').localeCompare(a.tried_at || ''))
    .slice(0, RECENT)
  // Opened groups list their songs again; closed ones load when opened.
  failed.value = null
  if (Object.values(open).some(Boolean)) await loadFailed()
}

async function loadFailed() {
  const { data } = await API.youtubeUpgradeFiles('failed', 1000)
  if (!disposed) failed.value = data.files
}

async function load() {
  if (loading.value || disposed || !auth.isAdmin.value) return
  loading.value = true
  try {
    const { data } = await API.youtubeUpgradeStatus()
    if (disposed) return
    status.value = data
    if (!data.running) stopAsked.value = false
    await loadLists()
    error.value = ''
    // A run just ended: the library page should see the new files.
    if (wasRunning && !data.running) library.load({ force: true })
    wasRunning = data.running
  } catch (e) {
    error.value = message(e)
  } finally {
    loading.value = false
  }
}

/** While a run goes: only the status, the lists when a file finished. */
async function poll() {
  if (disposed || loading.value || document.hidden) return
  if (!status.value?.running) return
  try {
    const before = JSON.stringify(status.value.counts)
    const { data } = await API.youtubeUpgradeStatus()
    if (disposed) return
    status.value = data
    if (!data.running || JSON.stringify(data.counts) !== before) await load()
  } catch {
    // The next tick tries again; Refresh shows the error.
  }
}

async function act(work) {
  busy.value = true
  error.value = ''
  info.value = ''
  try {
    await work()
  } catch (e) {
    error.value = message(e)
  } finally {
    busy.value = false
  }
}

async function start() {
  const ok = await ui.confirm({
    title: t('youtubeUpgrade.confirmTitle'),
    body: t('youtubeUpgrade.confirmBody'),
    confirmLabel: t('youtubeUpgrade.start'),
  })
  if (!ok) return
  await act(async () => {
    const { data } = await API.youtubeUpgradeStart()
    status.value = data
    stopAsked.value = false
    wasRunning = data.running
  })
}

async function stop() {
  await act(async () => {
    const { data } = await API.youtubeUpgradeStop()
    status.value = data
    stopAsked.value = data.running
  })
}

async function setNightly(on) {
  await act(async () => {
    const { data } = await API.youtubeUpgradeNightly(on)
    status.value = data
  })
}

async function retry(reasons) {
  await act(async () => {
    const { data } = await API.youtubeUpgradeRetry(reasons)
    info.value = t('youtubeUpgrade.retried', { count: data.marked })
  })
}

async function toggleGroup(reason) {
  open[reason] = !open[reason]
  if (open[reason] && failed.value === null) {
    try {
      await loadFailed()
    } catch (e) {
      error.value = message(e)
    }
  }
}

/** What became of an accepted file, when it wasn't upgraded. */
function acceptOutcome(data) {
  if (data.status === 'upgraded') return ''
  if (data.status === 'stopped') return t(stopKey(data.reason))
  return t('youtubeUpgrade.acceptFailed', {
    reason:
      data.status === 'missing'
        ? t('youtubeUpgrade.counts.missing')
        : t(reasonLabel(data.reason)),
  })
}

async function decide(file, accept) {
  deciding.value = accept ? file : ''
  let outcome = ''
  await act(async () => {
    if (accept) {
      const { data } = await API.youtubeUpgradeAccept(file)
      outcome = acceptOutcome(data)
      if (!outcome) library.load({ force: true })
    } else {
      await API.youtubeUpgradeReject(file)
    }
  })
  deciding.value = ''
  const failure = error.value
  await load()
  // Reloading clears the line: what happened to the file stays on it.
  error.value = outcome || failure || error.value
}

onMounted(() => {
  load()
  timer = setInterval(poll, POLL_MS)
})
onUnmounted(() => {
  disposed = true
  clearInterval(timer)
})
</script>
