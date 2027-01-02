import { describe, expect, it } from 'vitest'

import { t } from '../i18n'
import {
  completionSongs,
  completionState,
  editionCounts,
  editionOptions,
  missingKeys,
  otherVersionNote,
  otherVersionTrack,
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

// "Risingson" is there, at its place, in another length: the audio of
// its video instead of the album track.
const OTHER_FILE = 'Massive Attack/Mezzanine/02 - Risingson.opus'
const OTHER = {
  ...EDITION,
  id: '3',
  tracks: EDITION.tracks.map((t, index) =>
    index === 1
      ? { ...t, other_version: { library_file: OTHER_FILE, duration: 313.4 } }
      : t
  ),
}
const ONLY_OTHER = {
  ...OTHER,
  id: '4',
  tracks: OTHER.tracks.map((t, index) =>
    index === 3 ? { ...t, owned: true } : t
  ),
}

describe('editionCounts', () => {
  it('counts what the library has of the edition', () => {
    expect(editionCounts(EDITION)).toEqual({
      owned: 2,
      total: 4,
      missing: 2,
      otherVersion: 0,
    })
    expect(editionCounts(null)).toEqual({
      owned: 0,
      total: 0,
      missing: 0,
      otherVersion: 0,
    })
  })

  it('counts a song in another version as neither there nor missing', () => {
    expect(editionCounts(OTHER)).toEqual({
      owned: 2,
      total: 4,
      missing: 1,
      otherVersion: 1,
    })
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

  it('leaves a song the album has in another version unticked', () => {
    expect([...missingKeys(OTHER)]).toEqual([trackKey(OTHER.tracks[3], 3)])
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

  it('sends a song in another version only when it is ticked, as a song', () => {
    const key = trackKey(OTHER.tracks[1], 1)
    const [song] = completionSongs(OTHER, new Set([key]))
    expect(song.name).toBe('Risingson')
    expect(song).not.toHaveProperty('other_version')
    expect(OTHER.tracks[1].other_version.library_file).toBe(OTHER_FILE)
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

  it('does not call an album complete over a song in another version', () => {
    expect(completionState({ result: found, candidate: ONLY_OTHER })).toBe(
      'missing'
    )
  })
})

describe('otherVersionTrack', () => {
  it('is the library file as a track, for Replace audio', () => {
    expect(otherVersionTrack(OTHER.tracks[1])).toMatchObject({
      file: OTHER_FILE,
      title: 'Risingson',
      artists: ['Massive Attack'],
      album: 'Mezzanine',
      duration: 313.4,
    })
    expect(otherVersionTrack(OTHER.tracks[0])).toBeNull()
    expect(otherVersionTrack(null)).toBeNull()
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

describe('otherVersionNote', () => {
  it('names both lengths: the file\u2019s and the listed one', () => {
    expect(otherVersionNote(OTHER.tracks[1], t)).toBe(
      '5:13 instead of 5:00: another version in your library'
    )
    expect(otherVersionNote(OTHER.tracks[0], t)).toBe('')
  })
})
