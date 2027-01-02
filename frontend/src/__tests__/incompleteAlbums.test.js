import { describe, expect, it } from 'vitest'
import { t } from '../i18n'
import {
  albumsBadge,
  checkedCount,
  downloadPayload,
  downloadToast,
  editionLabel,
  markQueued,
  pickable,
  scopeOptions,
  selectionCounts,
  stillPicked,
  summaryCounts,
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
