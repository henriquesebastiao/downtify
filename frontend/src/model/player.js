// The built-in player: an active <audio> element shared by the mini player and
// the Now playing view, with its queue, shuffle/repeat, sleep timer and
// OS media controls (Media Session).
import { ref, computed, watch } from 'vue'
import { libraryOnly } from '/src/model/musicPolicy'

import { normalizeTrack } from '/src/lib/library'
import { unlockAudio as unlockElement } from '/src/lib/audioUnlock'
import { usePlayerPrefs } from '/src/model/playerPrefs'
import { dbToGain } from '/src/lib/equalizer'
import {
  attachEqualizer,
  fadeInput,
  resumeEqualizer,
} from '/src/model/equalizer'
import { resolveTrackUrl, warmServerCache } from '/src/model/streamResolve'
import {
  normalizationEnabled,
  normalizationGain,
  normalizationLevel,
  knownTrackNormalization,
  getTrackNormalization,
  prefetchTrackNormalization,
  applyTrackNormalization,
} from '/src/model/normalization'

const VOLUME_KEY = 'downtify-player-volume'
const RATE_KEY = 'downtify-player-rate'
const SESSION_KEY = 'downtify-player-session'
// Queues past this size aren't persisted across reloads (localStorage
// quota); the player still works, it just starts empty next time.
const MAX_PERSISTED_TRACKS = 2000

// Matches the `sm` breakpoint the mobile-only volume-UI hiding uses.
// Phones control the actual output level with their hardware volume
// buttons, which scale whatever this element outputs — so the element
// itself is kept at full volume there instead of applying the
// desktop-saved level on top of the hardware one.
const MOBILE_VOLUME_BREAKPOINT_PX = 640

function isMobileViewport() {
  return (
    typeof window !== 'undefined' &&
    window.innerWidth < MOBILE_VOLUME_BREAKPOINT_PX
  )
}

function storage() {
  try {
    return typeof localStorage !== 'undefined' ? localStorage : null
  } catch {
    return null
  }
}

const playlist = ref([])
const currentIndex = ref(-1)
const isPlaying = ref(false)
// A play() the browser refused (autoplay policy: no user gesture yet).
const playBlocked = ref(false)
// A silent sound is playing to unlock the audio (`unlockAudio`): the
// element's events say nothing about the player then.
let unlocking = false
const isBuffering = ref(false)
const currentTime = ref(0)
const duration = ref(0)
const volume = ref(
  isMobileViewport() ? 1 : parseFloat(storage()?.getItem(VOLUME_KEY) || '0.85')
)
const isMuted = ref(false)
// Podcast episodes only, for now — music always plays at 1x. Per device,
// like volume, so a listener doesn't have to reset it every episode.
const playbackRate = ref(parseFloat(storage()?.getItem(RATE_KEY) || '1'))
const repeatMode = ref('off') // 'off' | 'all' | 'one'
const shuffle = ref(false)
// Where the queue came from: { type: 'album'|'playlist'|'artist'|
// 'library'|'search', title, route } — shown as "Playing from".
const context = ref(null)
// Sleep timer: epoch ms to stop at, or 'track' to stop after this one.
const sleepAt = ref(null)
const playError = ref('')
// The unstored stream track being resolved right now (a tap, or the
// queue advancing into it) - rows spin on it. Prefetches don't land
// here: they resolve silently one track ahead.
const resolving = ref(null)

// shuffleOrder is a plain array; this makes `upcoming` notice changes.
const shuffleVersion = ref(0)

const { crossfade } = usePlayerPrefs()
let audio = null
let spare = null
let overlap = null
let fadeAttempted = false
let requestedFadeProfile = null
let shuffleOrder = []
let shufflePos = 0
let sleepTimer = null
let restoreTime = 0
let playbackAttempt = 0
// Synchronized playback (model/sync.js): a speed that stands in for the
// user's own while the tab is in a group, and the follower mode, in which
// the tab never moves to the next song by itself (the leader does).
let rateOverride = null
let following = false
let soleOutput = false
// What another device plays, shown here without audio (`setRemoteView`).
const remote = ref(null)
// The group's play/pause as a sounding follower shows it (`setPlayingView`),
// or `null`: the audio's own state.
const playingView = ref(null)
// A follower hands what the user does to the group (model/sync.js): it
// answers `true` when it took the gesture over (sent to the leader, or the
// tab became the leader), so the player does nothing more. Without a
// delegate - out of a group, or on the leader - every gesture runs here.
let followerDelegate = null

/**
 * Whether the delegate took a gesture of the user. `run` does the gesture
 * here: a gesture that starts something else (a new song, a new queue)
 * hands it over to run once this tab leads.
 */
function delegated(action, extra, run) {
  return followerDelegate
    ? followerDelegate(action, extra, run) === true
    : false
}

/** The speed the audio element runs at: the group's, else the user's. */
function effectiveRate() {
  return rateOverride ?? playbackRate.value
}

function ensureAudio() {
  if (audio) return audio
  audio = createDeck()
  attachEqualizer(audio)
  return audio
}

function createDeck() {
  const deck = new Audio()
  // Buffer aggressively: a stream starts while it is still arriving, and
  // the next one is already resolved one track ahead (see prefetchNext).
  // iOS loads only the metadata before the first play either way. With 'auto'
  // it won't load the song for a jump made until then (to the restored
  // position), so that jump never ends and blocks every later one.
  deck.preload = isIOS() ? 'metadata' : 'auto'
  deck.volume = volume.value
  deck.muted = isMuted.value
  deck.playbackRate = effectiveRate()
  deck.addEventListener('timeupdate', () => {
    if (deck !== audio || unlocking) return
    currentTime.value = deck.currentTime
    if (
      !duration.value &&
      Number.isFinite(deck.duration) &&
      deck.duration > 0
    ) {
      duration.value = deck.duration
    }
    if (waitingForSystemSeek && hasSeekablePlayback(deck)) updateSystemSeek()
    maybeCrossfade()
  })
  deck.addEventListener('progress', () => {
    if (deck !== audio || unlocking) return
    // The current track finished loading: warm the next one now, so a
    // skip starts instantly instead of waiting on the network.
    if (fullyBuffered()) maybePrefetch()
  })
  deck.addEventListener('loadedmetadata', () => {
    if (deck !== audio || unlocking) return
    duration.value = isFinite(deck.duration) ? deck.duration : 0
    if (restoreTime) {
      deck.currentTime = Math.min(restoreTime, duration.value || 0)
      restoreTime = 0
    }
  })
  deck.addEventListener('durationchange', () => {
    if (deck !== audio || unlocking) return
    duration.value = isFinite(deck.duration) ? deck.duration : 0
  })
  deck.addEventListener('seeked', () => {
    if (deck !== audio || unlocking) return
    currentTime.value = deck.currentTime
    updateMediaState()
  })
  deck.addEventListener('ended', () => {
    if (overlap?.timer && spare === deck) finishOverlap()
    if (deck !== audio || unlocking) return
    onEnded()
  })
  deck.addEventListener('play', () => {
    if (deck !== audio || unlocking) return
    isPlaying.value = true
  })
  deck.addEventListener('pause', () => {
    if (deck !== audio || unlocking) return
    finishOverlap()
    isPlaying.value = false
  })
  deck.addEventListener('waiting', () => {
    if (deck !== audio || unlocking) return
    isBuffering.value = true
  })
  deck.addEventListener('playing', () => {
    if (deck !== audio || unlocking) return
    playBlocked.value = false
    isBuffering.value = false
    playError.value = ''
  })
  deck.addEventListener('error', () => {
    if (deck !== audio || unlocking) return
    isBuffering.value = false
    playError.value = 'unplayable'
  })
  return deck
}

function resetGain(node, value) {
  const now = node.context.currentTime
  node.gain.cancelScheduledValues(now)
  node.gain.setValueAtTime(value, now)
}

function finishOverlap() {
  if (!overlap) return
  const { incoming, outgoing, timer } = overlap
  overlap = null
  clearTimeout(timer)
  spare.pause()
  spare.removeAttribute('src')
  spare.load()
  spare.muted = true
  resetGain(incoming, 1)
  resetGain(outgoing, 1)
  updateMediaState()
}

function canOverlap() {
  return (
    crossfade.value > 0 &&
    !following &&
    (rateOverride === null || soleOutput) &&
    !remote.value &&
    !audio.paused &&
    !audio.seeking &&
    effectiveRate() === 1 &&
    repeatMode.value !== 'one' &&
    sleepAt.value !== 'track'
  )
}

function librarySong(track) {
  return track?.file && track.url && !track.stream && !track.podcastEpisodeId
}

async function maybeCrossfade() {
  if (overlap || fadeAttempted || !canOverlap()) return
  const left = audio.duration - audio.currentTime
  if (
    !Number.isFinite(left) ||
    left <= 0 ||
    left > crossfade.value ||
    audio.duration <= 2 * crossfade.value
  )
    return
  const current = playlist.value[currentIndex.value]
  const track = playlist.value[nextIndex()]
  if (
    !librarySong(current) ||
    !librarySong(track) ||
    current.file === track.file
  )
    return
  const profile = knownTrackNormalization(track)
  if (profile === undefined) {
    // Play next can change the queue after the last buffer progress event.
    // Retry on a later tick without flooding a failing loudness endpoint.
    if (requestedFadeProfile !== track) {
      requestedFadeProfile = track
      prefetchTrackNormalization(track)
    }
    return
  }
  const outgoing = fadeInput(audio)
  if (!outgoing) return
  fadeAttempted = true
  spare ??= createDeck()
  const incoming = fadeInput(spare)
  if (!incoming) return
  const transition = { incoming, outgoing, timer: null }
  overlap = transition
  resetGain(incoming, 0)
  spare.src = track.url
  spare.muted = isMuted.value
  spare.playbackRate = 1
  try {
    await spare.play()
  } catch {
    if (overlap === transition) finishOverlap()
    return
  }
  // The queue or transport may have changed while the next file loaded.
  if (overlap !== transition) return
  const index = nextIndex()
  const seconds = audio.duration - audio.currentTime
  if (
    !canOverlap() ||
    playlist.value[index] !== track ||
    playlist.value[currentIndex.value] !== current ||
    spare.paused ||
    !(seconds > 0 && seconds <= crossfade.value && spare.duration > 2 * seconds)
  ) {
    finishOverlap()
    return
  }

  const oldGain = normalizationGain.value
  ;[audio, spare] = [spare, audio]
  selectTrack(index)
  fadeAttempted = false
  duration.value = audio.duration
  currentTime.value = audio.currentTime
  isBuffering.value = false
  applyTrackNormalization(profile)
  attachEqualizer(audio)
  // The shared output switches to the new song's normalization. Compensate
  // on the old input so its level stays continuous throughout the fade.
  const scale = normalizationEnabled.value
    ? dbToGain(oldGain - normalizationGain.value)
    : 1
  resetGain(outgoing, scale)
  const now = incoming.context.currentTime
  resetGain(incoming, 0)
  for (let i = 1; i <= 32; i++) {
    const angle = ((i / 32) * Math.PI) / 2
    const at = now + (seconds * i) / 32
    outgoing.gain.linearRampToValueAtTime(scale * Math.cos(angle), at)
    incoming.gain.linearRampToValueAtTime(Math.sin(angle), at)
  }
  transition.timer = setTimeout(finishOverlap, seconds * 1000 + 100)
  maybePrefetch()
}

// A new normalization setting invalidates the outgoing gain correction.
watch([normalizationEnabled, normalizationLevel], finishOverlap)

watch(crossfade, (seconds) => {
  finishOverlap()
  fadeAttempted = false
  if (seconds && audio && globalThis.navigator?.userActivation?.isActive) {
    prepareAudioSession()
    resumeEqualizer(true)
  }
})

function toTrack(item) {
  return typeof item === 'string' ? normalizeTrack(item) : item
}

// ── Shuffle order ────────────────────────────────────────────────────
function buildShuffleOrder() {
  const indices = playlist.value.map((_, i) => i)
  for (let i = indices.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1))
    ;[indices[i], indices[j]] = [indices[j], indices[i]]
  }
  // The playing track stays first so shuffling never skips it.
  const current = currentIndex.value
  if (current >= 0) {
    indices.splice(indices.indexOf(current), 1)
    indices.unshift(current)
  }
  shuffleOrder = indices
  shufflePos = 0
  shuffleVersion.value += 1
}

function trackIdentity(track) {
  return track?.file || track?.url || ''
}

function sameTrackOrder(a, b) {
  if (a.length !== b.length) return false
  // A streamed track has no file: its (fresh, expiring) URL identifies
  // it instead, so re-selecting the playing stream never restarts it by
  // accident - and a new stream never compares equal to the old one.
  return a.every((track, i) => trackIdentity(track) === trackIdentity(b[i]))
}

// ── Queue ────────────────────────────────────────────────────────────
function setPlaylist(files, options = {}) {
  const incoming = (files || []).map(toTrack)
  const tracks = incoming.filter((track) => !libraryOnly.value || !track.stream)
  if (libraryOnly.value && typeof options.startIndex === 'number') {
    const startIndex = tracks.indexOf(incoming[options.startIndex])
    if (startIndex < 0) return
    options = { ...options, startIndex }
  }
  if (options.context !== undefined) context.value = options.context
  if (
    typeof options.startIndex !== 'number' &&
    sameTrackOrder(tracks, playlist.value)
  ) {
    // Re-selecting the queue that's already loaded must not interrupt
    // what's currently playing.
    return
  }
  playlist.value = tracks
  if (typeof options.startIndex === 'number') {
    if (shuffle.value) {
      currentIndex.value = options.startIndex
      buildShuffleOrder()
    }
    playAt(options.startIndex)
    return
  }
  // Any other queue replacement drops whatever was playing/queued
  // before — a stale currentIndex would otherwise point at an unrelated
  // track in the new list that just happens to share the same position.
  currentIndex.value = -1
  pause()
  if (audio) {
    audio.removeAttribute('src')
  }
  currentTime.value = 0
  duration.value = 0
  if (shuffle.value) buildShuffleOrder()
  if (options.autoplay && tracks.length > 0) {
    playAt(shuffle.value ? shuffleOrder[0] : 0)
  }
}

/**
 * Load a queue and play it from `index`, `at` seconds into that song:
 * "Continue here" picking up what another device was playing.
 */
function resumeQueue(files, { index = 0, at = 0, context: ctx = null } = {}) {
  setPlaylist(files, { startIndex: index, context: ctx })
  if (currentIndex.value < 0) return
  restoreTime = Math.max(0, Number(at) || 0)
  currentTime.value = restoreTime
}

/**
 * Replace the queue under the song that is playing, without touching the
 * audio: `index` is where that song sits in `files`. Nothing happens when
 * it isn't there.
 */
function adoptQueue(files, index) {
  const tracks = (files || []).map(toTrack)
  if (!tracks[index]) return
  playlist.value = tracks
  currentIndex.value = index
  prefetchedFor = -1
  if (shuffle.value) buildShuffleOrder()
}

/** Play a list, optionally shuffled, starting from the first track. */
function playList(files, { context: ctx = null, shuffled = false } = {}) {
  const tracks = (files || [])
    .map(toTrack)
    .filter((track) => !libraryOnly.value || !track.stream)
  if (!tracks.length) return
  shuffle.value = shuffled
  playlist.value = tracks
  context.value = ctx
  currentIndex.value = -1
  if (shuffled) {
    buildShuffleOrder()
    playAt(shuffleOrder[0])
  } else {
    playAt(0)
  }
}

function insertTracks(files, position) {
  const tracks = (files || [])
    .map(toTrack)
    .filter((track) => !libraryOnly.value || !track.stream)
  if (!tracks.length) return
  if (!playlist.value.length) {
    setPlaylist(tracks, { autoplay: true, context: null })
    return
  }
  const list = playlist.value.slice()
  list.splice(position, 0, ...tracks)
  playlist.value = list
  // New rows may hold the next stream: let the loaded trigger below
  // reconsider what "one ahead" is.
  prefetchedFor = -1
  if (currentIndex.value >= position) currentIndex.value += tracks.length
  if (shuffle.value) {
    // Keep the shuffled path, slotting the new tracks in right after
    // the current one when asked to play them next.
    shuffleOrder = shuffleOrder.map((i) =>
      i >= position ? i + tracks.length : i
    )
    const added = tracks.map((_, k) => position + k)
    const at =
      position === currentIndex.value + 1 ? shufflePos + 1 : shuffleOrder.length
    shuffleOrder.splice(at, 0, ...added)
    shuffleVersion.value += 1
  }
}

/** Add to the end of the queue. */
function enqueue(files) {
  insertTracks(files, playlist.value.length)
}

/** Add right after the current track. */
function playNext(files) {
  insertTracks(files, currentIndex.value + 1)
}

function moveTrack(from, to) {
  const list = playlist.value.slice()
  if (from === to || from < 0 || to < 0) return
  if (from >= list.length || to >= list.length) return
  const [track] = list.splice(from, 1)
  list.splice(to, 0, track)
  playlist.value = list
  const current = currentIndex.value
  if (current === from) currentIndex.value = to
  else if (from < current && to >= current) currentIndex.value = current - 1
  else if (from > current && to <= current) currentIndex.value = current + 1
  if (shuffle.value) buildShuffleOrder()
}

function removeAt(index) {
  if (index < 0 || index >= playlist.value.length) return
  const list = playlist.value.slice()
  list.splice(index, 1)
  prefetchedFor = -1
  const wasCurrent = index === currentIndex.value
  playlist.value = list
  if (index < currentIndex.value) currentIndex.value -= 1
  if (shuffle.value) {
    if (shuffleOrder.length === list.length + 1) {
      // Keep the shuffled path: drop the track, shift the indices above it.
      const pos = shuffleOrder.indexOf(index)
      shuffleOrder.splice(pos, 1)
      if (pos < shufflePos) shufflePos -= 1
      shuffleOrder = shuffleOrder.map((i) => (i > index ? i - 1 : i))
      shuffleVersion.value += 1
    } else {
      buildShuffleOrder()
    }
  }
  if (wasCurrent) {
    if (!list.length) {
      stop()
    } else if (shuffle.value) {
      // The removed track's slot now holds the next shuffled one.
      playAt(shuffleOrder[shufflePos] ?? shuffleOrder[0])
    } else {
      playAt(Math.min(index, list.length - 1))
    }
  }
}

/** Drop everything after the current track. */
function clearUpcoming() {
  if (currentIndex.value < 0) {
    stop()
    return
  }
  playlist.value = [playlist.value[currentIndex.value]]
  currentIndex.value = 0
  if (shuffle.value) buildShuffleOrder()
}

/** Remove files that no longer exist (deleted from the library). */
function forgetFiles(files) {
  const gone = new Set(files)
  for (let i = playlist.value.length - 1; i >= 0; i--) {
    if (gone.has(playlist.value[i].file)) removeAt(i)
  }
}

/** Refresh queued track details (e.g. tags) from the library. */
function refreshTracks(byFile) {
  let changed = false
  const list = playlist.value.map((track) => {
    const fresh = byFile.get(track.file)
    if (fresh && fresh !== track) {
      changed = true
      return fresh
    }
    return track
  })
  if (changed) playlist.value = list
}

function stop() {
  pause()
  if (audio) audio.removeAttribute('src')
  playlist.value = []
  currentIndex.value = -1
  currentTime.value = 0
  restoreTime = 0
  duration.value = 0
  context.value = null
}

// ── Transport ────────────────────────────────────────────────────────
function playAt(index) {
  if (libraryOnly.value && playlist.value[index]?.stream) return
  if (index < 0 || index >= playlist.value.length) return
  finishOverlap()
  fadeAttempted = false
  const a = ensureAudio()
  selectTrack(index)
  if (needsStreamUrl(playlist.value[index])) {
    void playUnresolved(index)
    return
  }
  startAudio(a, index)
}

function selectTrack(index) {
  currentIndex.value = index
  prefetchedFor = -1
  requestedFadeProfile = null
  if (shuffle.value) {
    if (shuffleOrder.length !== playlist.value.length) buildShuffleOrder()
    const pos = shuffleOrder.indexOf(index)
    if (pos >= 0) shufflePos = pos
    shuffleVersion.value += 1
  }
  playError.value = ''
}

// Unresolved stream failures in a row before giving up on the queue
// (reset by any success) - a run of unresolvable tracks skips itself
// instead of stalling the player forever.
const MAX_RESOLVE_FAILURES = 3
let resolveFailures = 0

/** A streamed track whose fresh URL isn't known yet. */
function needsStreamUrl(track) {
  return !!track?.stream && !track.url
}

function startAudio(a, index) {
  if (libraryOnly.value && playlist.value[index]?.stream) return
  // The same tap may still be unlocking audio. Accept this song's
  // metadata immediately, even when it comes from the browser cache.
  unlocking = false
  a.muted = isMuted.value
  duration.value = 0
  a.src = playlist.value[index].url
  a.currentTime = 0
  // A track change doesn't reliably keep the rate in every browser — a
  // podcast episode played at 1.5x shouldn't drop back to 1x on next.
  a.playbackRate = effectiveRate()
  currentTime.value = 0
  startPlayback(a)
  // One track ahead: the next stream resolves while this one plays, so
  // advancing into it (or the track ending) never waits on the network.
  maybePrefetch()
}

// The next track is warmed once per current track: at its start, and
// again the moment it has fully loaded (whichever finds work first).
let prefetchedFor = -1

function maybePrefetch() {
  if (currentIndex.value < 0 || prefetchedFor === currentIndex.value) return
  prefetchedFor = currentIndex.value
  prefetchTrackNormalization(playlist.value[nextIndex()])
  prefetchNext()
}

/** True once the audio element holds the whole current track. */
function fullyBuffered() {
  const total = duration.value
  if (!(total > 0) || !audio) return false
  try {
    const buffered = audio.buffered
    for (let i = 0; i < buffered.length; i++) {
      if (buffered.end(i) >= total - 1) return true
    }
  } catch {
    return false
  }
  return false
}

/** Resolve an unstored stream track, then play it - or skip past it. */
async function playUnresolved(index) {
  const track = playlist.value[index]
  ensureAudio()
  resolving.value = track
  isBuffering.value = true
  playError.value = ''
  currentTime.value = 0
  duration.value = 0
  let url = ''
  try {
    ;({ url } = await resolveTrackUrl(track))
  } catch {
    url = ''
  } finally {
    if (resolving.value === track) resolving.value = null
  }
  // The queue moved on (or the track left it) while resolving.
  if (playlist.value[index] !== track || currentIndex.value !== index) return
  if (!url) {
    resolveFailures += 1
    if (resolveFailures >= MAX_RESOLVE_FAILURES) {
      resolveFailures = 0
      playError.value = 'unplayable'
      isBuffering.value = false
      pause()
      return
    }
    next()
    return
  }
  resolveFailures = 0
  playlist.value[index] = { ...track, url }
  startAudio(ensureAudio(), index)
}

/** Resolve the next unstored track while this one plays, one ahead. */
function prefetchNext() {
  if (libraryOnly.value) return
  const upcoming = nextIndex()
  if (upcoming < 0) return
  const track = playlist.value[upcoming]
  if (!needsStreamUrl(track)) return
  const list = playlist.value
  resolveTrackUrl(track).then(
    ({ url, videoId }) => {
      // Another queue took its place meanwhile: leave it alone.
      if (playlist.value === list && playlist.value[upcoming] === track) {
        playlist.value[upcoming] = { ...track, url }
      }
      // Warm the server download too, so the file (not just its URL)
      // already waits when the turn comes.
      warmServerCache(videoId)
    },
    () => {
      // Silent: advancing into it resolves again, with an error then.
    }
  )
}

/** `play()`, noting a refusal for lack of a user gesture in `playBlocked`. */
function tryPlay(a) {
  const result = a.play()
  result?.catch?.((error) => {
    if (error?.name === 'NotAllowedError') playBlocked.value = true
  })
}

// WebKit grants playback per element. Start the spare during the same
// gesture as the first song, before a later timeupdate needs it.
function prepareAudioSession() {
  const session = globalThis.navigator?.audioSession
  if (!session) return
  try {
    if (session.type !== 'playback') session.type = 'playback'
  } catch {
    // Older WebKit versions expose a read-only audio session.
  }
  if (!crossfade.value || spare || !navigator.userActivation?.isActive) return
  const deck = createDeck()
  // An idle deck stays muted: WebKit keeps offering an unloaded element as
  // the song on the lock screen, except when it is muted.
  deck.muted = true
  spare = deck
  // Even a silent file can take over the lock screen if played unmuted.
  unlockElement(deck, {
    end(allowed) {
      if (!allowed && spare === deck && !deck.src) spare = null
    },
  })
}

function startPlayback(a) {
  if (libraryOnly.value && playlist.value[currentIndex.value]?.stream) return
  prepareAudioSession()
  const attempt = ++playbackAttempt
  const track = playlist.value[currentIndex.value]
  const known = knownTrackNormalization(track)
  if (known === undefined) {
    // Normalized but not measured yet: hold the start until the server
    // answers (the request gives up quickly), so no moment of the song
    // plays at the wrong level.
    const identity = trackIdentity(track)
    const url = a.src
    a.pause()
    applyTrackNormalization(null)
    // Build/resume during the user gesture, before awaiting the measurement.
    resumeEqualizer(crossfade.value > 0)
    isBuffering.value = true
    void getTrackNormalization(track).then((profile) => {
      if (
        attempt !== playbackAttempt ||
        a.src !== url ||
        trackIdentity(playlist.value[currentIndex.value]) !== identity
      )
        return
      applyTrackNormalization(profile)
      isBuffering.value = false
      startDeck(a, attempt)
    })
    return
  }
  applyTrackNormalization(known)
  startDeck(a, attempt)
}

// The lock screen can only seek what started last on iOS. After an
// interruption let the equalizer wake up before the song that plays
// through it, but don't wait forever: it may not be allowed to yet.
const EQUALIZER_WAKE_MS = 500

function startDeck(a, attempt) {
  const waking = resumeEqualizer(crossfade.value > 0)
  if (!waking || !isIOS()) return tryPlay(a)
  const timeout = new Promise((done) => setTimeout(done, EQUALIZER_WAKE_MS))
  void Promise.race([waking, timeout]).then(() => {
    if (attempt === playbackAttempt) tryPlay(a)
  })
}

function play() {
  if (libraryOnly.value && playlist.value[currentIndex.value]?.stream) return
  if (playlist.value.length === 0) return
  const a = ensureAudio()
  if (currentIndex.value < 0) {
    playAt(shuffle.value && shuffleOrder.length ? shuffleOrder[0] : 0)
    return
  }
  if (!a.src) {
    // Paused mid-resolve (or before it started): go through playAt so an
    // unstored track resolves instead of loading an empty src.
    if (needsStreamUrl(playlist.value[currentIndex.value])) {
      playAt(currentIndex.value)
      return
    }
    a.src = playlist.value[currentIndex.value].url
  }
  startPlayback(a)
}

function pause() {
  finishOverlap()
  playbackAttempt += 1
  isBuffering.value = false
  if (audio) audio.pause()
}

function toggle() {
  if (isPlaying.value) pause()
  else play()
}

function seek(seconds) {
  finishOverlap()
  fadeAttempted = false
  const a = ensureAudio()
  const max = duration.value || 0
  const clamped = Math.max(0, Math.min(max, seconds))
  a.currentTime = clamped
  currentTime.value = clamped
}

function seekRatio(ratio) {
  if (!duration.value) return
  seek(duration.value * Math.max(0, Math.min(1, ratio)))
}

function seekBy(delta) {
  seek(currentTime.value + delta)
}

function setVolume(v) {
  const clamped = Math.max(0, Math.min(1, v))
  volume.value = clamped
  if (audio) audio.volume = clamped
  if (spare) spare.volume = clamped
  try {
    storage()?.setItem(VOLUME_KEY, String(clamped))
  } catch {
    // ignore
  }
  if (clamped > 0 && isMuted.value) {
    isMuted.value = false
    if (audio) audio.muted = false
    if (overlap) spare.muted = false
  }
}

function toggleMute() {
  isMuted.value = !isMuted.value
  if (audio) audio.muted = isMuted.value
  if (overlap) spare.muted = isMuted.value
}

function setPlaybackRate(rate) {
  finishOverlap()
  const clamped = Math.max(0.5, Math.min(3, rate))
  playbackRate.value = clamped
  if (audio) audio.playbackRate = effectiveRate()
  try {
    storage()?.setItem(RATE_KEY, String(clamped))
  } catch {
    // ignore
  }
}

function nextIndex() {
  if (playlist.value.length === 0) return -1
  if (shuffle.value) {
    if (shuffleOrder.length !== playlist.value.length) buildShuffleOrder()
    const nextPos = shufflePos + 1
    if (nextPos >= shuffleOrder.length) {
      return repeatMode.value === 'all' ? shuffleOrder[0] : -1
    }
    return shuffleOrder[nextPos]
  }
  const i = currentIndex.value + 1
  if (i >= playlist.value.length) {
    return repeatMode.value === 'all' ? 0 : -1
  }
  return i
}

function prevIndex() {
  if (playlist.value.length === 0) return -1
  if (shuffle.value) {
    if (shuffleOrder.length !== playlist.value.length) buildShuffleOrder()
    const prevPos = (shufflePos - 1 + shuffleOrder.length) % shuffleOrder.length
    return shuffleOrder[prevPos]
  }
  const i = currentIndex.value - 1
  if (i < 0) {
    return repeatMode.value === 'all' ? playlist.value.length - 1 : 0
  }
  return i
}

function next() {
  const i = nextIndex()
  if (i < 0) {
    pause()
    return
  }
  playAt(i)
}

function prev() {
  const a = ensureAudio()
  if (a.currentTime > 3) {
    seek(0)
    return
  }
  const i = prevIndex()
  if (i < 0) return
  playAt(i)
}

function onEnded() {
  if (following) return
  if (sleepAt.value === 'track') {
    setSleepTimer(null)
    pause()
    return
  }
  if (repeatMode.value === 'one') {
    seek(0)
    if (audio) startPlayback(audio)
    return
  }
  next()
}

function setRepeat(mode) {
  if (['off', 'all', 'one'].includes(mode)) repeatMode.value = mode
}

function cycleRepeat() {
  const order = ['off', 'all', 'one']
  const i = order.indexOf(repeatMode.value)
  setRepeat(order[(i + 1) % order.length])
}

function setShuffle(v) {
  shuffle.value = !!v
  if (shuffle.value) buildShuffleOrder()
}

function toggleShuffle() {
  setShuffle(!shuffle.value)
}

// ── Sleep timer ──────────────────────────────────────────────────────
/** `minutes` (number), `'track'` (end of this track) or null (off). */
function setSleepTimer(minutes) {
  if (sleepTimer) {
    clearTimeout(sleepTimer)
    sleepTimer = null
  }
  if (minutes === 'track') {
    sleepAt.value = 'track'
    return
  }
  if (!minutes) {
    sleepAt.value = null
    return
  }
  sleepAt.value = Date.now() + minutes * 60 * 1000
  sleepTimer = setTimeout(
    () => {
      pause()
      sleepAt.value = null
      sleepTimer = null
    },
    minutes * 60 * 1000
  )
}

// ── Synchronized playback hooks ──────────────────────────────────────
/** The audio element, for the group's clock-accurate position. */
function getAudio() {
  return ensureAudio()
}

/**
 * Run the audio at `rate` without touching the user's speed preference
 * (`null` hands it back). The pitch is kept.
 */
function setRateOverride(rate) {
  if (rate !== null) finishOverlap()
  rateOverride = Number.isFinite(rate) ? rate : null
  if (!audio) return
  if (rateOverride !== null) audio.preservesPitch = true
  audio.playbackRate = effectiveRate()
}

/**
 * Show another device's playback as this tab's own without loading any
 * audio ("remote view", for a group member that doesn't sound here):
 * `{ track, position, playing }` feeds `currentTrack`, `currentTime`,
 * `duration` and `isPlaying` as the interface and the media session read
 * them; `null` ends it. The audio element isn't touched.
 */
function setRemoteView(view) {
  remote.value = view && view.track ? { ...view } : null
}

/**
 * What the play button shows while this tab follows a group that it sounds
 * for: the group's state (`true` / `false`), so it turns at the click instead
 * of when the audio catches up; `null` hands it back to the audio.
 */
function setPlayingView(playing) {
  playingView.value = typeof playing === 'boolean' ? playing : null
}

/**
 * The first touch of the page: let the audio element play later without
 * another one (`lib/audioUnlock`). Nothing audible, no change of state.
 */
function unlockAudio() {
  unlockElement(ensureAudio(), {
    begin: () => {
      unlocking = true
    },
    end: () => setTimeout(() => (unlocking = false), 100),
  })
}

/** Stop and unload the audio element, so a silent member downloads nothing. */
function releaseAudio() {
  finishOverlap()
  playbackAttempt += 1
  isBuffering.value = false
  if (!audio) return
  audio.pause()
  audio.removeAttribute('src')
  audio.load?.()
}

function setSoleOutput(on) {
  soleOutput = !!on
  if (!soleOutput && rateOverride !== null) finishOverlap()
}

/** In follower mode the tab waits for the leader instead of advancing. */
function setFollowing(on) {
  if (on) finishOverlap()
  following = !!on
}

/**
 * Who handles the user's gestures while this tab follows a group
 * (`fn(action, extra, run)`, see `delegated`; `null` hands them back). The
 * calls the synchronization makes itself go through the same functions:
 * the delegate recognizes them and answers `false`.
 */
function setFollowerDelegate(fn) {
  followerDelegate = typeof fn === 'function' ? fn : null
}

// What the user triggers (buttons, progress bar, keys, Now playing, the
// system's media controls). Each one gives the delegate a chance first.
const userPlay = () => delegated('play') || play()
const userPause = () => delegated('pause') || pause()
const userToggle = () => (shownPlaying.value ? userPause() : userPlay())
const userNext = () => delegated('next') || next()
const userPrev = () => delegated('previous') || prev()
function userSeek(seconds) {
  const max = shownDuration.value || 0
  const position = Math.max(0, Math.min(max, seconds))
  return delegated('seek', { position }) || seek(seconds)
}
function userSeekRatio(ratio) {
  if (!shownDuration.value) return
  userSeek(shownDuration.value * Math.max(0, Math.min(1, ratio)))
}
const userSeekBy = (delta) => userSeek(shownTime.value + delta)
// Starting another song or queue: this tab becomes the group's leader.
const launch = (name, fn) =>
  function (...args) {
    return delegated('launch', { name }, () => fn(...args)) || fn(...args)
  }
const userPlayAt = launch('playAt', playAt)
const userSetPlaylist = launch('setPlaylist', setPlaylist)
const userResumeQueue = launch('resumeQueue', resumeQueue)
const userPlayList = launch('playList', playList)
const userEnqueue = launch('enqueue', enqueue)
const userPlayNext = launch('playNext', playNext)

// ── Derived state ────────────────────────────────────────────────────
const currentTrack = computed(() =>
  currentIndex.value >= 0 && currentIndex.value < playlist.value.length
    ? playlist.value[currentIndex.value]
    : null
)

// What the interface shows: the remote view when there is one, else the
// audio's own state.
const shownTrack = computed(() =>
  remote.value ? remote.value.track : currentTrack.value
)
const shownPlaying = computed(() =>
  remote.value
    ? Boolean(remote.value.playing)
    : (playingView.value ?? isPlaying.value)
)
const shownTime = computed(() =>
  remote.value ? Number(remote.value.position) || 0 : currentTime.value
)
const shownDuration = computed(() =>
  remote.value ? Number(remote.value.track?.duration) || 0 : duration.value
)

const progressPct = computed(() =>
  shownDuration.value > 0 ? (shownTime.value / shownDuration.value) * 100 : 0
)

/** Upcoming tracks, in the order they'll play: `[{ track, index }]`. */
const upcoming = computed(() => {
  const list = playlist.value
  // Reading these keeps the computed in step with shuffle/index changes.
  const current = currentIndex.value
  shuffleVersion.value
  if (shuffle.value && shuffleOrder.length === list.length) {
    return shuffleOrder
      .slice(shufflePos + 1)
      .map((index) => ({ track: list[index], index }))
  }
  return list
    .slice(current + 1)
    .map((track, k) => ({ track, index: current + 1 + k }))
})

// ── Media Session (lock screen / headset / keyboard media keys) ──────
function isIOS() {
  return (
    /iPhone|iPad|iPod/.test(navigator.userAgent) ||
    (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1)
  )
}

function updateMediaSession(track) {
  if (typeof navigator === 'undefined' || !('mediaSession' in navigator)) {
    return
  }
  const session = navigator.mediaSession
  if (!track) {
    session.metadata = null
    return
  }
  if (typeof MediaMetadata !== 'undefined') {
    const origin = typeof location !== 'undefined' ? location.origin : ''
    const cover = String(track.cover || '')
    const artwork =
      track.hasCover && cover
        ? [
            {
              src: cover.startsWith('http') ? cover : `${origin}${cover}`,
              sizes: '512x512',
            },
          ]
        : []
    session.metadata = new MediaMetadata({
      title: track.title,
      artist: track.artist,
      album: track.album || '',
      artwork,
    })
  }
  // iOS can show time jumps in place of previous/next. Keep the track
  // buttons for music and use the system timeline for absolute seeking.
  const preferTracks = !track.podcastEpisodeId && isIOS()
  const handlers = {
    play: userPlay,
    pause: userPause,
    seekbackward: preferTracks ? null : () => userSeekBy(-10),
    seekforward: preferTracks ? null : () => userSeekBy(10),
    previoustrack: userPrev,
    nexttrack: userNext,
    // iOS has no stop button. It also skips a list of commands equal to the
    // last tab's, even when that tab couldn't seek, and the slider would stay
    // disabled. Leaving out stop keeps this list different.
    stop: isIOS() ? null : userPause,
  }
  for (const [action, handler] of Object.entries(handlers)) {
    try {
      session.setActionHandler(action, handler)
    } catch {
      // Unsupported action on this browser.
    }
  }
}

watch(shownTrack, (track) => updateMediaSession(track))

// The OS advances its clock between updates. Re-anchor it when playback
// changes or a seek finishes, without fighting a finger dragging the slider.
function updateMediaState() {
  const session = globalThis.navigator?.mediaSession
  if (!session) return
  if (isIOS()) {
    // iOS reads all of this from the song itself. Setting playbackState
    // puts the page's own session in charge, which can't seek. Only a fade
    // needs help: two songs play, and the position is the new one's.
    if (!overlap?.timer) return session.setPositionState?.()
  } else {
    const state = !shownTrack.value
      ? 'none'
      : shownPlaying.value
        ? 'playing'
        : 'paused'
    if (session.playbackState !== state) session.playbackState = state
  }
  if (!session.setPositionState) return
  const total = shownDuration.value
  const position = shownTime.value
  try {
    if (!shownTrack.value || !Number.isFinite(total) || total <= 0) {
      session.setPositionState()
      return
    }
    session.setPositionState({
      duration: total,
      position: Math.max(0, Math.min(total, position)),
      playbackRate: remote.value ? 1 : effectiveRate() || 1,
    })
  } catch {
    // Some browsers expose the method but reject position updates.
  }
}

watch(
  [shownTrack, shownPlaying, shownDuration, playbackRate, isBuffering, remote],
  updateMediaState
)

function seekFromSystem({ seekTime }) {
  if (Number.isFinite(seekTime) && shownDuration.value > 0) userSeek(seekTime)
}

// WebKit can cache a disabled seek command if it arrives before playback
// starts (webkit.org/b/326021). Repeating the same handler won't change
// the command set. Add it on the first seekable tick of the active song.
let waitingForSystemSeek = false

function hasSeekablePlayback(deck) {
  return deck.currentTime > 0 && !deck.seeking && deck.seekable.length > 0
}

function updateSystemSeek() {
  const session = globalThis.navigator?.mediaSession
  if (!session) return
  const total = shownDuration.value
  const ready = shownTrack.value && Number.isFinite(total) && total > 0
  waitingForSystemSeek =
    ready &&
    isIOS() &&
    !remote.value &&
    librarySong(shownTrack.value) &&
    !audio.paused &&
    !hasSeekablePlayback(audio)
  try {
    session.setActionHandler(
      'seekto',
      ready && !waitingForSystemSeek ? seekFromSystem : null
    )
  } catch {
    // Some browsers support track buttons but not absolute seeking.
  }
}

watch([shownTrack, shownDuration, shownPlaying], updateSystemSeek)

// Switched on mid-song: level the current one too (the equalizer ramps
// to it), instead of waiting for the next.
watch(normalizationEnabled, (on) => {
  const track = playlist.value[currentIndex.value]
  if (!on || !track?.file) return
  void getTrackNormalization(track).then((profile) => {
    if (
      normalizationEnabled.value &&
      playlist.value[currentIndex.value] === track
    )
      applyTrackNormalization(profile)
  })
})
watch(libraryOnly, (enabled) => {
  if (!enabled) return
  const selected = playlist.value[currentIndex.value]
  if (selected?.stream) {
    pause()
    if (audio) {
      audio.removeAttribute('src')
      audio.load()
    }
    isBuffering.value = false
    resolving.value = null
  }
  playlist.value = playlist.value.filter((track) => !track.stream)
  currentIndex.value = playlist.value.indexOf(selected)
  if (shuffle.value) buildShuffleOrder()
})

// ── Persist the session across reloads ───────────────────────────────
function saveSession() {
  const store = storage()
  if (!store) return
  // A stream's URL expires within hours: persisting it would restore a
  // dead track, so a queue holding one is never saved at all.
  if (
    !playlist.value.length ||
    playlist.value.length > MAX_PERSISTED_TRACKS ||
    playlist.value.some((track) => track?.stream)
  ) {
    store.removeItem(SESSION_KEY)
    return
  }
  try {
    store.setItem(
      SESSION_KEY,
      JSON.stringify({
        tracks: playlist.value,
        index: currentIndex.value,
        time: Math.floor(currentTime.value),
        context: context.value,
        shuffle: shuffle.value,
        repeat: repeatMode.value,
      })
    )
  } catch {
    // Quota exceeded — keep playing, just don't persist.
  }
}

function restoreSession() {
  const raw = storage()?.getItem(SESSION_KEY)
  if (!raw) return
  try {
    const saved = JSON.parse(raw)
    if (!Array.isArray(saved.tracks) || !saved.tracks.length) return
    playlist.value = saved.tracks
    currentIndex.value = Math.min(saved.index ?? -1, saved.tracks.length - 1)
    context.value = saved.context || null
    repeatMode.value = saved.repeat || 'off'
    shuffle.value = !!saved.shuffle
    if (shuffle.value) buildShuffleOrder()
    const track = currentTrack.value
    if (track) {
      const a = ensureAudio()
      restoreTime = saved.time || 0
      currentTime.value = restoreTime
      a.src = track.url
    }
  } catch {
    storage()?.removeItem(SESSION_KEY)
  }
}

if (typeof window !== 'undefined' && typeof Audio !== 'undefined') {
  restoreSession()
  watch([playlist, currentIndex, context, shuffle, repeatMode], saveSession)
  window.addEventListener('pagehide', saveSession)
  window.addEventListener('visibilitychange', () => {
    if (document.hidden && shownTrack.value) {
      updateMediaState()
      updateSystemSeek()
    }
  })
  setInterval(() => {
    if (isPlaying.value) saveSession()
  }, 5000)
}

// ── Public API ───────────────────────────────────────────────────────
export function formatTime(seconds) {
  if (!isFinite(seconds) || seconds < 0) return '0:00'
  const total = Math.floor(seconds)
  const m = Math.floor(total / 60)
  const s = total % 60
  return `${m}:${s.toString().padStart(2, '0')}`
}

export function trackInfoFromFile(file) {
  return normalizeTrack(file)
}

export function usePlayer() {
  return {
    playlist,
    currentIndex,
    currentTrack: shownTrack,
    realTrack: currentTrack,
    remoteView: remote,
    upcoming,
    context,
    isPlaying: shownPlaying,
    playBlocked,
    isBuffering,
    playError,
    currentTime: shownTime,
    duration: shownDuration,
    progressPct,
    volume,
    isMuted,
    playbackRate,
    repeatMode,
    shuffle,
    sleepAt,
    resolving,
    setPlaylist: userSetPlaylist,
    resumeQueue: userResumeQueue,
    playList: userPlayList,
    enqueue: userEnqueue,
    playNext: userPlayNext,
    moveTrack,
    removeAt,
    clearUpcoming,
    forgetFiles,
    refreshTracks,
    stop,
    playAt: userPlayAt,
    play: userPlay,
    pause: userPause,
    toggle: userToggle,
    seek: userSeek,
    seekRatio: userSeekRatio,
    seekBy: userSeekBy,
    setVolume,
    toggleMute,
    setPlaybackRate,
    getAudio,
    setRateOverride,
    setFollowing,
    setSoleOutput,
    setRemoteView,
    setPlayingView,
    adoptQueue,
    releaseAudio,
    unlockAudio,
    setFollowerDelegate,
    next: userNext,
    prev: userPrev,
    setRepeat,
    cycleRepeat,
    setShuffle,
    toggleShuffle,
    setSleepTimer,
  }
}
