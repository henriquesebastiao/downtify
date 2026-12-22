import { describe, expect, it } from 'vitest'

import { libraryPageState, startsWithNewest } from '../lib/libraryPage.js'

const settled = {
  tab: 'albums',
  loading: false,
  loaded: true,
  ready: true,
  failed: false,
  trackCount: 10,
  playlistCount: 1,
  itemCount: 3,
  filtered: false,
}
const state = (changes) => libraryPageState({ ...settled, ...changes })

describe('what the Library page shows', () => {
  it('shows a tab as soon as its own list is here', () => {
    // The counts and the playlists are still on their way.
    expect(
      state({ loading: true, loaded: false, trackCount: 0, playlistCount: 0 })
    ).toBe('list')
  })

  it('never calls the library empty before it knows', () => {
    for (const tab of ['albums', 'artists', 'playlists', 'tracks']) {
      const waiting = {
        tab,
        loading: true,
        loaded: false,
        trackCount: 0,
        playlistCount: 0,
        itemCount: 0,
      }
      expect(state({ ...waiting, ready: false })).toBe('loading')
      expect(state({ ...waiting, ready: tab !== 'playlists' })).toBe('loading')
    }
  })

  it('waits for the tab, not for whatever else is loading', () => {
    expect(state({ loading: true, ready: false, itemCount: 0 })).toBe('loading')
    // A refresh in the background keeps the list on screen.
    expect(state({ loading: true })).toBe('list')
  })

  it('says so when the library really is empty', () => {
    const empty = { trackCount: 0, playlistCount: 0, itemCount: 0 }
    expect(state(empty)).toBe('empty')
    // The playlists tab still offers saved links and shared playlists.
    expect(state({ ...empty, tab: 'playlists' })).toBe('list')
  })

  it('tells a filter without matches from an empty tab', () => {
    expect(state({ itemCount: 0, filtered: true })).toBe('no-matches')
    expect(state({ itemCount: 0, filtered: true, tab: 'playlists' })).toBe(
      'no-matches'
    )
    expect(state({ itemCount: 0, tab: 'playlists' })).toBe('list')
  })

  it('shows a failure only where there is nothing else to show', () => {
    const failed = { failed: true, loaded: false }
    expect(state({ ...failed, trackCount: 0, itemCount: 0 })).toBe('failed')
    expect(state(failed)).toBe('list')
    // Without the playlists that tab has nothing, whatever the counts say.
    expect(
      state({ ...failed, tab: 'playlists', ready: false, itemCount: 0 })
    ).toBe('failed')
  })
})

describe('starting the Tracks tab with the newest songs', () => {
  const plain = {
    sort: { key: 'added', dir: 'asc' },
    filter: '',
    format: 'all',
  }

  it('is only for the list that starts with them', () => {
    expect(startsWithNewest(plain)).toBe(true)
    expect(startsWithNewest({ ...plain, filter: '  ' })).toBe(true)
    for (const other of [
      { sort: { key: 'added', dir: 'desc' } },
      { sort: { key: 'title', dir: 'asc' } },
      { sort: null },
      { filter: 'love' },
      { format: 'MP3' },
    ]) {
      expect(startsWithNewest({ ...plain, ...other })).toBe(false)
    }
  })
})
