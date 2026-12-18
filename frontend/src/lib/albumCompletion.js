// Complete album (issue #724): what the dialog shows for a library album's
// editions, from `GET /api/library/albums/complete` - see
// downtify/library/album_completion.py. The server sends the editions best
// pick first, each track marked `owned` when the library has it on this
// album, and already tagged as the library album's (album, album artist,
// year), so a download joins it instead of starting a second album. A track
// the album has at its place in another version (another length) is not
// `owned`: it carries `other_version` ({ library_file, duration, title,
// codec, bitrate, sample_rate, source }), is counted apart and is left
// unticked. Compare plays both versions; then an admin keeps the library's
// (`POST /api/library/albums/kept-versions`: the track comes back `owned`
// with `kept_version`) or replaces that file's audio.
import { formatDuration } from './format'
import { normalizeTrack } from './library'

/** A track's key in the dialog: its place in the edition. */
export function trackKey(track, index) {
  return `${index}:${track?.song_id || track?.url || track?.name || ''}`
}

/** Whether the album has `track` in another version, not as listed. */
function inOtherVersion(track) {
  return Boolean(!track?.owned && track?.other_version?.library_file)
}

/**
 * `{ owned, total, missing, otherVersion }` tracks of an edition:
 * `otherVersion` those the album has in another version, `missing` the
 * rest of what it lacks.
 */
export function editionCounts(candidate) {
  const tracks = candidate?.tracks || []
  const owned = tracks.filter((track) => track.owned).length
  const otherVersion = tracks.filter(inOtherVersion).length
  return {
    owned,
    total: tracks.length,
    missing: tracks.length - owned - otherVersion,
    otherVersion,
  }
}

/**
 * Whether a download of a track would only duplicate a song: the library
 * has it elsewhere (`in_library`), or the album has another song at its
 * number (`place_taken`). See downtify/library/album_completion.py.
 */
export function isHeld(track) {
  return Boolean(track?.in_library || track?.place_taken)
}

/**
 * The keys of the tracks the library doesn't have: ticked at first. Not
 * one the album has in another version - downloaded, it would sit next to
 * that file - nor one a download would only duplicate.
 */
export function missingKeys(candidate) {
  const keys = new Set()
  ;(candidate?.tracks || []).forEach((track, index) => {
    if (!track.owned && !inOtherVersion(track) && !isHeld(track)) {
      keys.add(trackKey(track, index))
    }
  })
  return keys
}

/** A library path's file name without its folders and extension. */
function fileName(path) {
  const name = String(path || '')
    .split('/')
    .pop()
  return name.replace(/\.[^.]+$/, '')
}

/** A library path's folder (the album it is on). */
function folderName(path) {
  const parts = String(path || '').split('/')
  return parts.length > 1 ? parts[parts.length - 2] : ''
}

/**
 * Why a missing track isn't ticked, in words: "Already in your library:
 * Collected", "At this number in your album: 04 - Interlude". `''` for
 * any other track.
 */
export function heldLabel(track, t) {
  if (track?.in_library) {
    const place = folderName(track.in_library) || fileName(track.in_library)
    return t('completeAlbum.inLibraryElsewhere', { place })
  }
  if (track?.place_taken) {
    return t('completeAlbum.placeTaken', {
      file: fileName(track.place_taken),
    })
  }
  return ''
}

/**
 * What a track the album has in another version says under its title:
 * the length of the library's file against the listed one. `''` for any
 * other track.
 */
export function otherVersionNote(track, t) {
  if (!inOtherVersion(track)) return ''
  return t('completeAlbum.otherVersion', {
    have: formatDuration(Number(track.other_version.duration)),
    listed: formatDuration(Number(track.duration)),
  })
}

/**
 * The library file that holds `track` in another version, as the track
 * object the Replace audio dialog works on; `null` when there is none.
 */
export function otherVersionTrack(track) {
  if (!inOtherVersion(track)) return null
  return normalizeTrack({
    file: track.other_version.library_file,
    title: track.name,
    artist: (track.artists || []).join('; '),
    artists: track.artists,
    album: track.album_name,
    album_artist: track.album_artist,
    compilation: track.compilation,
    track_number: track.track_number,
    duration: track.other_version.duration,
  })
}

/** "13 s" under a minute, "1:05" from there: a difference in length. */
export function lengthText(seconds) {
  const whole = Math.round(Math.abs(Number(seconds) || 0))
  return whole < 60 ? `${whole} s` : formatDuration(whole)
}

/** Differences up to this many seconds count as the same length. */
export const SAME_LENGTH_SECONDS = 2

/**
 * What Compare says of the two lengths, without taking sides: the
 * library's version is longer (often a music video's intro or outro),
 * shorter (often a radio or single edit) or as long. `''` for a track the
 * album has as listed.
 */
export function compareNote(track, t) {
  if (!inOtherVersion(track)) return ''
  const diff =
    Number(track.other_version.duration || 0) - Number(track.duration || 0)
  if (Math.abs(diff) <= SAME_LENGTH_SECONDS)
    return t('completeAlbum.compare.sameLength')
  const key = diff > 0 ? 'longer' : 'shorter'
  return t(`completeAlbum.compare.${key}`, { time: lengthText(diff) })
}

/**
 * "OPUS · 160 kbps · 48 kHz" for a library file (its `bitrate` in bits
 * per second, as the library reads it); `''` when unknown.
 */
export function formatLabel(file) {
  const rate = Number(file?.sample_rate) || 0
  return [
    String(file?.codec || '').toUpperCase(),
    Number(file?.bitrate) ? `${Math.round(file.bitrate / 1000)} kbps` : '',
    rate ? `${Number((rate / 1000).toFixed(1))} kHz` : '',
  ]
    .filter(Boolean)
    .join(' · ')
}

/**
 * Where the library file's audio came from, `{ text, url }`: the YouTube
 * video or page Downtify downloaded it from, and whether an admin
 * replaced it by hand. Unknown for files Downtify didn't record.
 */
export function fileOrigin(file, t) {
  const source = file?.source || null
  const parts = []
  let url = ''
  if (source?.kind === 'youtube') {
    parts.push(t('completeAlbum.compare.fromYoutube'))
    url = source.url || ''
  } else if (source?.kind === 'link' && source.url) {
    let host = source.url
    try {
      host = new URL(source.url).hostname.replace(/^www\./, '')
    } catch {
      // Shown as it is.
    }
    parts.push(host)
    url = source.url
  }
  if (source?.replaced) {
    parts.push(t(`completeAlbum.compare.replaced.${source.replaced}`))
  }
  return {
    text: parts.join(' · ') || t('completeAlbum.compare.unknownOrigin'),
    url,
  }
}

/**
 * The song to look up on YouTube Music for the album's own version of
 * `track`: a YouTube Music edition names its song already; a Deezer one
 * is searched by artist, title and length (one search per listen).
 */
export function albumVersionSong(track, source) {
  return {
    artists: track?.artists || [],
    name: track?.name || '',
    duration: Number(track?.duration) || 0,
    youtube_id: source === 'youtube' ? String(track?.song_id || '') : '',
  }
}

/**
 * The completion with track `index` of edition `pick` kept in the
 * library's own version: `owned`, as the server sends it from then on.
 */
export function withKeptTrack(result, pick, index) {
  const candidates = result?.candidates || []
  const track = candidates[pick]?.tracks?.[index]
  if (!inOtherVersion(track)) return result
  const kept = {
    ...track,
    owned: true,
    kept_version: true,
    library_file: track.other_version.library_file,
  }
  delete kept.other_version
  return {
    ...result,
    candidates: candidates.map((candidate, at) =>
      at === pick
        ? {
            ...candidate,
            tracks: candidate.tracks.map((t, i) => (i === index ? kept : t)),
            owned_count: (Number(candidate.owned_count) || 0) + 1,
          }
        : candidate
    ),
  }
}

/**
 * Which state the dialog is in: `loading`, `error`, `notFound` (no
 * catalogue lists the album), `complete` (the edition has nothing the
 * library lacks) or `missing` (also when all it lacks is there in another
 * version).
 */
export function completionState({ loading, error, result, candidate }) {
  if (loading || (!error && !result)) return 'loading'
  if (error) return 'error'
  if (!candidate) return 'notFound'
  const counts = editionCounts(candidate)
  return counts.owned < counts.total ? 'missing' : 'complete'
}

/**
 * The songs to queue for the ticked `selected` keys, in the edition's
 * order: the server's tracks as they are (already the album's), minus the
 * dialog's own fields. A track the library has is never sent.
 */
export function completionSongs(candidate, selected) {
  const songs = []
  ;(candidate?.tracks || []).forEach((track, index) => {
    if (track.owned || !selected?.has(trackKey(track, index))) return
    const song = { ...track, downtify_track_order: index }
    delete song.owned
    delete song.library_file
    delete song.other_version
    delete song.kept_version
    delete song.in_library
    delete song.place_taken
    songs.push(song)
  })
  return songs
}

/** The edition picker's options: title, year and track count. */
export function editionOptions(candidates, t) {
  return (candidates || []).map((candidate, index) => ({
    value: index,
    label: [
      candidate.title,
      candidate.year,
      t('common.tracks', { count: candidate.track_count || 0 }),
    ]
      .filter(Boolean)
      .join(' · '),
  }))
}
