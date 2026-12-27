// The signed-in user's own preferences (Settings > General) and the
// "what am I playing" reports behind the admins' Activity page and
// "Continue here" on the account's other devices.
//
// Theme, language, "Show lyrics" and "Normalize playback volume" still
// apply at once in this browser (and are remembered in it); they are
// also kept with the account, so signing in somewhere else brings them
// along. "Albums in search" lives only with the account - and changing
// any of these changes nothing for anyone else.
import { ref, watch } from 'vue'

import API from '/src/model/api'
import { currentLocale, setLocale } from '/src/i18n'
import { playbackReport } from '/src/lib/auth'
import {
  pausedHeartbeatDue,
  queueReport,
  queueSignature,
} from '/src/lib/handoff'
import { useAuth } from '/src/model/auth'
import { usePlayer } from '/src/model/player'
import { usePlayerPrefs } from '/src/model/playerPrefs'
import { useTheme } from '/src/model/theme'

const searchAlbums = ref(true)
// Other people's public playlists in the lists (the server also applies
// it, so apps agree). On unless switched off.
const showPublicPlaylists = ref(true)
// The Release Radar playlist (model/releaseRadar.js turns it on and off).
const releaseRadar = ref(false)
// Whether the admin lets users share playlists at all.
const playlistSharing = ref(true)
const ready = ref(false)
// Whether this tab is a member of a synchronized playback group
// (model/sync.js keeps it).
const inSyncGroup = ref(false)
let started = false

function current() {
  const theme = useTheme()
  const { showLyrics, normalizeVolume, playVideos } = usePlayerPrefs()
  return {
    theme: theme.mode.value,
    locale: currentLocale.value,
    show_lyrics: showLyrics.value,
    play_videos: playVideos.value,
    normalize_volume: normalizeVolume.value,
    search_albums: searchAlbums.value,
    show_public_playlists: showPublicPlaylists.value,
  }
}

function apply(prefs) {
  const theme = useTheme()
  const { showLyrics, normalizeVolume, playVideos } = usePlayerPrefs()
  if (prefs.theme) theme.setMode(prefs.theme)
  if (prefs.locale && prefs.locale !== currentLocale.value)
    setLocale(prefs.locale)
  if (typeof prefs.show_lyrics === 'boolean')
    showLyrics.value = prefs.show_lyrics
  if (typeof prefs.play_videos === 'boolean')
    playVideos.value = prefs.play_videos
  if (typeof prefs.normalize_volume === 'boolean')
    normalizeVolume.value = prefs.normalize_volume
  if (typeof prefs.search_albums === 'boolean')
    searchAlbums.value = prefs.search_albums
  if (typeof prefs.show_public_playlists === 'boolean')
    showPublicPlaylists.value = prefs.show_public_playlists
  if (typeof prefs.release_radar === 'boolean')
    releaseRadar.value = prefs.release_radar
}

async function save() {
  try {
    await API.setPreferences(current())
  } catch {
    // Kept in this browser anyway; the next change tries again.
  }
}

/** Load the account's preferences, then keep them in step. */
async function start() {
  if (started) return
  started = true
  let prefs = {}
  try {
    const me = (await API.getMe()).data || {}
    prefs = me.preferences || {}
    playlistSharing.value = me.playlist_sharing !== false
  } catch {
    started = false
    return
  }
  apply(prefs)
  ready.value = true
  // An account without them adopts this browser's.
  if (Object.keys(prefs).length < 4) save()
  const theme = useTheme()
  const { showLyrics, normalizeVolume, playVideos } = usePlayerPrefs()
  watch(
    [
      theme.mode,
      currentLocale,
      showLyrics,
      playVideos,
      normalizeVolume,
      searchAlbums,
      showPublicPlaylists,
    ],
    () => save(),
    { flush: 'post' }
  )
}

// ── Playback reports ──────────────────────────────────────────────────
const HEARTBEAT_MS = 30000
const VOLUME_REPORT_MS = 200
let reporting = false
// Sends a report at once (set up by startPlaybackReports).
let sendNow = () => {}

/** Report this tab's playback now (after an order from another device). */
function reportNow(state) {
  sendNow(state)
}

function startPlaybackReports() {
  if (reporting) return
  reporting = true
  const player = usePlayer()
  let lastSent = 0
  let lastState = ''
  let lastFile = ''
  let lastQueue = ''
  let pausedAt = 0

  function send(state) {
    // A remote view (a silent group member) isn't this tab's own playback.
    if (player.remoteView?.value) return
    const track = player.currentTrack.value
    // The queue only goes along when it changed: the server keeps the
    // last one, and heartbeats stay small.
    const queue =
      state === 'stopped'
        ? null
        : queueReport(player.playlist.value, player.currentIndex.value)
    const signature = queueSignature(queue)
    const report = playbackReport(track, {
      player: API.clientId,
      state,
      position: player.currentTime.value,
      queue: signature !== lastQueue ? queue : null,
      volume: player.volume?.value,
    })
    if (!report) return
    lastSent = Date.now()
    if (state === 'paused' && lastState !== 'paused') pausedAt = lastSent
    lastState = state
    lastFile = track?.file || ''
    lastQueue = signature
    API.reportPlayback(report).catch(() => {
      // Best effort: it feeds the admins' Activity page and the other
      // devices' "Continue here". The next change sends the queue again.
      lastQueue = ''
    })
  }

  sendNow = (state) => {
    if (!player.currentTrack.value) return
    send(state || (player.isPlaying.value ? 'playing' : 'paused'))
  }

  watch(
    () => [player.currentTrack.value?.file, player.isPlaying.value],
    ([file, playing]) => {
      if (!file) {
        // A member's player may empty at a song's end or while the
        // group changes song: the group goes on, so it isn't a stop (the
        // server forgets a silent player by itself). Closing the page is.
        if (lastFile && !inSyncGroup.value) send('stopped')
        lastFile = ''
        return
      }
      const state = playing ? 'playing' : 'paused'
      if (file !== lastFile || state !== lastState) send(state)
    }
  )
  // A new volume (the slider, or another device's order) goes out on its
  // own, slowly enough for a drag not to flood the server.
  let volumeTimer = null
  watch(
    () => player.volume?.value,
    () => {
      clearTimeout(volumeTimer)
      volumeTimer = setTimeout(() => sendNow(), VOLUME_REPORT_MS)
    }
  )
  watch(player.currentTime, () => {
    if (player.isPlaying.value && Date.now() - lastSent > HEARTBEAT_MS)
      send('playing')
  })
  // A paused tab stays drivable from another device: the server forgets a
  // silent player after 90 s, so it keeps reporting (for 30 minutes).
  setInterval(() => {
    if (
      pausedHeartbeatDue({
        paused: lastState === 'paused' && Boolean(player.currentTrack.value),
        pausedAt,
        lastSent,
        now: Date.now(),
        every: HEARTBEAT_MS,
      })
    )
      send('paused')
  }, 5000)
  window.addEventListener('pagehide', () => {
    if (lastFile) send('stopped')
  })
}

export function useAccount() {
  const auth = useAuth()
  return {
    searchAlbums,
    showPublicPlaylists,
    releaseRadar,
    playlistSharing,
    ready,
    inSyncGroup,
    start,
    startPlaybackReports,
    reportNow,
    user: auth.user,
  }
}
