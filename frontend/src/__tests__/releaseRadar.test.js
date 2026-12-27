import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'

import { buildPlaylists, builtInFirst, playlistIcon } from '../lib/library.js'

const mocks = vi.hoisted(() => ({
  setPreferences: vi.fn(),
  refreshPlaylists: vi.fn(),
  push: vi.fn(),
  toast: vi.fn(),
  confirm: vi.fn(),
}))
const enabled = ref(false)
const playlists = ref([])

vi.mock('vue-router', () => ({ useRouter: () => ({ push: mocks.push }) }))
vi.mock('/src/model/api', () => ({
  default: { setPreferences: mocks.setPreferences },
}))
vi.mock('/src/i18n', () => ({ useI18n: () => ({ t: (key) => key }) }))
vi.mock('/src/model/account', () => ({
  useAccount: () => ({ releaseRadar: enabled }),
}))
vi.mock('/src/model/library', () => ({
  useLibrary: () => ({
    playlists,
    refreshPlaylists: mocks.refreshPlaylists,
  }),
}))
vi.mock('/src/model/ui', () => ({
  useUi: () => ({ toast: mocks.toast, confirm: mocks.confirm }),
}))

const { useReleaseRadar } = await import('../model/releaseRadar.js')

const RADAR = { name: 'Downtify Release Radar', radar: true }

beforeEach(() => {
  vi.clearAllMocks()
  enabled.value = false
  playlists.value = []
  mocks.setPreferences.mockResolvedValue({})
  mocks.refreshPlaylists.mockResolvedValue()
})

describe('switching the Release Radar', () => {
  it('saves only this preference and offers the new playlist', async () => {
    mocks.refreshPlaylists.mockImplementation(async () => {
      playlists.value = [{ name: 'Mix' }, RADAR]
    })

    expect(await useReleaseRadar().set(true)).toBe(true)

    expect(mocks.setPreferences).toHaveBeenCalledWith({ release_radar: true })
    expect(enabled.value).toBe(true)
    const [text, { action }] = mocks.toast.mock.calls[0]
    expect(text).toBe('releaseRadar.ready')
    action.run()
    expect(mocks.push).toHaveBeenCalledWith({
      name: 'Playlist',
      query: { name: RADAR.name },
    })
  })

  it('says so when no artist has anything new', async () => {
    await useReleaseRadar().set(true)

    expect(mocks.toast).toHaveBeenCalledWith('releaseRadar.empty', {
      kind: 'info',
    })
  })

  it('goes back when the server did not take it', async () => {
    mocks.setPreferences.mockRejectedValue(new Error('offline'))

    expect(await useReleaseRadar().set(true)).toBe(false)

    expect(enabled.value).toBe(false)
    expect(useReleaseRadar().busy.value).toBe(false)
    expect(mocks.toast).toHaveBeenCalledWith('toast.actionFailed', {
      kind: 'error',
    })
  })

  it("asks before the playlist's menu turns it off", async () => {
    enabled.value = true
    mocks.confirm.mockResolvedValueOnce(false)
    expect(await useReleaseRadar().turnOff()).toBe(false)
    expect(mocks.setPreferences).not.toHaveBeenCalled()

    mocks.confirm.mockResolvedValueOnce(true)
    expect(await useReleaseRadar().turnOff()).toBe(true)
    expect(mocks.setPreferences).toHaveBeenCalledWith({ release_radar: false })
    expect(enabled.value).toBe(false)
  })
})

describe('the Release Radar among the playlists', () => {
  const [radar, liked, mix] = buildPlaylists(
    [
      { name: 'Downtify Release Radar', files: [], radar: true },
      { name: 'Downtify Liked Songs', files: [], liked: true },
      { name: 'Mix', files: [], manual: true },
    ],
    new Map(),
    []
  )

  it('is one Downtify writes itself, like the liked songs', () => {
    expect(radar).toMatchObject({
      radar: true,
      builtIn: true,
      canEditTracks: false,
      title: 'Downtify Release Radar',
    })
    expect(liked.builtIn).toBe(true)
    expect(mix.builtIn).toBe(false)
  })

  it('has its own icon and comes after the liked songs', () => {
    expect([radar, liked, mix].map(playlistIcon)).toEqual([
      'radar',
      'heart',
      'playlist',
    ])
    expect([mix, radar, liked].sort(builtInFirst)).toEqual([liked, radar, mix])
  })
})
