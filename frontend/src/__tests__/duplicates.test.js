import { describe, expect, it } from 'vitest'

import {
  groupKey,
  keptCopy,
  mergeCounts,
  mergeOutcome,
  mergesFor,
  stillListed,
  suggestedKeep,
} from '../lib/duplicates'

// Copies as the health check lists them: biggest first.
const copy = (file, playlists = []) => ({ file, playlists })
const one = {
  files: [copy('a/One.flac'), copy('b/One.mp3', ['Chill']), copy('c/One.mp3')],
}
const two = { files: [copy('a/Two.mp3'), copy('b/Two.mp3')] }
const three = {
  files: [copy('a/Three.mp3', ['Mix']), copy('b/Three.mp3', ['Gym'])],
}

describe('suggestedKeep', () => {
  it('keeps the copy in the most playlists', () => {
    expect(suggestedKeep(one)).toBe('b/One.mp3')
  })

  it('keeps the biggest copy (the first listed) among equals', () => {
    expect(suggestedKeep(two)).toBe('a/Two.mp3')
    expect(suggestedKeep(three)).toBe('a/Three.mp3')
  })

  it('has nothing to suggest for an empty group', () => {
    expect(suggestedKeep({ files: [] })).toBe('')
    expect(suggestedKeep(null)).toBe('')
  })
})

describe('keptCopy', () => {
  it('keeps the copy picked on the card', () => {
    expect(keptCopy(one, 'c/One.mp3')).toBe('c/One.mp3')
  })

  it('falls back to the suggestion without a pick, or a stale one', () => {
    expect(keptCopy(one, '')).toBe('b/One.mp3')
    expect(keptCopy(one, 'gone/One.mp3')).toBe('b/One.mp3')
  })
})

describe('mergesFor', () => {
  const groups = [one, two, three]

  it('sends each selected group with the copy its card shows', () => {
    const selected = new Set([groupKey(one), groupKey(three)])
    const choices = { [groupKey(three)]: 'b/Three.mp3' }

    expect(mergesFor(groups, selected, choices)).toEqual([
      // Never changed: the suggestion.
      { keep: 'b/One.mp3', remove: ['a/One.flac', 'c/One.mp3'] },
      // Picked on its card.
      { keep: 'b/Three.mp3', remove: ['a/Three.mp3'] },
    ])
  })

  it('uses the suggestion for groups whose card was never shown', () => {
    // "Select all" covers groups past "Show more": no card, no choice.
    const all = new Set(groups.map(groupKey))

    expect(mergesFor(groups, all, {}).map((m) => m.keep)).toEqual([
      'b/One.mp3',
      'a/Two.mp3',
      'a/Three.mp3',
    ])
  })

  it('leaves out selected groups that are no longer listed', () => {
    const selected = new Set(['gone|group', groupKey(two)])

    expect(mergesFor(groups, selected)).toEqual([
      { keep: 'a/Two.mp3', remove: ['b/Two.mp3'] },
    ])
  })
})

describe('mergeCounts', () => {
  it('counts groups and the copies they remove', () => {
    const all = new Set([one, two, three].map(groupKey))
    expect(mergeCounts(mergesFor([one, two, three], all))).toEqual({
      groups: 3,
      copies: 4,
    })
    expect(mergeCounts([])).toEqual({ groups: 0, copies: 0 })
  })
})

describe('stillListed', () => {
  it('drops groups a merge or a new check took off the list', () => {
    const selected = new Set([groupKey(one), groupKey(two)])
    // One copy of "one" was merged: its group changed, so it drops out.
    const after = [{ files: one.files.slice(0, 2) }, two]

    expect([...stillListed(selected, after)]).toEqual([groupKey(two)])
  })
})

describe('mergeOutcome', () => {
  it('tells one merge from many and counts what many removed', () => {
    expect(
      mergeOutcome({ kept: 'a.mp3', removed: ['b.mp3'], failed: [] })
    ).toMatchObject({ many: false, copies: 1 })
    expect(
      mergeOutcome({
        merged: [
          { kept: 'a.mp3', removed: ['b.mp3'] },
          { kept: 'c.mp3', removed: ['d.mp3', 'e.mp3'] },
        ],
        failed_groups: [{ keep: 'f.mp3', code: 'dedupe_missing' }],
      })
    ).toMatchObject({ many: true, groups: 2, copies: 3 })
    expect(mergeOutcome(null)).toBeNull()
  })
})
