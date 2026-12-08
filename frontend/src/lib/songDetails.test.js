import { describe, expect, it } from 'vitest'
import {
  candidateChecks,
  formatLine,
  matchMethodKey,
  navidromeVerdict,
  savedByKey,
  spotifyTrackUrl,
} from './songDetails'

describe('song details', () => {
  it('names how a match was made', () => {
    expect(matchMethodKey('path')).toBe('songDetails.method.path')
    expect(matchMethodKey('title_artist')).toBe(
      'songDetails.method.title_artist'
    )
    expect(matchMethodKey('weird')).toBe('songDetails.method.any')
    expect(savedByKey('filename')).toBe('songDetails.savedBy.filename')
    expect(savedByKey('')).toBe('songDetails.savedBy.earlier')
  })

  it('links only real Spotify track ids', () => {
    expect(spotifyTrackUrl('4uLU6hMCjMI75M1A2tKUQC')).toBe(
      'https://open.spotify.com/track/4uLU6hMCjMI75M1A2tKUQC'
    )
    expect(spotifyTrackUrl('spotify-1')).toBe('')
    expect(spotifyTrackUrl('javascript:alert(1)')).toBe('')
    expect(spotifyTrackUrl(undefined)).toBe('')
  })

  it('describes the audio format', () => {
    expect(
      formatLine({ codec: 'mp3', bitrate: 320000, sample_rate: 44100 })
    ).toBe('MP3 · 320 kbps · 44.1 kHz')
    expect(formatLine({ codec: 'flac', bitrate: 0, sample_rate: 48000 })).toBe(
      'FLAC · 48 kHz'
    )
    expect(formatLine({})).toBe('')
    expect(formatLine(null)).toBe('')
  })

  it('lists the checks a candidate ran, in order', () => {
    expect(
      candidateChecks({
        checks: { length: false, title: true, artist: true, path: null },
      })
    ).toEqual([
      { key: 'title', ok: true },
      { key: 'artist', ok: true },
      { key: 'length', ok: false },
    ])
    expect(candidateChecks({})).toEqual([])
  })

  it('sums up the Navidrome check', () => {
    const queries = [{ query: 'x', found: 3 }]
    expect(
      navidromeVerdict({ saved: null, match: { matched: { id: 'a' } } })
    ).toBe('matched')
    expect(
      navidromeVerdict({
        saved: { id: 'a', found: true },
        match: { matched: { id: 'a' } },
      })
    ).toBe('matched')
    expect(
      navidromeVerdict({
        saved: { id: 'old', found: false },
        match: { matched: { id: 'new' } },
      })
    ).toBe('moved')
    expect(
      navidromeVerdict({
        saved: { id: 'old', found: false },
        match: { matched: null, queries },
      })
    ).toBe('savedGone')
    expect(
      navidromeVerdict({ saved: null, match: { matched: null, queries } })
    ).toBe('noMatch')
    expect(
      navidromeVerdict({
        saved: null,
        match: { matched: null, queries: [{ query: 'x', found: 0 }] },
      })
    ).toBe('noResults')
  })
})
