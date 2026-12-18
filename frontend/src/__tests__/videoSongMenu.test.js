import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('vue-router', () => ({ useRouter: () => ({ push: vi.fn() }) }))
vi.mock('/src/model/trackActions', () => ({
  useTrackActions: () => ({ play: vi.fn() }),
}))
vi.mock('/src/model/musicPolicy', async () => {
  const { ref } = await import('vue')
  return { libraryOnly: ref(false) }
})

import { useVideoSongMenu } from '/src/model/videoSongMenu'
import { useChooseMusicVideo } from '/src/model/chooseMusicVideo'
import { libraryOnly } from '/src/model/musicPolicy'

const VIDEO = {
  file: 'Nora Vale/Harbor/03 - Night Drive.mp3',
  video: 'Nora Vale/Harbor/03 - Night Drive-video.mp4',
  song: {
    file: 'Nora Vale/Harbor/03 - Night Drive.mp3',
    title: 'Night Drive',
    artist: 'Nora Vale',
    album: 'Harbor',
  },
}

beforeEach(() => {
  useChooseMusicVideo().close()
  libraryOnly.value = false
})

const chooseEntry = (video) =>
  useVideoSongMenu()
    .items(video)
    .find((entry) => entry.label === 'Choose another video…')

describe('useVideoSongMenu', () => {
  it('offers to choose another video for the song', () => {
    const onLeave = vi.fn()
    const item = useVideoSongMenu()
      .items(VIDEO, { onLeave })
      .find((entry) => entry.label === 'Choose another video…')

    item.action()

    expect(useChooseMusicVideo().track.value).toMatchObject({
      file: VIDEO.file,
      title: 'Night Drive',
      artist: 'Nora Vale',
    })
    // The full-screen player closes first: the dialog has a player too.
    expect(onLeave).toHaveBeenCalled()
  })

  it('leaves it out in library-only mode, where YouTube is out of reach', () => {
    libraryOnly.value = true
    expect(chooseEntry(VIDEO).hidden).toBe(true)
    libraryOnly.value = false
    expect(chooseEntry(VIDEO).hidden).toBe(false)
  })
})
