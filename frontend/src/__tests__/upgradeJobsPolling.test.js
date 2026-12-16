import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createRenderer, h } from 'vue'

// The Library upgrade's WebSocket handler is registered once, when its
// model first loads, and stays: it must not read the job rows while no
// Upgrade section is mounted (folded, or another page).
const api = vi.hoisted(() => ({
  handlers: [],
  getLibraryUpgrade: vi.fn(),
  getLibraryUpgradeJobs: vi.fn(),
  onMessage: vi.fn(),
}))
vi.mock('/src/model/api', () => ({ default: api }))
vi.mock('/src/model/library', () => ({
  useLibrary: () => ({ refreshSoon: vi.fn() }),
}))
vi.mock('/src/model/maintenance', () => ({ notifyWaiting: () => false }))

function mount(component) {
  const node = () => ({ children: [], parent: null })
  const nodeOps = {
    createElement: node,
    createText: node,
    createComment: node,
    setText: () => {},
    setElementText: () => {},
    parentNode: (n) => n.parent,
    nextSibling: () => null,
    insert: (child, parent) => {
      child.parent = parent
      parent.children.push(child)
    },
    remove: () => {},
  }
  const app = createRenderer({ ...nodeOps, patchProp: () => {} }).createApp({
    render: () => h(component),
  })
  app.mount(node())
  return app
}

const progress = { type: 'library_upgrade', upgrade: { state: 'running' } }

beforeEach(() => {
  vi.useFakeTimers()
  vi.resetModules()
  api.onMessage.mockImplementation((fn) => api.handlers.push(fn))
  api.handlers.length = 0
  api.getLibraryUpgradeJobs.mockReset().mockResolvedValue({ data: [] })
})
afterEach(() => vi.useRealTimers())

async function message() {
  for (const fn of api.handlers) fn(progress)
  await vi.advanceTimersByTimeAsync(2000)
}

describe('Library upgrade job rows', () => {
  it('are read only while an Upgrade section is mounted', async () => {
    const { useUpgrade } = await import('/src/model/upgrade')
    await message()
    expect(api.getLibraryUpgradeJobs).not.toHaveBeenCalled()

    const app = mount({
      setup() {
        useUpgrade()
        return () => h('div')
      },
    })
    api.getLibraryUpgradeJobs.mockClear()
    await message()
    expect(api.getLibraryUpgradeJobs).toHaveBeenCalledTimes(1)

    app.unmount()
    api.getLibraryUpgradeJobs.mockClear()
    await message()
    await message()
    expect(api.getLibraryUpgradeJobs).not.toHaveBeenCalled()
  })
})
