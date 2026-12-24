// The stage and the page, rendered to a string: no answer may be in the
// DOM before it is revealed.
import { describe, expect, it, vi } from 'vitest'
import { createSSRApp, h, ref } from 'vue'
import { renderToString } from 'vue/server-renderer'

const state = vi.hoisted(() => ({ loaded: true, playlists: [] }))
vi.mock('/src/model/coverPalette', async () => {
  const { computed } = await import('vue')
  return {
    useCoverPalette: (track) =>
      computed(() => (track.value ? { background: '#abcdef' } : null)),
  }
})
vi.mock('/src/model/ui', () => ({
  useUi: () => ({ pushModal: () => 1, popModal: () => {} }),
}))
vi.mock('/src/model/library', async () => {
  const { ref: r } = await import('vue')
  return {
    useLibrary: () => ({
      loaded: r(state.loaded),
      error: r(''),
      playlists: r(state.playlists),
      load: () => {},
      loadPlaylistTracks: () => {},
      findPlaylist: () => null,
    }),
  }
})
vi.mock('/src/model/player', () => ({
  usePlayer: () => ({ currentTrack: ref(null) }),
}))
vi.mock('/src/model/sync', () => ({ useSync: () => ({ role: ref('') }) }))
vi.mock('vue-router', () => ({
  RouterLink: { render: () => null },
  useRoute: () => ({ query: {} }),
  onBeforeRouteLeave: () => {},
}))

import QuizStage from '../components/quiz/QuizStage.vue'
import QuizView from '../views/QuizView.vue'
import { createQuizGame } from '../model/quiz'
import en from '../i18n/locales/en.js'

const secret = {
  file: 'Secretfile.mp3',
  url: '/downloads/Secretfile.mp3',
  cover: '/cover?file=Secretfile.mp3',
  hasCover: true,
  title: 'Zzyzx Title',
  artist: 'Qwerty Artist',
  album: 'Plugh Album',
  duration: 200,
}
const WORDS = ['Zzyzx', 'Qwerty', 'Plugh', 'Secretfile', '#abcdef']

function newGame(mode) {
  const game = createQuizGame({
    createAudio: () => ({
      play: () => Promise.resolve(),
      pause: () => {},
      addEventListener: () => {},
      removeEventListener: () => {},
      removeAttribute: () => {},
      load: () => {},
    }),
    timers: { setInterval: () => 1, clearInterval: () => {} },
    wakeLock: () => null,
    doc: null,
  })
  game.start([secret], { mode })
  return game
}

async function render(component, props) {
  const context = {}
  const app = createSSRApp({ render: () => h(component, props) })
  const html = await renderToString(app, context)
  return html + Object.values(context.teleports || {}).join('')
}

describe('the quiz stage', () => {
  for (const mode of ['classic', 'expert']) {
    it(`${mode}: says nothing of the song before the answer`, async () => {
      const game = newGame(mode)
      const html = await render(QuizStage, { game, playlistTitle: 'Mix' })
      expect(html).toContain('role="dialog"')
      expect(html).toContain('aria-modal="true"')
      expect(html).toContain('data-ring')
      for (const word of WORDS) expect(html).not.toContain(word)
      game.skip()
      const revealed = await render(QuizStage, { game, playlistTitle: 'Mix' })
      for (const word of WORDS) expect(revealed).toContain(word)
    })
  }

  it('lists the songs played at the end', async () => {
    const game = newGame('classic')
    game.skip()
    game.skip()
    const html = await render(QuizStage, { game })
    expect(html).toContain(en.quiz.replay)
    expect(html).toContain('Zzyzx')
  })
})

describe('the quiz page', () => {
  it('shows a skeleton while the playlists load', async () => {
    Object.assign(state, { loaded: false, playlists: [] })
    const html = await render(QuizView)
    expect(html).toContain('skeleton')
    expect(html).not.toContain(en.quiz.emptyTitle)
  })

  it('says so when there is no playlist', async () => {
    Object.assign(state, { loaded: true, playlists: [] })
    expect(await render(QuizView)).toContain(en.quiz.emptyTitle)
  })

  it('offers the playlists, both modes, and waits for a pick', async () => {
    Object.assign(state, {
      loaded: true,
      playlists: [
        { key: 'mix', name: 'Mix', title: 'My Mix', fileCount: 3, covers: [] },
      ],
    })
    const html = await render(QuizView)
    expect(html).toContain('My Mix')
    expect(html).toContain(en.quiz.classic.name)
    expect(html).toContain(en.quiz.expert.name)
    expect(html).toContain(en.quiz.pickFirst)
    expect(html).not.toContain('data-quiz-stage')
  })
})
