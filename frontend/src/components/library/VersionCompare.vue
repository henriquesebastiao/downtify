<template>
  <section
    class="mx-2 mb-2 flex flex-col gap-3 rounded-[12px] border border-line bg-surface-2/60 p-3 text-[13px]"
    :aria-label="t('completeAlbum.compare.label', { title: track.name })"
  >
    <!-- The two versions side by side: the library's file, the album's. -->
    <table class="w-full table-fixed border-separate border-spacing-y-1">
      <colgroup>
        <col class="w-16 sm:w-20" />
        <col />
        <col />
      </colgroup>
      <thead>
        <tr class="text-left align-top">
          <td />
          <th scope="col" class="pr-3 font-semibold text-fg">
            {{ t('completeAlbum.compare.mine') }}
          </th>
          <th scope="col" class="font-semibold text-fg">
            {{ t('completeAlbum.compare.album', { source: sourceName }) }}
          </th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="line in lines" :key="line.key" class="align-top">
          <th scope="row" class="pr-2 text-left font-normal text-faint">
            {{ line.label }}
          </th>
          <td
            v-for="side in ['mine', 'album']"
            :key="side"
            class="text-fg-3 [overflow-wrap:anywhere]"
            :class="[{ tabular: line.tabular }, side === 'mine' && 'pr-3']"
          >
            <a
              v-if="line[side].url"
              :href="line[side].url"
              target="_blank"
              rel="noopener noreferrer"
              class="underline decoration-line-3 underline-offset-2 transition-colors duration-(--dur-fast) ease-out-soft hover:text-fg"
              >{{ line[side].text }}</a
            >
            <template v-else>{{ line[side].text }}</template>
          </td>
        </tr>
      </tbody>
    </table>

    <!-- One timeline for both: switching keeps the second. -->
    <div class="grid grid-cols-2 gap-2 sm:pl-20">
      <UiButton
        size="sm"
        :icon="playing === 'mine' ? 'pause' : 'play'"
        @click="toggle('mine')"
      >
        {{ t('completeAlbum.compare.playMine') }}
      </UiButton>
      <UiButton
        size="sm"
        :icon="playing === 'album' ? 'pause' : 'play'"
        :loading="albumBusy"
        :disabled="libraryOnly"
        @click="toggle('album')"
      >
        {{ t('completeAlbum.compare.playAlbum') }}
      </UiButton>
    </div>
    <div class="flex items-center gap-2">
      <span class="tabular w-10 shrink-0 text-right text-[12px] text-faint">
        {{ formatDuration(position) }}
      </span>
      <input
        type="range"
        min="0"
        :max="timeline"
        step="1"
        :value="position"
        :aria-label="t('completeAlbum.compare.position')"
        :aria-valuetext="formatDuration(position)"
        class="h-6 min-w-0 flex-1 cursor-pointer accent-accent"
        @input="seek(Number($event.target.value))"
      />
      <span class="tabular w-10 shrink-0 text-[12px] text-faint">
        {{ formatDuration(timeline) }}
      </span>
    </div>
    <p
      v-if="albumMessage"
      class="text-[12px] text-pretty"
      :class="albumState === 'error' ? 'text-warn' : 'text-muted'"
      role="status"
    >
      {{ albumMessage }}
    </p>
    <p v-if="mineFailed" class="text-[12px] text-warn" role="status">
      {{ t('completeAlbum.compare.mineFailed') }}
    </p>
    <p class="text-pretty text-muted">
      {{ note }} {{ t('completeAlbum.compare.sameSecond') }}
    </p>

    <!-- The two ways out (admins): keep the library's version, or put
         the album's in its place. -->
    <div v-if="canKeep || canReplace" class="flex flex-wrap justify-end gap-2">
      <UiButton
        v-if="canReplace"
        variant="ghost"
        size="sm"
        icon="retry"
        @click="leave('replace')"
      >
        {{ t('completeAlbum.compare.replace') }}
      </UiButton>
      <UiButton
        v-if="canKeep"
        variant="primary"
        size="sm"
        icon="check"
        :loading="keeping"
        @click="leave('keep')"
      >
        {{ t('completeAlbum.compare.keep') }}
      </UiButton>
    </div>

    <audio
      ref="mineEl"
      :src="mineUrl"
      preload="metadata"
      @loadedmetadata="lengthOf('mine')"
      @timeupdate="follow('mine')"
      @play="started('mine')"
      @pause="stopped('mine')"
      @ended="stopped('mine')"
      @error="mineFailed = true"
    />
    <audio
      v-if="albumUrl"
      ref="albumEl"
      :src="albumUrl"
      preload="auto"
      @loadedmetadata="lengthOf('album')"
      @canplay="albumState = 'ready'"
      @timeupdate="follow('album')"
      @play="started('album')"
      @pause="stopped('album')"
      @ended="stopped('album')"
      @error="albumFailed"
    />
  </section>
</template>

<script setup>
// Compare (Complete album): a song the album has in another version, the
// library's file against the album's own version - title, length, format
// and where each comes from, and both to listen to in full. The album's
// version is found on YouTube Music (its song, not its video) when it is
// first played, one search per click, and streamed through the server the
// way the player streams a song that isn't downloaded, so it seeks freely.
// The two share one timeline: switching carries on at the same second.
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import UiButton from '../ui/UiButton.vue'
import {
  albumVersionSong,
  compareNote,
  fileOrigin,
  formatLabel,
} from '/src/lib/albumCompletion'
import { formatDuration } from '/src/lib/format'
import { fileURL } from '/src/lib/paths'
import { libraryOnly } from '/src/model/musicPolicy'
import { usePlayer } from '/src/model/player'
import { resolveTrackUrl } from '/src/model/streamResolve'
import { useI18n } from '/src/i18n'

const props = defineProps({
  // An edition track with `other_version` (lib/albumCompletion.js).
  track: { type: Object, required: true },
  // The edition's catalogue: `deezer` or `youtube`.
  source: { type: String, default: 'deezer' },
  canKeep: { type: Boolean, default: false },
  canReplace: { type: Boolean, default: false },
  keeping: { type: Boolean, default: false },
})
const emit = defineEmits(['keep', 'replace'])

const { t } = useI18n()
const player = usePlayer()

const mineEl = ref(null)
const albumEl = ref(null)
// Which version sounds (`mine`, `album`), and the shared position.
const playing = ref('')
const active = ref('mine')
const position = ref(0)
const mineFailed = ref(false)
// The album version: idle, resolving (searching YouTube Music), loading
// (the server fetches its audio), ready, error.
const albumState = ref('idle')
const albumError = ref('')
const albumUrl = ref('')
const albumId = ref('')

const other = computed(() => props.track.other_version || {})
const mineUrl = computed(() => fileURL(other.value.library_file))
const lengths = ref({
  mine: Number(other.value.duration) || 0,
  album: Number(props.track.duration) || 0,
})
const timeline = computed(() =>
  Math.max(1, Math.ceil(Math.max(lengths.value.mine, lengths.value.album)))
)
const sourceName = computed(() =>
  props.source === 'youtube' ? 'YouTube Music' : 'Deezer'
)
const albumBusy = computed(
  () => albumState.value === 'resolving' || albumState.value === 'loading'
)
const note = computed(() => compareNote(props.track, t))
const albumMessage = computed(() => {
  if (libraryOnly.value) return t('completeAlbum.compare.libraryOnly')
  if (albumState.value === 'error') return albumError.value
  if (albumState.value === 'resolving')
    return t('completeAlbum.compare.searching')
  if (albumState.value === 'idle') return t('completeAlbum.compare.albumHint')
  return ''
})
const lines = computed(() => {
  const file = other.value
  return [
    {
      key: 'title',
      label: t('completeAlbum.compare.titleLabel'),
      mine: { text: file.title || props.track.name },
      album: { text: props.track.name },
    },
    {
      key: 'length',
      tabular: true,
      label: t('completeAlbum.compare.length'),
      mine: { text: formatDuration(Number(file.duration) || 0) },
      album: { text: formatDuration(Number(props.track.duration) || 0) },
    },
    {
      key: 'format',
      label: t('completeAlbum.compare.format'),
      mine: { text: formatLabel(file) || '—' },
      album: { text: t('completeAlbum.compare.notDownloaded') },
    },
    {
      key: 'origin',
      label: t('completeAlbum.compare.origin'),
      mine: fileOrigin(file, t),
      album: albumId.value
        ? {
            text: t('completeAlbum.compare.fromYoutubeMusic'),
            url: `https://music.youtube.com/watch?v=${albumId.value}`,
          }
        : { text: sourceName.value },
    },
  ]
})

function audioOf(which) {
  return which === 'mine' ? mineEl.value : albumEl.value
}

async function toggle(which) {
  const audio = audioOf(which)
  if (playing.value === which && audio) {
    audio.pause()
    return
  }
  if (which === 'album' && !albumUrl.value && !(await findAlbumVersion()))
    return
  start(which)
}

// One search per click: a miss or a failed stream searches again on the
// next one.
async function findAlbumVersion() {
  albumState.value = 'resolving'
  albumError.value = ''
  try {
    const found = await resolveTrackUrl(
      albumVersionSong(props.track, props.source)
    )
    albumId.value = found.videoId
    albumUrl.value = found.url
    albumState.value = 'loading'
    await nextTick()
    return true
  } catch (err) {
    albumState.value = 'error'
    albumError.value = t(
      err?.message === 'nomatch'
        ? 'completeAlbum.compare.noAlbumVersion'
        : 'completeAlbum.compare.albumFailed'
    )
    return false
  }
}

function start(which) {
  audioOf(which === 'mine' ? 'album' : 'mine')?.pause()
  if (player.isPlaying.value) player.pause()
  const audio = audioOf(which)
  if (!audio) return
  active.value = which
  const length = lengths.value[which]
  audio.currentTime = length
    ? Math.min(position.value, Math.max(0, length - 1))
    : position.value
  audio.play().catch(() => {
    // A stream that fails says so through its `error` event.
  })
}

function seek(seconds) {
  position.value = seconds
  const audio = audioOf(active.value)
  if (!audio) return
  const length = lengths.value[active.value]
  audio.currentTime = length ? Math.min(seconds, length) : seconds
}

function lengthOf(which) {
  const seconds = audioOf(which)?.duration
  if (Number.isFinite(seconds) && seconds > 0)
    lengths.value = { ...lengths.value, [which]: seconds }
}

function follow(which) {
  if (active.value === which) position.value = audioOf(which)?.currentTime || 0
}

function started(which) {
  playing.value = which
  if (which === 'album') albumState.value = 'ready'
}

function stopped(which) {
  if (playing.value === which) playing.value = ''
}

function albumFailed() {
  albumState.value = 'error'
  albumError.value = t('completeAlbum.compare.albumFailed')
  albumUrl.value = ''
  albumId.value = ''
  stopped('album')
}

function stopAll() {
  mineEl.value?.pause()
  albumEl.value?.pause()
}

function leave(what) {
  stopAll()
  emit(what)
}

// The player starting elsewhere silences the comparison.
watch(
  () => player.isPlaying.value,
  (on) => {
    if (on) stopAll()
  }
)

// A detached <audio> may keep playing: stop both when the panel closes.
onBeforeUnmount(stopAll)
</script>
