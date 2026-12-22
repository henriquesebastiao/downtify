import { beforeEach, describe, expect, it, vi } from 'vitest'
import {
  elementStub,
  findAll,
  forClient,
  mount,
  settle,
  textOf,
} from './support/clientRender'

const mocks = vi.hoisted(() => ({
  api: {
    musicVideoChoices: vi.fn(),
    downloadMusicVideo: vi.fn(),
    musicVideoPreviewURL: vi.fn((id) => `/preview/${id}`),
  },
  toast: vi.fn(),
  forget: vi.fn(),
  invalidate: vi.fn(),
  admin: { value: true },
}))
vi.mock('/src/model/api', () => ({ default: mocks.api }))
vi.mock('/src/model/ui', () => ({ useUi: () => ({ toast: mocks.toast }) }))
vi.mock('/src/model/musicVideo', () => ({ forgetMusicVideos: mocks.forget }))
vi.mock('/src/model/videoLibrary', () => ({
  useVideoLibrary: () => ({ invalidate: mocks.invalidate }),
}))
vi.mock('/src/model/player', () => ({
  usePlayer: () => ({
    isPlaying: { value: false },
    pause: vi.fn(),
    play: vi.fn(),
  }),
}))
vi.mock('/src/model/auth', () => ({
  useAuth: () => ({ isAdmin: mocks.admin }),
}))
vi.mock('/src/components/ui/AppIcon.vue', () => elementStub('icon'))
vi.mock('/src/components/ui/CoverArt.vue', () => elementStub('cover'))
vi.mock('/src/components/ui/UiBadge.vue', () => elementStub('badge'))
vi.mock('/src/components/ui/UiButton.vue', () => elementStub('button'))
vi.mock('/src/components/ui/UiInput.vue', () => elementStub('field'))
vi.mock('/src/components/ui/UiModal.vue', () => elementStub('modal'))
vi.mock('/src/components/ui/UiSkeletonRows.vue', () => elementStub('skeleton'))
vi.mock('/src/components/ui/UiSelect.vue', () => elementStub('select'))

import Dialog from '../components/library/ChooseMusicVideoDialog.vue'
import dialogSource from '../components/library/ChooseMusicVideoDialog.vue?raw'
import { useChooseMusicVideo } from '/src/model/chooseMusicVideo'

const client = forClient(Dialog, dialogSource)

const TRACK = {
  file: 'Nora Vale/Harbor/03 - Night Drive.mp3',
  title: 'Night Drive',
  artist: 'Nora Vale',
}

const SONG = {
  file: TRACK.file,
  title: 'Night Drive',
  artist: 'Nora Vale',
  album: 'Harbor',
  duration: 200,
  video_id: '',
}

function choice(videoId, title, values = {}) {
  return {
    video_id: videoId,
    title,
    artists: ['Nora Vale'],
    song_artists: ['Nora Vale'],
    duration: '3:20',
    duration_seconds: 200,
    thumbnail_url: `https://i.ytimg.com/vi/${videoId}/hqdefault.jpg`,
    official: false,
    url: `https://www.youtube.com/watch?v=${videoId}`,
    kind: 'video',
    note: '',
    reason: '',
    saved: false,
    ...values,
  }
}

const CHOICES = [
  choice('vvvvvvvvvvv', 'Nora Vale - Night Drive (Official Video)', {
    official: true,
  }),
  choice('lllllllllll', 'Nora Vale - Night Drive (Live at Harbor Hall)', {
    kind: 'live',
  }),
  choice('ddddddddddd', 'Nora Vale - Night Drive Drum Playthrough', {
    kind: 'other',
    reason: 'about',
    note: 'The video is about the song, not its music video',
  }),
  choice('xxxxxxxxxxx', 'Nora Vale - Night Drive (Extended)', {
    duration_seconds: 320,
    reason: 'length',
  }),
]

function answer(song = SONG, choices = CHOICES, videos = []) {
  return { data: { song, choices, videos } }
}

// The song's videos: the official one it plays, a live one beside it.
const VIDEOS = [
  {
    video: 'Nora Vale/Harbor/03 - Night Drive-video.mp4',
    video_id: 'vvvvvvvvvvv',
    kind: 'video',
    label: '',
    video_title: 'Nora Vale - Night Drive (Official Video)',
    playing: true,
  },
  {
    video: 'Nora Vale/Harbor/03 - Night Drive-live.mp4',
    video_id: 'hhhhhhhhhhh',
    kind: 'live',
    label: 'Harbor Hall',
    video_title: 'Nora Vale - Night Drive (Live at Harbor Hall)',
    playing: false,
  },
]

function opened(track = TRACK, options = {}) {
  const dialog = mount(client)
  useChooseMusicVideo().open(track, options)
  return {
    ...dialog,
    rows: () => findAll(dialog.root, (n) => n.props?.role === 'radio'),
    // The badges on the choices (the song's own row has one too).
    badges: () =>
      findAll(dialog.root, (n) => n.props?.role === 'radio').flatMap((row) =>
        findAll(row, (n) => n.tag === 'badge').map((b) => textOf(b).trim())
      ),
    field: () => findAll(dialog.root, (n) => n.tag === 'field')[0],
    form: () => findAll(dialog.root, (n) => n.tag === 'form')[0],
    skeleton: () => findAll(dialog.root, (n) => n.tag === 'skeleton')[0],
  }
}

beforeEach(() => {
  vi.clearAllMocks()
  mocks.admin.value = true
  useChooseMusicVideo().close()
})

describe('ChooseMusicVideoDialog', () => {
  it('shows a skeleton until the choices are in', async () => {
    let resolve
    mocks.api.musicVideoChoices.mockReturnValue(
      new Promise((done) => (resolve = done))
    )
    const dialog = opened()
    await settle()

    expect(dialog.skeleton()).toBeTruthy()
    resolve(answer())
    await settle()
    expect(dialog.skeleton()).toBeFalsy()
    dialog.unmount()
  })

  it('offers the videos for the song, saying what each is', async () => {
    mocks.api.musicVideoChoices.mockResolvedValue(answer())
    const dialog = opened()
    await settle()

    expect(mocks.api.musicVideoChoices).toHaveBeenCalledWith(TRACK.file, '')
    expect(dialog.rows()).toHaveLength(4)
    expect(dialog.text()).toContain('Nora Vale - Night Drive (Official Video)')
    expect(dialog.badges()).toEqual([
      'Official',
      'Live',
      'Playthrough or the like',
      '5:20 long, the song 3:20',
    ])
    dialog.unmount()
  })

  it('searches what was typed or pasted', async () => {
    mocks.api.musicVideoChoices.mockResolvedValue(answer())
    const dialog = opened()
    await settle()

    dialog.field().props['onUpdate:modelValue']('https://youtu.be/lllllllllll')
    await settle()
    dialog.form().props.onSubmit({ preventDefault() {} })
    await settle()

    expect(mocks.api.musicVideoChoices).toHaveBeenLastCalledWith(
      TRACK.file,
      'https://youtu.be/lllllllllll'
    )
    dialog.unmount()
  })

  it('opens above another dialog it was opened from', async () => {
    mocks.api.musicVideoChoices.mockResolvedValue(answer())
    const dialog = opened()
    await settle()

    // A bare boolean prop reaches the stub as an attribute.
    const modal = findAll(dialog.root, (n) => n.tag === 'modal')[0]
    expect(modal.props).toHaveProperty('above')
    dialog.unmount()
  })

  it('saves the chosen video and closes', async () => {
    mocks.api.musicVideoChoices.mockResolvedValue(answer())
    mocks.api.downloadMusicVideo.mockResolvedValue({
      data: { file: TRACK.file, video: 'v.mp4', video_id: 'lllllllllll' },
    })
    const onSaved = vi.fn()
    const dialog = opened(TRACK, { onSaved })
    await settle()

    expect(dialog.button('Use this video').props.disabled).toBe(true)
    dialog.rows()[1].props.onClick()
    await settle()
    dialog.button('Use this video').props.onClick()
    await settle()

    expect(mocks.api.downloadMusicVideo).toHaveBeenCalledWith(
      'lllllllllll',
      TRACK.file,
      ''
    )
    expect(mocks.forget).toHaveBeenCalledWith(TRACK.file)
    expect(mocks.invalidate).toHaveBeenCalled()
    expect(mocks.toast).toHaveBeenCalledWith(
      expect.stringContaining('Night Drive'),
      { kind: 'success' }
    )
    expect(onSaved).toHaveBeenCalledWith(TRACK.file)
    expect(useChooseMusicVideo().track.value).toBe(null)
    dialog.unmount()
  })

  it('marks the video the song has now, and does not save it again', async () => {
    const choices = CHOICES.map((item, at) => ({ ...item, saved: at === 0 }))
    mocks.api.musicVideoChoices.mockResolvedValue(
      answer({ ...SONG, video_id: 'vvvvvvvvvvv' }, choices)
    )
    const dialog = opened()
    await settle()

    expect(dialog.badges()[0]).toBe('Video saved')
    // Not picked for you: saving it again would download it again.
    expect(dialog.button('Use this video').props.disabled).toBe(true)
    dialog.rows()[0].props.onClick()
    await settle()
    expect(dialog.button('Use this video').props.disabled).toBe(true)
    dialog.unmount()
  })

  it('plays the preview under the chosen row', async () => {
    mocks.api.musicVideoChoices.mockResolvedValue(answer())
    const dialog = opened()
    await settle()

    dialog.rows()[1].props.onClick()
    await settle()
    dialog.button('Watch first').props.onClick()
    await settle()

    const rows = findAll(dialog.root, (n) => n.tag === 'li')
    const withVideo = rows.filter(
      (row) => findAll(row, (n) => n.tag === 'video').length
    )
    expect(withVideo).toEqual([rows[1]])
    expect(findAll(rows[1], (n) => n.tag === 'video')[0].props.src).toBe(
      '/preview/lllllllllll'
    )
    dialog.unmount()
  })

  it("says why the server refused, in the server's words", async () => {
    mocks.api.musicVideoChoices.mockRejectedValue({
      response: { data: { detail: 'That link is not a YouTube video' } },
    })
    const dialog = opened()
    await settle()

    expect(dialog.text()).toContain('That link is not a YouTube video')
    dialog.unmount()
  })

  it('adds the video beside the song’s videos, or replaces one of them', async () => {
    mocks.api.musicVideoChoices.mockResolvedValue(
      answer({ ...SONG, video_id: 'vvvvvvvvvvv' }, CHOICES, VIDEOS)
    )
    mocks.api.downloadMusicVideo.mockResolvedValue({ data: {} })
    const dialog = opened()
    await settle()

    const select = () => findAll(dialog.root, (n) => n.tag === 'select')[0]
    expect(select().props.modelValue).toBe('')
    expect(select().props.options).toEqual([
      { value: '', label: 'Official video, played first' },
      { value: VIDEOS[1].video, label: 'Live video · Harbor Hall' },
      { value: 'add', label: 'None: add it as another video' },
    ])
    select().props['onUpdate:modelValue']('add')
    await settle()
    dialog.rows()[1].props.onClick()
    await settle()
    dialog.button('Use this video').props.onClick()
    await settle()

    expect(mocks.api.downloadMusicVideo).toHaveBeenCalledWith(
      'lllllllllll',
      TRACK.file,
      'add'
    )
    dialog.unmount()
  })

  it('does not offer to save a video the song has beside its own', async () => {
    const choices = CHOICES.map((item) => ({ ...item, saved: false }))
    choices.push(
      choice('hhhhhhhhhhh', 'Nora Vale - Night Drive (Live at Harbor Hall)', {
        kind: 'live',
        saved: true,
      })
    )
    mocks.api.musicVideoChoices.mockResolvedValue(
      answer({ ...SONG, video_id: 'vvvvvvvvvvv' }, choices, VIDEOS)
    )
    const dialog = opened()
    await settle()

    dialog.rows()[4].props.onClick()
    await settle()
    expect(dialog.button('Use this video').props.disabled).toBe(true)
    dialog.unmount()
  })

  it('leaves replacing a video to an admin', async () => {
    mocks.admin.value = false
    mocks.api.musicVideoChoices.mockResolvedValue(
      answer({ ...SONG, video_id: 'vvvvvvvvvvv' })
    )
    const dialog = opened()
    await settle()

    dialog.rows()[1].props.onClick()
    await settle()

    expect(dialog.button('Use this video').props.disabled).toBe(true)
    expect(dialog.text()).toContain('only an admin can replace it')
    expect(findAll(dialog.root, (n) => n.tag === 'select')).toHaveLength(0)
    dialog.unmount()
  })
})
