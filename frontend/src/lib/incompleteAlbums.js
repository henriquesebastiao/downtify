// Incomplete albums (Doctor, issue #724): what the section shows of the
// last `POST /api/doctor/albums/scan` result - see
// downtify/doctor/incomplete_albums.py. The server sends the incomplete
// albums closest to complete first, each with the edition it was checked
// against; the songs to download are worked out again on the server
// (`POST /api/doctor/albums/download`), from that edition.

/** The "albums to check" choices: at least this many songs. */
export const MIN_SONGS = [1, 2, 3]

/** The scope select's options. */
export function scopeOptions(t) {
  return MIN_SONGS.map((count) => ({
    value: count,
    label:
      count === 1
        ? t('doctor.albums.scopeEvery')
        : t('doctor.albums.scopeAtLeast', { count }),
  }))
}

/** The catalogue an edition comes from, by name. */
export function sourceName(source) {
  return source === 'youtube' ? 'YouTube Music' : 'Deezer'
}

/**
 * "Mezzanine (Remastered) · 2019 · Deezer" for an album's edition; its
 * title only when it isn't the album's own.
 */
export function editionLabel(album) {
  const edition = album?.edition || {}
  const title = String(edition.title || '')
  const own = title.toLowerCase() === String(album?.title || '').toLowerCase()
  return [
    own ? '' : title,
    edition.year,
    edition.source && sourceName(edition.source),
  ]
    .filter(Boolean)
    .join(' · ')
}

/**
 * Whether there is nothing to download for a listed album: every song it
 * lacks is there in another version (`other_version`, which `missing`
 * leaves out).
 */
export function onlyOtherVersions(album) {
  return !Number(album?.missing) && Number(album?.other_version) > 0
}

/**
 * The albums that can still be picked: listed, with songs to download,
 * and not queued since.
 */
export function pickable(albums) {
  return (albums || []).filter(
    (album) => !album.queued && !onlyOtherVersions(album)
  )
}

/** The picked keys still on the list (and not queued). */
export function stillPicked(selected, albums) {
  const open = new Set(pickable(albums).map((album) => album.key))
  return new Set([...(selected || [])].filter((key) => open.has(key)))
}

/** `{ albums, songs }`: how many albums are picked and songs they lack. */
export function selectionCounts(albums, selected) {
  let count = 0
  let songs = 0
  for (const album of pickable(albums)) {
    if (!selected?.has(album.key)) continue
    count += 1
    songs += Number(album.missing) || 0
  }
  return { albums: count, songs }
}

/** The body of `POST /api/doctor/albums/download` for the picked albums. */
export function downloadPayload(albums, selected) {
  return pickable(albums)
    .filter((album) => selected?.has(album.key))
    .map((album) => ({
      artist: album.artist,
      album: album.title,
      edition: { source: album.edition.source, id: String(album.edition.id) },
    }))
}

/**
 * The result without the albums `keys` (Not interested): they leave the
 * list and are counted as ignored - what the server does to its copy.
 */
export function withoutAlbums(result, keys) {
  if (!result) return result
  const gone = new Set(keys)
  const albums = (result.albums || []).filter((a) => !gone.has(a.key))
  const removed = (result.albums || []).length - albums.length
  const counts = { ...(result.counts || {}) }
  counts.incomplete = Math.max(0, (counts.incomplete || 0) - removed)
  counts.ignored = (counts.ignored || 0) + removed
  return { ...result, albums, counts }
}

/** The result with `queued` (songs) on the albums just queued: `{ key: n }`. */
export function markQueued(result, queued) {
  if (!result) return result
  return {
    ...result,
    albums: (result.albums || []).map((album) =>
      queued[album.key] ? { ...album, queued: queued[album.key] } : album
    ),
  }
}

/** How many albums the check looked at (left out: those it never got to). */
export function checkedCount(result) {
  const counts = result?.counts || {}
  return ['incomplete', 'complete', 'not_found', 'failed'].reduce(
    (sum, key) => sum + (counts[key] || 0),
    0
  )
}

/** The counts to show after a check, `[key, count]`, those above zero. */
export function summaryCounts(result) {
  const counts = result?.counts || {}
  return ['incomplete', 'complete', 'not_found', 'failed', 'ignored']
    .map((key) => [key, counts[key] || 0])
    .filter(([, count]) => count > 0)
}

/** The section's badge: not checked, all good, or how many are incomplete. */
export function albumsBadge(result, t) {
  if (!result) return { text: t('doctor.badge.notChecked'), tone: 'neutral' }
  const count = result.counts?.incomplete || 0
  return count
    ? { text: t('doctor.albums.badge', { count }), tone: 'warn' }
    : { text: t('doctor.badge.allGood'), tone: 'accent' }
}

/** A failure the download reported, in words. */
export function failureText(code, t) {
  const key = `doctor.albums.error.${code}`
  const text = t(key)
  return text === key ? code : text
}

/**
 * The toast after `POST /api/doctor/albums/download`: what was queued,
 * songs skipped because the library got them since the check, and the
 * albums that couldn't be queued with why. `{ text, kind }`.
 */
export function downloadToast(data, t) {
  const parts = [
    t('doctor.albums.queuedToast', {
      count: data?.queued || 0,
      albums: data?.albums || 0,
    }),
  ]
  if (data?.skipped_owned) {
    parts.push(t('doctor.albums.skippedOwned', { count: data.skipped_owned }))
  }
  const failed = data?.failed || []
  if (failed.length) {
    parts.push(
      t('doctor.albums.failedAlbums', {
        names: failed
          .slice(0, 5)
          .map((f) => `${f.album} (${failureText(f.error, t)})`)
          .join(', '),
      })
    )
  }
  return {
    text: parts.join(' '),
    kind: failed.length || !data?.queued ? 'info' : 'success',
  }
}
