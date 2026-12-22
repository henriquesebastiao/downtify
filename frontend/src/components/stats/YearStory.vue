<template>
  <Teleport to="body">
    <Transition name="now-playing">
      <div
        v-if="open"
        ref="root"
        role="dialog"
        aria-modal="true"
        :aria-label="label"
        tabindex="-1"
        class="fixed inset-0 z-[90] overflow-hidden bg-black text-white outline-none select-none"
      >
        <!-- Rewind's slides, in a shadow root: its style sheet is made for
             a page of its own. -->
        <div ref="host" />
        <div
          v-if="!ready"
          class="absolute inset-0 flex items-center justify-center"
          aria-busy="true"
        >
          <span class="sr-only" role="status">{{
            t('yearRecap.loading')
          }}</span>
          <UiSkeleton
            glass
            class="aspect-[9/16] h-[min(calc(100dvh-40px),calc(100vw*16/9))] !rounded-3xl"
          />
        </div>
        <button
          type="button"
          class="press transition-press absolute top-[max(2.25rem,env(safe-area-inset-top))] right-3 z-10 flex size-10 items-center justify-center rounded-full bg-black/40 text-white hover:bg-white/15 sm:top-5 sm:right-5"
          :aria-label="t('common.close')"
          @click="emit('close')"
        >
          <AppIcon name="x" :size="20" />
        </button>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup>
// Your year in music, played as a story: Rewind's slides
// (src/vendor/rewind, MIT) with what lib/yearStory.js made of the year
// report. Tap right or left, hold to pause; arrow keys, space, Escape.
// The page opens it lazily, so Rewind's code loads on the first play.
import { nextTick, onBeforeUnmount, ref, watch } from 'vue'
import AppIcon from '/src/components/ui/AppIcon.vue'
import UiSkeleton from '/src/components/ui/UiSkeleton.vue'
import { useI18n } from '/src/i18n'
import { prepareCovers } from '/src/vendor/rewind/covers.js'
import { buildSlides, playStory } from '/src/vendor/rewind/slides.js'
import rewindLicense from '/src/vendor/rewind/LICENSE?raw'
import rewindCss from '/src/vendor/rewind/style.css?raw'

const props = defineProps({
  open: { type: Boolean, default: false },
  label: { type: String, default: '' },
  // Makes Rewind's stats object (lib/yearStory.js → storyStats).
  stats: { type: Function, required: true },
  // Makes the share image: (format) => Promise<Blob>.
  makeCard: { type: Function, required: true },
})
const emit = defineEmits(['close', 'save', 'share', 'failed'])
const { t } = useI18n()

// In a shadow root the variables belong on the host, and @font-face does
// nothing: the app's fonts take the place of Rewind's. Its licence goes
// along: a build drops the comments of the code.
const SHEET = `/* Rewind
${rewindLicense}*/
${rewindCss.replace(/@font-face\s*\{[^}]*\}/g, '').replaceAll(':root', ':host')}
:host {
  --display: 'Sora Variable', 'Segoe UI', system-ui, sans-serif;
  --body: 'DM Sans Variable', 'Segoe UI', system-ui, sans-serif;
  --mono: ui-monospace, 'Cascadia Mono', Consolas, monospace;
}
.story { font-family: var(--body); color: var(--ink); line-height: normal; }
.osd { font-size: 3.2cqw; }
.mega, .title, .huge { overflow-wrap: anywhere; }
.credit { position: absolute; z-index: 6; bottom: 2.4cqw; left: 0; right: 0; margin: 0; text-align: center; font-size: 2.8cqw; color: var(--ink-3); }
@media (max-width: 699px) { .osd-count { display: none; } }
`

const root = ref(null)
const host = ref(null)
const ready = ref(false)
let player = null
let run = 0
let previousFocus = null
let cardUrls = []
let cards = {}

function card(format) {
  cards[format] ||= props.makeCard(format).then((blob) => {
    const url = URL.createObjectURL(blob)
    cardUrls.push(url)
    return { blob, url }
  })
  return cards[format]
}

async function onCard(action, format, preview) {
  if (action === 'replay') {
    player?.show(0)
    return
  }
  const mine = run
  try {
    const { blob, url } = await card(format)
    if (mine !== run) return
    if (action === 'preview') {
      // The other format may have been picked while this one was drawn.
      const picked = preview.closest('.slide')?.querySelector('.seg.on')
        ?.dataset.format
      if (!picked || picked === format) preview.src = url
    } else {
      emit(action === 'share' ? 'share' : 'save', blob)
    }
  } catch {
    delete cards[format]
    if (mine === run) emit('failed')
  }
}

function stop() {
  run += 1
  player?.destroy()
  player = null
  ready.value = false
  for (const url of cardUrls) URL.revokeObjectURL(url)
  cardUrls = []
  cards = {}
  window.removeEventListener('keydown', onKey, true)
  document.getElementById('app')?.removeAttribute('inert')
}

async function start() {
  const mine = ++run
  previousFocus = document.activeElement
  window.addEventListener('keydown', onKey, true)
  await nextTick()
  if (mine !== run) return
  root.value?.focus()
  // Behind the story nothing takes focus or clicks.
  document.getElementById('app')?.setAttribute('inert', '')
  const stats = props.stats()
  await prepareCovers(stats)
  if (mine !== run || !host.value) return
  const shadow = host.value.attachShadow({ mode: 'open' })
  const style = document.createElement('style')
  style.textContent = SHEET
  const story = document.createElement('main')
  story.className = 'story'
  shadow.append(style, story)
  player = playStory(story, buildSlides(stats, onCard), { words: stats.words })
  ready.value = true
}

// Every key is the story's while it is open: the app's own shortcuts
// (space plays the music, arrows seek) wait.
function onKey(event) {
  if (event.ctrlKey || event.metaKey || event.altKey) return
  if (event.key === 'Tab') return
  event.stopImmediatePropagation()
  const target = event.composedPath()[0]
  const onButton =
    target?.tagName === 'BUTTON' && !target.classList.contains('nav')
  if (event.key === 'Escape') emit('close')
  else if (event.key === 'ArrowRight') player?.step(1)
  else if (event.key === 'ArrowLeft') player?.step(-1)
  else if (event.key === ' ' && !onButton) {
    event.preventDefault()
    player?.toggle()
  }
}

watch(
  () => props.open,
  (open) => {
    if (open) {
      start().catch(() => {
        emit('failed')
        emit('close')
      })
    } else {
      stop()
      previousFocus?.focus?.()
    }
  },
  { immediate: true }
)
onBeforeUnmount(stop)
</script>
