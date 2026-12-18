import { describe, expect, it, vi } from 'vitest'
import { elementStub, forClient, mount, settle } from './support/clientRender'

vi.mock('/src/components/ui/AppIcon.vue', () => elementStub('icon'))
// The menu shows its trigger (the button naming what plays now).
vi.mock('/src/components/ui/UiMenu.vue', async () => {
  const { h } = await import('vue')
  return {
    default: {
      inheritAttrs: true,
      render() {
        return h('menu', null, this.$slots.trigger?.())
      },
    },
  }
})

import VideoSwitch from '../components/player/NowPlayingVideoSwitch.vue'
import switchSource from '../components/player/NowPlayingVideoSwitch.vue?raw'

const client = forClient(VideoSwitch, switchSource)

const LIVE = {
  video: 'a-live.mp4',
  kind: 'live',
  label: 'Harbor Hall',
  url: '/v?file=a.mp3&video=a-live.mp4',
  crop: null,
}
const GHENT = {
  video: 'a - Ghent-live.mp4',
  kind: 'live',
  label: 'Ghent',
  url: '/v?file=a.mp3&video=a+-+Ghent-live.mp4',
  crop: null,
}

function buttons(view) {
  return view.find((n) => n.tag === 'button')
}

describe('NowPlayingVideoSwitch', () => {
  it('shows nothing for a song with one video', async () => {
    const view = mount(client, { others: [], modelValue: '' })
    await settle()
    expect(buttons(view)).toHaveLength(0)
    view.unmount()
  })

  it('switches to the live video and back', async () => {
    const picked = []
    const view = mount(client, {
      others: [LIVE],
      modelValue: '',
      'onUpdate:modelValue': (kind) => picked.push(kind),
    })
    await settle()
    const [button] = buttons(view)
    expect(view.text()).toContain('Live video')
    expect(button.props['aria-pressed']).toBe('false')
    button.props.onClick()
    expect(picked).toEqual(['a-live.mp4'])
    view.unmount()

    const back = mount(client, {
      others: [LIVE],
      modelValue: 'a-live.mp4',
      'onUpdate:modelValue': (kind) => picked.push(kind),
    })
    await settle()
    const [pressed] = buttons(back)
    expect(pressed.props['aria-pressed']).toBe('true')
    pressed.props.onClick()
    expect(picked).toEqual(['a-live.mp4', ''])
    back.unmount()
  })

  it('lists every video of a song with several in a menu', async () => {
    const picked = []
    const view = mount(client, {
      others: [LIVE, GHENT],
      kind: 'video',
      modelValue: 'a - Ghent-live.mp4',
      'onUpdate:modelValue': (key) => picked.push(key),
    })
    await settle()
    const [menu] = view.find((n) => n.tag === 'menu')
    const items = menu.props.items
    expect(items.map((item) => item.label)).toEqual([
      'Official video',
      'Live video · Harbor Hall',
      'Live video · Ghent',
    ])
    expect(items.map((item) => Boolean(item.checked))).toEqual([
      false,
      false,
      true,
    ])
    items[1].action()
    items[0].action()
    expect(picked).toEqual(['a-live.mp4', ''])
    // What plays now names the menu's button.
    expect(view.text()).toContain('Live video · Ghent')
    view.unmount()
  })

  it('names a lyric video by its kind', async () => {
    const view = mount(client, {
      others: [{ video: 'a-lyrics.mp4', kind: 'lyric', url: '/v?l' }],
      modelValue: '',
    })
    await settle()
    expect(view.text()).toContain('Lyric video')
    view.unmount()
  })
})
