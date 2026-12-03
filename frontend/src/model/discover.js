// Discover: suggested artists, the block list, and counting listens.
//
// Suggestions are built on the server from the library (sent up, as the
// Library page groups it), the likes and the listens the player reports
// here - see downtify/discovery/discover.py. Listens are kept on the server, so what
// is played on a phone counts on the desktop too.
import { ref, shallowRef, watch } from 'vue'

import API from '/src/model/api'
import { libraryOnly } from '/src/model/musicPolicy'
import { usePlayer } from '/src/model/player'
import { addPlayed, appendNew, listenThreshold } from '/src/lib/discover'
import { listenReport } from '/src/lib/stats'
import { artistKey } from '/src/lib/library'

const items = shallowRef([])
const seeds = shallowRef([])
const partial = ref(false)
const loading = ref(false)
const loaded = ref(false)
const error = ref('')
const blocked = shallowRef([])
// Albums and playlists built on the artists, in two answers after them:
// Deezer's (POST .../collections/deezer), then what Spotify adds, its albums
// matched to Deezer (POST .../collections/spotify) - slower, so they're
// added at the end of each shelf once they come.
const albums = shallowRef([])
const moreAlbums = shallowRef([])
// Deezer's "100% <artist>" and Spotify's "This Is <artist>", one shelf each.
const deezerPlaylists = shallowRef([])
const spotifyPlaylists = shallowRef([])
const collectionsLoading = ref(false)
const spotifyLoading = ref(false)
const collectionsError = ref('')

let pending = null
let pendingCollections = null
// Bumped by every load of the collections: an answer from an older one
// (the page refreshed meanwhile) is dropped instead of mixed in.
let collectionsRun = 0
let artistRun = 0
watch(libraryOnly, () => {
  artistRun += 1
  collectionsRun += 1
  pending = null
  pendingCollections = null
  items.value = []
  seeds.value = []
  albums.value = []
  moreAlbums.value = []
  deezerPlaylists.value = []
  spotifyPlaylists.value = []
  loading.value = false
  loaded.value = false
  partial.value = false
  collectionsLoading.value = false
  spotifyLoading.value = false
  error.value = ''
  collectionsError.value = ''
})

/** Ask for suggestions; `library` is `libraryPayload(...)`. */
async function load(library) {
  if (pending) return pending
  const run = ++artistRun
  loading.value = true
  error.value = ''
  pending = (async () => {
    try {
      const res = await API.getDiscover(library)
      if (run !== artistRun) return
      items.value = res.data?.artists || []
      seeds.value = res.data?.seeds || []
      partial.value = Boolean(res.data?.partial)
      loaded.value = true
    } catch (err) {
      if (run === artistRun)
        error.value = err?.response?.data?.detail || err?.message || 'failed'
    } finally {
      if (run === artistRun) {
        loading.value = false
        pending = null
      }
    }
  })()
  return pending
}

function errorText(err) {
  return err?.response?.data?.detail || err?.message || 'failed'
}

/**
 * Albums and playlists; `payload` is lib/discover.js `collectionsPayload`.
 * Deezer's answer replaces what's shown; Spotify's is then asked for (told
 * which albums are already there) and added at the end of each shelf.
 */
async function loadCollections(payload) {
  if (pendingCollections) return pendingCollections
  const run = ++collectionsRun
  collectionsLoading.value = true
  collectionsError.value = ''
  pendingCollections = (async () => {
    try {
      const res = await API.getDiscoverDeezerCollections(payload)
      if (run !== collectionsRun) return
      albums.value = res.data?.albums || []
      moreAlbums.value = res.data?.more_albums || []
      deezerPlaylists.value = res.data?.playlists || []
      spotifyPlaylists.value = []
      if (res.data?.partial) partial.value = true
    } catch (err) {
      if (run === collectionsRun) collectionsError.value = errorText(err)
    } finally {
      if (run === collectionsRun) {
        collectionsLoading.value = false
        pendingCollections = null
      }
    }
    if (run === collectionsRun) addFromSpotify(payload, run)
  })()
  return pendingCollections
}

async function addFromSpotify(payload, run) {
  spotifyLoading.value = true
  try {
    const shown = [...albums.value, ...moreAlbums.value]
      .map((item) => item.key)
      .filter(Boolean)
    const res = await API.getDiscoverSpotifyCollections({ ...payload, shown })
    if (run !== collectionsRun) return
    albums.value = appendNew(albums.value, res.data?.albums)
    moreAlbums.value = appendNew(moreAlbums.value, res.data?.more_albums)
    spotifyPlaylists.value = res.data?.playlists || []
    if (res.data?.partial) partial.value = true
  } catch (err) {
    // Deezer's shelves stand on their own; only say something when there
    // is nothing at all to show.
    if (run === collectionsRun && !albums.value.length) {
      collectionsError.value = errorText(err)
    }
  } finally {
    if (run === collectionsRun) spotifyLoading.value = false
  }
}

async function loadBlocked() {
  try {
    const res = await API.getBlockedArtists()
    blocked.value = res.data || []
  } catch {
    // Keep what is shown; opening the list again retries.
  }
}

/** Never suggest `name` again. Hides it at once, undone if that fails. */
async function block(name) {
  const key = artistKey(name)
  const before = [
    items.value,
    albums.value,
    deezerPlaylists.value,
    spotifyPlaylists.value,
  ]
  items.value = before[0].filter((item) => artistKey(item.name) !== key)
  // Their album and "100%" / "This Is" playlists go with them.
  albums.value = before[1].filter((item) => artistKey(item.artist) !== key)
  deezerPlaylists.value = before[2].filter(
    (item) => artistKey(item.artist) !== key
  )
  spotifyPlaylists.value = before[3].filter(
    (item) => artistKey(item.artist) !== key
  )
  try {
    const res = await API.blockArtist(name)
    blocked.value = [
      res.data,
      ...blocked.value.filter((row) => artistKey(row.name) !== key),
    ]
    return true
  } catch {
    ;[
      items.value,
      albums.value,
      deezerPlaylists.value,
      spotifyPlaylists.value,
    ] = before
    return false
  }
}

async function unblock(name) {
  const key = artistKey(name)
  try {
    await API.unblockArtist(name)
    blocked.value = blocked.value.filter((row) => artistKey(row.name) !== key)
    return true
  } catch {
    return false
  }
}

async function clearListens() {
  try {
    await API.clearListens()
    return true
  } catch {
    return false
  }
}

// ── Listens: a track counts once per play, after half of it (or four
// minutes) has actually played - seeking past the middle doesn't. A
// library song goes to Discover (and the play history behind the Stats
// page); a streamed one only to the play history.
let tracking = false

function startListenTracking() {
  if (tracking) return
  tracking = true
  const player = usePlayer()
  let played = 0
  let last = 0
  let counted = false

  watch(player.currentTrack, () => {
    played = 0
    last = player.currentTime.value || 0
    counted = false
  })

  watch(player.currentTime, (now) => {
    played = addPlayed(played, last, now)
    // Back to the start (repeat one, or "previous" on the same song)
    // is a new play.
    if (counted && now < 1 && last > now) {
      played = 0
      counted = false
    }
    last = now
    const track = player.currentTrack.value
    const report = listenReport(track)
    if (counted || !report) return
    if (played < listenThreshold(player.duration.value || track.duration))
      return
    counted = true
    const send = report.stream ? API.recordStreamListen : API.recordListen
    send(report.body).catch(() => {
      // Best effort: one listen more or less barely moves the ranking.
    })
  })
}

export function useDiscover() {
  return {
    items,
    seeds,
    partial,
    loading,
    loaded,
    error,
    blocked,
    albums,
    moreAlbums,
    deezerPlaylists,
    spotifyPlaylists,
    collectionsLoading,
    spotifyLoading,
    collectionsError,
    load,
    loadCollections,
    loadBlocked,
    block,
    unblock,
    clearListens,
    startListenTracking,
  }
}
