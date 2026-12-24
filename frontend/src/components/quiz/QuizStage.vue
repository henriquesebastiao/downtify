<template>
  <Teleport to="body">
    <!-- Dark in every theme, like Now playing: read from across a room. -->
    <div
      ref="root"
      class="animate-reveal fixed inset-0 z-[200] flex flex-col overflow-hidden bg-black text-white outline-none"
      role="dialog"
      aria-modal="true"
      :aria-label="t('quiz.title')"
      tabindex="-1"
      data-quiz-stage
    >
      <!-- Only once the answer is out: its colours would give it away. -->
      <Transition name="fade">
        <NowPlayingBackdrop
          v-if="answer"
          :key="state.index"
          :track="answer"
          :palette="palette"
        />
      </Transition>

      <header
        class="relative flex items-center gap-4 px-4 pt-[calc(0.75rem+env(safe-area-inset-top))] pb-2 sm:px-8"
      >
        <p
          v-if="state.status === 'playing'"
          class="tabular shrink-0 text-lg font-semibold sm:text-2xl"
        >
          {{
            t('quiz.round', {
              current: state.index + 1,
              total: state.total,
            })
          }}
        </p>
        <p class="min-w-0 flex-1 truncate text-sm text-white/60 sm:text-base">
          {{ playlistTitle }}
        </p>
        <button
          v-if="canFullscreen"
          type="button"
          :class="ICON_BUTTON"
          :aria-label="t('quiz.fullscreen')"
          :title="t('quiz.fullscreen')"
          @click="onControl(toggleFullscreen, $event)"
        >
          <AppIcon :name="isFullscreen ? 'minimize' : 'expand'" :size="20" />
        </button>
        <button
          type="button"
          :class="ICON_BUTTON"
          :aria-label="t('quiz.quit')"
          :title="t('quiz.quit')"
          data-quit
          @click="emit('quit')"
        >
          <AppIcon name="x" :size="22" />
        </button>
      </header>

      <main
        class="relative flex min-h-0 flex-1 flex-col items-center justify-center gap-[3dvh] overflow-y-auto px-4 sm:px-8"
      >
        <template v-if="state.status === 'playing'">
          <p
            class="text-display text-center text-2xl font-semibold sm:text-4xl"
            role="status"
          >
            {{ t(`quiz.state.${label}`) }}
          </p>

          <Transition name="swap" mode="out-in">
            <div v-if="!answer" key="hidden" class="flex flex-col items-center">
              <QuizRing
                :remaining="state.remaining"
                :length="state.length"
                :class="
                  state.hints
                    ? 'size-[min(80vw,42dvh)]'
                    : 'size-[min(80vw,58dvh)]'
                "
              />
              <!-- Its room is kept from the start: nothing moves when a
                   hint appears. -->
              <div
                v-if="state.hints"
                class="mt-[2dvh] flex h-[16dvh] w-[90vw] flex-col items-center text-center select-none"
                data-hints
              >
                <QuizHint
                  :hint="titleHint"
                  class="text-display text-[min(7vw,7dvh)] leading-tight font-bold"
                />
                <QuizHint
                  :hint="artistHint"
                  class="mt-auto text-[min(5vw,4.5dvh)] leading-tight font-semibold text-white/85"
                />
              </div>
            </div>
            <div
              v-else
              :key="`answer-${state.index}`"
              class="flex max-w-full flex-col items-center gap-[3dvh] landscape:flex-row landscape:gap-[4vw]"
              data-answer
            >
              <CoverArt
                :src="answer.hasCover ? answer.cover : ''"
                :name="answer.album || answer.title"
                :alt="answer.album || answer.title"
                :letter-size="96"
                :icon-size="64"
                shadow
                class="animate-materialize size-[min(70vw,36dvh)] landscape:size-[min(40vw,56dvh)]"
              />
              <div
                class="flex max-w-[min(90vw,48rem)] min-w-0 flex-col items-center gap-2 text-center landscape:max-w-[44vw] landscape:items-start landscape:text-left"
              >
                <p
                  class="text-display line-clamp-3 text-[clamp(1.75rem,5vw,4.5rem)] leading-tight font-bold break-words"
                >
                  {{ answer.title }}
                </p>
                <p
                  class="line-clamp-2 text-[clamp(1.25rem,3vw,2.5rem)] font-semibold text-white/85"
                >
                  {{ answer.artist }}
                </p>
                <p
                  v-if="answer.album"
                  class="line-clamp-2 text-[clamp(1rem,1.8vw,1.5rem)] text-white/60"
                >
                  {{ answer.album }}
                </p>
                <QuizRing
                  :remaining="state.remaining"
                  :length="state.length"
                  class="mt-[2dvh] size-[max(4rem,min(16vw,13dvh))]"
                />
              </div>
            </div>
          </Transition>
        </template>

        <div
          v-else-if="state.status === 'finished'"
          class="animate-reveal flex max-h-full min-h-0 w-full max-w-2xl flex-col items-center gap-5 py-2"
        >
          <p class="text-display text-3xl font-bold sm:text-5xl">
            {{ t('quiz.finished') }}
          </p>
          <p class="tabular text-white/70">
            {{ t('quiz.played', { count: history.length }) }}
          </p>
          <ol class="min-h-0 w-full flex-1 overflow-y-auto">
            <li v-for="(track, i) in history" :key="`${i}-${track.file}`">
              <button
                type="button"
                class="press transition-press flex w-full items-center gap-3 rounded-control px-2 py-2 text-left hover:bg-white/10"
                :class="state.listening === i ? 'bg-white/10' : ''"
                :aria-label="t('actions.playItem', { name: track.title })"
                :aria-pressed="state.listening === i && state.sounding"
                data-listen
                @click="game.listen(i)"
              >
                <span class="tabular w-8 shrink-0 text-right text-white/50">{{
                  i + 1
                }}</span>
                <CoverArt
                  :src="track.hasCover ? track.cover : ''"
                  :thumb="150"
                  :name="track.album || track.title"
                  rounded="rounded-[8px]"
                  :letter-size="14"
                  :icon-size="16"
                  class="size-12"
                />
                <span class="flex min-w-0 flex-1 flex-col">
                  <span class="truncate font-semibold">{{ track.title }}</span>
                  <span class="truncate text-sm text-white/60">{{
                    track.artist
                  }}</span>
                </span>
                <EqBars
                  v-if="state.listening === i"
                  :playing="state.sounding"
                />
                <AppIcon
                  :name="
                    state.listening === i && state.sounding ? 'pause' : 'play'
                  "
                  :size="20"
                  class="shrink-0 text-white/80"
                />
              </button>
            </li>
          </ol>
          <div class="flex flex-wrap justify-center gap-3">
            <UiButton
              variant="primary"
              size="lg"
              icon="refresh"
              data-replay
              @click="replay"
            >
              {{ t('quiz.replay') }}
            </UiButton>
            <UiButton variant="photo" size="lg" @click="emit('quit')">
              {{ t('quiz.back') }}
            </UiButton>
          </div>
        </div>

        <div
          v-else-if="state.status === 'error'"
          class="animate-reveal flex max-w-md flex-col items-center gap-4 text-center"
          role="alert"
        >
          <AppIcon name="alert" :size="48" />
          <p class="text-display text-2xl font-semibold">
            {{ t('quiz.errorTitle') }}
          </p>
          <p class="text-white/70">{{ t('quiz.errorBody') }}</p>
          <div class="flex flex-wrap justify-center gap-3">
            <UiButton variant="primary" icon="refresh" @click="replay">
              {{ t('common.retry') }}
            </UiButton>
            <UiButton variant="photo" @click="emit('quit')">
              {{ t('quiz.back') }}
            </UiButton>
          </div>
        </div>
      </main>

      <footer
        class="relative flex min-h-20 items-center justify-center gap-3 px-4 pt-2 pb-[calc(0.75rem+env(safe-area-inset-bottom))]"
      >
        <template v-if="state.status === 'playing'">
          <!-- Turning, not moving, while the song is on its way. -->
          <span
            v-if="state.loading"
            class="absolute left-4 size-5 animate-spin rounded-full border-2 border-white/70 border-r-transparent motion-reduce:animate-none sm:left-8"
            aria-hidden="true"
          />
          <button
            type="button"
            :class="TEXT_BUTTON"
            data-pause
            @click="onControl(game.togglePause, $event)"
          >
            <AppIcon :name="state.paused ? 'play' : 'pause'" :size="20" />
            {{ state.paused ? t('quiz.resume') : t('quiz.pause') }}
          </button>
          <button
            type="button"
            :class="TEXT_BUTTON"
            data-skip
            @click="onControl(game.skip, $event)"
          >
            <AppIcon name="next" :size="20" />
            {{ state.revealed ? t('quiz.nextSong') : t('quiz.showAnswer') }}
          </button>
          <button
            v-if="state.muted"
            type="button"
            :class="TEXT_BUTTON"
            @click="onControl(() => game.setMuted(false), $event)"
          >
            <AppIcon name="volume-mute" :size="20" />
            {{ t('quiz.unmute') }}
          </button>
        </template>
      </footer>
    </div>
  </Teleport>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import NowPlayingBackdrop from '../player/NowPlayingBackdrop.vue'
import AppIcon from '../ui/AppIcon.vue'
import CoverArt from '../ui/CoverArt.vue'
import EqBars from '../ui/EqBars.vue'
import UiButton from '../ui/UiButton.vue'
import QuizHint from './QuizHint.vue'
import QuizRing from './QuizRing.vue'
import { useI18n } from '/src/i18n'
import { createQuizKeyHandler } from '/src/lib/quiz'
import { useCoverPalette } from '/src/model/coverPalette'
import { useUi } from '/src/model/ui'

const ICON_BUTTON =
  'press transition-press inline-flex size-11 shrink-0 items-center justify-center rounded-full bg-white/10 text-white hover:bg-white/20'
const TEXT_BUTTON =
  'press transition-press inline-flex h-12 items-center gap-2 rounded-full bg-white/10 px-5 text-sm font-semibold text-white/80 hover:bg-white/20 hover:text-white'

const props = defineProps({
  // A game of model/quiz.js.
  game: { type: Object, required: true },
  playlistTitle: { type: String, default: '' },
})
const emit = defineEmits(['quit'])

const { t } = useI18n()
const ui = useUi()
const state = props.game.state
const answer = computed(() => props.game.answer.value)
const titleHint = computed(() => props.game.titleHint.value)
const artistHint = computed(() => props.game.artistHint.value)
const history = computed(() => props.game.history.value)
const palette = useCoverPalette(answer)

const label = computed(() => {
  if (state.blocked) return 'blocked'
  if (state.paused) return 'paused'
  if (state.loading) return 'loading'
  return state.phase === 'think'
    ? 'think'
    : state.revealed
      ? 'answer'
      : 'listening'
})

const root = ref(null)
const focusStage = () => root.value?.focus?.({ preventScroll: true })

/** A pointer click leaves the focus on the stage, so that Space keeps
 * pausing instead of pressing that button again. */
function onControl(action, event) {
  action()
  if (event?.detail) focusStage()
}

function replay() {
  props.game.replay()
  nextTick(focusStage)
}

// ── Fullscreen ───────────────────────────────────────────────────────
// Asked by the page in the click that starts the game. Leaving it (Escape
// does, in the browser) doesn't stop the game.
const canFullscreen = ref(false)
const isFullscreen = ref(false)
const onFullscreen = () => {
  isFullscreen.value = Boolean(document.fullscreenElement)
}
function toggleFullscreen() {
  const done = document.fullscreenElement
    ? document.exitFullscreen?.()
    : document.documentElement.requestFullscreen?.()
  done?.catch?.(() => {})
}

// ── Keyboard and focus ───────────────────────────────────────────────
const keys = createQuizKeyHandler({
  togglePause: () => props.game.togglePause(),
  skip: () => props.game.skip(),
  quit: () => emit('quit'),
})

function onKeydown(event) {
  if (event.key === 'Tab') trapTab(event)
  keys(event)
}

/** Tab goes around the game's own controls. */
function trapTab(event) {
  const items = [
    ...(root.value?.querySelectorAll?.('button:not(:disabled)') || []),
  ]
  if (!items.length) return
  const at = items.indexOf(document.activeElement)
  const edge = event.shiftKey ? at <= 0 : at === items.length - 1
  if (!edge && at !== -1) return
  event.preventDefault()
  items[event.shiftKey ? items.length - 1 : 0].focus()
}

let opener = null
let overflow = ''
let modal = null
onMounted(() => {
  opener = document.activeElement
  overflow = document.body.style.overflow
  document.body.style.overflow = 'hidden'
  // The app's shortcuts see an open dialog, and the capture listener keeps
  // every key from reaching them.
  modal = ui.pushModal(() => emit('quit'))
  window.addEventListener('keydown', onKeydown, true)
  canFullscreen.value = Boolean(document.fullscreenEnabled)
  onFullscreen()
  document.addEventListener('fullscreenchange', onFullscreen)
  focusStage()
})
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeydown, true)
  document.removeEventListener('fullscreenchange', onFullscreen)
  ui.popModal(modal)
  document.body.style.overflow = overflow
  if (document.fullscreenElement) {
    document.exitFullscreen?.()?.catch?.(() => {})
  }
  opener?.focus?.({ preventScroll: true })
})
</script>
