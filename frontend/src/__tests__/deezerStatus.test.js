import { describe, expect, it } from 'vitest'

import {
  deezerNotice,
  hiddenSince,
  hideNotice,
  sayLinksClosed,
} from '../lib/deezerStatus'
import { AVAILABLE_LOCALES, loadLocale } from '../i18n'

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

describe('a Deezer link that no longer opens', () => {
  const t = (key) => `<${key}>`
  const failed = (status, data) => ({ response: { status, data } })

  it('says so in the page’s language', () => {
    const error = failed(410, { detail: 'Deezer has closed…' })
    sayLinksClosed(error, t)
    expect(error.response.data.detail).toBe('<deezerClosed.links>')
  })

  it('leaves every other failure as it is', () => {
    const error = failed(404, { detail: 'Not found' })
    sayLinksClosed(error, t)
    expect(error.response.data.detail).toBe('Not found')
    sayLinksClosed(failed(410, null), t)
    sayLinksClosed(new Error('offline'), t)
  })

  it('has the message in every language', async () => {
    for (const { code } of AVAILABLE_LOCALES) {
      const { deezerClosed } = await loadLocale(code)
      expect(deezerClosed.links, code).toMatch(/Spotify.*YouTube Music/)
    }
  })
})
