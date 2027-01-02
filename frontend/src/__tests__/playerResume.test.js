import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('/src/model/streamResolve', () => ({
  resolveTrackUrl: vi.fn(),
  warmServerCache: vi.fn(),
}))

const audios = vi.hoisted(() => ({ list: [] }))

function stubAudio() {
  const handlers = {}
  const audio = {
    src: '',
    currentTime: 0,
    duration: 0,
    volume: 1,
    playbackRate: 1,
    buffered: { length: 0, end: () => 0 },
    play: vi.fn(() => Promise.resolve()),
    pause: vi.fn(),
    removeAttribute: vi.fn(),
    addEventListener: vi.fn((event, fn) => {
      handlers[event] = fn
    }),
    fire: (event) => handlers[event]?.(),
  }
  audios.list.push(audio)
  return audio
}

const lib = (title) => ({
  file: `${title}.mp3`,
  title,
  artist: 'Artist',
  url: `/downloads/${title}.mp3`,
})

describe('resumeQueue ("Continue here")', () => {
  let player

  beforeEach(async () => {
    vi.resetModules()
    audios.list.length = 0
    globalThis.window = {
      innerWidth: 1280,
      addEventListener: () => {},
      location: { protocol: 'http:', hostname: 'localhost', port: '' },
    }
    globalThis.localStorage = {
      getItem: () => null,
      setItem: () => {},
      removeItem: () => {},
    }
    globalThis.Audio = function () {
      return stubAudio()
    }
    player = (await import('../model/player.js')).usePlayer()
  })

  it('plays the queue from the given song, at the given time', async () => {
    player.resumeQueue([lib('A'), lib('B'), lib('C')], { index: 1, at: 42 })
    expect(player.currentTrack.value.title).toBe('B')
    expect(player.currentTime.value).toBe(42)
    const audio = audios.list[0]
    expect(audio.src).toBe('/downloads/B.mp3')
    audio.duration = 200
    audio.fire('loadedmetadata')
    expect(audio.currentTime).toBe(42)
    expect(player.playlist.value.map((t) => t.title)).toEqual(['A', 'B', 'C'])
  })

  // WebKit only finishes a jump made before the first play on iOS when the
  // page asked for no more than the metadata.
  it.each([
    ['iPhone', 'metadata'],
    ['desktop', 'auto'],
  ])('restores the last position on %s', async (userAgent, preload) => {
    vi.stubGlobal('navigator', { userAgent })
    const saved = { tracks: [lib('A')], index: 0, time: 42 }
    localStorage.getItem = (key) =>
      key === 'downtify-player-session' ? JSON.stringify(saved) : null
    vi.resetModules()
    await import('../model/player.js')
    vi.unstubAllGlobals()
    const audio = audios.list.at(-1)
    audio.duration = 200
    audio.fire('loadedmetadata')
    expect(audio.currentTime).toBe(42)
    expect(audio.preload).toBe(preload)
  })

  it('does nothing with an empty queue', () => {
    player.resumeQueue([], { index: 0, at: 10 })
    expect(player.currentTrack.value).toBeNull()
    expect(player.currentTime.value).toBe(0)
  })

  it('adoptQueue swaps the queue under the song without touching the audio', () => {
    player.resumeQueue([lib('B')], { index: 0, at: 5 })
    const audio = audios.list[0]
    audio.src = '/downloads/B.mp3'
    audio.removeAttribute.mockClear()
    player.adoptQueue([lib('A'), lib('B'), lib('C')], 1)
    expect(player.playlist.value.map((t) => t.title)).toEqual(['A', 'B', 'C'])
    expect(player.currentIndex.value).toBe(1)
    expect(player.currentTrack.value.title).toBe('B')
    expect(audio.src).toBe('/downloads/B.mp3')
    expect(audio.removeAttribute).not.toHaveBeenCalled()
    player.adoptQueue([lib('A')], 3)
    expect(player.playlist.value).toHaveLength(3)
  })
})
