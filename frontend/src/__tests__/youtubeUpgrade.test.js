import { describe, expect, it } from 'vitest'
import en from '/src/i18n/locales/en.js'
import {
  NO_RETRY,
  REASONS,
  analysingNow,
  canRetry,
  errorKey,
  fileName,
  foundCount,
  queueBanner,
  waitKey,
  reasonHint,
  reasonLabel,
  sortReasons,
  stopKey,
} from '/src/lib/youtubeUpgrade'

const at = (key) => key.split('.').reduce((cur, k) => cur?.[k], en)

describe('Upgrade YouTube downloads', () => {
  it('has a label and a hint for every reason the server gives', () => {
    for (const reason of [
      'no_results',
      'no_match',
      'weak_match',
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

  it('has no review left: no rejected reason, no review strings', () => {
    expect(REASONS.has('rejected')).toBe(false)
    const block = en.youtubeUpgrade
    for (const key of ['review', 'reviewTitle', 'accept', 'reject']) {
      expect(block[key], key).toBeUndefined()
    }
    expect(block.counts.review).toBeUndefined()
    expect(block.errors.not_in_review).toBeUndefined()
    expect(block.failedHint).not.toMatch(/settings/i)
  })

  it('knows which reasons trying again cannot fix', () => {
    expect([...NO_RETRY].sort()).toEqual(['no_tags', 'not_better'])
    expect(canRetry('weak_match')).toBe(true)
    expect(canRetry('no_results')).toBe(true)
    expect(canRetry('not_better')).toBe(false)
  })

  it('lists the reasons Try again can help first, most files first', () => {
    const sorted = sortReasons([
      { reason: 'not_better', count: 50 },
      { reason: 'no_match', count: 3 },
      { reason: 'no_results', count: 40 },
      { reason: 'low_confidence', count: 3 },
      { reason: 'no_tags', count: 2 },
      { reason: 'empty', count: 0 },
    ])
    expect(sorted.map((r) => r.reason)).toEqual([
      'no_results',
      'low_confidence',
      'no_match',
      'not_better',
      'no_tags',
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
      foundCount({ waiting: 4, upgraded: 2, failed: 1, missing: 1, fine: 9 })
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

  it('tells the Queue page whether the upgrade runs, and how far', () => {
    const counts = {
      waiting: 40,
      upgraded: 50,
      failed: 10,
      missing: 3,
      fine: 7,
    }
    expect(
      queueBanner({
        running: true,
        waiting_for_downloads: false,
        current: 'Artist\\Album/01 Song.mp3',
        counts,
      })
    ).toEqual({
      kind: 'running',
      wait: '',
      left: 40,
      total: 100, // gone songs don't count
      current: '01 Song.mp3',
    })
    expect(
      queueBanner({ running: true, waiting_for_downloads: true, counts: {} })
    ).toEqual({
      kind: 'running',
      wait: 'youtubeUpgrade.waitingForDownloads',
      left: 0,
      total: 0,
      current: '',
    })
    // Not running: a quiet line only when it runs each night.
    expect(queueBanner({ running: false, nightly: true, counts })).toEqual({
      kind: 'nightly',
    })
    expect(queueBanner({ running: false, nightly: false, counts })).toBeNull()
    expect(queueBanner(null)).toBeNull()
  })

  it('says why a run waits: a paused queue, or downloads still going', () => {
    const run = { running: true, waiting_for_downloads: true }
    expect(waitKey(run)).toBe('youtubeUpgrade.waitingForDownloads')
    expect(waitKey({ ...run, downloads_paused: true })).toBe(
      'youtubeUpgrade.queuePaused'
    )
    expect(waitKey({ ...run, waiting_for_downloads: false })).toBe('')
    expect(waitKey({ ...run, running: false, downloads_paused: true })).toBe('')
    expect(waitKey(null)).toBe('')
    expect(
      queueBanner({ ...run, downloads_paused: true, counts: {} }).wait
    ).toBe('youtubeUpgrade.queuePaused')
    expect(en.youtubeUpgrade.queuePaused).toBeTruthy()
    expect(en.youtubeUpgrade.openQueue).toBeTruthy()
  })

  it('names the count tile and the group alike', () => {
    expect(en.youtubeUpgrade.counts.failed).toBe(en.youtubeUpgrade.failedTitle)
  })

  it('says other versions are skipped on purpose (no_match)', () => {
    expect(en.youtubeUpgrade.hints.no_match).toMatch(/another version/)
    expect(en.youtubeUpgrade.hints.no_match).toMatch(/mix/)
  })

  it('has every Queue page string', () => {
    for (const key of [
      'queueTitle',
      'queueLeft',
      'queueNightly',
      'waitingForDownloads',
    ]) {
      expect(en.youtubeUpgrade[key], key).toBeTruthy()
    }
    expect(en.youtubeUpgrade.queueLeft).toContain('{left}')
    expect(en.youtubeUpgrade.queueLeft).toContain('{total}')
  })

  it('shows a file by its name only', () => {
    expect(fileName('a/b/c.mp3')).toBe('c.mp3')
    expect(fileName('a\\b.mp3')).toBe('b.mp3')
    expect(fileName(undefined)).toBe('')
  })
})
