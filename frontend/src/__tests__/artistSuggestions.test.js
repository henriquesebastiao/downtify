import { describe, expect, it } from 'vitest'
import {
  appendSuggestionPage,
  emptySuggestionPage,
  libraryCounts,
} from '../lib/artistSuggestions'

const page = (names, next_offset = null, total = names.length) => ({
  items: names.map((name) => ({ name })),
  total,
  next_offset,
})

describe('appendSuggestionPage', () => {
  it('adds the next page below the first', () => {
    const merged = appendSuggestionPage(
      page(['A', 'B'], 2, 3),
      page(['C'], null, 3)
    )
    expect(merged.items.map((row) => row.name)).toEqual(['A', 'B', 'C'])
    expect(merged.next_offset).toBeNull()
    expect(merged.total).toBe(3)
  })

  it('does not repeat an artist the list shifted onto the next page', () => {
    const merged = appendSuggestionPage(
      page(['A', 'B'], 2),
      page(['B', 'C'], 4, 6)
    )
    expect(merged.items.map((row) => row.name)).toEqual(['A', 'B', 'C'])
    expect(merged.next_offset).toBe(4)
  })

  it('starts from an empty list', () => {
    expect(emptySuggestionPage()).toEqual({
      items: [],
      total: 0,
      next_offset: null,
    })
    expect(
      appendSuggestionPage(emptySuggestionPage(), page(['A'])).items
    ).toEqual([{ name: 'A' }])
  })
})

describe('libraryCounts', () => {
  it('says how many of the tracks are as a guest', () => {
    expect(
      libraryCounts({ track_count: 54, guest_count: 12, album_count: 6 })
    ).toEqual([
      ['tracks', 54],
      ['guest', 12],
      ['albums', 6],
    ])
  })

  it('leaves out what there is none of', () => {
    expect(
      libraryCounts({ track_count: 3, guest_count: 0, album_count: 0 })
    ).toEqual([['tracks', 3]])
    expect(libraryCounts({ track_count: 3 })).toEqual([['tracks', 3]])
  })
})
