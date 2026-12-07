<template>
  <Teleport to="body">
    <Transition name="now-playing">
      <div
        v-if="video"
        ref="root"
        role="dialog"
        aria-modal="true"
        :aria-label="title"
        tabindex="-1"
        class="fixed inset-0 z-[90] overflow-hidden bg-black text-white outline-none select-none"
        :class="chromeShown ? '' : 'cursor-none'"
        @pointermove="wake"
        @pointerdown="onPointerDown"
      >
        <video
          ref="el"
          :key="video.file"
          :src="video.url"
          :poster="video.poster"
          autoplay
          playsinline
          preload="auto"
          class="absolute inset-0 size-full object-contain"
          @click="onVideoClick"
          @dblclick="toggleFullscreen"
          @loadedmetadata="onMeta"
          @timeupdate="onTime"
          @play="onPlay"
          @pause="onPause"
          @waiting="buffering = true"
          @playing="buffering = false"
          @canplay="buffering = false"
          @ended="onEnded"
          @error="failed = true"
          @volumechange="onVolume"
        />

        <!-- Waiting for the picture: the spinner the rest of the app uses. -->
        <div
          v-if="buffering && !failed"
          class="pointer-events-none absolute inset-0 flex items-center justify-center"
          role="status"
          :aria-label="t('videos.loading')"
        >
          <span
            class="size-10 animate-spin rounded-full border-[3px] border-white/80 border-r-transparent"
          />
        </div>

        <Transition name="reveal">
          <div
            v-if="failed"
            class="absolute inset-0 flex flex-col items-center justify-center gap-3 p-6 text-center"
          >
            <AppIcon name="alert" :size="28" class="text-white/80" />
            <p class="text-base font-semibold">{{ t('videos.failed') }}</p>
            <div class="flex gap-2">
              <UiButton variant="photo" icon="refresh" @click="retry">{{
                t('common.retry')
              }}</UiButton>
              <UiButton v-if="nextVideo" icon="skip-forward" @click="goNext">{{
                t('videos.next')
              }}</UiButton>
            </div>
          </div>
        </Transition>

        <!-- Top: back, what is playing, its song -->
        <div
          class="absolute inset-x-0 top-0 flex items-start gap-3 bg-gradient-to-b from-black/75 to-transparent px-3 pt-[max(0.75rem,env(safe-area-inset-top))] pb-12 transition-opacity duration-(--dur-base) ease-out-soft sm:px-5"
          :class="chromeShown ? '' : 'pointer-events-none opacity-0'"
        >
          <button
            type="button"
            class="press transition-press flex size-11 shrink-0 items-center justify-center rounded-full hover:bg-white/15"
            :aria-label="t('videos.close')"
            :title="t('videos.close')"
            @click="emit('close')"
          >
            <AppIcon name="arrow-left" :size="22" />
          </button>
          <Transition name="text-swap" mode="out-in">
            <div :key="video.file" class="flex min-w-0 flex-1 flex-col pt-1">
              <span
                class="text-display truncate text-lg font-semibold sm:text-xl"
                >{{ title }}</span
              >
              <span class="truncate text-[13px] text-white/70">{{ meta }}</span>
            </div>
          </Transition>
          <UiMenu :items="menu" :label="t('common.more')">
            <template #trigger>
              <button
                type="button"
                class="press transition-press flex size-11 items-center justify-center rounded-full hover:bg-white/15"
                :aria-label="t('common.more')"
              >
                <AppIcon name="more" :size="20" />
              </button>
            </template>
          </UiMenu>
        </div>

        <!-- Picked up where it was left: say so, offer the start -->
        <Transition name="toast">
          <div
            v-if="resumedAt && chromeShown"
            class="absolute bottom-32 left-4 flex items-center gap-3 rounded-full bg-black/70 py-1.5 pr-1.5 pl-4 text-[13px] backdrop-blur sm:left-6"
          >
            <span>{{
              t('videos.resumedAt', { time: formatTime(resumedAt) })
            }}</span>
            <button
              type="button"
              class="press transition-press rounded-full bg-white/15 px-3 py-1 font-semibold hover:bg-white/25"
              @click="startOver"
            >
              {{ t('videos.startOver') }}
            </button>
          </div>
        </Transition>

        <!-- The last seconds: what comes next -->
        <Transition name="toast">
          <button
            v-if="showUpNextCard"
            type="button"
            class="press transition-press absolute right-4 bottom-32 flex w-[min(340px,calc(100vw-2rem))] items-center gap-3 rounded-[14px] border border-white/15 bg-black/75 p-2 pr-4 text-left backdrop-blur sm:right-6"
            @click="goNext"
          >
            <CoverArt
              :src="nextVideo.poster"
              :name="nextTitle"
              icon="film"
              rounded="rounded-[9px]"
              class="aspect-video w-28 shrink-0"
            />
            <span class="flex min-w-0 flex-col">
              <span class="eyebrow !text-white/60">{{
                t('videos.upNextIn', { seconds: secondsLeft })
              }}</span>
              <span class="truncate text-sm font-semibold">{{
                nextTitle
              }}</span>
            </span>
          </button>
        </Transition>

        <!-- Bottom: the controls -->
        <div
          class="absolute inset-x-0 bottom-0 flex flex-col gap-1 bg-gradient-to-t from-black/85 to-transparent px-3 pt-16 pb-[max(0.75rem,env(safe-area-inset-bottom))] transition-opacity duration-(--dur-base) ease-out-soft sm:px-5"
          :class="chromeShown ? '' : 'pointer-events-none opacity-0'"
        >
          <SliderBar
            :model-value="time"
            :max="length || 1"
            :step="5"
            :playing="playing"
            :label="t('videos.seek')"
            :value-text="`${formatTime(time)} / ${formatTime(length)}`"
            track-class="bg-white/25"
            fill-class="bg-accent"
            thumb-class="bg-white"
            @update:model-value="seek"
          />
          <div class="flex items-center gap-1 sm:gap-2">
            <button
              type="button"
              :class="CONTROL"
              :disabled="!previousVideo"
              :aria-label="t('videos.previous')"
              :title="t('videos.previous')"
              @click="goPrevious"
            >
              <AppIcon name="skip-back" :size="20" />
            </button>
            <button
              type="button"
              :class="[
                CONTROL_BASE,
                'size-12 bg-white text-neutral-900 hover:bg-white/90',
              ]"
              :aria-label="playing ? t('player.pause') : t('player.play')"
              @click="toggle"
            >
              <Transition name="swap" mode="out-in">
                <AppIcon
                  :key="playing ? 'pause' : 'play'"
                  :name="playing ? 'pause' : 'play'"
                  :size="22"
                />
              </Transition>
            </button>
            <button
              type="button"
              :class="CONTROL"
              :disabled="!nextVideo"
              :aria-label="t('videos.next')"
              :title="t('videos.next')"
              @click="goNext"
            >
              <AppIcon name="skip-forward" :size="20" />
            </button>
            <span class="tabular ml-1 text-[13px] text-white/80 sm:ml-2">
              {{ formatTime(time) }} / {{ formatTime(length) }}
            </span>
            <span class="flex-1" />
            <button
              type="button"
              :class="CONTROL"
              :aria-label="sound.muted ? t('player.unmute') : t('player.mute')"
              :title="sound.muted ? t('player.unmute') : t('player.mute')"
              @click="toggleMute"
            >
              <AppIcon
                :name="volumeIcon(sound.volume, sound.muted)"
                :size="20"
              />
            </button>
            <SliderBar
              :model-value="
                sound.muted ? 0 : (sliderFromGain(sound.volume) ?? 0) * 100
              "
              :max="100"
              :label="t('player.volume')"
              track-class="bg-white/25"
              fill-class="bg-white"
              thumb-class="bg-white"
              class="w-24 max-sm:hidden"
              @update:model-value="setVolume(gainFromSlider($event / 100))"
            />
            <button
              v-if="queue.length > 1"
              type="button"
              :class="[CONTROL, upNextOpen ? 'text-accent' : '']"
              :aria-pressed="upNextOpen"
              :aria-label="t('videos.upNext')"
              :title="t('videos.upNext')"
              @click="upNextOpen = !upNextOpen"
            >
              <AppIcon name="queue" :size="20" />
            </button>
            <button
              v-if="canFullscreen"
              type="button"
              :class="CONTROL"
              :aria-label="
                fullscreen ? t('videos.exitFullscreen') : t('videos.fullscreen')
              "
              :title="
                fullscreen ? t('videos.exitFullscreen') : t('videos.fullscreen')
              "
              @click="toggleFullscreen"
            >
              <AppIcon :name="fullscreen ? 'minimize' : 'expand'" :size="20" />
            </button>
          </div>
        </div>

        <!-- Up next: the rest of the list, to jump to -->
        <Transition name="menu">
          <aside
            v-if="upNextOpen"
            class="absolute top-20 right-3 bottom-36 flex w-[min(360px,calc(100vw-1.5rem))] origin-top-right flex-col overflow-hidden rounded-panel border border-white/15 bg-neutral-950/85 backdrop-blur-xl sm:right-5"
            :aria-label="t('videos.upNext')"
          >
            <div class="flex items-center justify-between px-4 pt-3 pb-2">
              <span class="text-sm font-semibold">{{
                t('videos.upNext')
              }}</span>
              <span class="tabular text-[12px] text-white/60"
                >{{ index + 1 }} / {{ queue.length }}</span
              >
            </div>
            <ol
              ref="upNextList"
              class="min-h-0 flex-1 overflow-y-auto px-2 pb-2"
            >
              <li v-for="(item, i) in queue" :key="item.file">
                <button
                  type="button"
                  class="flex w-full items-center gap-3 rounded-[10px] p-2 text-left transition-colors duration-(--dur-fast) ease-out-soft hover:bg-white/10"
                  :class="i === index ? 'bg-white/10' : ''"
                  :aria-current="i === index ? 'true' : undefined"
                  @click="emit('select', item)"
                >
                  <CoverArt
                    :src="item.poster"
                    :name="titleOf(item)"
                    icon="film"
                    rounded="rounded-[7px]"
                    class="aspect-video w-24 shrink-0"
                  />
                  <span class="flex min-w-0 flex-col">
                    <span
                      class="truncate text-sm font-semibold"
                      :class="i === index ? 'text-accent' : ''"
                      >{{ titleOf(item) }}</span
                    >
                    <span class="truncate text-[12px] text-white/60">{{
                      artistOf(item)
                    }}</span>
                  </span>
                </button>
              </li>
            </ol>
          </aside>
        </Transition>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup>
// The Library's video theater (issue #680): a saved music video, full
// window and with its own sound, Plex-style — controls that step aside
// while it plays, where it was left picked up again, and the next video
// of the list it was opened from once it ends. The music player pauses
// while it is open and carries on after.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useLocalStorage } from '@vueuse/core'
import AppIcon from '../../ui/AppIcon.vue'
import CoverArt from '../../ui/CoverArt.vue'
import UiButton from '../../ui/UiButton.vue'
import UiMenu from '../../ui/UiMenu.vue'
import SliderBar from '../../player/SliderBar.vue'
import { resumeAt, videoArtist, videoTitle } from '/src/lib/videoLibrary'
import {
  gainFromSlider,
  sliderFromGain,
  stepLevel,
  volumeIcon,
} from '/src/lib/volume'
import { formatTime, usePlayer } from '/src/model/player'
import { useVideoLibrary } from '/src/model/videoLibrary'
import { useVideoSongMenu } from '/src/model/videoSongMenu'
import { useI18n } from '/src/i18n'

const props = defineProps({
  // The video playing, or null when the theater is closed.
  video: { type: Object, default: null },
  // The list it plays through.
  queue: { type: Array, default: () => [] },
})
const emit = defineEmits(['close', 'select'])
const { t } = useI18n()
const player = usePlayer()
const library = useVideoLibrary()
const songMenu = useVideoSongMenu()

const CONTROL_BASE =
  'press transition-press flex shrink-0 items-center justify-center rounded-full transition-colors duration-(--dur-fast) ease-out-soft disabled:opacity-35'
const CONTROL = `${CONTROL_BASE} size-10 hover:bg-white/15 disabled:hover:bg-transparent`

/** Idle time (ms) before the controls step aside while playing. */
const IDLE_MS = 2600
/** Seconds before the end the next video is announced. */
const UP_NEXT_SECONDS = 10

const root = ref(null)
const el = ref(null)
const upNextList = ref(null)
const playing = ref(false)
const buffering = ref(true)
const failed = ref(false)
const time = ref(0)
const length = ref(0)
const idle = ref(false)
const upNextOpen = ref(false)
const resumedAt = ref(0)
const fullscreen = ref(false)
const canFullscreen =
  typeof document !== 'undefined' && Boolean(document.fullscreenEnabled)
const sound = useLocalStorage('downtify-video-sound', {
  volume: 1,
  muted: false,
})
let idleTimer = null
// A touch on the picture while the controls are away only brings them
// back (as on a phone's own player); a click plays or pauses.
let tapRevealed = false
let resumeTimer = null
let lastSaved = 0
let pausedPlayer = false

const titleOf = videoTitle
const artistOf = videoArtist
const title = computed(() => (props.video ? videoTitle(props.video) : ''))
const meta = computed(() =>
  [videoArtist(props.video), props.video?.song?.album]
    .filter(Boolean)
    .join(' · ')
)
const index = computed(() =>
  props.queue.findIndex((item) => item.file === props.video?.file)
)
const nextVideo = computed(() =>
  index.value >= 0 ? props.queue[index.value + 1] || null : null
)
const previousVideo = computed(() =>
  index.value > 0 ? props.queue[index.value - 1] : null
)
const nextTitle = computed(() =>
  nextVideo.value ? videoTitle(nextVideo.value) : ''
)
const secondsLeft = computed(() =>
  Math.max(0, Math.ceil(length.value - time.value))
)
const showUpNextCard = computed(
  () =>
    Boolean(nextVideo.value) &&
    !upNextOpen.value &&
    length.value > UP_NEXT_SECONDS * 3 &&
    secondsLeft.value <= UP_NEXT_SECONDS &&
    time.value > 0
)
const chromeShown = computed(
  () =>
    !playing.value ||
    !idle.value ||
    upNextOpen.value ||
    failed.value ||
    buffering.value
)
const menu = computed(() =>
  props.video ? songMenu.items(props.video, { onLeave: () => close() }) : []
)

function close() {
  emit('close')
}

// ── Showing and hiding the controls ─────────────────────────────────

function onPointerDown(event) {
  tapRevealed = event.pointerType !== 'mouse' && !chromeShown.value
  wake()
}

function onVideoClick() {
  if (tapRevealed) {
    tapRevealed = false
    return
  }
  toggle()
}

function wake() {
  idle.value = false
  clearTimeout(idleTimer)
  idleTimer = setTimeout(() => (idle.value = true), IDLE_MS)
}

// ── The video ───────────────────────────────────────────────────────

function onMeta() {
  const video = el.value
  if (!video) return
  length.value = video.duration || 0
  video.volume = sound.value.volume
  video.muted = sound.value.muted
  const at = resumeAt(library.places.value[props.video.file], length.value)
  resumedAt.value = at
  if (at) {
    video.currentTime = at
    clearTimeout(resumeTimer)
    resumeTimer = setTimeout(() => (resumedAt.value = 0), 6000)
  }
}

function remember(force = false) {
  const video = el.value
  if (!video || !props.video) return
  const now = Date.now()
  if (!force && now - lastSaved < 5000) return
  lastSaved = now
  library.remember(props.video.file, video.currentTime, video.duration)
}

function onTime() {
  const video = el.value
  if (!video) return
  time.value = video.currentTime
  if (!length.value && video.duration) length.value = video.duration
  remember()
}

function onPlay() {
  playing.value = true
  failed.value = false
  wake()
}

function onPause() {
  playing.value = false
  remember(true)
}

function onEnded() {
  playing.value = false
  library.remember(props.video.file, length.value, length.value)
  if (nextVideo.value) goNext()
}

function onVolume() {
  const video = el.value
  if (video) sound.value = { volume: video.volume, muted: video.muted }
}

function toggle() {
  const video = el.value
  if (!video) return
  if (video.paused) video.play().catch(() => {})
  else video.pause()
  wake()
}

function seek(seconds) {
  const video = el.value
  if (!video || !isFinite(seconds)) return
  video.currentTime = Math.max(0, Math.min(seconds, video.duration || seconds))
  time.value = video.currentTime
  resumedAt.value = 0
}

function seekBy(delta) {
  seek((el.value?.currentTime || 0) + delta)
  wake()
}

function startOver() {
  seek(0)
  el.value?.play().catch(() => {})
}

function setVolume(value) {
  const video = el.value
  const volume = Math.max(0, Math.min(1, value))
  sound.value = { volume, muted: volume === 0 }
  if (video) {
    video.volume = volume
    video.muted = volume === 0
  }
}

function toggleMute() {
  const video = el.value
  const muted = !sound.value.muted
  sound.value = { ...sound.value, muted }
  if (video) video.muted = muted
}

function retry() {
  failed.value = false
  buffering.value = true
  el.value?.load()
}

function goNext() {
  if (nextVideo.value) emit('select', nextVideo.value)
}

function goPrevious() {
  // Like any player: a few seconds in, "previous" starts this one again.
  if ((el.value?.currentTime || 0) > 5 || !previousVideo.value) {
    startOver()
    return
  }
  emit('select', previousVideo.value)
}

async function toggleFullscreen() {
  if (!canFullscreen) return
  try {
    if (document.fullscreenElement) await document.exitFullscreen()
    else await root.value?.requestFullscreen()
  } catch {
    // Refused (an iframe, a browser setting): the window stays as it is.
  }
}

function onFullscreenChange() {
  fullscreen.value = Boolean(document.fullscreenElement)
}

// ── Keyboard ────────────────────────────────────────────────────────

function onKey(event) {
  if (!props.video || event.defaultPrevented) return
  if (event.metaKey || event.ctrlKey || event.altKey) return
  const target = event.target
  if (target?.closest?.('input, textarea, select, [role="menu"]')) return
  const keys = {
    ' ': toggle,
    k: toggle,
    ArrowLeft: () => seekBy(-5),
    ArrowRight: () => seekBy(5),
    j: () => seekBy(-10),
    l: () => seekBy(10),
    ArrowUp: () => setVolume(stepLevel(sound.value.volume, 10)),
    ArrowDown: () => setVolume(stepLevel(sound.value.volume, -10)),
    m: toggleMute,
    f: toggleFullscreen,
    N: goNext,
    P: goPrevious,
    Escape: () => {
      if (upNextOpen.value) upNextOpen.value = false
      else if (!document.fullscreenElement) close()
    },
  }
  const action = keys[event.key]
  if (!action) return
  // A focused button handles its own Space/Enter.
  if (event.key === ' ' && target?.closest?.('button')) return
  event.preventDefault()
  action()
  wake()
}

// ── Opening, switching, closing ─────────────────────────────────────

watch(
  () => props.video?.file,
  async (file, before) => {
    if (before && el.value) remember(true)
    time.value = 0
    length.value = props.video?.duration || 0
    buffering.value = true
    failed.value = false
    resumedAt.value = 0
    lastSaved = 0
    if (file && !before) {
      // Its own sound replaces the music.
      if (player.isPlaying.value) {
        player.pause()
        pausedPlayer = true
      }
      await nextTick()
      root.value?.focus()
      wake()
    } else if (!file && before) {
      clearTimeout(idleTimer)
      upNextOpen.value = false
      if (document.fullscreenElement) document.exitFullscreen().catch(() => {})
      if (pausedPlayer) {
        pausedPlayer = false
        player.play()
      }
    }
  },
  { immediate: true }
)

// The music started again (from the mini player, a shortcut): the video
// makes way rather than both playing at once.
watch(
  () => player.isPlaying.value,
  (musicPlaying) => {
    if (musicPlaying && props.video && el.value && !el.value.paused) {
      pausedPlayer = false
      el.value.pause()
    }
  }
)

watch(upNextOpen, async (open) => {
  if (!open) return
  await nextTick()
  upNextList.value?.children[index.value]?.scrollIntoView({ block: 'center' })
})

onMounted(() => {
  window.addEventListener('keydown', onKey)
  document.addEventListener('fullscreenchange', onFullscreenChange)
})
onBeforeUnmount(() => {
  remember(true)
  window.removeEventListener('keydown', onKey)
  document.removeEventListener('fullscreenchange', onFullscreenChange)
  clearTimeout(idleTimer)
  clearTimeout(resumeTimer)
})
</script>
