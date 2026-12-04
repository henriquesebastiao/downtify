import { describe, expect, it } from 'vitest'
import en from '/src/i18n/locales/en.js'
import {
  NO_RETRY,
  REASONS,
  analysingNow,
  canRetry,
  errorKey,
  foundCount,
  reasonHint,
  reasonLabel,
  reviewCandidate,
  reviewKey,
  sortReasons,
  stopKey,
} from '/src/lib/youtubeUpgrade'

const at = (key) => key.split('.').reduce((cur, k) => cur?.[k], en)

describe('Upgrade YouTube downloads', () => {
  it('has a label and a hint for every reason the server gives', () => {
    for (const reason of [
      'no_results',
      'no_match',
      'low_confidence',
      'not_better',
      'quality_filtered',
      'search_failed',
      'transfer_failed',
      'tag_mismatch',
      'length_mismatch',
      'unreadable',
      'no_tags',
      'copy_is_transcode',
      'rejected',
      'failed',
      'trash_off',
      'trash_refused',
      'merge_refused',
      'target_exists',
      'write_failed',
      'dedupe_missing',
      'dedupe_invalid',
      'dedupe_replacement_pending',
    ]) {
      expect(REASONS.has(reason), reason).toBe(true)
      expect(reasonHint(reason)).toBe(`youtubeUpgrade.hints.${reason}`)
      expect(reasonLabel(reason)).toBe(`youtubeUpgrade.reasons.${reason}`)
      expect(at(reasonHint(reason)), reason).toBeTruthy()
      expect(at(reasonLabel(reason)), reason).toBeTruthy()
    }
  })

  it('reads an unknown reason as the generic one', () => {
    expect(reasonHint('weird')).toBe('youtubeUpgrade.hints.failed')
    expect(reasonLabel('')).toBe('youtubeUpgrade.reasons.failed')
    expect(reasonHint(undefined)).toBe('youtubeUpgrade.hints.failed')
  })

  it('knows which reasons a settings change cannot fix', () => {
    expect([...NO_RETRY].sort()).toEqual(['no_tags', 'not_better', 'rejected'])
    expect(canRetry('no_results')).toBe(true)
    expect(canRetry('not_better')).toBe(false)
  })

  it('lists the reasons Try again can help first, most files first', () => {
    const sorted = sortReasons([
      { reason: 'not_better', count: 50 },
      { reason: 'no_match', count: 3 },
      { reason: 'no_results', count: 40 },
      { reason: 'low_confidence', count: 3 },
      { reason: 'rejected', count: 2 },
      { reason: 'empty', count: 0 },
    ])
    expect(sorted.map((r) => r.reason)).toEqual([
      'no_results',
      'low_confidence',
      'no_match',
      'not_better',
      'rejected',
    ])
  })

  it('does not change the list it sorts, and takes none', () => {
    const list = [
      { reason: 'b', count: 1 },
      { reason: 'a', count: 2 },
    ]
    sortReasons(list)
    expect(list[0].reason).toBe('b')
    expect(sortReasons(undefined)).toEqual([])
  })

  it('names why a run stopped and why Start was refused', () => {
    expect(stopKey('offline')).toBe('youtubeUpgrade.stopped.offline')
    expect(stopKey('unreachable')).toBe('youtubeUpgrade.stopped.unreachable')
    expect(stopKey('not_configured')).toBe(
      'youtubeUpgrade.stopped.not_configured'
    )
    expect(stopKey('odd')).toBe('youtubeUpgrade.stopped.unreachable')
    expect(errorKey('slskd_off')).toBe('youtubeUpgrade.errors.slskd_off')
    expect(errorKey('library_only')).toBe('youtubeUpgrade.errors.library_only')
    expect(errorKey('nope')).toBe('youtubeUpgrade.errors.failed')
    for (const key of [stopKey('offline'), errorKey('trash_off')]) {
      expect(at(key)).toBeTruthy()
    }
  })

  it('counts found files without the ones that were fine', () => {
    expect(
      foundCount({ waiting: 4, upgraded: 2, failed: 1, review: 1, fine: 9 })
    ).toBe(8)
    expect(foundCount(undefined)).toBe(0)
  })

  it('shows analysis progress only while it runs', () => {
    expect(
      analysingNow({ running: true, analysing: { done: 2, total: 5 } })
    ).toBe(true)
    expect(
      analysingNow({ running: true, analysing: { done: 5, total: 5 } })
    ).toBe(false)
    expect(
      analysingNow({ running: false, analysing: { done: 2, total: 5 } })
    ).toBe(false)
    expect(analysingNow(null)).toBe(false)
  })

  it('describes a review: why, and the copy offered', () => {
    expect(reviewKey('weak_match')).toBe('youtubeUpgrade.review.weak_match')
    expect(reviewKey('unsure')).toBe('youtubeUpgrade.review.unsure')
    expect(reviewKey('other')).toBe('youtubeUpgrade.review.weak_match')
    const row = {
      reason: 'weak_match',
      review: {
        candidate: {
          username: 'peer',
          filename: 'Music\\Artist\\01 Song.mp3',
          bitRate: 320,
          isVariableBitRate: false,
          size: 9000000,
          match_score: 6,
        },
      },
    }
    expect(reviewCandidate(row)).toEqual({
      name: '01 Song.mp3',
      format: 'mp3',
      bitrate: 320,
      vbr: false,
      size: 9000000,
      username: 'peer',
      score: 6,
    })
    expect(reviewCandidate({ review: null })).toBeNull()
  })
})
