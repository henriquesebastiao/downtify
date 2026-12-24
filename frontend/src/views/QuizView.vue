<template>
  <div
    class="mx-auto flex max-w-[1680px] flex-col gap-8 px-4 pt-6 sm:px-6 md:pt-8 lg:px-10"
  >
    <PageHeader :title="t('quiz.title')" :subtitle="t('quiz.subtitle')" />

    <Transition name="reveal">
      <div
        v-if="!library.loaded.value && !library.error.value"
        key="loading"
        class="flex flex-col gap-8"
        aria-busy="true"
      >
        <span class="sr-only" role="status">{{ t('quiz.loading') }}</span>
        <div class="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <UiSkeleton v-for="n in 6" :key="n" class="h-[76px]" />
        </div>
        <div class="grid gap-4 md:grid-cols-2">
          <UiSkeleton v-for="n in 2" :key="n" class="h-32 !rounded-panel" />
        </div>
        <UiSkeleton class="h-40 !rounded-panel" />
      </div>

      <UiEmpty
        v-else-if="!library.loaded.value"
        key="failed"
        icon="alert"
        :title="t('quiz.loadFailed')"
      >
        <UiButton icon="refresh" @click="library.load()">
          {{ t('common.retry') }}
        </UiButton>
      </UiEmpty>

      <UiEmpty
        v-else-if="!choices.length"
        key="empty"
        icon="playlist"
        :title="t('quiz.emptyTitle')"
        :body="t('quiz.emptyBody')"
      >
        <UiButton
          icon="library"
          :to="{ name: 'Library', params: { tab: 'playlists' } }"
        >
          {{ t('quiz.openLibrary') }}
        </UiButton>
      </UiEmpty>

      <div v-else key="content" class="flex flex-col gap-8">
        <section class="flex flex-col gap-3">
          <div class="flex flex-wrap items-center justify-between gap-3">
            <h2 class="text-display text-xl font-semibold">
              {{ t('quiz.choosePlaylist') }}
            </h2>
            <label
              v-if="choices.length > SEARCH_FROM"
              class="flex h-10 w-full items-center gap-2.5 rounded-control border border-line-2 bg-surface px-3 focus-within:border-accent sm:max-w-xs"
            >
              <AppIcon name="search" :size="16" class="text-faint" />
              <span class="sr-only">{{ t('quiz.searchPlaylists') }}</span>
              <input
                v-model="query"
                type="search"
                :placeholder="t('quiz.searchPlaylists')"
                class="h-full min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-faint"
              />
            </label>
          </div>
          <p v-if="!shown.length" class="text-sm text-muted" role="status">
            {{ t('quiz.noMatch') }}
          </p>
          <div
            v-else
            class="grid max-h-[22rem] gap-2 overflow-y-auto p-0.5 sm:grid-cols-2 lg:grid-cols-3"
          >
            <button
              v-for="playlist in shown"
              :key="playlist.key"
              type="button"
              class="press transition-press flex items-center gap-3 rounded-control border p-2.5 text-left"
              :class="
                playlist.name === selected
                  ? 'border-accent bg-accent/10'
                  : 'border-line-2 bg-surface hover:bg-surface-2'
              "
              :aria-pressed="playlist.name === selected"
              data-playlist
              @click="select(playlist.name)"
            >
              <CoverArt
                :thumb="150"
                :src="playlist.cover"
                :covers="playlist.covers"
                :name="playlist.title"
                rounded="rounded-[8px]"
                :letter-size="16"
                :icon-size="18"
                :icon="playlist.liked ? 'heart' : 'playlist'"
                :symbol="playlist.liked"
                class="size-14"
              />
              <span class="flex min-w-0 flex-1 flex-col">
                <span class="truncate text-sm font-semibold">{{
                  playlist.title
                }}</span>
                <span class="tabular text-xs text-muted">{{
                  t('common.tracks', { count: itemTrackCount(playlist) })
                }}</span>
              </span>
              <AppIcon
                v-if="playlist.name === selected"
                name="check"
                :size="18"
                class="text-accent"
              />
            </button>
          </div>
        </section>

        <section class="flex flex-col gap-3">
          <h2 class="text-display text-xl font-semibold">
            {{ t('quiz.mode') }}
          </h2>
          <div class="grid gap-4 md:grid-cols-2">
            <button
              v-for="mode in QUIZ_MODES"
              :key="mode"
              type="button"
              class="press transition-press flex flex-col gap-2 rounded-panel border p-5 text-left"
              :class="
                settings.mode === mode
                  ? 'border-accent bg-accent/10'
                  : 'border-line-2 bg-surface hover:bg-surface-2'
              "
              :aria-pressed="settings.mode === mode"
              :data-mode="mode"
              @click="settings.mode = mode"
            >
              <span class="text-display text-lg font-semibold">
                {{ t(`quiz.${mode}.name`) }}
              </span>
              <span class="text-sm text-pretty text-muted">
                {{ t(`quiz.${mode}.description`, settings) }}
              </span>
            </button>
          </div>
        </section>

        <UiPanel :title="t('quiz.settings')">
          <div class="flex flex-col gap-5">
            <div class="grid gap-x-8 gap-y-4 md:grid-cols-2">
              <label
                v-for="key in durations"
                :key="key"
                class="flex flex-col gap-1.5"
              >
                <span class="flex items-baseline justify-between gap-3">
                  <span class="text-[13px] font-semibold text-fg-3">{{
                    t(`quiz.durations.${key}`)
                  }}</span>
                  <span class="tabular text-sm font-semibold">{{
                    t('quiz.seconds', { count: settings[key] })
                  }}</span>
                </span>
                <input
                  v-model.number="settings[key]"
                  type="range"
                  :min="QUIZ_LIMITS[key][0]"
                  :max="QUIZ_LIMITS[key][1]"
                  step="1"
                  class="h-8 w-full accent-(--c-accent)"
                  :data-duration="key"
                />
              </label>
            </div>
            <UiSwitch
              v-if="settings.mode === 'classic'"
              v-model="settings.hints"
              :label="t('quiz.hints')"
              :description="t('quiz.hintsHelp')"
              class="max-w-xl"
              data-hints-switch
            />
            <div class="flex flex-wrap items-center gap-3">
              <span class="text-[13px] font-semibold text-fg-3">{{
                t('quiz.count')
              }}</span>
              <UiSegmented
                v-model="settings.count"
                :options="countOptions"
                show-labels
                :aria-label="t('quiz.count')"
              />
            </div>
          </div>
        </UiPanel>

        <div class="flex flex-col items-start gap-2 pb-4">
          <UiButton
            variant="primary"
            size="lg"
            icon="play"
            data-launch
            :loading="loadingTracks"
            :disabled="!pool.length"
            @click="launch"
          >
            {{ t('quiz.launch') }}
          </UiButton>
          <p class="text-sm text-muted" role="status">{{ hint }}</p>
          <UiButton
            v-if="tracksFailed"
            size="sm"
            icon="refresh"
            @click="loadTracks"
          >
            {{ t('common.retry') }}
          </UiButton>
        </div>
      </div>
    </Transition>

    <QuizStage
      v-if="game.state.status !== 'idle'"
      :game="game"
      :playlist-title="playingTitle"
      @quit="leave"
    />
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { onBeforeRouteLeave, useRoute } from 'vue-router'
import PageHeader from '../components/library/PageHeader.vue'
import QuizStage from '../components/quiz/QuizStage.vue'
import AppIcon from '../components/ui/AppIcon.vue'
import CoverArt from '../components/ui/CoverArt.vue'
import UiButton from '../components/ui/UiButton.vue'
import UiEmpty from '../components/ui/UiEmpty.vue'
import UiPanel from '../components/ui/UiPanel.vue'
import UiSegmented from '../components/ui/UiSegmented.vue'
import UiSkeleton from '../components/ui/UiSkeleton.vue'
import UiSwitch from '../components/ui/UiSwitch.vue'
import { useI18n } from '/src/i18n'
import { filterItems, itemTrackCount } from '/src/lib/library'
import {
  QUIZ_COUNTS,
  QUIZ_LIMITS,
  QUIZ_MODES,
  loadSettings,
  playableTracks,
  saveSettings,
  uniqueSongs,
} from '/src/lib/quiz'
import { useLibrary } from '/src/model/library'
import { usePlayer } from '/src/model/player'
import { createQuizGame, takeOverSound } from '/src/model/quiz'
import { useSync } from '/src/model/sync'

// From this many playlists on, a search box helps.
const SEARCH_FROM = 9

const { t } = useI18n()
const route = useRoute()
const library = useLibrary()
const player = usePlayer()
const sync = useSync()
const game = createQuizGame()

function store() {
  try {
    return globalThis.localStorage
  } catch {
    return null
  }
}
const settings = reactive(loadSettings(store()))
watch(settings, () => saveSettings(store(), settings))

const durations = computed(() =>
  settings.mode === 'expert'
    ? ['introSeconds', 'thinkSeconds', 'revealSeconds']
    : ['listenSeconds', 'revealSeconds']
)
const countOptions = computed(() =>
  QUIZ_COUNTS.map((value) => ({
    value,
    label: value === 'all' ? t('quiz.all') : String(value),
  }))
)

// ── Playlist ─────────────────────────────────────────────────────────
library.load()
const choices = computed(() =>
  library.playlists.value.filter((playlist) => itemTrackCount(playlist))
)
const query = ref('')
const shown = computed(() =>
  filterItems(choices.value, query.value, ['title', 'owner'])
)

const selected = ref('')
const loadingTracks = ref(false)
const tracksFailed = ref(false)
const tracksLoaded = ref('')
const playlist = computed(() =>
  selected.value ? library.findPlaylist(selected.value) : null
)
const pool = computed(() =>
  tracksLoaded.value === selected.value
    ? playableTracks(playlist.value?.tracks)
    : []
)
const hint = computed(() => {
  if (!selected.value) return t('quiz.pickFirst')
  if (loadingTracks.value) return t('quiz.loadingSongs')
  if (tracksFailed.value) return t('quiz.songsFailed')
  if (!pool.value.length) return t('quiz.noSongs')
  return t('quiz.ready', { count: uniqueSongs(pool.value).length })
})

async function loadTracks() {
  const name = selected.value
  if (!name) return
  loadingTracks.value = true
  tracksFailed.value = false
  try {
    await library.loadPlaylistTracks(name)
    // Another playlist was picked meanwhile.
    if (selected.value === name) tracksLoaded.value = name
  } catch {
    if (selected.value === name) tracksFailed.value = true
  } finally {
    if (selected.value === name) loadingTracks.value = false
  }
}

function select(name) {
  if (selected.value === name && !tracksFailed.value) return
  selected.value = name
  tracksLoaded.value = ''
  void loadTracks()
}

// `?playlist=<name>`, once the playlists are known.
watch(
  [() => route.query.playlist, () => library.loaded.value],
  ([wanted, loaded]) => {
    if (!wanted || !loaded) return
    const found = library.findPlaylist(String(wanted))
    if (found) select(found.name)
  },
  { immediate: true }
)

// ── Game ─────────────────────────────────────────────────────────────
const playingTitle = ref('')
let sound = null

/** Everything here runs in the click: autoplay and fullscreen need it. */
function launch() {
  if (!pool.value.length) return
  playingTitle.value = playlist.value.title
  sound?.restore()
  sound = takeOverSound({
    player,
    game,
    title: t('quiz.title'),
    inGroup: () => Boolean(sync.role.value),
  })
  const started = game.start([...pool.value], settings, {
    volume: player.volume.value,
    muted: player.isMuted.value,
  })
  if (!started) {
    quit()
    return
  }
  document.documentElement.requestFullscreen?.()?.catch?.(() => {})
}

// A group joined during the game must not sound over it.
watch(
  () => sync.role.value,
  (role) => {
    if (role) sound?.silence()
  }
)
// The player names its own song again when it changes (a group's next).
watch(
  () => player.currentTrack.value,
  () => sound?.claimControls(),
  { flush: 'post' }
)

function quit() {
  game.quit()
  sound?.restore()
  sound = null
}

/** The cross and Escape: first the songs played so far, then the page. */
function leave() {
  if (game.leave()) quit()
}

onBeforeRouteLeave(() => {
  quit()
})
onBeforeUnmount(quit)
</script>
