import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createSSRApp, ref } from 'vue'
import { renderToString } from 'vue/server-renderer'

const state = vi.hoisted(() => ({
  admin: true,
  collapsed: false,
  open: false,
  view: null,
  pending: 0,
  queue: { paused: false, focus: false },
}))

vi.mock('/src/config', () => ({ default: { BASEURL: '' } }))
vi.mock('@vueuse/core', () => ({
  useLocalStorage: (key) =>
    key === 'downtify-sidebar-collapsed'
      ? ref(state.collapsed)
      : ref(state.open),
}))
vi.mock('/src/model/auth', () => ({
  useAuth: () => ({
    isAdmin: ref(state.admin),
    user: ref(null),
    authDisabled: ref(false),
  }),
}))
vi.mock('/src/model/library', () => ({
  useLibrary: () => ({
    ownPlaylists: ref([]),
    sharedPlaylists: ref([]),
    publicPlaylists: ref([]),
  }),
}))
vi.mock('/src/model/maintenance', () => ({
  useMaintenance: () => ({ view: ref(state.view), badge: ref(0) }),
}))
vi.mock('/src/model/queuePause', () => ({
  useQueuePause: () => ({
    paused: ref(state.queue.paused),
    focus: ref(state.queue.focus),
  }),
}))
vi.mock('/src/model/updateCheck', () => ({
  useUpdateCheck: () => ({ status: ref(null) }),
}))
vi.mock('/src/model/theme', () => ({
  useTheme: () => ({ isLight: ref(false) }),
}))
vi.mock('/src/lib/motion', () => ({ useMotionDuration: () => ref(0) }))
vi.mock('/src/components/shell/navState', () => ({
  usePendingCount: () => ref(state.pending),
}))
vi.mock('/src/model/trackDrag', () => ({
  openOnHold: () => ({}),
  useTrackDropTarget: () => ({}),
}))

import { SECTIONS } from '../model/maintenanceSections'
import { setLocale } from '../i18n'
import SectionChips from '../components/maintenance/SectionChips.vue'
import BottomNav from '../components/shell/BottomNav.vue'
import SideNav from '../components/shell/SideNav.vue'

const SUB_IDS = SECTIONS.filter((s) => s.subEntry).map((s) => s.id)

async function render(component, path) {
  const { createMemoryHistory, createRouter } = await import('vue-router')
  const page = { render: () => null }
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', name: 'Home', component: page },
      { path: '/search', name: 'Search', component: page },
      { path: '/library', name: 'Library', component: page },
      { path: '/queue', name: 'Queue', component: page },
      { path: '/maintenance', name: 'Maintenance', component: page },
      { path: '/discover', name: 'Discover', component: page },
      { path: '/stats', name: 'Stats', component: page },
      { path: '/monitor', name: 'Monitor', component: page },
      { path: '/podcasts', name: 'Podcasts', component: page },
      { path: '/charts', name: 'Charts', component: page },
      { path: '/similar', name: 'Similar', component: page },
      { path: '/settings', name: 'Settings', component: page },
    ],
  })
  await router.push(path)
  await router.isReady()
  const app = createSSRApp(component)
  app.use(router)
  return renderToString(app)
}

const subLinks = (html) =>
  [...html.matchAll(/<a[^>]*data-subentry="([^"]+)"[^>]*>/g)].map((m) => ({
    id: m[1],
    tag: m[0],
  }))

beforeEach(() => {
  vi.stubGlobal('localStorage', { getItem: () => null })
  setLocale('en')
  state.admin = true
  state.collapsed = false
  state.open = false
  state.view = null
  state.pending = 0
  state.queue = { paused: false, focus: false }
})

describe('Maintenance sub-entries in the sidebar', () => {
  it('non-admin sees no Maintenance sub-entries', async () => {
    state.admin = false
    const html = await render(SideNav, '/maintenance')
    expect(subLinks(html)).toHaveLength(0)
  })

  it('sub-entries show on the Maintenance page', async () => {
    const html = await render(SideNav, '/maintenance')
    const links = subLinks(html)
    expect(links).toHaveLength(9)
    expect(links.map((l) => l.id)).toEqual(SUB_IDS)
    expect(links[0].tag).toContain('/maintenance#queue')
  })

  it('stay folded elsewhere until the user unfolds them', async () => {
    expect(subLinks(await render(SideNav, '/'))).toHaveLength(0)
    state.open = true
    expect(subLinks(await render(SideNav, '/'))).toHaveLength(9)
  })

  it('active sub-entry follows the hash', async () => {
    const html = await render(SideNav, '/maintenance#doctor')
    const links = subLinks(html)
    const active = links.filter((l) => l.tag.includes('aria-current'))
    expect(active.map((l) => l.id)).toEqual(['doctor'])
    expect(html).toMatch(
      /<a[^>]*href="\/maintenance"[^>]*class="[^"]*bg-surface-2 font-semibold/
    )
  })

  it('chevron is absent on Maintenance and present elsewhere', async () => {
    const on = await render(SideNav, '/maintenance')
    expect(on).not.toContain('aria-expanded')
    expect(on).not.toContain('xl:pr-10')
    const off = await render(SideNav, '/')
    expect(off).toContain('aria-expanded')
    expect(off).toContain('xl:pr-10')
  })

  it('collapsed sidebar hides sub-entries', async () => {
    state.collapsed = true
    const html = await render(SideNav, '/maintenance')
    expect(subLinks(html)).toHaveLength(0)
  })

  it('running section gets a dot', async () => {
    state.view = {
      running: [{ section: 'loudness' }],
      waiting: [{ section: 'ratings' }],
    }
    const html = await render(SideNav, '/maintenance')
    const dotted = (id) => {
      const at = html.indexOf(`data-subentry="${id}"`)
      const end = html.indexOf('</a>', at)
      return html.slice(at, end).includes('data-dot')
    }
    expect(dotted('loudness')).toBe(true)
    expect(dotted('ratings')).toBe(true)
    expect(dotted('doctor')).toBe(false)
  })
})

describe('Maintenance section chips', () => {
  it('chips link to sections', async () => {
    const html = await render(SectionChips, '/maintenance')
    const hrefs = [...html.matchAll(/<a[^>]*href="([^"]+)"/g)].map((m) => m[1])
    expect(hrefs).toEqual(SUB_IDS.map((id) => `/maintenance#${id}`))
    expect(html).toContain('xl:hidden')
  })

  it('only the chip of the section in the address is current', async () => {
    const chips = (html) =>
      [...html.matchAll(/<a[^>]*data-chip="([^"]+)"[^>]*>/g)].map((m) => ({
        id: m[1],
        tag: m[0],
      }))
    const marked = (html) =>
      chips(html)
        .filter((c) => c.tag.includes('aria-current'))
        .map((c) => [c.id, /aria-current="([^"]+)"/.exec(c.tag)[1]])
    // No section in the address: no chip is current (not "page" for all).
    expect(marked(await render(SectionChips, '/maintenance'))).toEqual([])
    expect(marked(await render(SectionChips, '/maintenance#doctor'))).toEqual([
      ['doctor', 'location'],
    ])
  })
})

describe('the Queue badge says why downloads wait', () => {
  it.each([
    ['sidebar', SideNav],
    ['bottom bar', BottomNav],
  ])('%s: Focus, not Paused', async (_, nav) => {
    state.pending = 3
    state.queue = { paused: true, focus: true }
    const focus = await render(nav, '/')
    expect(focus).toContain('title="Focus mode is on"')
    expect(focus).not.toContain('Downloads paused')

    state.queue = { paused: true, focus: false }
    expect(await render(nav, '/')).toContain('title="Downloads paused"')
  })
})
