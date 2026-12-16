import { describe, expect, it } from 'vitest'
import { describeOrigin, originOf } from '../lib/queueOrigin'
import en from '../i18n/locales/en.js'

describe('originOf', () => {
  it('reads queued_by from a song or a server job', () => {
    const origin = { kind: 'csv', name: 'Mine' }
    expect(originOf({ queued_by: origin })).toBe(origin)
    expect(originOf({ song: { queued_by: origin } })).toBe(origin)
  })

  it('ignores missing, odd and unknown values', () => {
    expect(originOf(null)).toBeNull()
    expect(originOf({})).toBeNull()
    expect(originOf({ queued_by: 'playlist' })).toBeNull()
    expect(originOf({ queued_by: { kind: 'later-kind' } })).toBeNull()
  })
})

describe('describeOrigin', () => {
  it('names the playlist and links it', () => {
    expect(
      describeOrigin({
        kind: 'playlist',
        name: 'F 2.0',
        url: 'https://open.spotify.com/playlist/x',
      })
    ).toEqual({
      key: 'playlist',
      params: { name: 'F 2.0' },
      url: 'https://open.spotify.com/playlist/x',
    })
  })

  it('falls back to a plain line without a name', () => {
    expect(describeOrigin({ kind: 'album' })).toEqual({
      key: 'albumAny',
      params: {},
      url: '',
    })
  })

  it('never links anything but https', () => {
    expect(
      describeOrigin({ kind: 'song', url: 'javascript:alert(1)' }).url
    ).toBe('')
  })

  it('has an English line for every kind', () => {
    for (const kind of [
      'song',
      'playlist',
      'album',
      'csv',
      'doctor',
      'backup',
      'replace',
      'low_bitrate',
      'app',
    ]) {
      const { key } = describeOrigin({ kind })
      expect(en.queue.queuedBy[key], kind).toBeTruthy()
    }
    expect(en.queue.queuedBy.title).toBeTruthy()
  })
})
