import { describe, expect, it, vi } from 'vitest'
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'
import {
  activeAfterTyping,
  keyAction,
  pickerOptions,
  splitTyped,
  typedNames,
  watchedArtists,
  withArtists,
  withoutArtist,
} from '../lib/artistPicker'

vi.mock('/src/model/monitor', () => ({
  default: { listMonitoredPlaylists: () => Promise.resolve({ data: [] }) },
}))

import ArtistPicker from '../components/settings/ArtistPicker.vue'
import { setLocale } from '../i18n'

const WATCHED = ['Dan Vasc', 'Earth, Wind & Fire', 'Nora Vale', 'Vale of Pnath']

describe('watchedArtists', () => {
  it('names the artists of the Monitor list, not its playlists', () => {
    expect(
      watchedArtists([
        { kind: 'playlist', name: 'Road mix' },
        { kind: 'artist', name: 'Nora Vale' },
        { kind: 'artist', name: 'Dan Vasc' },
      ])
    ).toEqual(['Dan Vasc', 'Nora Vale'])
  })

  it('names an artist once, whatever the case, and skips a blank name', () => {
    expect(
      watchedArtists([
        { kind: 'artist', name: 'Nora Vale' },
        { kind: 'artist', name: ' nora vale ' },
        { kind: 'artist', name: '  ' },
        { kind: 'artist' },
      ])
    ).toEqual(['Nora Vale'])
  })

  it('is empty for an answer that is no list', () => {
    expect(watchedArtists(undefined)).toEqual([])
    expect(watchedArtists({ detail: 'Sign in required' })).toEqual([])
  })
})

describe('pickerOptions', () => {
  const options = (text, chosen = [], limit) =>
    pickerOptions({ watched: WATCHED, chosen, text, limit })

  it('offers the watched artists before anything is typed', () => {
    expect(options('')).toEqual(
      WATCHED.map((name) => ({ kind: 'watched', name }))
    )
  })

  it('leaves out the artists already chosen, whatever the case', () => {
    expect(options('', ['nora vale', 'Dan Vasc']).map((o) => o.name)).toEqual([
      'Earth, Wind & Fire',
      'Vale of Pnath',
    ])
  })

  it('shows no more than the limit', () => {
    expect(options('', [], 2)).toHaveLength(2)
  })

  it('puts a name that starts with the text before one that has it later', () => {
    // "Vale of Pnath" starts with it, "Nora Vale" has it as a second word.
    expect(options('vale').map((o) => o.name)).toEqual([
      'Vale of Pnath',
      'Nora Vale',
      'vale',
    ])
  })

  it('finds the text inside a word too, after the word starts', () => {
    expect(options('ir').map((o) => o.name)).toEqual([
      'Earth, Wind & Fire',
      'ir',
    ])
  })

  it('ends with the text as typed, for an artist the Monitor does not have', () => {
    expect(options(' AC/DC ')).toEqual([{ kind: 'typed', name: 'AC/DC' }])
  })

  it('offers the watched spelling instead of the same name typed', () => {
    expect(options('dan vasc')).toEqual([{ kind: 'watched', name: 'Dan Vasc' }])
  })

  it('offers nothing for a name that is already chosen', () => {
    expect(options('ac/dc', ['AC/DC'])).toEqual([])
  })

  it('works without a Monitor list: only the typed name', () => {
    expect(pickerOptions({ watched: [], chosen: [], text: 'Kite' })).toEqual([
      { kind: 'typed', name: 'Kite' },
    ])
    expect(pickerOptions({ watched: [], chosen: [], text: '' })).toEqual([])
  })
})

describe('typedNames', () => {
  it('reads one name, trimmed', () => {
    expect(typedNames('  Nora Vale ')).toEqual(['Nora Vale'])
  })

  it('reads several names between semicolons or on lines of their own', () => {
    expect(typedNames('AC/DC; Earth, Wind & Fire\nNora Vale;;')).toEqual([
      'AC/DC',
      'Earth, Wind & Fire',
      'Nora Vale',
    ])
  })

  it('keeps a comma as part of a name', () => {
    expect(typedNames('Earth, Wind & Fire')).toEqual(['Earth, Wind & Fire'])
  })

  it('is empty for blank text', () => {
    expect(typedNames('  ')).toEqual([])
    expect(typedNames(undefined)).toEqual([])
  })
})

describe('splitTyped', () => {
  // A phone's keyboard, or text dropped into the field, brings a
  // semicolon as text, not as a key press.
  it('leaves a name that is still being typed in the field', () => {
    expect(splitTyped('Kite')).toEqual({ names: [], rest: 'Kite' })
    expect(splitTyped('Earth, Wind & Fi')).toEqual({
      names: [],
      rest: 'Earth, Wind & Fi',
    })
  })

  it('takes out the names a semicolon has ended', () => {
    expect(splitTyped('Earth, Wind & Fire;')).toEqual({
      names: ['Earth, Wind & Fire'],
      rest: '',
    })
    expect(splitTyped('AC/DC; Kite; No')).toEqual({
      names: ['AC/DC', 'Kite'],
      rest: 'No',
    })
  })

  it('drops a semicolon that ends nothing', () => {
    expect(splitTyped(';')).toEqual({ names: [], rest: '' })
  })
})

describe('withArtists', () => {
  it('adds names at the end', () => {
    expect(withArtists(['AC/DC'], ['Nora Vale', 'Kite'])).toEqual([
      'AC/DC',
      'Nora Vale',
      'Kite',
    ])
  })

  it('does not add a name twice, whatever the case', () => {
    expect(withArtists(['AC/DC'], ['ac/dc', 'Kite', 'KITE'])).toEqual([
      'AC/DC',
      'Kite',
    ])
  })

  it('skips blank names and leaves the list it was given alone', () => {
    const chosen = ['AC/DC']
    expect(withArtists(chosen, ['  ', ' Kite '])).toEqual(['AC/DC', 'Kite'])
    expect(chosen).toEqual(['AC/DC'])
  })

  it('starts a list when there is none yet', () => {
    expect(withArtists(undefined, ['Kite'])).toEqual(['Kite'])
  })
})

describe('withoutArtist', () => {
  it('takes one name out by its place', () => {
    expect(withoutArtist(['AC/DC', 'Kite', 'Nora Vale'], 1)).toEqual([
      'AC/DC',
      'Nora Vale',
    ])
  })

  it('leaves the list it was given alone', () => {
    const chosen = ['AC/DC', 'Kite']
    withoutArtist(chosen, 0)
    expect(chosen).toEqual(['AC/DC', 'Kite'])
  })
})

describe('activeAfterTyping', () => {
  const some = [{ kind: 'watched', name: 'Dan Vasc' }]

  it('marks the best match once something is typed', () => {
    expect(activeAfterTyping('da', some)).toBe(0)
  })

  it('marks nothing while the field is empty, so Enter adds nothing', () => {
    expect(activeAfterTyping('', some)).toBe(-1)
    expect(activeAfterTyping('  ', some)).toBe(-1)
  })

  it('marks nothing when there is nothing to pick', () => {
    expect(activeAfterTyping('da', [])).toBe(-1)
  })
})

describe('keyAction', () => {
  const OPTIONS = [
    { kind: 'watched', name: 'Dan Vasc' },
    { kind: 'watched', name: 'Vale of Pnath' },
    { kind: 'typed', name: 'da' },
  ]
  const act = (key, state = {}) =>
    keyAction({
      key,
      text: 'da',
      active: 0,
      options: OPTIONS,
      chosen: ['AC/DC'],
      open: true,
      ...state,
    })

  it('moves down the list and back to its top', () => {
    expect(act('ArrowDown', { active: -1 })).toEqual({ move: 0 })
    expect(act('ArrowDown', { active: 0 })).toEqual({ move: 1 })
    expect(act('ArrowDown', { active: 2 })).toEqual({ move: 0 })
  })

  it('moves up the list and round to its end', () => {
    expect(act('ArrowUp', { active: 2 })).toEqual({ move: 1 })
    expect(act('ArrowUp', { active: 0 })).toEqual({ move: 2 })
    expect(act('ArrowUp', { active: -1 })).toEqual({ move: 2 })
  })

  it('leaves the arrow keys alone when there is nothing to pick', () => {
    expect(act('ArrowDown', { options: [] })).toBeNull()
    expect(act('ArrowUp', { options: [] })).toBeNull()
  })

  it('adds the marked artist on Enter', () => {
    expect(act('Enter', { active: 1 })).toEqual({ add: ['Vale of Pnath'] })
  })

  it('adds the text as typed on Enter when nothing is marked', () => {
    expect(act('Enter', { active: -1, text: ' Kite ' })).toEqual({
      add: ['Kite'],
    })
  })

  it('keeps Enter from doing anything else while the field is empty', () => {
    // Nothing to add, and it must not submit a form around the field.
    expect(act('Enter', { active: -1, text: '' })).toEqual({ add: [] })
  })

  it('adds the text as typed on a semicolon, whatever is marked', () => {
    expect(act(';', { active: 0, text: 'Dan' })).toEqual({ add: ['Dan'] })
    expect(act(';', { text: '' })).toEqual({ add: [] })
  })

  it('leaves a comma to the name being typed', () => {
    expect(act(',')).toBeNull()
  })

  it('takes the last artist out on Backspace in an empty field', () => {
    expect(act('Backspace', { text: '' })).toEqual({ removeLast: true })
  })

  it('leaves Backspace to the text, and to an empty list', () => {
    expect(act('Backspace', { text: 'da' })).toBeNull()
    expect(act('Backspace', { text: '', chosen: [] })).toBeNull()
  })

  it('closes the list on Escape, and leaves Escape alone once closed', () => {
    expect(act('Escape')).toEqual({ close: true })
    expect(act('Escape', { open: false })).toBeNull()
  })
})

describe('ArtistPicker', () => {
  const render = (props) => {
    setLocale('en')
    return renderToString(createSSRApp(ArtistPicker, props))
  }

  it('shows each chosen artist with a button that removes it', async () => {
    const html = await render({
      modelValue: ['AC/DC', 'Earth, Wind & Fire'],
      label: 'Only for these artists',
    })
    expect(html).toContain('AC/DC')
    expect(html).toContain('Earth, Wind &amp; Fire')
    expect(html).toMatch(/<button[^>]*aria-label="Remove AC\/DC"/)
    expect(html).toMatch(
      /<button[^>]*aria-label="Remove Earth, Wind &amp; Fire"/
    )
  })

  it('is a combobox named like its setting, with its list closed', async () => {
    const html = await render({
      modelValue: [],
      label: 'Only for these artists',
    })
    const input = html.match(/<input[^>]*>/)[0]
    expect(input).toContain('role="combobox"')
    expect(input).toContain('aria-label="Only for these artists"')
    expect(input).toContain('aria-expanded="false"')
    expect(input).toContain('placeholder="Add an artist"')
    expect(html).not.toContain('role="listbox"')
  })

  it('shows a saved value that is no list as no artists', async () => {
    const html = await render({ modelValue: null, label: 'Artists' })
    expect(html).not.toContain('aria-label="Remove')
  })
})
