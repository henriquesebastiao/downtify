// Player preferences remembered in this browser, like the theme.
// Lyrics and normalization enablement also follow the signed-in account
// (see model/account.js); the playback level stays local to this browser.
import { StorageSerializers, useLocalStorage } from '@vueuse/core'
import { computed } from 'vue'

// Only hides the lyrics; the files keep the ones Downtify embedded, and
// "Download lyrics" (a server setting) is untouched.
const showLyrics = useLocalStorage('downtify-show-lyrics', true)
const storedFade = useLocalStorage('downtify-crossfade-seconds', 0)
const crossfade = computed({
  get: () =>
    Number.isInteger(storedFade.value) &&
    storedFade.value >= 0 &&
    storedFade.value <= 12
      ? storedFade.value
      : 0,
  set: (seconds) => {
    storedFade.value = seconds
  },
})
const normalizeVolume = useLocalStorage('downtify-normalize-volume', false)
// Now playing's "Up next" column on wide screens; hidden, the lyrics (or
// the artwork) get the whole width (issue #679).
const showUpNext = useLocalStorage('downtify-now-playing-up-next', true)
// Show a song's music video in Now playing when it has one (issue #680).
// Follows the account like showLyrics (model/account.js).
const playVideos = useLocalStorage('downtify-play-videos', true)
const storedMiniPlayerLayout = useLocalStorage(
  'downtify-mini-player-layout',
  null,
  {
    serializer: StorageSerializers.object,
  }
)

function validMiniPlayerLayout(value) {
  return (
    Array.isArray(value) &&
    value.length === 3 &&
    value.every((part) => Number.isFinite(part) && part >= 0 && part <= 1) &&
    Math.abs(value.reduce((sum, part) => sum + part, 0) - 1) < 1e-6
  )
}

const miniPlayerLayout = computed({
  get: () =>
    validMiniPlayerLayout(storedMiniPlayerLayout.value)
      ? storedMiniPlayerLayout.value
      : null,
  set: (value) => {
    storedMiniPlayerLayout.value = value
  },
})
const storedNormalizationLevel = useLocalStorage(
  'downtify-normalization-level',
  'normal'
)
const levels = ['normal', 'louder', 'maximum']
const normalizationLevel = computed({
  get: () =>
    levels.includes(storedNormalizationLevel.value)
      ? storedNormalizationLevel.value
      : 'normal',
  set: (value) => {
    storedNormalizationLevel.value = levels.includes(value) ? value : 'normal'
  },
})

export function usePlayerPrefs() {
  return {
    showLyrics,
    crossfade,
    normalizeVolume,
    normalizationLevel,
    miniPlayerLayout,
    showUpNext,
    playVideos,
  }
}
