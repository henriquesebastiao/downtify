import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createRenderer, h, nextTick } from 'vue'

// The model only needs the server client at call time.
const api = vi.hoisted(() => ({
  maintenance: vi.fn(),
  getLibraryUpgrade: vi.fn(),
  getLibraryUpgradeJobs: vi.fn(),
  scanLibraryUpgrade: vi.fn(),
  resumeLibraryUpgrade: vi.fn(),
  onMessage: vi.fn(),
}))
const admin = vi.hoisted(() => ({ value: true }))
vi.mock('/src/model/api', () => ({ default: api }))
vi.mock('/src/model/library', () => ({
  useLibrary: () => ({ refreshSoon: vi.fn() }),
}))
vi.mock('/src/model/auth', async () => {
  const { ref } = await import('vue')
  admin.value = ref(true)
  return { useAuth: () => ({ isAdmin: admin.value }) }
})

import {
  applyUnlessWaiting,
  badgeCount,
  formatBytes,
  isWaiting,
  memoryPercent,
  notifyWaiting,
  sendInChunks,
  startedBody,
  timeLeft,
  useMaintenance,
} from '/src/model/maintenance'
import { useUi } from '/src/model/ui'
import { useUpgrade } from '/src/model/upgrade'

const waiting = (position = 2) => ({
  status: 202,
  data: { waiting: true, position, run_id: 'r1' },
})

describe('maintenance model', () => {
  it('formats time left', () => {
    expect(timeLeft(6000)).toBe('about 1 h 40 min')
    expect(timeLeft(30)).toBe('under a minute')
    expect(timeLeft(1500)).toBe('about 25 min')
  })

  it('memory bar percentage', () => {
    expect(memoryPercent({ used: 2.1e9, budget: 4e9 })).toBe(53)
    expect(memoryPercent({ used: 2.1e9, budget: null })).toBeNull()
  })

  it('badge counts heavy running plus waiting', () => {
    const data = {
      running: [{ heavy: true }, { heavy: false }],
      waiting: [{}, {}],
    }
    expect(badgeCount(data)).toBe(3)
    const { view, badge } = useMaintenance()
    view.value = data
    expect(badge.value).toBe(3)
    view.value = null
    expect(badge.value).toBe(0)
  })

  it('recognises a waiting answer', () => {
    expect(isWaiting({ status: 202, data: { waiting: true } })).toBe(true)
    expect(isWaiting({ status: 200, data: { waiting: true } })).toBe(false)
    expect(isWaiting({ status: 202, data: {} })).toBe(false)
  })
})

describe('formatBytes', () => {
  it('shows GB above a gigabyte, MB below, a dash when unknown', () => {
    expect(formatBytes(2.1 * 1024 ** 3)).toBe('2.1 GB')
    // A 4 GB budget set by hand reads as 4.0, like the recommendation.
    expect(formatBytes(4 * 1024 ** 3)).toBe('4.0 GB')
    expect(formatBytes(512 * 1024 ** 2)).toBe('512 MB')
    expect(formatBytes(null)).toBe('—')
    expect(formatBytes(undefined)).toBe('—')
  })
})

describe('waiting answers', () => {
  const ui = useUi()
  beforeEach(() => {
    ui.toasts.value = []
    api.maintenance.mockResolvedValue({ data: null })
  })

  it('notifyWaiting shows one toast with the position', () => {
    api.maintenance.mockClear()
    expect(notifyWaiting(waiting(3))).toBe(true)
    // The Maintenance view is read again (the badge counts the run).
    expect(api.maintenance).toHaveBeenCalledTimes(1)
    expect(ui.toasts.value).toHaveLength(1)
    expect(ui.toasts.value[0].text).toContain('#3')
    expect(ui.toasts.value[0].action).toBeTruthy()
  })

  it('notifyWaiting ignores an ordinary answer', () => {
    expect(notifyWaiting({ status: 200, data: { state: 'running' } })).toBe(
      false
    )
    expect(ui.toasts.value).toHaveLength(0)
  })

  it('applyUnlessWaiting (Doctor, Loudness) does not apply a waiting body', () => {
    const apply = vi.fn()
    expect(applyUnlessWaiting(waiting(), apply)).toBe(false)
    expect(apply).not.toHaveBeenCalled()
    expect(ui.toasts.value).toHaveLength(1)

    const body = { status: 200, data: { state: 'running' } }
    expect(applyUnlessWaiting(body, apply)).toBe(true)
    expect(apply).toHaveBeenCalledWith({ state: 'running' })
    expect(ui.toasts.value).toHaveLength(1)
  })

  it('Upgrade does not take a waiting body as the run state', async () => {
    const upgrade = useUpgrade()
    const before = upgrade.status.value
    api.scanLibraryUpgrade.mockResolvedValue(waiting())
    await upgrade.startScan({})
    expect(upgrade.status.value).toBe(before)
    expect(ui.toasts.value).toHaveLength(1)
    expect(api.getLibraryUpgradeJobs).not.toHaveBeenCalled()
  })

  it('Upgrade Resume kept in line does not take the waiting body', async () => {
    const upgrade = useUpgrade()
    const before = upgrade.status.value
    api.resumeLibraryUpgrade.mockResolvedValue(waiting())
    await upgrade.resume()
    expect(upgrade.status.value).toBe(before)
    expect(ui.toasts.value).toHaveLength(1)
  })

  it('Low bitrate: three waiting chunks give one toast', async () => {
    const files = Array.from({ length: 120 }, (_, i) => `f${i}.mp3`)
    const send = vi.fn().mockResolvedValue(waiting())
    await sendInChunks(files, 50, send)
    expect(send).toHaveBeenCalledTimes(3)
    expect(ui.toasts.value).toHaveLength(1)
  })

  it('Low bitrate: every chunk answer is given back', async () => {
    const send = vi
      .fn()
      .mockResolvedValueOnce(waiting())
      .mockResolvedValueOnce({ status: 202, data: { refused: [] } })
    const answers = await sendInChunks(['a', 'b', 'c'], 2, send)
    expect(answers).toHaveLength(2)
    expect(answers[0].data.waiting).toBe(true)
  })

  it('startedBody (YouTube start, Doctor playlists, ratings) never takes a waiting body', () => {
    expect(startedBody(waiting())).toBeNull()
    expect(ui.toasts.value).toHaveLength(1)
    const body = { running: true }
    expect(startedBody({ status: 200, data: body })).toBe(body)
    expect(ui.toasts.value).toHaveLength(1)
  })

  it('Doctor playlists apply: a waiting answer (job null) is not "applied"', () => {
    const res = {
      status: 202,
      data: { waiting: true, position: 1, job: null, apart: 2 },
    }
    expect(startedBody(res)).toBeNull()
    expect(ui.toasts.value).toHaveLength(1)
  })

  it('Low bitrate: no waiting chunk, no toast', async () => {
    const send = vi.fn().mockResolvedValue({ status: 200, data: {} })
    await sendInChunks(['a', 'b'], 50, send)
    expect(ui.toasts.value).toHaveLength(0)
  })
})

describe('useMaintenance polling', () => {
  const renderer = createRenderer({
    createElement: () => ({}),
    insert: () => {},
    remove: () => {},
    patchProp: () => {},
    createText: () => ({}),
    createComment: () => ({}),
    setText: () => {},
    setElementText: () => {},
    parentNode: () => null,
    nextSibling: () => null,
  })
  const mount = (options) => {
    const app = renderer.createApp({
      setup() {
        useMaintenance(options)
        return () => h('div')
      },
    })
    app.mount({})
    return app
  }

  beforeEach(() => {
    vi.useFakeTimers()
    api.maintenance.mockReset()
    api.maintenance.mockResolvedValue({ data: null })
    admin.value.value = true
  })
  afterEach(() => vi.useRealTimers())

  it('a non-admin never calls the maintenance API', async () => {
    admin.value.value = false
    const app = mount({ fast: true })
    await vi.advanceTimersByTimeAsync(120000)
    expect(api.maintenance).not.toHaveBeenCalled()
    app.unmount()
  })

  it('polls every 3 s on the page and stops after unmount', async () => {
    const app = mount({ fast: true })
    await nextTick()
    expect(api.maintenance).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(3000)
    expect(api.maintenance).toHaveBeenCalledTimes(2)
    await vi.advanceTimersByTimeAsync(3000)
    expect(api.maintenance).toHaveBeenCalledTimes(3)
    app.unmount()
    await vi.advanceTimersByTimeAsync(120000)
    expect(api.maintenance).toHaveBeenCalledTimes(3)
  })
})
