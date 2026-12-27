import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createSSRApp, h, ref } from 'vue'
import { renderToString } from 'vue/server-renderer'

const prepared = []
const toasts = []
let refuse = null

vi.mock('vue-router', async (original) => ({
  ...(await original()),
  useRouter: () => ({ push: () => {} }),
}))
vi.mock('/src/model/player', () => ({ usePlayer: () => ({}) }))
vi.mock('/src/model/library', () => ({
  useLibrary: () => ({
    downloadZip: async (files, choice) => {
      if (refuse) throw refuse
      prepared.push({ files, choice })
    },
  }),
}))
vi.mock('/src/model/history', () => ({ useHistory: () => ({}) }))
vi.mock('/src/model/ui', () => ({
  useUi: () => ({
    toast: (text, options) => toasts.push({ text, kind: options?.kind }),
    pushModal: () => 1,
    popModal: () => {},
  }),
}))
vi.mock('/src/model/auth', () => ({ useAuth: () => ({}) }))
vi.mock('/src/model/replaceAudio', () => ({ useReplaceAudio: () => ({}) }))
vi.mock('/src/model/buyLinks', () => ({ useBuyLinks: () => ({}) }))
vi.mock('/src/model/trackOrigin', () => ({ useTrackOrigin: () => ({}) }))
vi.mock('/src/model/songDetails', () => ({ useSongDetails: () => ({}) }))
vi.mock('/src/model/visibility', () => ({ useVisibility: () => ({}) }))
vi.mock('/src/model/api', () => ({ default: {} }))
// The real one needs a document to focus in.
vi.mock('../components/ui/UiModal.vue', () => ({
  default: {
    props: ['open', 'title', 'description', 'width'],
    setup:
      (props, { slots }) =>
      () =>
        props.open
          ? h('div', [props.title, props.description, slots.default()])
          : null,
  },
}))
vi.mock('/src/lib/trash', () => ({
  previewLines: () => [],
  trashError: () => '',
  useTrashCapability: () => ({}),
}))

import ZipFormatDialog from '../components/library/ZipFormatDialog.vue'
import { setLocale } from '../i18n'
import { MP3_BITRATES, hasFormatChoice, mp3 } from '../lib/zipFormat'
import { useTrackActions } from '../model/trackActions'
import { useZipDownload } from '../model/zipDownload'

const zip = useZipDownload()
const songs = [{ file: 'A/one.opus' }, { file: 'A/two.mp3' }]

beforeEach(async () => {
  prepared.length = 0
  toasts.length = 0
  refuse = null
  await setLocale('en')
})
afterEach(() => zip.answer(null))

describe('hasFormatChoice', () => {
  it('is there as soon as one file is not an MP3', () => {
    expect(hasFormatChoice(['a.mp3', 'b/c.opus'])).toBe(true)
    expect(hasFormatChoice(['a.mp3', 'b/C.MP3'])).toBe(false)
    expect(hasFormatChoice([])).toBe(false)
  })
})

describe('downloading a ZIP', () => {
  it('asks first, then starts with the answer', async () => {
    const actions = useTrackActions()
    const busy = ref(false)

    const done = actions.downloadZip(songs, busy)
    expect(zip.question.value.count).toBe(2)
    expect(busy.value).toBe(false)
    expect(prepared).toEqual([])

    zip.answer(mp3(192))
    await done

    expect(prepared).toEqual([
      {
        files: ['A/one.opus', 'A/two.mp3'],
        choice: { format: 'mp3', bitrate: 192 },
      },
    ])
    expect(busy.value).toBe(false)
    expect(toasts.map((toast) => toast.kind)).toEqual(['success'])
  })

  it('downloads nothing when the dialog is closed', async () => {
    const done = useTrackActions().downloadZip(songs)
    zip.answer(null)
    await done

    expect(prepared).toEqual([])
    expect(toasts).toEqual([])
  })

  it('asks every time: the last answer is not remembered', async () => {
    const actions = useTrackActions()
    const first = actions.downloadZip(songs)
    zip.answer(mp3(320))
    await first

    const second = actions.downloadZip(songs)
    expect(zip.question.value).not.toBe(null)
    expect(prepared).toHaveLength(1)
    zip.answer(null)
    await second
  })

  it('has nothing to ask when every song is an MP3 already', async () => {
    await useTrackActions().downloadZip([{ file: 'A/two.mp3' }])

    expect(prepared).toEqual([
      { files: ['A/two.mp3'], choice: { format: 'original' } },
    ])
  })

  it('says why the server refused, and is not busy any more', async () => {
    refuse = { response: { data: { detail: 'Converting needs ffmpeg' } } }
    const busy = ref(false)
    const done = useTrackActions().downloadZip(songs, busy)
    zip.answer(mp3(128))
    await done

    expect(toasts).toEqual([{ text: 'Converting needs ffmpeg', kind: 'error' }])
    expect(busy.value).toBe(false)
  })
})

describe('ZipFormatDialog', () => {
  const render = () => renderToString(createSSRApp(ZipFormatDialog))

  it('offers the original files and every MP3 bitrate', async () => {
    zip.ask(14)
    const html = await render()

    expect(html).toContain('14 tracks')
    expect(html).toContain('Original files')
    for (const bitrate of MP3_BITRATES) expect(html).toContain(`${bitrate}`)
  })

  it('is closed without a question', async () => {
    expect(await render()).not.toContain('Original files')
  })
})
