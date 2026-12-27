import { beforeEach, describe, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({
  onMessage: vi.fn(),
  changeCover: vi.fn(),
  listTracks: vi.fn(),
  getLibrarySummary: vi.fn(),
  listPlaylists: vi.fn(),
  getPlaylistBatches: vi.fn(),
}))
const player = vi.hoisted(() => ({ refreshTracks: vi.fn() }))
vi.mock('/src/model/api', () => ({ default: api }))
vi.mock('/src/model/player', () => ({ usePlayer: () => player }))

import {
  coverQuery,
  coverSourceName,
  coverTargetForAlbum,
  coverTargetForTrack,
  failureReasons,
} from '../lib/changeCover.js'
import { normalizeTrack } from '../lib/library.js'
import { coverURL, sizedCoverURL } from '../lib/paths.js'
import { useChangeCover } from '../model/changeCover.js'
import { useLibrary } from '../model/library.js'

const ROWS = ['One', 'Two', 'Three'].map((title, i) => ({
  file: `Ana Luz/${title}.opus`,
  title,
  artist: 'Ana Luz',
  album: i < 2 ? 'Blue Hour' : '',
  has_cover: i < 2,
  added: 100 + i,
}))

describe('cover addresses', () => {
  it('change when the file does', () => {
    const [track] = ROWS.map(normalizeTrack)

    expect(track.cover).toBe('/cover?file=Ana%20Luz%2FOne.opus&v=100')
    expect(sizedCoverURL(track.cover, 300)).toBe(`${track.cover}&size=300`)
    expect(coverURL('a.mp3')).toBe('/cover?file=a.mp3')
  })
})

describe('what the dialog is for', () => {
  const tracks = ROWS.map(normalizeTrack)

  it('searches for the album of a song, or the song without one', () => {
    expect(coverQuery(coverTargetForTrack(tracks[0]))).toBe('Ana Luz Blue Hour')
    expect(coverQuery(coverTargetForTrack(tracks[2]))).toBe('Ana Luz Three')
  })

  it('takes every song of an album', () => {
    const album = {
      title: 'Blue Hour',
      artist: 'Ana Luz',
      cover: tracks[0].cover,
      tracks: tracks.slice(0, 2),
    }

    expect(coverTargetForAlbum(album)).toMatchObject({
      files: [ROWS[0].file, ROWS[1].file],
      name: 'Blue Hour',
      whole: true,
    })
  })

  it('names sources and says each reason once', () => {
    expect(coverSourceName('itunes', 'Link')).toBe('iTunes')
    expect(coverSourceName('link', 'Link')).toBe('Link')
    expect(
      failureReasons([
        { file: 'a', error: 'Read-only file' },
        { file: 'b', error: 'Read-only file' },
        { file: 'c', error: 'File not found' },
      ])
    ).toBe('Read-only file; File not found')
  })
})

describe('changing a cover', () => {
  const library = useLibrary()
  const dialog = useChangeCover()

  beforeEach(async () => {
    vi.clearAllMocks()
    api.listTracks.mockResolvedValue({ data: ROWS.slice(0, 2) })
    api.getLibrarySummary.mockResolvedValue({ data: {} })
    api.listPlaylists.mockResolvedValue({ data: [] })
    api.getPlaylistBatches.mockResolvedValue({ data: {} })
    await library.loadArtistTracks('Ana Luz')
  })

  it('shows the new picture without loading the songs again', async () => {
    const [one, two] = library.tracks.value
    dialog.openTrack(one)
    api.changeCover.mockResolvedValue({
      data: { changed: [{ file: one.file, added: 900 }], failed: [] },
    })
    api.listTracks.mockClear()

    await dialog.save('https://img.example/a.jpg')

    expect(api.changeCover).toHaveBeenCalledWith(
      [one.file],
      'https://img.example/a.jpg'
    )
    expect(library.tracks.value[0].cover).toBe(coverURL(one.file, 900))
    expect(library.tracks.value[1]).toBe(two)
    expect(api.listTracks).not.toHaveBeenCalled()
    expect(player.refreshTracks).toHaveBeenCalled()
  })

  it('leaves everything as it is when nothing changed', async () => {
    const before = library.tracks.value
    dialog.openTrack(before[0])
    const data = {
      changed: [],
      failed: [{ file: before[0].file, error: 'Read-only file' }],
    }
    api.changeCover.mockResolvedValue({ data })

    expect(await dialog.save('data:image/png;base64,AA')).toEqual(data)
    expect(library.tracks.value).toBe(before)
    expect(api.getLibrarySummary).not.toHaveBeenCalled()
  })

  it('opens for songs and albums that have files', () => {
    dialog.close()
    dialog.openTrack({ title: 'Streamed' })
    dialog.openAlbum({ title: 'Empty', tracks: [] })
    expect(dialog.target.value).toBeNull()
  })
})
