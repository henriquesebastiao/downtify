import { describe, expect, it, vi } from 'vitest'

const {
  getLibrarySummary,
  listPlaylists,
  getPlaylistBatches,
  getLibraryAlbums,
  listTracks,
  getLibraryArtists,
} = vi.hoisted(() => ({
  getLibrarySummary: vi.fn(),
  listPlaylists: vi.fn(),
  getPlaylistBatches: vi.fn(),
  getLibraryAlbums: vi.fn(),
  listTracks: vi.fn(),
  getLibraryArtists: vi.fn(),
}))

vi.mock('/src/model/api', () => ({
  default: {
    onMessage: () => () => {},
    getLibrarySummary,
    listPlaylists,
    getPlaylistBatches,
    getLibraryAlbums,
    listTracks,
    getLibraryArtists,
  },
}))

vi.mock('/src/model/player', () => ({
  usePlayer: () => ({ refreshTracks: () => {}, forgetFiles: () => {} }),
}))

import { useLibrary } from '../model/library.js'

describe('load', () => {
  it('does not wait on the slow playlist batch reports', async () => {
    // GET /api/playlists/batches checks every tracked Spotify track
    // against the disk - seconds on a large library - and only adds
    // badges, so the Library must show without it.
    getLibrarySummary.mockResolvedValue({
      data: { track_count: 3, recent_albums: [] },
    })
    listPlaylists.mockResolvedValue({ data: [] })
    let answerBatches
    getPlaylistBatches.mockReturnValue(
      new Promise((resolve) => {
        answerBatches = resolve
      })
    )

    const library = useLibrary()
    await library.load({ force: true })

    expect(library.loaded.value).toBe(true)
    expect(library.trackCount.value).toBe(3)
    expect(library.batches.value).toEqual([])
    expect(getPlaylistBatches).toHaveBeenCalledTimes(1)

    const report = { spotify_playlist_id: 'abc', status: 'complete' }
    answerBatches({ data: { playlists: [report] } })
    await vi.waitFor(() => {
      expect(library.batches.value).toEqual([report])
    })
  })

  it('keeps the library usable when batch reports fail', async () => {
    getLibrarySummary.mockResolvedValue({ data: { track_count: 1 } })
    listPlaylists.mockResolvedValue({ data: [] })
    getPlaylistBatches.mockRejectedValue(new Error('boom'))

    const library = useLibrary()
    await library.load({ force: true })

    expect(library.loaded.value).toBe(true)
    expect(library.error.value).toBe('')
  })
})

describe('music videos in the summary', () => {
  it('takes their number and size from the summary', async () => {
    getLibrarySummary.mockResolvedValue({
      data: {
        track_count: 3,
        music_video_count: 2,
        music_video_songs: 3,
        music_video_bytes: 4096,
        recent_albums: [],
      },
    })
    listPlaylists.mockResolvedValue({ data: [] })
    getPlaylistBatches.mockResolvedValue({ data: { playlists: [] } })

    const library = useLibrary()
    await library.load({ force: true })

    expect(library.musicVideoCount.value).toBe(2)
    expect(library.musicVideoBytes.value).toBe(4096)
  })

  it('has none when a server says nothing of them', async () => {
    getLibrarySummary.mockResolvedValue({ data: { track_count: 1 } })
    listPlaylists.mockResolvedValue({ data: [] })
    getPlaylistBatches.mockResolvedValue({ data: { playlists: [] } })

    const library = useLibrary()
    await library.load({ force: true })

    expect(library.musicVideoCount.value).toBe(0)
    expect(library.musicVideoBytes.value).toBe(0)
  })
})

describe('load and a page asking for its list at the same time', () => {
  async function freshLibrary() {
    vi.resetModules()
    getLibrarySummary.mockReset()
    listPlaylists.mockReset()
    getPlaylistBatches.mockReset()
    getLibraryAlbums.mockReset()
    listTracks.mockReset()
    getLibraryArtists.mockReset()
    getLibraryArtists.mockResolvedValue({ data: [{ name: 'Ana' }] })
    getPlaylistBatches.mockResolvedValue({ data: { playlists: [] } })
    listPlaylists.mockResolvedValue({ data: [] })
    getLibraryAlbums.mockResolvedValue({ data: [] })
    const { useLibrary: fresh } = await import('../model/library.js')
    return fresh()
  }

  it('does not fetch a list the page just got again', async () => {
    const library = await freshLibrary()
    let answerSummary
    getLibrarySummary.mockReturnValue(
      new Promise((resolve) => {
        answerSummary = resolve
      })
    )

    const loading = library.load()
    await library.ensureAlbums()
    answerSummary({ data: { track_count: 1 } })
    await loading

    expect(getLibraryAlbums).toHaveBeenCalledTimes(1)
  })

  it('has the counts before the playlists answer', async () => {
    // GET /playlists is the slow one of the two on a big library.
    const library = await freshLibrary()
    getLibrarySummary.mockResolvedValue({ data: { track_count: 80000 } })
    let answerPlaylists
    listPlaylists.mockReturnValue(
      new Promise((resolve) => {
        answerPlaylists = resolve
      })
    )
    expect(library.summaryLoaded.value).toBe(false)

    const loading = library.load()
    await vi.waitFor(() => expect(library.summaryLoaded.value).toBe(true))
    expect(library.trackCount.value).toBe(80000)
    expect(library.loaded.value).toBe(false)
    expect(library.loading.value).toBe(true)

    answerPlaylists({ data: [{ name: 'Mix', files: [] }] })
    await loading
    expect(library.loaded.value).toBe(true)
    expect(library.playlists.value.map((p) => p.name)).toEqual(['Mix'])
  })

  it('keeps the counts when the playlists fail', async () => {
    const library = await freshLibrary()
    getLibrarySummary.mockResolvedValue({ data: { track_count: 5 } })
    listPlaylists.mockRejectedValue(new Error('boom'))

    await library.load()

    expect(library.trackCount.value).toBe(5)
    expect(library.loaded.value).toBe(false)
    expect(library.error.value).toBe('boom')
    expect(library.loading.value).toBe(false)
  })

  it('is loading until the last of them has answered', async () => {
    const library = await freshLibrary()
    getLibrarySummary.mockResolvedValue({ data: { track_count: 1 } })
    let answerAlbums
    getLibraryAlbums.mockReturnValue(
      new Promise((resolve) => {
        answerAlbums = resolve
      })
    )

    const albums = library.ensureAlbums()
    await library.load()
    expect(library.loading.value).toBe(true)

    answerAlbums({ data: [] })
    await albums
    expect(library.loading.value).toBe(false)
  })

  it('fetches the lists again on a forced reload', async () => {
    const library = await freshLibrary()
    getLibrarySummary.mockResolvedValue({ data: { track_count: 1 } })

    await library.ensureAlbums()
    await library.load({ force: true })

    expect(getLibraryAlbums).toHaveBeenCalledTimes(2)
  })

  describe('the whole list of songs', () => {
    const NEWEST = [{ file: 'new.mp3', title: 'New', added: 9 }]
    const ALL = [{ file: 'old.mp3', title: 'Old', added: 1 }, ...NEWEST]

    it('starts with the newest songs', async () => {
      const library = await freshLibrary()
      let answerAll
      listTracks.mockImplementation((params) =>
        params?.sort
          ? Promise.resolve({ data: NEWEST })
          : new Promise((resolve) => {
              answerAll = resolve
            })
      )

      const loading = library.ensureTracks({ newestFirst: true })
      await vi.waitFor(() => expect(answerAll).toBeTruthy())
      expect(listTracks.mock.calls[0]).toEqual([{ sort: 'added', limit: 200 }])
      expect(library.newestTracks.value.map((t) => t.title)).toEqual(['New'])
      // Not the library: a page that counts or groups it still waits.
      expect(library.tracks.value).toEqual([])
      expect(library.tracksComplete.value).toBe(false)

      answerAll({ data: ALL })
      await loading
      expect(library.tracks.value).toHaveLength(2)
      expect(library.tracksComplete.value).toBe(true)
      expect(library.newestTracks.value).toEqual([])
    })

    it('answers who has an artist page, so nothing else is asked', async () => {
      // Every row asks as it appears (TrackArtistLinks), the first ones
      // while the whole list is still on its way.
      const library = await freshLibrary()
      let answerAll
      listTracks.mockReturnValue(
        new Promise((resolve) => {
          answerAll = resolve
        })
      )
      const loading = library.ensureTracks()
      const asked = library.ensureArtistPages()
      answerAll({ data: [{ file: 'a.mp3', title: 'A', artist: 'Bo' }] })
      await Promise.all([loading, asked])

      expect(getLibraryArtists).not.toHaveBeenCalled()
      expect(library.hasArtistPage('bo')).toBe(true)
    })

    it('leaves the artist pages to their own list when it fails', async () => {
      const library = await freshLibrary()
      listTracks.mockRejectedValue(new Error('boom'))
      const loading = library.ensureTracks().catch(() => {})
      await library.ensureArtistPages()
      await loading
      expect(library.hasArtistPage('ana')).toBe(true)
    })

    it('still comes when the newest ones fail', async () => {
      const library = await freshLibrary()
      listTracks.mockImplementation((params) =>
        params?.sort
          ? Promise.reject(new Error('boom'))
          : Promise.resolve({ data: ALL })
      )

      await library.ensureTracks({ newestFirst: true })
      expect(library.tracks.value).toHaveLength(2)
    })

    it('is asked for alone when it is here already, or on a reload', async () => {
      const library = await freshLibrary()
      listTracks.mockResolvedValue({ data: ALL })

      await library.ensureTracks()
      await library.ensureTracks({ newestFirst: true })
      expect(listTracks).toHaveBeenCalledTimes(1)
      await library.ensureTracks({ newestFirst: true, force: true })
      expect(listTracks.mock.calls).toEqual([[], []])
    })
  })
})
