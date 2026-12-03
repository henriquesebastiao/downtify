import { describe, expect, it } from 'vitest'

import {
  completionSongs,
  completionState,
  editionCounts,
  editionOptions,
  missingKeys,
  trackKey,
} from '../lib/albumCompletion'

// What GET /api/library/albums/complete sends for one edition: the
// tracks already carry the library album's names.
function track(name, number, owned, extra = {}) {
  return {
    song_id: `deezer-${number}`,
    name,
    artists: ['Massive Attack'],
    album_name: 'Mezzanine',
    album_artist: 'Massive Attack',
    track_number: number,
    duration: 300,
    owned,
    ...(owned ? { library_file: `Massive Attack/Mezzanine/${name}.mp3` } : {}),
    ...extra,
  }
}

const EDITION = {
  source: 'deezer',
  id: '1',
  title: 'Mezzanine (Remastered)',
  year: '2019',
  track_count: 4,
  owned_count: 2,
  tracks: [
    track('Angel', 1, true),
    track('Risingson', 2, false),
    track('Teardrop', 3, true),
    track('Inertia Creeps', 4, false),
  ],
}
const COMPLETE = {
  ...EDITION,
  id: '2',
  tracks: EDITION.tracks.map((t) => ({ ...t, owned: true })),
}

describe('editionCounts', () => {
  it('counts what the library has of the edition', () => {
    expect(editionCounts(EDITION)).toEqual({ owned: 2, total: 4, missing: 2 })
    expect(editionCounts(null)).toEqual({ owned: 0, total: 0, missing: 0 })
  })
})

describe('missingKeys', () => {
  it('ticks only the songs the library lacks', () => {
    expect([...missingKeys(EDITION)]).toEqual([
      trackKey(EDITION.tracks[1], 1),
      trackKey(EDITION.tracks[3], 3),
    ])
    expect(missingKeys(COMPLETE).size).toBe(0)
  })

  it('keeps two listings of one song apart', () => {
    const twice = {
      tracks: [track('Angel', 1, false), track('Angel', 1, false)],
    }
    expect(missingKeys(twice).size).toBe(2)
  })
})

describe('completionSongs', () => {
  it('sends the ticked songs in the edition order, as the server tagged them', () => {
    const selected = new Set([
      trackKey(EDITION.tracks[3], 3),
      trackKey(EDITION.tracks[1], 1),
    ])
    const songs = completionSongs(EDITION, selected)
    expect(songs.map((song) => song.name)).toEqual([
      'Risingson',
      'Inertia Creeps',
    ])
    expect(songs[0]).toMatchObject({
      album_name: 'Mezzanine',
      album_artist: 'Massive Attack',
      track_number: 2,
      downtify_track_order: 1,
    })
    expect(songs[0]).not.toHaveProperty('owned')
    expect(songs[0]).not.toHaveProperty('library_file')
    // The response itself is left as it was.
    expect(EDITION.tracks[1].owned).toBe(false)
  })

  it('never sends a song the library has, even if ticked', () => {
    const selected = new Set(
      EDITION.tracks.map((song, index) => trackKey(song, index))
    )
    expect(completionSongs(EDITION, selected).map((s) => s.name)).toEqual([
      'Risingson',
      'Inertia Creeps',
    ])
    expect(completionSongs(EDITION, new Set())).toEqual([])
    expect(completionSongs(null, selected)).toEqual([])
  })
})

describe('completionState', () => {
  const found = { candidates: [EDITION], partial: false }

  it('waits for the answer', () => {
    expect(completionState({ loading: true })).toBe('loading')
    expect(completionState({})).toBe('loading')
  })

  it('shows a failure', () => {
    expect(completionState({ error: 'Could not reach Deezer' })).toBe('error')
  })

  it('tells not found, complete and missing apart', () => {
    expect(
      completionState({ result: { candidates: [] }, candidate: undefined })
    ).toBe('notFound')
    expect(completionState({ result: found, candidate: EDITION })).toBe(
      'missing'
    )
    expect(completionState({ result: found, candidate: COMPLETE })).toBe(
      'complete'
    )
  })
})

describe('editionOptions', () => {
  it('names each edition by title, year and length', () => {
    const t = (key, { count }) => `${count} tracks`
    expect(
      editionOptions(
        [EDITION, { title: 'Mezzanine (Deluxe)', year: '', track_count: 24 }],
        t
      )
    ).toEqual([
      { value: 0, label: 'Mezzanine (Remastered) · 2019 · 4 tracks' },
      { value: 1, label: 'Mezzanine (Deluxe) · 24 tracks' },
    ])
  })
})
