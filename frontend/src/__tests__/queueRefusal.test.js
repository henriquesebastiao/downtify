import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { createMemoryHistory, createRouter } from 'vue-router'

// A queue row for a song the server refused on purpose (the download
// policy, the music trash) says why in words, not with the raw code.
const admin = vi.hoisted(() => ({ value: true }))

// Reads `window.location` on import; nothing here calls the server.
vi.mock('/src/config.js', () => ({ default: {} }))
vi.mock('/src/model/api', () => {
  const api = new Proxy(
    { onMessage: () => () => {}, downloadFileURL: () => '' },
    {
      get: (target, name) =>
        name in target ? target[name] : () => Promise.resolve({ data: {} }),
    }
  )
  return { default: api }
})
vi.mock('/src/model/auth', async (importOriginal) => {
  const { computed } = await import('vue')
  const actual = await importOriginal()
  return {
    ...actual,
    useAuth: () => ({
      ...actual.useAuth(),
      isAdmin: computed(() => admin.value),
    }),
  }
})

import QueueItem from '../components/queue/QueueItem.vue'
import { setLocale } from '../i18n'

const SONG = { song_id: 'sp-1', name: 'Silvera', artists: ['Gojira'] }

async function row(message) {
  await setLocale('en')
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: { render: () => null } }],
  })
  await router.push('/queue')
  await router.isReady()
  const item = { key: SONG.song_id, state: 'failed', song: SONG, message }
  const html = await renderToString(
    createSSRApp(QueueItem, { item }).use(router)
  )
  // What the row shows, not the template's own comments.
  return html.replace(/<!--[\s\S]*?-->/g, '')
}

describe('a refused song in the queue', () => {
  beforeEach(() => {
    admin.value = true
  })

  it('says it is in the music trash and links an admin there', async () => {
    const html = await row('library_trash_excluded')

    expect(html).toContain(
      'In the music trash: an admin has to allow it again.'
    )
    expect(html).not.toContain('library_trash_excluded')
    expect(html).toContain('href="/library/trash"')
    expect(html).toContain('Open the trash')
  })

  it('gives no trash link to someone who cannot use it', async () => {
    admin.value = false
    const html = await row('library_trash_excluded')

    expect(html).toContain('In the music trash')
    expect(html).not.toContain('/library/trash')
  })

  it('says an exclusion in words', async () => {
    const html = await row('download_excluded')

    expect(html).toContain('Downloads suspended for this track.')
    expect(html).not.toContain('download_excluded')
    expect(html).not.toContain('/library/trash')
  })

  it('does not call a song downloading elsewhere excluded or failed', async () => {
    const html = await row('download_already_active')

    expect(html).toContain('An attempt for this track is already in progress.')
    expect(html).not.toContain('download_already_active')
    expect(html).not.toMatch(/suspended|music trash/i)
    expect(html).not.toContain('text-danger')
    expect(html).not.toContain('border-danger')
  })

  it('still reads the code an older server saved as "Error: …"', async () => {
    const html = await row('Error: library_trash_excluded')

    expect(html).toContain('In the music trash')
  })

  it('keeps any other failure as it was', async () => {
    const html = await row('Could not find a YouTube match')

    expect(html).toContain('Could not find a YouTube match')
    expect(html).toContain('text-danger')
  })
})
