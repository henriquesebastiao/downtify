// Whether two library songs are the same one to a player of the music quiz:
// the same title by the same artist, whatever the version (acoustic, live,
// remaster, a second album) and however the file is tagged. A song that came
// from a video often has the channel as its artist and "Artist - Title
// (Official Video)" as its title.
import { fold, songKey } from './library'

const BRACKETS = /\([^)]*\)|\[[^\]]*\]/g
const GUESTS = /\s(?:feat|ft|featuring)\b\.?\s.*$/
const DASH = /\s[-–—]\s/
// What follows a title without being part of it.
const VERSION =
  /\b(?:remaster(?:ed)?|version|edit|mix|remix|live|acoustic|acoustique|instrumental|demo|mono|stereo|bonus|visuali[sz]er|lyrics?|paroles|audio|official|officiel|clip|video|1080p|720p|hd|4k|from)\b|\bm\/v\b/
const TRAILING_TAGS =
  /(?:\s+(?:(?:official|officiel|music|lyrics?|clip|audio|video|visuali[sz]er|1080p|720p|hd|4k)|m\/v))+$/
const JOINERS = /\s*(?:[,;&+/]|\s(?:x|et|and|vs\.?|feat\.?|ft\.?|with)\s)\s*/

const letters = (text) => text.replace(/[^\p{L}\p{N}]+/gu, '')

function names(text) {
  return fold(text)
    .replace(BRACKETS, ' ')
    .replace(/\s-\stopic$/, '')
    .split(JOINERS)
    .map((name) => letters(name).replace(/vevo$/, ''))
    .filter(Boolean)
}

function plainTitle(text) {
  const trimmed = text.replace(TRAILING_TAGS, '').replace(GUESTS, '')
  return letters(trimmed) || letters(text)
}

/** The keys a song goes by: two songs that share one are the same song. */
export function sameSongKeys(track) {
  const artists = new Set(
    [track.artist, ...(track.artists || [])].flatMap((name) => names(name))
  )
  const known = (part) => names(part).some((name) => artists.has(name))
  const folded = fold(track.title)
  const bare = folded.replace(BRACKETS, ' ').replace(/\s+/g, ' ').trim()
  const parts = (letters(bare) ? bare : folded).split(DASH)
  while (parts.length > 1 && VERSION.test(parts.at(-1))) parts.pop()

  let by = [...artists]
  let title = parts[0]
  if (parts.length > 1 && known(parts[0])) {
    // "Artist - Title": the artists named there count too.
    by = [...new Set([...by, ...names(parts[0])])]
    title = parts[1]
  } else if (parts.length > 1 && !known(parts[1])) {
    // The same from someone else's channel: the channel isn't the artist.
    by = names(parts[0])
    title = parts[1]
  }
  const plain = plainTitle(title)
  const keys = plain ? by.map((name) => `${name}|${plain}`) : []
  const exact = songKey(track.artist, track.title)
  if (!exact.startsWith('|') && !exact.endsWith('|')) keys.push(`=${exact}`)
  // Nothing left to compare (a title of punctuation only).
  return keys.length ? keys : [`file|${track.file}`]
}
