import { describe, expect, it } from 'vitest'

import {
  deezerNotice,
  hiddenSince,
  hideNotice,
  offerYouTubeRatings,
} from '../lib/deezerStatus'

const CLOSED = {
  closed: true,
  since: '2027-01-15T10:00:00+00:00',
  next_try: '2027-01-15T11:00:00+00:00',
}

function memoryStorage() {
  const values = {}
  return {
    getItem: (key) => values[key] ?? null,
    setItem: (key, value) => {
      values[key] = String(value)
    },
  }
}

describe('deezerNotice', () => {
  it('says nothing while Deezer is open or the status is unknown', () => {
    expect(deezerNotice(null)).toBeNull()
    expect(deezerNotice({ closed: false, since: null })).toBeNull()
  })

  it('shows when Deezer closed and when it is asked again', () => {
    expect(deezerNotice(CLOSED)).toEqual({
      since: CLOSED.since,
      nextTry: CLOSED.next_try,
    })
  })

  it('stays hidden for the closing that was hidden, not a later one', () => {
    expect(deezerNotice(CLOSED, CLOSED.since)).toBeNull()
    expect(
      deezerNotice(
        { ...CLOSED, since: '2027-02-01T00:00:00+00:00' },
        CLOSED.since
      )
    ).not.toBeNull()
  })

  it('remembers the hidden closing in the given storage', () => {
    const storage = memoryStorage()
    expect(hiddenSince(storage)).toBe('')
    hideNotice(CLOSED.since, storage)
    expect(hiddenSince(storage)).toBe(CLOSED.since)
  })

  it('copes without storage', () => {
    const broken = {
      getItem: () => {
        throw new Error('no storage')
      },
      setItem: () => {
        throw new Error('no storage')
      },
    }
    expect(hiddenSince(broken)).toBe('')
    expect(() => hideNotice(CLOSED.since, broken)).not.toThrow()
  })
})

describe('offerYouTubeRatings', () => {
  const settings = (source, enabled = true) => ({
    navidrome: { enabled },
    navidrome_ratings: { source },
  })

  it('is for an admin whose Navidrome stars come from Deezer', () => {
    const offer = (given) =>
      offerYouTubeRatings({
        admin: true,
        loaded: true,
        settings: settings('deezer'),
        ...given,
      })
    expect(offer()).toBe(true)
    expect(offer({ admin: false })).toBe(false)
    expect(offer({ loaded: false })).toBe(false)
    expect(offer({ settings: settings('youtube_music') })).toBe(false)
    expect(offer({ settings: settings('deezer', false) })).toBe(false)
    expect(offer({ settings: {} })).toBe(false)
  })
})
