import { describe, expect, it } from 'vitest'
import { t } from '../i18n'
import {
  albumsBadge,
  checkedCount,
  downloadPayload,
  downloadToast,
  editionLabel,
  heldNote,
  markQueued,
  missingAlbums,
  otherVersionAlbums,
  pickable,
  scopeOptions,
  selectionCounts,
  settleKept,
  stillPicked,
  summaryCounts,
  toDownload,
  viewOptions,
  withoutAlbums,
} from '../lib/incompleteAlbums'

const album = (key, missing, extra = {}) => ({
  key,
  artist: `Artist ${key}`,
  title: `Album ${key}`,
  owned: 2,
  total: 2 + missing,
  missing,
  edition: { source: 'deezer', id: 100 + missing, title: `Album ${key}` },
  ...extra,
})

const result = {
  scanned_at: '2026-12-04T10:00:00Z',
  scope: { min_songs: 2, compilations: false },
  albums: [album('a', 1), album('b', 4), album('c', 2, { queued: 2 })],
  counts: {
    albums: 40,
    in_scope: 12,
    incomplete: 3,
    complete: 5,
    not_found: 2,
    failed: 1,
    ignored: 1,
    left: 0,
  },
  lookups: { looked_up: 4, kept: 7, requests: 13 },
}

describe('incomplete albums', () => {
  it('offers every album, or at least 2 or 3 songs', () => {
    expect(scopeOptions(t)).toEqual([
      { value: 1, label: 'Every album' },
      { value: 2, label: 'At least 2 songs' },
      { value: 3, label: 'At least 3 songs' },
    ])
  })

  it('labels an edition with its title, year and catalogue', () => {
    expect(
      editionLabel({
        title: 'Mezzanine',
        edition: {
          title: 'Mezzanine (Remastered)',
          year: '2019',
          source: 'youtube',
        },
      })
    ).toBe('Mezzanine (Remastered) · 2019 · YouTube Music')
    // The album's own title isn't repeated.
    expect(
      editionLabel({
        title: 'Dummy',
        edition: { title: 'dummy', year: '1994', source: 'deezer' },
      })
    ).toBe('1994 · Deezer')
  })

  it('counts and sends only picked albums not queued since', () => {
    const picked = new Set(['a', 'b', 'c', 'gone'])
    expect(pickable(result.albums).map((a) => a.key)).toEqual(['a', 'b'])
    expect(selectionCounts(result.albums, picked)).toEqual({
      albums: 2,
      songs: 5,
    })
    expect(downloadPayload(result.albums, picked)).toEqual([
      {
        artist: 'Artist a',
        album: 'Album a',
        edition: { source: 'deezer', id: '101' },
      },
      {
        artist: 'Artist b',
        album: 'Album b',
        edition: { source: 'deezer', id: '104' },
      },
    ])
    expect([...stillPicked(picked, result.albums)]).toEqual(['a', 'b'])
  })

  it('has nothing to download for an album that only has other versions', () => {
    // Two songs short as the edition has them; both are there, in
    // another version.
    const albums = [
      album('a', 1, { other_version: 1 }),
      album('d', 0, { total: 4, other_version: 2 }),
    ]
    const picked = new Set(['a', 'd'])
    expect(pickable(albums).map((a) => a.key)).toEqual(['a'])
    expect(selectionCounts(albums, picked)).toEqual({ albums: 1, songs: 1 })
    expect(downloadPayload(albums, picked).map((a) => a.album)).toEqual([
      'Album a',
    ])
    expect([...stillPicked(picked, albums)]).toEqual(['a'])
  })

  it('takes albums out as the server does when they are set aside', () => {
    const next = withoutAlbums(result, ['b'])
    expect(next.albums.map((a) => a.key)).toEqual(['a', 'c'])
    expect(next.counts.incomplete).toBe(2)
    expect(next.counts.ignored).toBe(2)
    expect(result.albums).toHaveLength(3)
  })

  it('marks the albums just queued', () => {
    const next = markQueued(result, { a: 1 })
    expect(next.albums.map((a) => a.queued)).toEqual([1, undefined, 2])
    expect(result.albums[0].queued).toBeUndefined()
  })

  it('sums up a check', () => {
    expect(checkedCount(result)).toBe(11)
    expect(summaryCounts(result)).toEqual([
      ['incomplete', 3],
      ['complete', 5],
      ['not_found', 2],
      ['failed', 1],
      ['ignored', 1],
    ])
    expect(albumsBadge(null, t)).toEqual({
      text: 'Not checked',
      tone: 'neutral',
    })
    expect(albumsBadge(result, t)).toEqual({
      text: '3 incomplete',
      tone: 'warn',
    })
    expect(albumsBadge({ ...result, counts: { incomplete: 0 } }, t).tone).toBe(
      'accent'
    )
    expect(t('doctor.albums.checked', { count: 12000, when: 'now' })).toBe(
      'Checked 12,000 albums · now'
    )
  })

  it('says what a download queued, skipped and could not queue', () => {
    expect(
      downloadToast({ queued: 6, albums: 2, skipped_owned: 0, failed: [] }, t)
    ).toEqual({ text: 'Songs queued: 6 (albums: 2).', kind: 'success' })
    const mixed = downloadToast(
      {
        queued: 3,
        albums: 1,
        skipped_owned: 1,
        failed: [{ album: 'Dummy', error: 'albums_check_again' }],
      },
      t
    )
    expect(mixed.kind).toBe('info')
    expect(mixed.text).toBe(
      'Songs queued: 3 (albums: 1). Already in the library since the check: 1. Not queued: Dummy (check again first).'
    )
  })
})

// A check with "to check": Dummy lacks a song and has one in another
// version; Moon Safari lacks nothing else.
const DUMMY = album('dummy', 1, {
  verdict: 'incomplete',
  other_version: 1,
  other_at: [1],
  other_files: ['Portishead/Dummy/Sour Times.mp3'],
  kept: 0,
})
const SAFARI = album('safari', 0, {
  verdict: 'to_check',
  other_version: 1,
  other_at: [1],
  other_files: ['Air/Moon Safari/Sexy Boy.mp3'],
  kept: 0,
})
const checked = {
  ...result,
  albums: [DUMMY],
  to_check: [SAFARI, DUMMY],
  counts: {
    ...result.counts,
    incomplete: 1,
    to_check: 1,
    other_versions: 2,
    complete: 5,
    kept: 0,
  },
}

describe('albums to check', () => {
  it('lists missing songs and other versions apart', () => {
    expect(missingAlbums(checked).map((a) => a.key)).toEqual(['dummy'])
    expect(otherVersionAlbums(checked).map((a) => a.key)).toEqual([
      'safari',
      'dummy',
    ])
    expect(viewOptions(checked, t)).toEqual([
      { value: 'missing', label: 'Missing songs (1)' },
      { value: 'other', label: 'Other versions (2)' },
    ])
  })

  it('reads a check from before "to check"', () => {
    const old = { albums: [album('a', 1), SAFARI], counts: {} }
    expect(missingAlbums(old).map((a) => a.key)).toEqual(['a'])
    expect(otherVersionAlbums(old).map((a) => a.key)).toEqual(['safari'])
  })

  it('counts albums to check, and its badge stays calm', () => {
    expect(summaryCounts(checked)).toContainEqual(['to_check', 1])
    expect(checkedCount(checked)).toBe(1 + 1 + 5 + 2 + 1)
    const onlyToCheck = {
      ...checked,
      counts: { ...checked.counts, incomplete: 0 },
    }
    expect(albumsBadge(onlyToCheck, t)).toEqual({
      text: '1 to check',
      tone: 'neutral',
    })
  })

  it('counts a kept version as the album’s song at once', () => {
    const settled = settleKept(checked, ['/Air/Moon Safari/Sexy Boy.mp3'])
    expect(settled.to_check.map((a) => a.key)).toEqual(['dummy'])
    expect(settled.counts).toMatchObject({
      to_check: 0,
      complete: 6,
      other_versions: 1,
      kept: 1,
    })
    const both = settleKept(checked, [
      'Air/Moon Safari/Sexy Boy.mp3',
      'Portishead/Dummy/Sour Times.mp3',
    ])
    expect(both.to_check).toEqual([])
    expect(both.albums[0]).toMatchObject({
      verdict: 'incomplete',
      owned: 3,
      missing: 1,
      other_version: 0,
      kept: 1,
    })
    // The check itself is left as it was; nothing kept, nothing new.
    expect(checked.to_check).toHaveLength(2)
    expect(settleKept(checked, [])).toBe(checked)
    expect(settleKept(checked, ['elsewhere.mp3'])).toBe(checked)
  })

  it('takes a set-aside album off both lists', () => {
    const left = withoutAlbums(checked, ['safari', 'dummy'])
    expect(left.albums).toEqual([])
    expect(left.to_check).toEqual([])
    expect(left.counts).toMatchObject({
      incomplete: 0,
      to_check: 0,
      other_versions: 0,
      ignored: 3,
    })
  })
})

describe('songs Download leaves out', () => {
  const held = album('h', 3, { held: 2, taken: 1, to_download: 0 })
  const some = album('s', 3, { held: 1, to_download: 2 })
  const other = album('o', 3, {
    taken: 3,
    tracklist_differs: true,
    to_download: 0,
  })

  it('picks only albums with something to download', () => {
    expect(pickable([held, some, other]).map((a) => a.key)).toEqual(['s'])
  })

  it('counts only the songs Download fetches', () => {
    expect(selectionCounts([held, some], new Set(['h', 's']))).toEqual({
      albums: 1,
      songs: 2,
    })
  })

  it('takes the missing songs from a check made before', () => {
    expect(toDownload(album('x', 3))).toBe(3)
  })

  it('says what is left out', () => {
    expect(heldNote(held, t)).toBe(
      '2 already in your library · 1 at a number another song of the album holds'
    )
    expect(heldNote(other, t)).toBe(
      'This edition’s track list doesn’t fit your files: review it to pick another.'
    )
    expect(heldNote(album('x', 3), t)).toBe('')
  })

  it('counts the songs left out after a download', () => {
    const { text } = downloadToast(
      { queued: 2, albums: 1, skipped_held: 3, failed: [] },
      t
    )
    expect(text).toContain('Left out, you’d have them twice: 3.')
  })
})
