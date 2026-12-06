import { beforeEach, describe, expect, it, vi } from 'vitest'
import { reactive } from 'vue'
import { videoSaveAction } from '../lib/musicVideo'

const api = vi.hoisted(() => ({
  downloadMusicVideo: vi.fn(),
  musicVideoSong: vi.fn(),
  getMusicVideo: vi.fn(),
}))
const queue = vi.hoisted(() => vi.fn())
const toast = vi.hoisted(() => vi.fn())
vi.mock('/src/model/api', () => ({ default: api }))
vi.mock('/src/model/download', () => ({
  useDownloadManager: () => ({ queue }),
}))
vi.mock('/src/model/ui', () => ({ useUi: () => ({ toast }) }))

const { useMusicVideoSearch } = await import('../model/musicVideoSearch')

const song = (values = {}) => ({
  file: 'Nora Vale/Night Drive.mp3',
  title: 'Night Drive',
  artist: 'Nora Vale',
  has_video: false,
  saved: false,
  ...values,
})

describe('videoSaveAction', () => {
  it('saves next to a library song without a video', () => {
    expect(videoSaveAction({ library: song() })).toBe('save')
  })

  it('knows the video already saved', () => {
    expect(
      videoSaveAction({ library: song({ has_video: true, saved: true }) })
    ).toBe('saved')
  })

  it('lets only an admin replace another video', () => {
    const video = { library: song({ has_video: true }) }
    expect(videoSaveAction(video, false)).toBe('taken')
    expect(videoSaveAction(video, true)).toBe('replace')
  })

  it('downloads the song with a video it has not got', () => {
    expect(videoSaveAction({ library: null })).toBe('song')
    expect(videoSaveAction({ library: null, song_queued: true })).toBe('queued')
    expect(videoSaveAction(null)).toBe('song')
  })
})

describe('useMusicVideoSearch', () => {
  beforeEach(() => {
    api.downloadMusicVideo.mockReset()
    api.musicVideoSong.mockReset()
    queue.mockReset()
    toast.mockReset()
  })

  it('saves a video next to its song and marks it saved', async () => {
    api.downloadMusicVideo.mockResolvedValue({
      data: { file: 'Nora Vale/Night Drive.mp3', video: 'x-video.mp4' },
    })
    const video = reactive({ video_id: 'vvvvvvvvvvv', library: song() })
    const { save, isBusy } = useMusicVideoSearch()
    const saving = save(video)
    expect(isBusy(video)).toBe(true)
    await saving
    expect(api.downloadMusicVideo).toHaveBeenCalledWith(
      'vvvvvvvvvvv',
      'Nora Vale/Night Drive.mp3'
    )
    expect(video.library).toMatchObject({ has_video: true, saved: true })
    expect(isBusy(video)).toBe(false)
    expect(toast.mock.calls[0][1]).toEqual({ kind: 'success' })
  })

  it('leaves a saved or taken video alone', async () => {
    const { save } = useMusicVideoSearch()
    await save({
      video_id: 'a',
      library: song({ has_video: true, saved: true }),
    })
    await save({ video_id: 'b', library: song({ has_video: true }) }, false)
    expect(api.downloadMusicVideo).not.toHaveBeenCalled()
  })

  it('downloads the song with the video once', async () => {
    api.musicVideoSong.mockResolvedValue({
      data: { name: 'Night Drive', music_video_id: 'vvvvvvvvvvv' },
    })
    const video = reactive({
      video_id: 'vvvvvvvvvvv',
      song_title: 'Night Drive',
      library: null,
    })
    const { save } = useMusicVideoSearch()
    await save(video)
    expect(queue).toHaveBeenCalledWith({
      name: 'Night Drive',
      music_video_id: 'vvvvvvvvvvv',
    })
    expect(videoSaveAction(video)).toBe('queued')
    await save(video)
    expect(queue).toHaveBeenCalledTimes(1)
  })

  it('says so when the song is nowhere to be found', async () => {
    api.musicVideoSong.mockRejectedValue({ response: { status: 404 } })
    const video = reactive({ video_id: 'v', library: null })
    await useMusicVideoSearch().save(video)
    expect(queue).not.toHaveBeenCalled()
    expect(video.song_queued).toBeUndefined()
    expect(toast.mock.calls[0][1]).toEqual({ kind: 'error' })
  })

  it('shows the server refusal', async () => {
    api.downloadMusicVideo.mockRejectedValue({
      response: { data: { detail: 'Only an admin can replace' } },
    })
    const video = reactive({ video_id: 'v', library: song() })
    await useMusicVideoSearch().save(video)
    expect(toast).toHaveBeenCalledWith('Only an admin can replace', {
      kind: 'error',
    })
    expect(video.library.saved).toBe(false)
  })
})
