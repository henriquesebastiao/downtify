// The artist picker of "Only for these artists" (Settings → Downloads &
// files → Music videos): the artists chosen show as chips, and the field
// after them suggests the artists of the Monitor list. A name the Monitor
// doesn't have is typed and added as it stands.
//
// Everything the picker decides is here, so it can be tested without a
// page: `components/settings/ArtistPicker.vue` only draws it.

/** How many suggestions show at once. */
export const OPTION_LIMIT = 8

const fold = (name) =>
  String(name ?? '')
    .trim()
    .toLowerCase()

/**
 * The artists of the Monitor list (`GET /api/monitor/playlists`): each
 * once, in alphabetical order. Its playlists are left out.
 */
export function watchedArtists(watches) {
  if (!Array.isArray(watches)) return []
  const names = new Map()
  for (const watch of watches) {
    if (watch?.kind !== 'artist') continue
    const name = String(watch.name ?? '').trim()
    if (name && !names.has(fold(name))) names.set(fold(name), name)
  }
  return [...names.values()].sort((a, b) =>
    a.localeCompare(b, undefined, { sensitivity: 'base' })
  )
}

// How well a watched name answers the text: 0 it starts with it, 1 one
// of its words does, 2 it has it somewhere, -1 not at all.
function rank(name, query) {
  const folded = fold(name)
  if (folded.startsWith(query)) return 0
  if (folded.split(/[^\p{L}\p{N}]+/u).some((word) => word.startsWith(query))) {
    return 1
  }
  return folded.includes(query) ? 2 : -1
}

/**
 * What the list under the field offers: the watched artists that answer
 * `text` and aren't chosen yet ({ kind: 'watched', name }), best first,
 * then the text itself ({ kind: 'typed', name }) for an artist the
 * Monitor doesn't have. Before anything is typed: the watched artists.
 */
export function pickerOptions({
  watched = [],
  chosen = [],
  text = '',
  limit = OPTION_LIMIT,
}) {
  const taken = new Set((chosen || []).map(fold))
  const free = watched.filter((name) => !taken.has(fold(name)))
  const query = fold(text)
  if (!query) {
    return free.slice(0, limit).map((name) => ({ kind: 'watched', name }))
  }
  const options = free
    .map((name) => ({ name, rank: rank(name, query) }))
    .filter((hit) => hit.rank >= 0)
    .sort((a, b) => a.rank - b.rank)
    .slice(0, limit)
    .map(({ name }) => ({ kind: 'watched', name }))
  // The watched spelling stands for the same name typed, and a name
  // that is chosen already isn't offered again.
  const known = taken.has(query) || free.some((name) => fold(name) === query)
  if (!known) options.push({ kind: 'typed', name: String(text).trim() })
  return options
}

/**
 * The names in typed or pasted text: one, or several between semicolons
 * or on lines of their own. A comma is part of a name ("Earth, Wind &
 * Fire"), the way Downtify joins artists in a tag.
 */
export function typedNames(text) {
  return String(text ?? '')
    .split(/[;\n]/)
    .map((name) => name.trim())
    .filter(Boolean)
}

/**
 * The field's text once a semicolon came in as text (a phone's keyboard,
 * text dropped into the field): the names it has ended, and what is
 * still being typed after the last one.
 */
export function splitTyped(text) {
  const value = String(text ?? '')
  const cut = Math.max(value.lastIndexOf(';'), value.lastIndexOf('\n'))
  if (cut < 0) return { names: [], rest: value }
  return {
    names: typedNames(value.slice(0, cut)),
    rest: value.slice(cut + 1).trimStart(),
  }
}

/** `chosen` with `names` added at its end, each name once. */
export function withArtists(chosen, names) {
  const list = Array.isArray(chosen) ? [...chosen] : []
  const taken = new Set(list.map(fold))
  for (const raw of names || []) {
    const name = String(raw ?? '').trim()
    if (!name || taken.has(fold(name))) continue
    taken.add(fold(name))
    list.push(name)
  }
  return list
}

/** `chosen` without the name at `index`. */
export function withoutArtist(chosen, index) {
  return (Array.isArray(chosen) ? chosen : []).filter((_, i) => i !== index)
}

/**
 * The option marked after the text changed: the best match once
 * something is typed, none (-1) while the field is empty, so Enter in an
 * empty field adds nothing.
 */
export function activeAfterTyping(text, options) {
  return fold(text) && options.length ? 0 : -1
}

/**
 * What a key does in the field, or null to leave it to the browser:
 * - { move: n }: mark option n (the arrow keys go round the list);
 * - { add: [names] }: add them and empty the field. Enter adds the
 *   marked option, else the text as typed; a semicolon always the text
 *   as typed. An empty list still swallows the key;
 * - { removeLast: true }: Backspace in an empty field;
 * - { close: true }: Escape while the list is open.
 */
export function keyAction({ key, text, active, options, chosen, open }) {
  const count = options.length
  if (key === 'ArrowDown') {
    return count ? { move: (active + 1) % count } : null
  }
  if (key === 'ArrowUp') {
    return count ? { move: active <= 0 ? count - 1 : active - 1 } : null
  }
  if (key === 'Enter') {
    const marked = options[active]
    return { add: marked ? [marked.name] : typedNames(text) }
  }
  if (key === ';') return { add: typedNames(text) }
  if (key === 'Backspace') {
    return text === '' && chosen?.length ? { removeLast: true } : null
  }
  if (key === 'Escape') return open ? { close: true } : null
  return null
}
