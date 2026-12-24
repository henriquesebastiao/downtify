import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createSSRApp, ref } from 'vue'
import { renderToString } from 'vue/server-renderer'

const state = vi.hoisted(() => ({
  admin: true,
  collapsed: false,
  open: false,
  narrowOpen: false,
  wide: true,
  width: 248,
  viewport: 1600,
  view: null,
  pending: 0,
  queue: { paused: false, focus: false },
}))

vi.mock('/src/config', () => ({ default: { BASEURL: '' } }))
vi.mock('@vueuse/core', () => ({
  useLocalStorage: (key) => {
    if (key === 'downtify-sidebar-collapsed') return ref(state.collapsed)
    if (key === 'downtify-sidebar-open-narrow') return ref(state.narrowOpen)
    if (key === 'downtify-sidebar-width') return ref(state.width)
    return ref(state.open)
  },
  useMediaQuery: () => ref(state.wide),
  useWindowSize: () => ({ width: ref(state.viewport) }),
  useResizeObserver: () => {},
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
import en from '../i18n/locales/en.js'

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
      { path: '/quiz', name: 'Quiz', component: page },
      { path: '/settings', name: 'Settings', component: page },
    ],
  })
  await router.push(path)
  await router.isReady()
  const app = createSSRApp(component)
  app.use(router)
  return renderToString(app)
}

// The chevron that folds the sub-entries (the sidebar's own open/close
// button carries aria-expanded too, so look for the chevron's label).
const hasChevron = (html) =>
  new RegExp(`<button[^>]*aria-label="${en.maintenance.sectionsNav}"`).test(
    html
  )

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
  state.narrowOpen = false
  state.wide = true
  state.width = 248
  state.viewport = 1600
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
    expect(hasChevron(on)).toBe(false)
    expect(on).not.toContain('pr-10')
    const off = await render(SideNav, '/')
    expect(hasChevron(off)).toBe(true)
    expect(off).toContain('pr-10')
  })

  it('collapsed sidebar hides sub-entries', async () => {
    state.collapsed = true
    const html = await render(SideNav, '/maintenance')
    expect(subLinks(html)).toHaveLength(0)
  })

  it('narrow window: sub-entries only once its sidebar is opened', async () => {
    state.wide = false
    expect(subLinks(await render(SideNav, '/maintenance'))).toHaveLength(0)
    state.narrowOpen = true
    expect(subLinks(await render(SideNav, '/maintenance'))).toHaveLength(9)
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

describe('sidebar layout', () => {
  it('keeps the logo and the bottom block out of the scrolling part', async () => {
    const html = await render(SideNav, '/')
    const logo = html.indexOf(`title="${en.nav.home}"`)
    const scroll = html.indexOf('data-sidebar-scroll')
    const nav = html.indexOf(`aria-label="${en.nav.main}"`)
    const footer = html.indexOf('data-sidebar-footer')
    const settings = html.indexOf('href="/settings"')
    expect(logo).toBeGreaterThan(-1)
    expect(logo).toBeLessThan(scroll)
    expect(scroll).toBeLessThan(nav)
    expect(nav).toBeLessThan(footer)
    expect(footer).toBeLessThan(settings)
    // Only the middle scrolls: the sidebar itself no longer does.
    const aside = /<aside[^>]*>/.exec(html)[0]
    expect(aside).not.toContain('overflow-y-auto')
    const middle = /<div[^>]*data-sidebar-scroll[^>]*>/.exec(html)[0]
    expect(middle).toContain('overflow-y-auto')
  })

  it('open: takes the saved width and has a grip to resize it', async () => {
    state.width = 320
    const html = await render(SideNav, '/')
    expect(/<aside[^>]*>/.exec(html)[0]).toContain('width:320px')
    const grip = /<div[^>]*data-sidebar-grip[^>]*>/.exec(html)[0]
    expect(grip).toContain('role="separator"')
    expect(grip).toContain('aria-valuenow="320"')
    expect(grip).toContain(`aria-label="${en.nav.resize}"`)
  })

  it('a saved width out of bounds is clamped to the window', async () => {
    state.width = 900
    state.viewport = 800
    const html = await render(SideNav, '/')
    expect(/<aside[^>]*>/.exec(html)[0]).toContain('width:320px')
  })

  it('collapsed: icons only, no grip', async () => {
    state.collapsed = true
    const html = await render(SideNav, '/')
    const aside = /<aside[^>]*>/.exec(html)[0]
    expect(aside).toContain('w-[72px]')
    expect(aside).not.toContain('width:')
    expect(html).not.toContain('data-sidebar-grip')
  })
})
