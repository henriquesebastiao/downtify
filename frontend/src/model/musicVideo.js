// Which library song has a music video (GET /api/music-video). A video
// found is remembered for the session; "none yet" only for a little
// while, since a song's video arrives after the song itself (the server
// fetches videos one at a time, after the downloads).
import { getCurrentScope, onScopeDispose, ref, watch } from 'vue'
import API from '/src/model/api'

/** How long (ms) a "no video" answer is trusted before asking again. */
export const MISS_TTL_MS = 30000

const known = new Map()

/** The stream URL of *file*'s video, or '' when it has none (yet). */
export async function musicVideoURL(file, now = Date.now()) {
  if (!file) return ''
  const cached = known.get(file)
  if (cached && (cached.url || now - cached.at < MISS_TTL_MS)) return cached.url
  let url = ''
  let kind = ''
  let crop = null
  let others = []
  try {
    const data = (await API.getMusicVideo(file)).data || {}
    url = data.url || ''
    kind = data.kind || ''
    crop = data.crop || null
    others = Array.isArray(data.others) ? data.others : []
  } catch {
    url = ''
  }
  known.set(file, { url, kind, crop, others, at: now })
  return url
}

/** *file*'s other videos (`{video, kind, label, url, crop}`: the live one
 * its official video is saved next to, more added by hand), [] when it
 * has none. Only known once musicVideoURL found the video. */
export function musicVideoOthers(file) {
  return known.get(file)?.others || []
}

/** What *file*'s first video is (`video`, `live`, `lyric`; '' before a
 * check said). Only known once musicVideoURL found the video. */
export function musicVideoKind(file) {
  return known.get(file)?.kind || ''
}

/** *file*'s other video *key* names: its library path (`video`), or a
 * kind for its first of that kind. */
function otherOf(file, key) {
  if (!key) return null
  const others = musicVideoOthers(file)
  return (
    others.find((other) => other.video === key) ||
    others.find((other) => other.kind === key) ||
    null
  )
}

/** The picture box of *file*'s video (with *key*, of that other video:
 * otherOf) when black bars are burnt into it (`{width, height, x, y,
 * video_width, video_height}`), else null. Only known once
 * musicVideoURL found the video. */
export function musicVideoCrop(file, key = '') {
  if (!key) return known.get(file)?.crop || null
  return otherOf(file, key)?.crop || null
}

/** The URL to play for *file*: its other video *key* names when it has
 * it, else *url* (the one it plays first). */
function chosenURL(file, url, key) {
  if (!url || !key) return url
  return otherOf(file, key)?.url || url
}

/** Forget what was learnt (a video may have arrived since); only
 * *file*'s answer when one is named. */
export function forgetMusicVideos(file) {
  if (file) known.delete(file)
  else known.clear()
}

/**
 * The video URL of the playing track, while `enabled()` says videos are
 * wanted; '' otherwise (streams and podcasts have none). While the track
 * has none it asks again every MISS_TTL_MS, so a video that arrives
 * while the song plays still shows up. `other()` names the song's other
 * video to play instead (its library path, or a kind: `live`), '' for
 * the one it plays first.
 */
export function useMusicVideo(track, enabled, other = () => '') {
  const url = ref('')
  let timer = null
  let lookup = 0

  function stop() {
    if (timer) clearTimeout(timer)
    timer = null
  }

  async function check(file) {
    stop()
    const mine = ++lookup
    const found = await musicVideoURL(file)
    if (mine !== lookup || track.value?.file !== file || !enabled()) return
    url.value = chosenURL(file, found, other())
    if (!found) timer = setTimeout(() => check(file), MISS_TTL_MS + 50)
  }

  watch(
    () => [
      track.value?.file,
      track.value?.stream,
      track.value?.isPodcast,
      enabled(),
      other(),
    ],
    ([file, stream, podcast, on]) => {
      stop()
      lookup += 1
      url.value = ''
      if (!on || !file || stream || podcast) return
      check(file)
    },
    { immediate: true }
  )
  if (getCurrentScope()) onScopeDispose(stop)
  return url
}
