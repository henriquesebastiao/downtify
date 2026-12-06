import { describe, expect, it } from 'vitest'
import {
  MAX_REMEMBERED,
  continueWatching,
  filterVideos,
  groupByArtist,
  rememberPlace,
  resumeAt,
  shuffled,
  sortVideos,
  videoTitle,
  watchedShare,
} from '../lib/videoLibrary'

const video = (file, title, artist, added_at, extra = {}) => ({
  file,
  added_at,
  song: { title, artist, album: `${title} (Album)` },
  ...extra,
})

const videos = [
  video('a.mp3', 'Night Drive', 'Nora Vale', '2026-12-01'),
  video('b.mp3', 'Undertow', 'Kenji Aoki', '2026-12-03'),
  video('c.mp3', 'Atlas', 'Nora Vale', '2026-12-02'),
]

describe('sorting and filtering', () => {
  it('sorts by date, title or artist without touching the list', () => {
    expect(sortVideos(videos).map((v) => v.file)).toEqual([
      'b.mp3',
      'c.mp3',
      'a.mp3',
    ])
    expect(sortVideos(videos, 'title').map((v) => v.file)).toEqual([
      'c.mp3',
      'a.mp3',
      'b.mp3',
    ])
    expect(sortVideos(videos, 'artist').map((v) => v.file)).toEqual([
      'b.mp3',
      'c.mp3',
      'a.mp3',
    ])
    expect(videos[0].file).toBe('a.mp3')
  })

  it('filters on every word, across title, artist and album', () => {
    expect(filterVideos(videos, 'nora atlas').map((v) => v.file)).toEqual([
      'c.mp3',
    ])
    expect(filterVideos(videos, 'UNDERTOW (album)')).toHaveLength(1)
    expect(filterVideos(videos, '  ')).toBe(videos)
  })

  it('groups an artist-sorted list under each artist', () => {
    const groups = groupByArtist(sortVideos(videos, 'artist'))
    expect(groups.map((g) => [g.artist, g.videos.length])).toEqual([
      ['Kenji Aoki', 1],
      ['Nora Vale', 2],
    ])
  })

  it('names a video after its song, else its file', () => {
    expect(videoTitle({ file: 'x/03 - Song.mp3' })).toBe('03 - Song')
    expect(videoTitle(videos[0])).toBe('Night Drive')
  })
})

describe('where a video was left', () => {
  it('remembers a place worth resuming only', () => {
    let places = rememberPlace({}, 'a.mp3', 42.4, 200, 1)
    expect(places['a.mp3']).toEqual({ t: 42, d: 200, at: 1 })
    expect(rememberPlace(places, 'a.mp3', 5, 200)).toEqual({})
    expect(rememberPlace(places, 'a.mp3', 195, 200)).toEqual({})
    places = rememberPlace(places, '', 50, 200)
    expect(Object.keys(places)).toEqual(['a.mp3'])
  })

  it('keeps the most recent places only', () => {
    let places = {}
    for (let i = 0; i <= MAX_REMEMBERED; i += 1) {
      places = rememberPlace(places, `${i}.mp3`, 50, 200, i)
    }
    expect(Object.keys(places)).toHaveLength(MAX_REMEMBERED)
    expect(places['0.mp3']).toBeUndefined()
  })

  it('resumes between the start and the end', () => {
    expect(resumeAt({ t: 60, d: 200 })).toBe(60)
    expect(resumeAt({ t: 60, d: 200 }, 61)).toBe(0)
    expect(resumeAt({ t: 3, d: 200 })).toBe(0)
    expect(resumeAt(null, 200)).toBe(0)
    expect(watchedShare({ t: 50, d: 200 })).toBe(0.25)
    expect(watchedShare(undefined)).toBe(0)
  })

  it('lists what to carry on with, latest first', () => {
    const places = {
      'a.mp3': { t: 30, d: 200, at: 5 },
      'c.mp3': { t: 90, d: 200, at: 9 },
      'b.mp3': { t: 2, d: 200, at: 10 },
    }
    expect(continueWatching(videos, places).map((v) => v.file)).toEqual([
      'c.mp3',
      'a.mp3',
    ])
  })
})

it('shuffles every video once', () => {
  const order = shuffled(videos, () => 0)
  expect(order.map((v) => v.file).sort()).toEqual(['a.mp3', 'b.mp3', 'c.mp3'])
  expect(order).not.toBe(videos)
})
