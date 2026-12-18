// Incomplete albums (Doctor, issue #724): what the section shows of the
// last `POST /api/doctor/albums/scan` result - see
// downtify/doctor/incomplete_albums.py. The server sends the incomplete
// albums closest to complete first, each with the edition it was checked
// against; the songs to download are worked out again on the server
// (`POST /api/doctor/albums/download`), from that edition. Albums with songs
// in another version come apart, in `to_check` (by artist and title): they
// are compared, not downloaded, and an album lacking nothing else counts
// as "to check", not incomplete.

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
 * The albums missing songs. A check from before "to check" listed albums
 * that only had songs in another version among them: they aren't.
 */
export function missingAlbums(result) {
  return (result?.albums || []).filter((album) => !onlyOtherVersions(album))
}

/** The albums with songs in another version, to compare. */
export function otherVersionAlbums(result) {
  const listed = Array.isArray(result?.to_check)
    ? result.to_check
    : result?.albums || []
  return listed.filter((album) => Number(album.other_version) > 0)
}

/** The list's two views: songs to download, versions to compare. */
export function viewOptions(result, t) {
  return [
    {
      value: 'missing',
      label: t('doctor.albums.viewMissing', {
        count: result?.counts?.incomplete ?? missingAlbums(result).length,
      }),
    },
    {
      value: 'other',
      label: t('doctor.albums.viewOther', {
        count:
          result?.counts?.other_versions ?? otherVersionAlbums(result).length,
      }),
    },
  ]
}

function pathKey(file) {
  return String(file || '')
    .replace(/\\/g, '/')
    .trim()
    .replace(/^\/+|\/+$/g, '')
}

/**
 * The result with the `files` kept in their own version (Compare's Keep
 * mine) counted as their albums' songs, as the server counts them when
 * the Doctor page loads (`incomplete_albums.settled_kept`): an album with
 * nothing else to compare leaves `to_check`, and one lacking nothing else
 * is complete.
 */
export function settleKept(result, files) {
  const wanted = new Set([...(files || [])].map(pathKey).filter(Boolean))
  if (!result || !wanted.size) return result
  const updates = new Map()
  let changed = 0
  let completed = 0
  for (const row of [...(result.albums || []), ...(result.to_check || [])]) {
    if (updates.has(row.key)) continue
    const places = row.other_at || []
    const pairs = (row.other_files || []).map((file, i) => [file, places[i]])
    const left = pairs.filter(([file]) => !wanted.has(pathKey(file)))
    const gone = pairs.length - left.length
    if (!gone) continue
    const update = {
      other_files: left.map(([file]) => file),
      other_at: left.map(([, at]) => at),
      other_version: left.length,
      owned: (Number(row.owned) || 0) + gone,
      kept: (Number(row.kept) || 0) + gone,
    }
    if (row.verdict === 'to_check' && !left.length) {
      update.verdict = 'complete'
      completed += 1
    }
    updates.set(row.key, update)
    changed += gone
  }
  if (!changed) return result
  const settle = (row) =>
    updates.has(row.key) ? { ...row, ...updates.get(row.key) } : row
  const before = (result.to_check || []).map(settle)
  const toCheck = before.filter((row) => Number(row.other_version) > 0)
  const counts = { ...(result.counts || {}) }
  counts.other_versions = Math.max(
    0,
    (counts.other_versions || 0) - (before.length - toCheck.length)
  )
  counts.to_check = Math.max(0, (counts.to_check || 0) - completed)
  counts.complete = (counts.complete || 0) + completed
  counts.kept = (counts.kept || 0) + changed
  return {
    ...result,
    albums: (result.albums || []).map(settle),
    to_check: toCheck,
    counts,
  }
}

/**
 * What Download leaves out of an album, in words: "2 already in your
 * library · 1 at a number another song holds", or that its edition is
 * another release. `''` when nothing is left out.
 */
export function heldNote(album, t) {
  if (album?.tracklist_differs) return t('doctor.albums.tracklistDiffers')
  const parts = []
  if (album?.held) {
    parts.push(t('doctor.albums.held', { count: album.held }))
  }
  if (album?.taken) {
    parts.push(t('doctor.albums.taken', { count: album.taken }))
  }
  return parts.join(' · ')
}

/**
 * The songs Download fetches for an album: the missing ones but those the
 * library holds elsewhere or at their number, none of an edition that is
 * another release. A result from before the check counted them: missing.
 */
export function toDownload(album) {
  const count = album?.to_download ?? album?.missing
  return Number(count) || 0
}

/**
 * The albums that can still be picked: listed, with songs to download
 * (none only in another version or already in the library), and not
 * queued since.
 */
export function pickable(albums) {
  return (albums || []).filter(
    (album) =>
      !album.queued && !onlyOtherVersions(album) && toDownload(album) > 0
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
    songs += toDownload(album)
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
  const others = result.to_check || []
  const toCheck = others.filter((a) => !gone.has(a.key))
  const removed = new Map(
    [...(result.albums || []), ...others]
      .filter((a) => gone.has(a.key))
      .map((a) => [a.key, a])
  )
  const counts = { ...(result.counts || {}) }
  counts.incomplete = Math.max(
    0,
    (counts.incomplete || 0) - ((result.albums || []).length - albums.length)
  )
  if (result.to_check) {
    counts.other_versions = Math.max(
      0,
      (counts.other_versions || 0) - (others.length - toCheck.length)
    )
    counts.to_check = Math.max(
      0,
      (counts.to_check || 0) -
        [...removed.values()].filter((a) => a.verdict === 'to_check').length
    )
  }
  counts.ignored = (counts.ignored || 0) + removed.size
  return {
    ...result,
    albums,
    ...(result.to_check ? { to_check: toCheck } : {}),
    counts,
  }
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
  return ['incomplete', 'to_check', 'complete', 'not_found', 'failed'].reduce(
    (sum, key) => sum + (counts[key] || 0),
    0
  )
}

/** The counts to show after a check, `[key, count]`, those above zero. */
export function summaryCounts(result) {
  const counts = result?.counts || {}
  return [
    'incomplete',
    'to_check',
    'complete',
    'not_found',
    'failed',
    'ignored',
  ]
    .map((key) => [key, counts[key] || 0])
    .filter(([, count]) => count > 0)
}

/**
 * The section's badge: not checked, how many are incomplete, else how
 * many are to check (nothing to download: neutral), else all good.
 */
export function albumsBadge(result, t) {
  if (!result) return { text: t('doctor.badge.notChecked'), tone: 'neutral' }
  const count = result.counts?.incomplete || 0
  if (count) return { text: t('doctor.albums.badge', { count }), tone: 'warn' }
  const toCheck = result.counts?.to_check || 0
  return toCheck
    ? {
        text: t('doctor.albums.badgeToCheck', { count: toCheck }),
        tone: 'neutral',
      }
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
  if (data?.skipped_held) {
    parts.push(t('doctor.albums.skippedHeld', { count: data.skipped_held }))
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
