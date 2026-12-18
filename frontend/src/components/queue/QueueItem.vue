<template>
  <article
    class="rounded-[14px] border transition-colors"
    :class="[
      item.state === 'failed' && !busyElsewhere
        ? 'border-danger/25 bg-danger/6'
        : item.state === 'active' || item.state === 'failed'
          ? 'border-line-2 bg-surface'
          : 'border-transparent hover:bg-surface',
      compact ? 'px-3 py-2' : 'p-3.5',
    ]"
  >
    <!-- A failed card's buttons take a line of their own on a phone,
         so the song's name and its error keep the width. -->
    <div
      class="flex items-center gap-3.5"
      :class="item.state === 'failed' ? 'max-sm:flex-wrap' : ''"
    >
      <CoverArt
        :src="deezerImage(song.cover_url)"
        :name="song.album_name || song.name"
        :rounded="compact ? 'rounded-[6px]' : 'rounded-[8px]'"
        :letter-size="compact ? 12 : 18"
        :class="compact ? 'size-10' : 'size-14'"
      />
      <div
        class="min-w-0 flex-1"
        :class="
          item.state === 'failed' ? 'max-sm:basis-[calc(100%-4.5rem)]' : ''
        "
      >
        <div class="flex min-w-0 items-center gap-2">
          <span
            class="truncate text-sm font-semibold"
            :class="compact ? '' : 'text-[15px]'"
            >{{ song.name }}</span
          >
          <SourceBadge
            v-if="item.provider"
            :source="item.provider"
            :compact="compact"
          />
        </div>
        <p class="truncate text-[13px] text-muted">
          {{ artists
          }}<span v-if="song.album_name"> · {{ song.album_name }}</span>
        </p>
        <RouterLink
          v-if="item.watch"
          :to="watchRouteFor(item.watch)"
          class="mt-1 flex w-fit max-w-full items-center gap-1.5 text-xs text-muted hover:text-fg"
          :title="t('queue.fromWatchTitle', { name: item.watch.name })"
        >
          <CoverArt
            :src="watchCover(item.watch)"
            :name="item.watch.name"
            :round="item.watch.kind === 'artist'"
            :icon="item.watch.kind === 'artist' ? 'user' : 'playlist'"
            rounded="rounded-[4px]"
            :letter-size="8"
            class="size-4 shrink-0"
          />
          <span class="truncate hover:underline">{{
            t('queue.fromWatch', { name: item.watch.name })
          }}</span>
        </RouterLink>
        <component
          :is="origin.url ? 'a' : 'p'"
          v-else-if="origin"
          v-bind="
            origin.url
              ? { href: origin.url, target: '_blank', rel: 'noopener' }
              : {}
          "
          class="mt-1 flex w-fit max-w-full items-center gap-1.5 text-xs text-muted"
          :class="origin.url ? 'hover:text-fg hover:underline' : ''"
          :title="t('queue.queuedBy.title')"
        >
          <AppIcon :name="originIcon" class="size-3.5 shrink-0" />
          <span class="truncate">{{
            t(`queue.queuedBy.${origin.key}`, origin.params)
          }}</span>
        </component>
        <template v-if="item.state === 'active'">
          <div class="mt-2 flex items-center gap-3">
            <UiProgress
              :value="item.progress"
              :indeterminate="!item.progress"
            />
            <span class="tabular w-9 shrink-0 text-right text-xs text-fg-3">
              {{ item.progress ? `${Math.round(item.progress)}%` : '' }}
            </span>
            <span
              v-if="item.position != null"
              class="tabular shrink-0 rounded-full bg-surface-2 px-2 py-0.5 text-[11px] font-semibold text-muted"
              :title="t('queue.statusQueued')"
            >
              #{{ item.position }}
            </span>
          </div>
          <p v-if="item.message" class="mt-1 truncate text-xs text-muted">
            {{ item.message }}
          </p>
        </template>
        <template v-else-if="item.state === 'failed'">
          <p
            class="mt-1 flex items-start gap-1.5 text-xs"
            :class="busyElsewhere ? 'text-muted' : 'text-danger'"
          >
            <AppIcon
              :name="busyElsewhere ? 'info' : 'alert'"
              :size="14"
              class="mt-px"
            />
            <span class="line-clamp-2">{{ failure }}</span>
          </p>
          <!-- Only an admin can let a song out of the music trash. -->
          <RouterLink
            v-if="refusal === 'library_trash_excluded' && auth.isAdmin.value"
            to="/library/trash"
            class="mt-1 flex w-fit items-center gap-1.5 text-xs text-muted hover:text-fg hover:underline"
          >
            <AppIcon name="trash" :size="14" />
            {{ t('trash.openTrash') }}
          </RouterLink>
          <ul
            v-if="showSources"
            class="mt-2 flex flex-col gap-1"
            :aria-label="t('queue.sourcesTried')"
          >
            <li
              v-for="(attempt, index) in attempts"
              :key="index"
              class="flex min-w-0 items-start gap-2 text-xs"
            >
              <SourceBadge
                :source="attempt.provider"
                compact
                class="shrink-0"
              />
              <span class="min-w-0 text-muted">
                <span class="text-fg-3">{{ attemptReason(attempt, t) }}</span>
                <span
                  v-if="attempt.detail"
                  class="line-clamp-2 break-words text-faint"
                  :title="attempt.detail"
                  >{{ shortError(attempt.detail) }}</span
                >
              </span>
            </li>
            <li v-if="!attempts.length" class="text-xs text-faint">
              {{ t('queue.sourceNotRecordedHint') }}
            </li>
          </ul>
        </template>
      </div>

      <div
        class="flex shrink-0 items-center gap-1"
        :class="item.state === 'failed' ? 'max-sm:ml-auto' : ''"
      >
        <span
          v-if="item.state === 'queued' && item.position != null"
          class="tabular rounded-full bg-surface-2 px-2 py-0.5 text-[11px] font-semibold text-muted max-sm:hidden"
        >
          #{{ item.position }}
        </span>
        <span
          v-if="item.state === 'queued'"
          class="text-xs text-faint max-sm:hidden"
        >
          {{
            queuePause.paused.value && !queuePause.focus.value
              ? t('queue.statusPaused')
              : t('queue.statusQueued')
          }}
        </span>
        <template v-if="item.state === 'done' && item.filename">
          <UiIconButton
            icon="play"
            :label="t('actions.play')"
            size="sm"
            @click="play"
          />
          <a
            :href="item.web_download_url"
            :download="saveName(item.filename)"
            class="flex size-8 items-center justify-center rounded-control text-muted hover:bg-surface-2 hover:text-fg"
            :title="t('library.saveToDevice')"
            :aria-label="t('library.saveToDevice')"
          >
            <AppIcon name="download" :size="16" />
          </a>
        </template>
        <UiButton
          v-if="item.state === 'failed'"
          size="sm"
          variant="secondary"
          icon="retry"
          @click="dm.retry(song)"
        >
          {{ t('queue.retry') }}
        </UiButton>
        <UiButton
          v-if="
            auth.isAdmin.value &&
            (item.state === 'failed' || item.state === 'active')
          "
          size="sm"
          variant="secondary"
          :disabled="suspending"
          @click="suspendDownload"
        >
          {{ t('downloadPolicy.block') }}
        </UiButton>
        <UiIconButton
          icon="x"
          :label="t('queue.remove')"
          size="sm"
          @click="dm.remove(song)"
        />
      </div>
    </div>

    <form
      v-if="item.state === 'failed'"
      class="mt-3 flex flex-wrap items-center gap-2 pl-[70px] max-sm:pl-0"
      @submit.prevent="useLink"
    >
      <label
        class="flex h-9 min-w-0 flex-1 basis-60 items-center gap-2 rounded-control border border-line-3 bg-bg px-3 focus-within:border-accent"
      >
        <AppIcon name="link" :size="15" class="text-faint" />
        <span class="sr-only">{{ t('queue.overridePlaceholder') }}</span>
        <input
          v-model="override"
          type="url"
          :placeholder="t('queue.overridePlaceholder')"
          class="h-full min-w-0 flex-1 bg-transparent text-[13px] outline-none placeholder:text-faint"
        />
      </label>
      <UiButton size="sm" variant="ghost" type="submit" :disabled="!override">
        {{ t('queue.useLink') }}
      </UiButton>
      <p v-if="overrideError" class="basis-full text-xs text-danger">
        {{ overrideError }}
      </p>
    </form>
  </article>
</template>

<script setup>
import { computed, ref } from 'vue'
import API from '/src/model/api'
import { useAuth } from '/src/model/auth'
import { useUi } from '/src/model/ui'
import AppIcon from '../ui/AppIcon.vue'
import CoverArt from '../ui/CoverArt.vue'
import SourceBadge from '../ui/SourceBadge.vue'
import UiButton from '../ui/UiButton.vue'
import UiIconButton from '../ui/UiIconButton.vue'
import UiProgress from '../ui/UiProgress.vue'
import { useDownloadManager } from '/src/model/download'
import { useLibrary } from '/src/model/library'
import { useQueuePause } from '/src/model/queuePause'
import { useTrackActions } from '/src/model/trackActions'
// Display only: the job's `cover_url` is what its file gets.
import { deezerImage } from '/src/lib/deezerImage'
import { normalizeTrack } from '/src/lib/library'
import { saveName } from '/src/lib/paths'
import { watchCover } from '/src/lib/queueWatches'
import { describeOrigin } from '/src/lib/queueOrigin'
import { attemptReason, attemptsOf, shortError } from '/src/lib/sourceAttempts'
import { blockReason, blockText } from '/src/lib/downloadBlocks'
import { watchRouteFor } from '/src/lib/watchStats'
import { classifyInput } from '/src/lib/input'
import { useI18n } from '/src/i18n'

const props = defineProps({
  item: { type: Object, required: true },
  compact: { type: Boolean, default: false },
  // A failed song lists what each audio source did (Failed tab switch).
  showSources: { type: Boolean, default: false },
})
const attempts = computed(() => attemptsOf(props.item))
// What put the song here, when no Monitor watch did (#394).
const origin = computed(() => describeOrigin(props.item.origin))
const ORIGIN_ICONS = {
  song: 'music',
  playlist: 'playlist',
  playlistAny: 'playlist',
  album: 'disc',
  albumAny: 'disc',
  csv: 'upload',
  csvAny: 'upload',
  doctor: 'stethoscope',
  backup: 'refresh',
  replace: 'retry',
  low_bitrate: 'gauge',
  app: 'smartphone',
}
const originIcon = computed(() => ORIGIN_ICONS[origin.value?.key] || 'info')

const { t } = useI18n()
// A song the server won't download on purpose says why in words
// (lib/downloadBlocks.js); one downloading already isn't a failure.
const refusal = computed(() => blockReason(props.item.message))
const busyElsewhere = computed(
  () => refusal.value === 'download_already_active'
)
const failure = computed(() => {
  const message = props.item.message
  if (refusal.value) return blockText(message, t)
  // A watch failure's headline is generic; the error says what broke.
  const detail = props.item.detail ? shortError(props.item.detail) : ''
  if (message && detail && !message.includes(detail)) {
    return `${message}: ${detail}`
  }
  return message || t('queue.failedGeneric')
})
const auth = useAuth()
const ui = useUi()
const suspending = ref(false)
const dm = useDownloadManager()
const library = useLibrary()
const actions = useTrackActions()
const queuePause = useQueuePause()
const override = ref('')
const overrideError = ref('')

const song = computed(() => props.item.song)
async function suspendDownload() {
  if (
    !(await ui.confirm({
      title: t('downloadPolicy.confirm'),
      body: t('downloadPolicy.confirmHelp'),
      confirmLabel: t('downloadPolicy.block'),
    }))
  )
    return
  const track = song.value || {}
  suspending.value = true
  try {
    await API.excludeDownload({
      song_id: String(track.song_id || ''),
      name: String(track.name || ''),
      artist: String(track.artist || ''),
      artists: Array.isArray(track.artists) ? track.artists : [],
      album_name: String(track.album_name || ''),
      duration: Number(track.duration) || 0,
    })
    ui.toast(t('downloadPolicy.blocked'))
    window.dispatchEvent(new Event('downtify-download-policy-changed'))
  } catch {
    ui.toast(t('downloadPolicy.error'), { kind: 'error' })
  } finally {
    suspending.value = false
  }
}
const artists = computed(
  () =>
    (song.value.artists || []).join(', ') ||
    song.value.artist ||
    t('common.unknownArtist')
)

function play() {
  const file = props.item.filename
  const track = library.tracksByFile.value.get(file) || normalizeTrack(file)
  actions.play([track], 0, null)
}

function youtubeId(url) {
  const match = String(url || '').match(
    /(?:[?&]v=|youtu\.be\/)([A-Za-z0-9_-]{6,})/
  )
  return match ? match[1] : ''
}

// A YouTube video or a SoundCloud track to use as the audio.
function useLink() {
  const parsed = classifyInput(override.value)
  const track = parsed.type === 'link' && parsed.kind === 'track'
  if (track && parsed.source === 'soundcloud') {
    dm.retryWithAudio(song.value, parsed.url, 'soundcloud')
  } else if (track && parsed.source === 'youtube') {
    dm.retryWithAudio(song.value, youtubeId(parsed.url))
  } else {
    overrideError.value = t('queue.invalidAudioLink')
    return
  }
  overrideError.value = ''
  override.value = ''
}
</script>
