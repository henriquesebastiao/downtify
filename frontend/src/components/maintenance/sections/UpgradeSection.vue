<template>
  <div class="flex flex-col gap-6 p-5">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <p class="min-w-0 flex-1 basis-60 text-sm text-pretty text-muted">
        {{ t('upgrade.subtitle') }}
      </p>
      <div class="flex flex-wrap items-center gap-2">
        <UiButton
          v-if="canPause"
          variant="secondary"
          icon="pause"
          @click="pause"
        >
          {{ t('upgrade.pause') }}
        </UiButton>
        <UiButton
          v-if="canResume"
          variant="primary"
          icon="play"
          @click="resume"
        >
          {{ t('upgrade.resume') }}
        </UiButton>
        <UiButton v-if="canCancel" variant="danger" icon="x" @click="cancel">
          {{ t('upgrade.cancel') }}
        </UiButton>
        <UiButton
          v-if="canScan"
          variant="primary"
          icon="refresh"
          :loading="loading"
          @click="runScan"
        >
          {{ hasRun ? t('upgrade.rescan') : t('upgrade.scan') }}
        </UiButton>
      </div>
    </div>

    <p v-if="error" class="text-[13px] text-danger" role="alert">
      {{ error }}
    </p>

    <UiPanel
      v-if="canScan && status.deemixAvailable"
      :title="t('upgrade.deemixTitle')"
    >
      <UiSwitch
        v-model="replaceAudio"
        :label="t('upgrade.replaceAudio')"
        :description="t('upgrade.replaceAudioHint')"
      />
      <UiSwitch
        v-if="replaceAudio"
        v-model="deleteOriginals"
        class="mt-4"
        :label="t('upgrade.deleteOriginals')"
        :description="t('upgrade.deleteOriginalsHint')"
      />
    </UiPanel>
    <UiPanel
      v-if="canScan"
      :title="t('upgrade.lyricsQuickTitle')"
      :description="t('upgrade.lyricsQuickHint')"
    >
      <UiButton
        variant="secondary"
        icon="lyrics"
        :loading="loading"
        @click="scanForLyrics"
      >
        {{ t('upgrade.lyricsQuickButton') }}
      </UiButton>
    </UiPanel>
    <UiPanel
      v-if="canScan"
      :title="t('upgrade.isrcQuickTitle')"
      :description="t('upgrade.isrcQuickHint')"
    >
      <div class="flex flex-wrap gap-2">
        <UiButton
          variant="secondary"
          icon="search"
          :loading="loading"
          @click="scanForIsrcs(true)"
        >
          {{ t('upgrade.isrcLookupButton') }}
        </UiButton>
        <UiButton
          variant="secondary"
          icon="tag"
          :loading="loading"
          @click="scanForIsrcs(false)"
        >
          {{ t('upgrade.isrcAddButton') }}
        </UiButton>
      </div>
    </UiPanel>
    <UiPanel
      v-if="canScan"
      :title="t('upgrade.acoustidQuickTitle')"
      :description="t('upgrade.acoustidQuickHint')"
    >
      <p v-if="acoustidWhyNot" class="mb-3 text-[13px] text-muted">
        {{ t(`upgrade.${acoustidWhyNot}`) }}
        <RouterLink
          :to="{ name: 'Settings', params: { section: 'tags' } }"
          class="text-accent underline"
          >{{ t('upgrade.acoustidOpenSettings') }}</RouterLink
        >
      </p>
      <div class="flex flex-wrap gap-2">
        <UiButton
          variant="secondary"
          icon="search"
          :loading="loading"
          :disabled="Boolean(acoustidWhyNot)"
          @click="scanBySound(true)"
        >
          {{ t('upgrade.acoustidLookupButton') }}
        </UiButton>
        <UiButton
          variant="secondary"
          icon="tag"
          :loading="loading"
          :disabled="Boolean(acoustidWhyNot)"
          @click="scanBySound(false)"
        >
          {{ t('upgrade.acoustidAddButton') }}
        </UiButton>
      </div>
    </UiPanel>
    <UiPanel
      v-if="canScan"
      :title="t('upgrade.replaygainQuickTitle')"
      :description="t('upgrade.replaygainQuickHint')"
    >
      <UiButton
        variant="secondary"
        icon="tag"
        :loading="loading"
        @click="scanForReplayGain"
      >
        {{ t('upgrade.replaygainAddButton') }}
      </UiButton>
    </UiPanel>
    <UiPanel
      v-if="canScan"
      :title="t('upgrade.videoQuickTitle')"
      :description="t('upgrade.videoQuickHint')"
    >
      <div class="flex flex-wrap gap-2">
        <UiButton
          variant="secondary"
          icon="search"
          :loading="loading"
          @click="lookUpVideos"
        >
          {{ t('upgrade.videoLookupButton') }}
        </UiButton>
        <template v-if="status.musicVideosFound">
          <UiButton variant="secondary" icon="list" @click="videosOpen = true">
            {{ t('upgrade.videoReviewButton') }}
          </UiButton>
          <UiButton
            variant="secondary"
            icon="download"
            :loading="loading"
            @click="downloadVideos()"
          >
            {{
              t('upgrade.videoDownloadAll', {
                count: status.musicVideosFound,
              })
            }}
          </UiButton>
        </template>
      </div>
      <!-- The videos already saved: by their YouTube titles, a few saved
           before playthroughs and "official audio" were told apart may
           be one. -->
      <div class="mt-4 flex flex-wrap gap-2">
        <UiButton
          variant="secondary"
          icon="check-circle"
          :loading="loading"
          @click="checkVideos"
        >
          {{ t('upgrade.videoCheckButton') }}
        </UiButton>
        <UiButton
          v-if="status.musicVideosFlagged"
          variant="secondary"
          icon="alert"
          @click="checksOpen = true"
        >
          {{
            t('upgrade.videoFlaggedButton', {
              count: status.musicVideosFlagged,
            })
          }}
        </UiButton>
      </div>
      <p class="mt-3 text-[13px] text-pretty text-muted">
        {{ t('upgrade.videoCheckHint') }}
      </p>
      <!-- More live videos for the songs that have theirs: what the
           nightly look does, at once. -->
      <template v-if="status.musicVideoMoreLive">
        <div class="mt-4 flex flex-wrap gap-2">
          <UiButton
            variant="secondary"
            icon="search"
            :loading="loading"
            @click="lookForLiveVideos"
          >
            {{ t('upgrade.videoLiveButton') }}
          </UiButton>
        </div>
        <p class="mt-3 text-[13px] text-pretty text-muted">
          {{ t('upgrade.videoLiveHint') }}
        </p>
      </template>
      <!-- Files for media servers next to the saved videos: the videos
           saved before the switch was turned on, or all of them again. -->
      <template v-if="status.musicVideoMediaFiles">
        <div class="mt-4 flex flex-wrap gap-2">
          <UiButton
            variant="secondary"
            icon="tag"
            :loading="loading"
            @click="writeVideoFiles()"
          >
            {{ t('upgrade.videoFilesButton') }}
          </UiButton>
          <UiButton
            variant="secondary"
            icon="refresh"
            :loading="loading"
            @click="writeVideoFiles({ all: true })"
          >
            {{ t('upgrade.videoFilesAgainButton') }}
          </UiButton>
        </div>
        <p class="mt-3 text-[13px] text-pretty text-muted">
          {{ t('upgrade.videoFilesHint') }}
        </p>
      </template>
      <p
        v-if="status.musicVideoArtists"
        class="mt-3 text-[13px] text-pretty text-muted"
      >
        {{ t('upgrade.videoArtistsNote') }}
      </p>
      <p
        v-if="status.musicVideosFound"
        class="mt-3 text-[13px] text-muted"
        role="status"
      >
        {{ t('upgrade.videoFound', { count: status.musicVideosFound }) }}
      </p>
    </UiPanel>
    <UiPanel
      v-if="auth.isAdmin.value"
      :title="t('lowBitrate.panelTitle')"
      :description="t('lowBitrate.panelHint')"
    >
      <UiButton
        variant="secondary"
        icon="gauge"
        :to="{ name: 'Maintenance', hash: '#low-bitrate' }"
      >
        {{ t('lowBitrate.open') }}
      </UiButton>
    </UiPanel>
    <UiPanel
      v-if="auth.isAdmin.value"
      :title="t('youtubeUpgrade.panelTitle')"
      :description="t('youtubeUpgrade.panelHint')"
    >
      <UiButton
        variant="secondary"
        icon="youtube"
        :to="{ name: 'Maintenance', hash: '#youtube-upgrade' }"
      >
        {{ t('youtubeUpgrade.open') }}
      </UiButton>
    </UiPanel>
    <p v-if="status.finalizationError" role="alert" class="text-sm text-danger">
      {{ status.finalizationError }}
    </p>
    <!-- The run paused itself: the disk is at its limit, YouTube said no. -->
    <p v-if="status.pauseReason" role="alert" class="text-sm text-danger">
      {{ status.pauseReason }}
    </p>
    <p
      v-if="
        status.replacements.prepared ||
        status.replacements.linked ||
        status.replacements.removed ||
        status.replacements.retained
      "
      class="text-sm text-muted"
    >
      {{
        t('upgrade.replacementProgress', {
          pending:
            (status.replacements.prepared || 0) +
            (status.replacements.linked || 0),
          removed: status.replacements.removed || 0,
          kept: status.replacements.retained || 0,
        })
      }}
    </p>

    <!-- Asking where the last scan got to: not "never scanned" meanwhile. -->
    <div v-if="!loaded && !error" class="flex flex-col gap-4" aria-busy="true">
      <UiSkeleton class="h-28 w-full !rounded-panel" />
      <UiSkeleton class="h-48 w-full !rounded-panel" />
    </div>

    <!-- Scanning -->
    <UiPanel v-else-if="isScanning" :title="t('upgrade.scanning')">
      <UiProgress :value="scan.pct" :indeterminate="!scan.total" :height="6" />
      <p class="mt-2.5 text-[13px] text-muted">
        {{
          t('upgrade.scanProgress', {
            done: scan.scanned,
            total: scan.total,
          })
        }}
      </p>
    </UiPanel>

    <!-- Running / paused / finished -->
    <UiPanel
      v-else-if="hasQueue"
      :title="isRunning ? t(labels.working) : stateTitle"
    >
      <UiProgress :value="tracks.pct" :height="6" />
      <div
        class="mt-3 flex flex-wrap items-center gap-x-5 gap-y-1 text-[13px] text-muted"
      >
        <span class="font-semibold text-fg">
          {{
            t('upgrade.ofTracks', { done: tracks.done, total: tracks.total })
          }}
        </span>
        <!-- A lookup moves no data: the songs' sizes would read as a
             download. -->
        <span v-if="bytes.total && !videoLookup && !videoCheck && !videoFiles">
          {{
            t('upgrade.ofBytes', {
              done: formatBytes(bytes.done),
              total: formatBytes(bytes.total),
            })
          }}
        </span>
        <span>{{ tracks.pct }}%</span>
      </div>
      <dl class="mt-4 flex flex-wrap gap-x-6 gap-y-2 text-[13px]">
        <div v-for="item in tallies" :key="item.key" class="flex gap-1.5">
          <dt class="text-muted">{{ item.label }}</dt>
          <dd class="font-semibold text-fg">{{ item.value }}</dd>
        </div>
      </dl>
      <p
        v-if="lyricsRan"
        class="mt-3 flex items-start gap-2 text-[13px] text-muted"
      >
        <AppIcon name="lyrics" :size="16" class="mt-0.5 shrink-0" />
        {{
          t('upgrade.lyricsOutcome', {
            added: status.lyrics.added,
            notFound: status.lyrics.notFound,
            failed: status.lyrics.failed,
          })
        }}
      </p>
      <p
        v-if="lyricsRan && summary.plainLyricsOnly"
        class="mt-1 pl-6 text-[13px] text-muted"
      >
        {{ t('upgrade.lyricsPlainOnly', { count: summary.plainLyricsOnly }) }}
      </p>
      <p
        v-if="videoLookup"
        class="mt-4 flex items-start gap-2 text-[13px] text-muted"
      >
        <AppIcon name="info" :size="16" class="mt-0.5 shrink-0" />
        {{ t('upgrade.videoLookupNote') }}
      </p>
      <p
        v-if="videoCheck"
        class="mt-4 flex items-start gap-2 text-[13px] text-muted"
      >
        <AppIcon name="info" :size="16" class="mt-0.5 shrink-0" />
        {{ t('upgrade.videoCheckNote') }}
      </p>
      <p
        v-if="isRunning"
        class="flex items-start gap-2 text-[13px] text-muted"
        :class="videoLookup || videoCheck ? 'mt-2' : 'mt-4'"
      >
        <AppIcon name="info" :size="16" class="mt-0.5 shrink-0" />
        {{ t('upgrade.longJob') }}
      </p>
    </UiPanel>

    <!-- Scan finished, waiting for the user to choose -->
    <template v-if="waitingToStart">
      <UiPanel :title="t('upgrade.scanResult')">
        <p class="text-[13px] text-muted">
          {{ t('upgrade.libraryCount', { count: summary.libraryTracks }) }}
          ·
          {{ t('upgrade.librarySize') }}:
          {{ formatBytes(summary.libraryBytes) }}
        </p>
        <div class="mt-4 flex flex-col gap-3">
          <div
            v-for="name in found"
            :key="name"
            class="flex items-start gap-3 rounded-control border border-line-2 bg-surface-2 p-3.5"
          >
            <UiSwitch
              :model-value="selected.includes(name)"
              :label="t(`upgrade.${name}`)"
              :description="t(`upgrade.${name}Hint`)"
              class="flex-1"
              @update:model-value="(on) => toggle(name, on)"
            >
              <span
                v-if="name === 'lyrics' && summary.plainLyricsOnly"
                class="mt-1 block text-[13px] text-muted"
              >
                {{
                  t('upgrade.lyricsPlainOnly', {
                    count: summary.plainLyricsOnly,
                  })
                }}
              </span>
            </UiSwitch>
            <UiBadge tone="accent">
              {{
                t('upgrade.tracksAffected', {
                  count: summary.categories[name] || 0,
                })
              }}
            </UiBadge>
          </div>
        </div>
      </UiPanel>

      <UiPanel :title="t('upgrade.options')">
        <div class="flex flex-col gap-4">
          <label class="flex flex-wrap items-center justify-between gap-3">
            <span class="min-w-0 flex-1">
              <span class="block text-sm font-semibold text-fg">
                {{ t('upgrade.artworkMin') }}
              </span>
              <span class="mt-0.5 block text-[13px] text-muted">
                {{ t('upgrade.artworkMinHint') }}
              </span>
            </span>
            <UiSelect
              v-model="artworkMin"
              :options="sizeOptions"
              :label="t('upgrade.artworkMin')"
              icon="disc"
            />
          </label>
          <label class="flex flex-wrap items-center justify-between gap-3">
            <span class="min-w-0 flex-1 text-sm font-semibold text-fg">
              {{ t('upgrade.artworkSource') }}
            </span>
            <UiSelect
              v-model="artworkSource"
              :options="sourceOptions"
              :label="t('upgrade.artworkSource')"
              icon="palette"
            />
          </label>
          <label class="flex flex-wrap items-center justify-between gap-3">
            <span class="min-w-0 flex-1">
              <span class="block text-sm font-semibold text-fg">
                {{ t('upgrade.recheck') }}
              </span>
              <span class="mt-0.5 block text-[13px] text-muted">
                {{ t('upgrade.recheckHint') }}
              </span>
            </span>
            <UiSelect
              v-model="recheckDays"
              :options="recheckOptions"
              :label="t('upgrade.recheck')"
              icon="clock"
            />
          </label>
        </div>
      </UiPanel>

      <div class="flex flex-col gap-3">
        <p class="flex items-start gap-2 text-[13px] text-pretty text-muted">
          <AppIcon name="lock" :size="16" class="mt-0.5 shrink-0" />
          {{ t('upgrade.safeNote') }}
        </p>
        <p class="flex items-start gap-2 text-[13px] text-pretty text-muted">
          <AppIcon name="info" :size="16" class="mt-0.5 shrink-0" />
          {{
            t(replaceAudio ? 'upgrade.replaceAudioHint' : 'upgrade.audioNote')
          }}
        </p>
        <div class="flex flex-wrap items-center gap-3">
          <UiButton
            variant="primary"
            size="lg"
            icon="wand"
            :disabled="!selected.length || replacementOptionsChanged"
            @click="start"
          >
            {{ t('upgrade.startCount', { count: willRun }) }}
          </UiButton>
          <p v-if="replacementOptionsChanged" class="text-[13px] text-muted">
            {{ t('upgrade.replacementRescan') }}
          </p>
          <p v-else-if="!selected.length" class="text-[13px] text-muted">
            {{ t('upgrade.pickSomething') }}
          </p>
        </div>
      </div>
    </template>

    <!-- Nothing to do -->
    <UiEmpty
      v-else-if="state === 'ready'"
      icon="check"
      :title="t('upgrade.nothingTitle')"
      :body="
        summary.recentlyChecked
          ? t('upgrade.nothingCheckedBody', {
              count: summary.recentlyChecked,
            })
          : t('upgrade.nothingBody')
      "
    >
      <UiButton
        v-if="summary.recentlyChecked"
        variant="secondary"
        icon="refresh"
        :loading="loading"
        @click="rescanEverything"
      >
        {{ t('upgrade.recheckNever') }}
      </UiButton>
    </UiEmpty>

    <!-- Never scanned -->
    <UiEmpty
      v-else-if="!busy && !hasQueue"
      icon="sparkle"
      :title="t('upgrade.notScannedTitle')"
      :body="t('upgrade.notScannedBody')"
    >
      <UiButton
        variant="primary"
        icon="refresh"
        :loading="loading"
        @click="runScan"
      >
        {{ t('upgrade.scan') }}
      </UiButton>
    </UiEmpty>

    <!-- Per-track rows -->
    <UiPanel v-if="jobs.length" :title="t('upgrade.tracksTitle')" padded>
      <ul class="flex flex-col divide-y divide-line-2">
        <li
          v-for="job in jobs"
          :key="job.file"
          class="flex flex-wrap items-center gap-x-3 gap-y-1 py-2.5 first:pt-0 last:pb-0"
        >
          <span class="min-w-0 flex-1">
            <span class="block truncate text-sm font-semibold text-fg">
              {{ job.title || job.file }}
            </span>
            <span class="block truncate text-[13px] text-muted">
              {{ job.artist }}
            </span>
          </span>
          <span v-if="job.detail" class="text-[13px] text-muted">
            {{ job.detail }}
          </span>
          <a
            v-if="job.video_url"
            :href="job.video_url"
            target="_blank"
            rel="noopener noreferrer"
            class="press transition-press grid size-9 shrink-0 place-items-center rounded-full text-muted hover:bg-surface-2 hover:text-fg"
            :aria-label="
              t('upgrade.videoWatch', { name: job.title || job.file })
            "
            :title="t('upgrade.videoWatch', { name: job.title || job.file })"
          >
            <AppIcon name="youtube" :size="18" />
          </a>
          <UiBadge :tone="toneFor(job)" :icon="iconFor(job)">
            {{ labelFor(job) }}
          </UiBadge>
          <UiButton
            v-if="
              canScan &&
              status.deemixAvailable &&
              job.categories?.includes('audio') &&
              ['skipped', 'failed'].includes(job.status)
            "
            variant="ghost"
            @click="reviewJob = job"
            >{{ t('upgrade.chooseRecording') }}</UiButton
          >
        </li>
      </ul>
    </UiPanel>
    <DeemixRecordingDialog
      :job="reviewJob"
      @close="reviewJob = null"
      @choose="analyzeRecording"
    />
    <MusicVideoFindsDialog
      :open="videosOpen"
      @close="videosOpen = false"
      @download="downloadVideos"
      @changed="load({ force: true })"
    />
    <MusicVideoChecksDialog
      :open="checksOpen"
      @close="checksOpen = false"
      @lookup="lookUpVideosFor"
      @changed="load({ force: true })"
    />
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'

import AppIcon from '/src/components/ui/AppIcon.vue'
import UiBadge from '/src/components/ui/UiBadge.vue'
import UiButton from '/src/components/ui/UiButton.vue'
import UiEmpty from '/src/components/ui/UiEmpty.vue'
import UiPanel from '/src/components/ui/UiPanel.vue'
import UiProgress from '/src/components/ui/UiProgress.vue'
import UiSelect from '/src/components/ui/UiSelect.vue'
import UiSwitch from '/src/components/ui/UiSwitch.vue'
import UiSkeleton from '/src/components/ui/UiSkeleton.vue'
import DeemixRecordingDialog from '/src/components/library/DeemixRecordingDialog.vue'
import MusicVideoChecksDialog from '/src/components/maintenance/MusicVideoChecksDialog.vue'
import MusicVideoFindsDialog from '/src/components/maintenance/MusicVideoFindsDialog.vue'
import { formatBytes } from '/src/lib/format'
import {
  ARTWORK_SIZES,
  isVideoCheck,
  isVideoFiles,
  isVideoLookup,
  runLabels,
  videoCheckScan,
  videoDownloadScan,
  videoFilesScan,
  videoLiveScan,
  videoLookupScan,
} from '/src/lib/upgrade'
import { acoustidBlocker, normalizeAcoustid } from '/src/lib/acoustid'
import API from '/src/model/api'
import { useAuth } from '/src/model/auth'
import { useUpgrade } from '/src/model/upgrade'
import { useI18n } from '/src/i18n'

const { t } = useI18n()
const auth = useAuth()
const {
  status,
  state,
  counts,
  summary,
  jobs,
  tracks,
  bytes,
  scan,
  found,
  busy,
  selected,
  willRun,
  loading,
  loaded,
  error,
  load,
  startScan,
  start,
  pause,
  resume,
  cancel,
  toggle,
  isScanning,
  isRunning,
  waitingToStart,
  canScan,
  canPause,
  canResume,
  canCancel,
} = useUpgrade()

const artworkMin = ref(1200)
const artworkSource = ref('highest')
const recheckDays = ref(30)
const replaceAudio = ref(false)
const deleteOriginals = ref(false)
const reviewJob = ref(null)
async function analyzeRecording({ file, id }) {
  if (!canScan.value) return
  reviewJob.value = null
  return startScan({
    replace_audio_deemix: true,
    delete_replaced_audio: deleteOriginals.value,
    files: [file],
    deemix_recordings: { [file]: id },
  })
}
const replacementOptionsChanged = computed(
  () =>
    replaceAudio.value !== Boolean(status.value.options.replace_audio_deemix) ||
    (replaceAudio.value &&
      deleteOriginals.value !==
        Boolean(status.value.options.delete_replaced_audio))
)

const runScan = () =>
  startScan({
    replace_audio_deemix: replaceAudio.value,
    delete_replaced_audio: replaceAudio.value && deleteOriginals.value,
    artwork_min_px: artworkMin.value,
    artwork_source: artworkSource.value,
    recheck_days: recheckDays.value,
  })

// Scan, then look lyrics up for the tracks without them at once: the
// other categories are left for another run.
const scanForLyrics = () =>
  startScan({
    artwork_min_px: artworkMin.value,
    artwork_source: artworkSource.value,
    recheck_days: recheckDays.value,
    categories: ['lyrics'],
    start_after_scan: true,
  })

// ISRCs for older files: a scan of the ISRC tag alone, then at once the
// lookups. *lookupOnly* lists the codes it would add and writes nothing.
const scanForIsrcs = (lookupOnly) =>
  startScan({
    recheck_days: recheckDays.value,
    categories: lookupOnly ? ['isrc', 'isrc_lookup'] : ['isrc'],
    start_after_scan: true,
  })

// ISRCs by sound (AcoustID): the same run, for files Deezer can't place.
// Off until AcoustID is set up in Settings.
const acoustid = ref(normalizeAcoustid(null))
const acoustidWhyNot = computed(() => acoustidBlocker(acoustid.value))
const scanBySound = (lookupOnly) =>
  startScan({
    recheck_days: recheckDays.value,
    categories: lookupOnly ? ['acoustid', 'acoustid_lookup'] : ['acoustid'],
    start_after_scan: true,
  })

// ReplayGain tags for older files: a scan of those tags alone, then at
// once the measuring.
const scanForReplayGain = () =>
  startScan({
    recheck_days: recheckDays.value,
    categories: ['replaygain'],
    start_after_scan: true,
  })

// Music videos for older songs, in two steps. The first looks each
// song's video up and lists it: nothing is downloaded. The second saves
// the found videos: all of them, or the songs ticked in the dialog.
const videosOpen = ref(false)
const lookUpVideos = () => startScan(videoLookupScan(recheckDays.value))
function downloadVideos(files) {
  videosOpen.value = false
  return startScan(videoDownloadScan(files))
}

// The saved videos, checked by their YouTube titles; the ones listed
// are removed, replaced (removed, then looked up again) or kept.
const checksOpen = ref(false)
const checkVideos = () => startScan(videoCheckScan(recheckDays.value))
function lookUpVideosFor(files) {
  checksOpen.value = false
  return startScan(videoLookupScan(recheckDays.value, files))
}

// The files media servers read next to the saved videos, written for
// the ones that have none yet, or with `all` for every one again.
const writeVideoFiles = (options) =>
  startScan(videoFilesScan(recheckDays.value, options))
const lookForLiveVideos = () => startScan(videoLiveScan(recheckDays.value))

async function loadAcoustid() {
  try {
    acoustid.value = normalizeAcoustid((await API.getAcoustid()).data)
  } catch {
    // Shown as "turned off".
  }
}

const lyricsRan = computed(
  () =>
    (status.value.run?.categories || []).includes('lyrics') &&
    status.value.lyrics.added +
      status.value.lyrics.notFound +
      status.value.lyrics.failed >
      0
)

// "Nothing to upgrade" when everything was simply checked recently is a
// dead end without a way past the memory.
function rescanEverything() {
  recheckDays.value = 0
  return runScan()
}

onMounted(() => {
  load()
  loadAcoustid()
})

// Show the values the last scan actually ran with, so re-running it
// from another device doesn't silently use different ones.
watch(
  () => status.value.options,
  (options) => {
    if (!options) return
    replaceAudio.value = Boolean(options.replace_audio_deemix)
    deleteOriginals.value = Boolean(options.delete_replaced_audio)
    if (options.artwork_min_px) artworkMin.value = options.artwork_min_px
    if (options.artwork_source) artworkSource.value = options.artwork_source
    if (typeof options.recheck_days === 'number') {
      recheckDays.value = options.recheck_days
    }
  },
  { immediate: true }
)

const hasRun = computed(() => state.value !== 'idle')
const hasQueue = computed(
  () =>
    counts.value.total > 0 &&
    ['running', 'paused', 'done', 'cancelled'].includes(state.value)
)

// A run that only looked music videos up is worded as a lookup: it
// "found" videos, it didn't "upgrade" anything.
const videoLookup = computed(() => isVideoLookup(status.value))
const videoCheck = computed(() => isVideoCheck(status.value))
const videoFiles = computed(() => isVideoFiles(status.value))
const labels = computed(() => runLabels(status.value))

const stateTitle = computed(() =>
  t(
    ['paused', 'done', 'cancelled'].includes(state.value)
      ? labels.value[state.value]
      : labels.value.working
  )
)

const tallies = computed(() =>
  [
    { key: 'completed', value: counts.value.completed },
    { key: 'skipped', value: counts.value.skipped },
    { key: 'failed', value: counts.value.failed },
    { key: 'queued', value: counts.value.queued },
  ].map((item) => ({ ...item, label: t(labels.value[item.key]) }))
)

const sizeOptions = computed(() =>
  ARTWORK_SIZES.map((px) => ({ value: px, label: `${px}px` }))
)

const sourceOptions = computed(() => [
  { value: 'highest', label: t('upgrade.highest') },
  { value: 'spotify', label: t('upgrade.preferSpotify') },
  { value: 'itunes', label: t('upgrade.preferItunes') },
  { value: 'youtube-music', label: t('upgrade.preferYoutube') },
])

const recheckOptions = computed(() => [
  { value: 0, label: t('upgrade.recheckNever') },
  ...[7, 30, 90, 365].map((days) => ({
    value: days,
    label: t('upgrade.recheckDays', { count: days }),
  })),
])

const JOB_TONES = {
  done: 'accent',
  failed: 'danger',
  running: 'warn',
  queued: 'neutral',
  skipped: 'neutral',
}
const JOB_ICONS = {
  done: 'check',
  failed: 'alert',
  running: 'refresh',
  queued: 'clock',
  skipped: 'minus',
}
const STAGE_KEYS = {
  matching: 'upgrade.stageMatching',
  artwork: 'upgrade.stageArtwork',
  lyrics: 'upgrade.stageLyrics',
  writing: 'upgrade.stageWriting',
  fingerprint: 'upgrade.stageFingerprint',
  measuring: 'upgrade.stageMeasuring',
  video_lookup: 'upgrade.stageVideoLookup',
  video_download: 'upgrade.stageVideoDownload',
  video_check: 'upgrade.stageVideoCheck',
  video_files: 'upgrade.stageVideoFiles',
}

const toneFor = (job) => JOB_TONES[job.status] || 'neutral'
const iconFor = (job) => JOB_ICONS[job.status] || ''

function labelFor(job) {
  if (job.status === 'running' && STAGE_KEYS[job.stage]) {
    return t(STAGE_KEYS[job.stage])
  }
  const key = job.status === 'done' ? 'completed' : job.status
  return t(labels.value[key] || `upgrade.${key}`)
}
</script>
