import { describe, expect, it, vi } from 'vitest'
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
    getFlaggedMusicVideos: vi.fn(),
    removeFlaggedMusicVideos: vi.fn(),
    keepFlaggedMusicVideos: vi.fn(),
  },
}))
vi.mock('/src/model/api', () => ({ default: mocks.api }))
vi.mock('/src/components/ui/AppIcon.vue', () => elementStub('icon'))
vi.mock('/src/components/ui/UiBadge.vue', () => elementStub('badge'))
vi.mock('/src/components/ui/UiButton.vue', () => elementStub('button'))
vi.mock('/src/components/ui/UiIconButton.vue', () => elementStub('button'))
vi.mock('/src/components/ui/UiModal.vue', () => elementStub('modal'))
vi.mock('/src/components/ui/UiSkeletonRows.vue', () => elementStub('skeleton'))

import Dialog from '../components/maintenance/MusicVideoChecksDialog.vue'
import { useChooseMusicVideo } from '/src/model/chooseMusicVideo'
import dialogSource from '../components/maintenance/MusicVideoChecksDialog.vue?raw'

const client = forClient(Dialog, dialogSource)

function open(props) {
  const dialog = mount(client, props)
  return {
    ...dialog,
    selectAll: () =>
      findAll(
        dialog.root,
        (n) =>
          n.tag === 'input' &&
          n.props.type === 'checkbox' &&
          textOf(n.parent).includes('Select all')
      )[0],
    badges: () => findAll(dialog.root, (n) => n.tag === 'badge').map(textOf),
  }
}

const FLAGGED = [
  {
    file: 'a.mp3',
    video: 'a-video.mp4',
    video_id: 'aaaaaaaaaaa',
    video_title: 'Meine Lieben (Drum Playthrough)',
    kind: 'other',
    song_title: 'Meine Lieben',
    song_artist: 'Kanonenfieber',
    album: 'Soldatenschicksale',
  },
  {
    file: 'b.mp3',
    video: 'b-video.mp4',
    video_id: 'bbbbbbbbbbb',
    video_title: 'Heile, Heile Segen (Official Audio)',
    kind: 'audio',
    song_title: 'Heile, Heile Segen',
    song_artist: 'Mono Inc.',
    album: '',
  },
]

function opened(onLookup = vi.fn(), onChanged = vi.fn()) {
  mocks.api.getFlaggedMusicVideos.mockResolvedValue({
    data: { total: 2, flagged: FLAGGED },
  })
  return open({ open: true, onLookup, onChanged })
}

describe('MusicVideoChecksDialog', () => {
  it('lists the saved videos a check flagged, saying why', async () => {
    const dialog = opened()
    await settle()

    expect(dialog.text()).toContain('Meine Lieben')
    expect(dialog.text()).toContain('Meine Lieben (Drum Playthrough)')
    expect(dialog.text()).toContain('Heile, Heile Segen (Official Audio)')
    expect(dialog.badges().map((b) => b.trim())).toEqual([
      'Playthrough or the like',
      'Audio only',
    ])
    // Nothing is picked yet: every action waits for a tick.
    expect(dialog.button('Remove video').props.disabled).toBe(true)
    dialog.unmount()
  })

  it('removes the picked videos and looks for others', async () => {
    const onLookup = vi.fn()
    const onChanged = vi.fn()
    mocks.api.removeFlaggedMusicVideos.mockResolvedValue({
      data: { removed: 2, flagged: 0 },
    })
    const dialog = opened(onLookup, onChanged)
    await settle()

    dialog.selectAll().props.onChange({ target: { checked: true } })
    await settle()
    dialog.button('Look for another').props.onClick()
    await settle()

    expect(mocks.api.removeFlaggedMusicVideos).toHaveBeenCalledWith({
      files: ['a.mp3', 'b.mp3'],
    })
    expect(onLookup).toHaveBeenCalledWith(['a.mp3', 'b.mp3'])
    expect(onChanged).toHaveBeenCalled()
    expect(dialog.text()).toContain('Nothing to look at.')
    dialog.unmount()
  })

  it('keeps the picked videos without looking again', async () => {
    const onLookup = vi.fn()
    mocks.api.keepFlaggedMusicVideos.mockResolvedValue({
      data: { kept: 2, flagged: 0 },
    })
    const dialog = opened(onLookup)
    await settle()

    dialog.selectAll().props.onChange({ target: { checked: true } })
    await settle()
    dialog.button('Keep').props.onClick()
    await settle()

    expect(mocks.api.keepFlaggedMusicVideos).toHaveBeenCalledWith({
      files: ['a.mp3', 'b.mp3'],
    })
    expect(onLookup).not.toHaveBeenCalled()
    dialog.unmount()
  })

  it('says what went wrong and keeps the list', async () => {
    mocks.api.removeFlaggedMusicVideos.mockRejectedValue({
      response: { data: { detail: 'Music videos are not available' } },
    })
    const dialog = opened()
    await settle()

    dialog.selectAll().props.onChange({ target: { checked: true } })
    await settle()
    dialog.button('Remove video').props.onClick()
    await settle()

    expect(dialog.text()).toContain('Music videos are not available')
    expect(dialog.text()).toContain('Meine Lieben (Drum Playthrough)')
    dialog.unmount()
  })

  it('lets the video be chosen by hand, and drops the row once it is', async () => {
    const onChanged = vi.fn()
    const dialog = opened(vi.fn(), onChanged)
    await settle()

    findAll(
      dialog.root,
      (n) =>
        n.tag === 'button' &&
        n.props.label === 'Choose the video for Meine Lieben'
    )[0].props.onClick()
    await settle()

    const chooser = useChooseMusicVideo()
    expect(chooser.track.value).toMatchObject({
      file: 'a.mp3',
      title: 'Meine Lieben',
      artist: 'Kanonenfieber',
      album: 'Soldatenschicksale',
    })
    chooser.saved('a.mp3')
    await settle()

    expect(dialog.text()).not.toContain('Meine Lieben (Drum Playthrough)')
    expect(dialog.text()).toContain('Heile, Heile Segen (Official Audio)')
    expect(onChanged).toHaveBeenCalled()
    chooser.close()
    dialog.unmount()
  })
})
