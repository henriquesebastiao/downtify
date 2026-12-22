// Which song the "Choose music video" dialog is open for (one at a time,
// for the whole app - see ChooseMusicVideoDialog in AppShell). A track
// row, a video tile's song or a check-list row: `{file, title, artist}`.
// `onSaved(file)` lets whoever opened it hear that the song got a video.
import { ref } from 'vue'

const track = ref(null)
let onSaved = null

function open(next, options = {}) {
  track.value = next
  onSaved = options.onSaved || null
}

function close() {
  track.value = null
  onSaved = null
}

/** The dialog saved a video for `file`. */
function saved(file) {
  onSaved?.(file)
}

export function useChooseMusicVideo() {
  return { track, open, close, saved }
}
