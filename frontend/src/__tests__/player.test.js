import {
  afterEach,
  beforeAll,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from 'vitest'

// player.js reads localStorage at module load time (to restore the
// saved volume), which doesn't exist in Vitest's default (non-browser)
// environment — stub it before dynamically importing the module,
// rather than adding a jsdom/happy-dom dependency just for this test.
let trackInfoFromFile

beforeAll(async () => {
  // player.js now reaches the API client (stream resolving), which reads
  // `window.location` on load - stub it like the volume cases below do.
  globalThis.window = {
    innerWidth: 1280,
    location: { protocol: 'http:', hostname: 'localhost', port: '' },
  }
  globalThis.localStorage = {
    getItem: () => null,
    setItem: () => {},
  }
  ;({ trackInfoFromFile } = await import('../model/player.js'))
})

describe('trackInfoFromFile', () => {
  it('parses "Artist - Title" for a file at the library root', () => {
    const track = trackInfoFromFile('The Night Owls - Do I Still Recall.mp3')
    expect(track.artist).toBe('The Night Owls')
    expect(track.title).toBe('Do I Still Recall')
  })

  it('does not leak the playlist folder into the artist', () => {
    // The bug: parsing the whole path found the first " - " in
    // "My Playlist/Artist - Title.mp3" *before* the real one, so the
    // artist came out as "My Playlist/Artist" instead of "Artist".
    const track = trackInfoFromFile(
      'My Playlist/The Night Owls - Do I Still Recall.mp3'
    )
    expect(track.artist).toBe('The Night Owls')
    expect(track.title).toBe('Do I Still Recall')
  })

  it('strips a nested Artist/Album organize-by-* folder too', () => {
    const track = trackInfoFromFile(
      'The Night Owls/Some Album/The Night Owls - Do I Still Recall.mp3'
    )
    expect(track.artist).toBe('The Night Owls')
    expect(track.title).toBe('Do I Still Recall')
  })

  it('is unaffected by a folder name that itself contains " - "', () => {
    const track = trackInfoFromFile('My Playlist - 2026/Artist - Title.mp3')
    expect(track.artist).toBe('Artist')
    expect(track.title).toBe('Title')
  })

  it('only splits on the first " - ", keeping the rest in the title', () => {
    const track = trackInfoFromFile('Artist - Title - Remix.mp3')
    expect(track.artist).toBe('Artist')
    expect(track.title).toBe('Title - Remix')
  })

  it('falls back to the whole basename as the title when there is no " - "', () => {
    const track = trackInfoFromFile('My Playlist/Standalone Track.mp3')
    expect(track.artist).toBe('')
    expect(track.title).toBe('Standalone Track')
  })

  it('keeps the full relative path (with folder) in the file field', () => {
    const track = trackInfoFromFile('My Playlist/Artist - Title.mp3')
    expect(track.file).toBe('My Playlist/Artist - Title.mp3')
  })

  it('serves downloads-folder tracks from the /downloads mount', () => {
    const track = trackInfoFromFile('My Playlist/Artist - Title.mp3')
    expect(track.url).toBe('/downloads/My%20Playlist/Artist%20-%20Title.mp3')
  })

  it('serves slskd tracks left in place through /media', () => {
    const track = trackInfoFromFile('slskd/Some User/Artist - Title #1.flac')
    expect(track.url).toBe(
      '/media/slskd/Some%20User/Artist%20-%20Title%20%231.flac'
    )
  })
})

// player.js also reads `window.innerWidth` at module load time to decide
// the initial volume — each case needs a fresh module instance (isolated
// via vi.resetModules()) with its own `window`/`localStorage` stub,
// rather than the shared one `trackInfoFromFile`'s tests import once.
describe('usePlayer initial volume', () => {
  beforeEach(() => {
    vi.resetModules()
  })

  afterEach(() => {
    delete globalThis.window
  })

  it('starts at max volume on a mobile-width viewport, ignoring a saved level', async () => {
    globalThis.window = {
      innerWidth: 375,
      matchMedia: (query) => ({ matches: query === '(pointer: coarse)' }),
      location: { protocol: 'http:', hostname: 'localhost', port: '' },
    }
    globalThis.localStorage = { getItem: () => '0.3', setItem: () => {} }
    const { usePlayer } = await import('../model/player.js')
    expect(usePlayer().volume.value).toBe(1)
  })

  it('restores the saved volume in a narrow window with a mouse', async () => {
    // A browser's side panel: no hardware buttons, but the player's own.
    globalThis.window = {
      innerWidth: 375,
      matchMedia: (query) => ({ matches: query === '(pointer: fine)' }),
      location: { protocol: 'http:', hostname: 'localhost', port: '' },
    }
    globalThis.localStorage = { getItem: () => '0.3', setItem: () => {} }
    const { usePlayer } = await import('../model/player.js')
    expect(usePlayer().volume.value).toBe(0.3)
  })

  it('restores the saved volume on a desktop-width viewport', async () => {
    globalThis.window = {
      innerWidth: 1280,
      location: { protocol: 'http:', hostname: 'localhost', port: '' },
    }
    globalThis.localStorage = { getItem: () => '0.3', setItem: () => {} }
    const { usePlayer } = await import('../model/player.js')
    expect(usePlayer().volume.value).toBe(0.3)
  })
})

// Queue editing, driven through a fake <audio> element.
class FakeAudio {
  constructor() {
    this.src = ''
    this.currentTime = 0
    this.paused = true
    this.listeners = {}
  }
  addEventListener(name, fn) {
    this.listeners[name] = fn
  }
  play() {
    this.paused = false
    this.listeners.play?.()
    return Promise.resolve()
  }
  pause() {
    this.paused = true
    this.listeners.pause?.()
  }
  removeAttribute() {
    this.src = ''
  }
}

describe('usePlayer queue', () => {
  let player
  const titles = () => player.playlist.value.map((t) => t.title)
  const upcoming = () => player.upcoming.value.map((u) => u.track.title)

  beforeEach(async () => {
    vi.resetModules()
    globalThis.window = {
      innerWidth: 1280,
      location: { protocol: 'http:', hostname: 'localhost', port: '' },
      addEventListener: () => {},
    }
    globalThis.localStorage = { getItem: () => null, setItem: () => {} }
    globalThis.Audio = FakeAudio
    const { usePlayer } = await import('../model/player.js')
    player = usePlayer()
    player.setPlaylist(['A - One.mp3', 'A - Two.mp3', 'A - Three.mp3'], {
      startIndex: 0,
      context: { type: 'album', title: 'Numbers' },
    })
  })

  afterEach(() => {
    delete globalThis.Audio
  })

  it('plays from the chosen track and remembers where from', () => {
    expect(player.currentTrack.value.title).toBe('One')
    expect(player.isPlaying.value).toBe(true)
    expect(player.context.value.title).toBe('Numbers')
    expect(upcoming()).toEqual(['Two', 'Three'])
  })

  it('queues tracks next or last', () => {
    player.enqueue(['B - Last.mp3'])
    player.playNext(['B - Next.mp3'])
    expect(upcoming()).toEqual(['Next', 'Two', 'Three', 'Last'])
    expect(player.currentTrack.value.title).toBe('One')
  })

  it('reorders without losing the current track', () => {
    player.playAt(1)
    player.moveTrack(0, 2)
    expect(titles()).toEqual(['Two', 'Three', 'One'])
    expect(player.currentTrack.value.title).toBe('Two')
    expect(upcoming()).toEqual(['Three', 'One'])
  })

  it('removes an upcoming track', () => {
    player.removeAt(2)
    expect(titles()).toEqual(['One', 'Two'])
    expect(player.currentTrack.value.title).toBe('One')
  })

  it('moves on when the playing track is removed', () => {
    player.removeAt(0)
    expect(player.currentTrack.value.title).toBe('Two')
  })

  it('keeps the shuffled order when an upcoming track is removed', () => {
    const files = Array.from({ length: 12 }, (_, i) => `A - T${i}.mp3`)
    player.setPlaylist(files, { startIndex: 0, context: null })
    player.toggleShuffle()
    const before = upcoming()
    const gone = player.upcoming.value[3]
    player.removeAt(gone.index)
    expect(upcoming()).toEqual(before.filter((t) => t !== gone.track.title))
    expect(player.currentTrack.value.title).toBe('T0')
  })

  it('plays the next shuffled track when the playing one is removed', () => {
    const files = Array.from({ length: 12 }, (_, i) => `A - T${i}.mp3`)
    player.setPlaylist(files, { startIndex: 0, context: null })
    player.toggleShuffle()
    const [next, ...rest] = upcoming()
    player.removeAt(player.currentIndex.value)
    expect(player.currentTrack.value.title).toBe(next)
    expect(upcoming()).toEqual(rest)
  })

  it('drops deleted files from the queue', () => {
    player.forgetFiles(['A - Two.mp3'])
    expect(titles()).toEqual(['One', 'Three'])
  })

  it('clears what is left to play', () => {
    player.clearUpcoming()
    expect(titles()).toEqual(['One'])
    expect(upcoming()).toEqual([])
  })

  it('keeps the volume through a sync alignment and a song change', () => {
    const saved = []
    globalThis.localStorage.setItem = (key, value) => saved.push([key, value])
    player.setVolume(0.3)
    expect(player.volume.value).toBe(0.3)
    expect(saved).toContainEqual(['downtify-player-volume', '0.3'])
    // What a follower's alignment does: speed and seeks only.
    player.setRateOverride(1.02)
    player.seek(5)
    player.setRateOverride(null)
    player.next()
    expect(player.volume.value).toBe(0.3)
    expect(player.getAudio().volume).toBe(0.3)
  })

  it('stops after the last track unless repeating', () => {
    player.playAt(2)
    player.next()
    expect(player.isPlaying.value).toBe(false)
    player.setRepeat('all')
    player.next()
    expect(player.currentTrack.value.title).toBe('One')
  })

  it('keeps the current track first when shuffling', () => {
    player.playAt(1)
    player.setShuffle(true)
    expect(player.currentTrack.value.title).toBe('Two')
    expect(upcoming().sort()).toEqual(['One', 'Three'])
  })

  it('can stop after the current track', () => {
    player.setSleepTimer('track')
    expect(player.sleepAt.value).toBe('track')
    player.setSleepTimer(null)
    expect(player.sleepAt.value).toBe(null)
  })
})

// Closing the player bar calls stop(): what it leaves saved must not bring
// the bar back on the next page load.
describe('usePlayer stop', () => {
  let saved

  // A fresh import is a page load: it restores whatever was saved. The
  // previous load's watcher has saved its last change by then.
  async function load() {
    vi.resetModules()
    const { usePlayer } = await import('../model/player.js')
    return usePlayer()
  }

  beforeEach(() => {
    saved = new Map()
    globalThis.window = {
      innerWidth: 1280,
      location: { protocol: 'http:', hostname: 'localhost', port: '' },
      addEventListener: () => {},
    }
    globalThis.localStorage = {
      getItem: (key) => saved.get(key) ?? null,
      setItem: (key, value) => saved.set(key, String(value)),
      removeItem: (key) => saved.delete(key),
    }
    globalThis.Audio = FakeAudio
  })

  afterEach(() => {
    delete globalThis.Audio
  })

  it('forgets the session so a reload keeps the player closed', async () => {
    let player = await load()
    player.setPlaylist(['A - One.mp3', 'A - Two.mp3'], {
      startIndex: 0,
      context: { type: 'album', title: 'Numbers' },
    })
    player = await load()
    expect(player.currentTrack.value.title).toBe('One')

    player.stop()
    expect(player.currentTrack.value).toBeFalsy()
    player = await load()
    expect(player.currentTrack.value).toBeFalsy()
  })
})
