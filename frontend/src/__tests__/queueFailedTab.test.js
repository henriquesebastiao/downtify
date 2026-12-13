import { describe, expect, it, vi } from 'vitest'
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { createMemoryHistory, createRouter } from 'vue-router'

const FAILED_SONG = {
  song_id: 'deezer-1',
  name: 'Requiem for the Brave',
  artists: ['Epic Score'],
  album_name: 'Empire of Dust',
}

// Reads `window.location` on import; nothing here calls the server.
vi.mock('/src/config.js', () => ({ default: {} }))

vi.mock('/src/model/api', () => {
  const known = {
    onUnauthorized: () => () => {},
    onForbidden: () => () => {},
    onMessage: () => () => {},
    downloadFileURL: () => '',
    libraryArchiveURL: () => '',
    getAuthStatus: () =>
      Promise.resolve({ data: { signed_in: true, user: { role: 'admin' } } }),
    getQueue: () =>
      Promise.resolve({
        data: [
          {
            song: FAILED_SONG,
            status: 'error',
            message: 'Could not find a YouTube match',
            sources: [],
          },
        ],
      }),
  }
  // Every other call answers with nothing: the page only needs its queue.
  const api = new Proxy(known, {
    get: (target, name) =>
      name in target ? target[name] : () => Promise.resolve({ data: {} }),
  })
  return { default: api }
})

import QueueView from '../views/QueueView.vue'
import { syncQueueFromServer } from '../model/download'
import { queueRowEstimate } from '../lib/queueList'
import { setLocale } from '../i18n'

// The list is virtualized against the window, so a server render draws
// its box (as tall as its rows) without the rows themselves.
const LIST_OF_ONE_FAILED = `style="height:${queueRowEstimate('failed')}px;"`

async function renderQueue(tab) {
  setLocale('en')
  await syncQueueFromServer()
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/queue/:tab?', name: 'Queue', component: QueueView },
      { path: '/:rest(.*)*', component: { render: () => null } },
    ],
  })
  await router.push(`/queue/${tab}`)
  await router.isReady()
  return renderToString(createSSRApp(QueueView).use(router))
}

describe('QueueView', () => {
  it('lists the failed songs under the Failed tab', async () => {
    const html = await renderQueue('failed')

    // The "Show each source" switch sits above the list, not instead of it.
    expect(html).toContain('Show each source')
    expect(html).toContain(LIST_OF_ONE_FAILED)
  })

  it('lists the same songs under All', async () => {
    const html = await renderQueue('all')

    expect(html).not.toContain('Show each source')
    expect(html).toContain(LIST_OF_ONE_FAILED)
  })

  it('shows only the saved list under Still missing', async () => {
    const html = await renderQueue('missing')

    // Its own list (still loading here), and no queue list or empty
    // state of the other tabs under it.
    expect(html).toContain('Every song that failed')
    expect(html).not.toContain(LIST_OF_ONE_FAILED)
    expect(html).not.toContain('queue.emptyTab.missing')
  })
})
