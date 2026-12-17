// The slskd quality ladder (Settings > Downloads & files > slskd quality).
// Same bands, formats and factors as downtify/sources/quality_ladder.py;
// the server checks and clamps whatever is saved, these helpers only keep
// the form from offering something it would refuse.

/** Best to worst; the order never changes. */
export const LADDER_BANDS = [
  'lossless',
  'high',
  'mid',
  'low',
  'poor',
  'trash',
  'unknown',
]
/** Bands with a bitrate floor, best first. */
export const FLOOR_BANDS = ['high', 'mid', 'low', 'poor', 'trash']
/** Bands whose floor can be edited (Trash starts at 0). */
export const EDITABLE_FLOOR_BANDS = ['high', 'mid', 'low', 'poor']
export const LADDER_FORMATS = [
  'mp3',
  'flac',
  'wav',
  'aiff',
  'ape',
  'wv',
  'm4a',
  'ogg',
  'opus',
]
export const LOSSLESS_FORMATS = ['flac', 'wav', 'aiff', 'ape', 'wv']
/** Lossy formats: the columns of "Edit per format". */
export const LOSSY_FORMATS = ['mp3', 'm4a', 'ogg', 'opus']
/** One kbps of this format sounds like this many kbps of MP3. */
export const FORMAT_FACTORS = { mp3: 1, m4a: 1, ogg: 1, opus: 1.6 }

const FORMAT_LABELS = {
  mp3: 'MP3',
  m4a: 'M4A / AAC',
  ogg: 'OGG (Vorbis)',
  opus: 'Opus',
  flac: 'FLAC',
  wav: 'WAV',
  aiff: 'AIFF',
  ape: 'APE',
  wv: 'WavPack',
}

// Separate switches and timers shown next to the ladder, not part of a
// preset.
const OWN_SETTINGS = [
  'prefer_bitrate',
  'search_harder',
  'harder_timeout_seconds',
  'backup_timeout_seconds',
]

export function ladderFormatLabel(format) {
  return FORMAT_LABELS[format] || String(format || '').toUpperCase()
}

function copy(value) {
  return JSON.parse(JSON.stringify(value))
}

/**
 * Moves one of the two lines (`'harder'` or `'youtube'`) by one band.
 * They never cross: the YouTube line moved above the harder line takes it
 * along, and so does the harder line moved below the YouTube line.
 */
export function moveLine(ladder, line, delta) {
  const next = copy(ladder)
  const last = LADDER_BANDS.length - 1
  const key = line === 'youtube' ? 'youtube_after' : 'harder_after'
  const at = LADDER_BANDS.indexOf(next[key])
  const to = Math.min(last, Math.max(0, (at < 0 ? 0 : at) + delta))
  next[key] = LADDER_BANDS[to]
  const harder = LADDER_BANDS.indexOf(next.harder_after)
  const youtube = LADDER_BANDS.indexOf(next.youtube_after)
  if (youtube < harder) {
    if (line === 'youtube') next.harder_after = next.youtube_after
    else next.youtube_after = next.harder_after
  }
  return next
}

/** The step a band is tried in: normal, last resort or backup. */
export function stepOfBand(ladder, band) {
  const index = LADDER_BANDS.indexOf(band)
  if (index <= LADDER_BANDS.indexOf(ladder.harder_after)) return 'normal'
  if (index <= LADDER_BANDS.indexOf(ladder.youtube_after)) return 'lastResort'
  return 'backup'
}

export function toggleBand(ladder, band, on) {
  const next = copy(ladder)
  next.bands[band] = !!on
  // Never nothing ticked: the server would refuse to save it.
  if (!Object.values(next.bands).some(Boolean)) return copy(ladder)
  return next
}

/** All formats, the ticked ones first in their order. */
export function formatRows(ladder) {
  const ticked = ladder.formats.filter((f) => LADDER_FORMATS.includes(f))
  return [
    ...ticked.map((format) => ({ format, on: true })),
    ...LADDER_FORMATS.filter((f) => !ticked.includes(f)).map((format) => ({
      format,
      on: false,
    })),
  ]
}

export function moveFormat(ladder, format, delta) {
  const next = copy(ladder)
  const at = next.formats.indexOf(format)
  const to = at + delta
  if (at < 0 || to < 0 || to >= next.formats.length) return next
  next.formats.splice(at, 1)
  next.formats.splice(to, 0, format)
  return next
}

export function toggleFormat(ladder, format, on) {
  const next = copy(ladder)
  if (on && !next.formats.includes(format)) next.formats.push(format)
  if (!on) next.formats = next.formats.filter((f) => f !== format)
  if (!next.formats.length) return copy(ladder)
  return next
}

/** Ticked formats that "Formats to avoid" keeps out anyway. */
export function avoidedFormats(ladder, avoid) {
  const out = new Set(avoid || [])
  return ladder.formats.filter((f) => out.has(f))
}

/**
 * A band's lowest MP3 bitrate set to `value`; the bands below never ask
 * for more than the one above them.
 */
export function setFloor(ladder, band, value) {
  const next = copy(ladder)
  const number = Number.parseInt(value, 10)
  if (Number.isNaN(number)) return next
  next.band_floors[band] = Math.min(10000, Math.max(0, number))
  for (let i = 1; i < FLOOR_BANDS.length; i += 1) {
    const above = next.band_floors[FLOOR_BANDS[i - 1]]
    const here = FLOOR_BANDS[i]
    next.band_floors[here] = Math.min(next.band_floors[here], above)
  }
  return next
}

/** The MP3 range of a floor band: { from, to } (to is null for the top). */
export function bandRange(ladder, band) {
  const index = FLOOR_BANDS.indexOf(band)
  if (index < 0) return null
  const from = ladder.band_floors[band]
  const above = index ? ladder.band_floors[FLOOR_BANDS[index - 1]] : null
  return { from, to: above === null ? null : Math.max(from, above - 1) }
}

/** What a format's cell is when it isn't overridden, in its own kbps. */
export function naturalFloor(ladder, format, band) {
  return Math.round(ladder.band_floors[band] / (FORMAT_FACTORS[format] || 1))
}

export function overrideOf(ladder, format, band) {
  return ladder.format_overrides?.[format]?.[band] ?? ''
}

/** One cell of "Edit per format": blank clears it. */
export function setOverride(ladder, format, band, value) {
  const next = copy(ladder)
  const overrides = next.format_overrides || {}
  const cells = { ...(overrides[format] || {}) }
  const number = Number.parseInt(value, 10)
  if (String(value ?? '').trim() === '' || Number.isNaN(number)) {
    delete cells[band]
  } else {
    cells[band] = Math.min(10000, Math.max(0, number))
  }
  if (Object.keys(cells).length) overrides[format] = cells
  else delete overrides[format]
  next.format_overrides = overrides
  return next
}

/** The ladder of a preset ('lossy' or 'lossless'), keeping `current`'s
 * own settings (search harder, timers). */
export function presetLadder(id, current, defaults) {
  const next = copy(defaults)
  if (id === 'lossless') {
    next.bands.lossless = true
    next.formats = ['flac', ...next.formats.filter((f) => f !== 'flac')]
  }
  for (const key of OWN_SETTINGS) {
    if (current && key in current) next[key] = current[key]
  }
  return next
}

function canonical(value) {
  if (Array.isArray(value)) return value.map(canonical)
  if (value && typeof value === 'object') {
    return Object.fromEntries(
      Object.keys(value)
        .filter((key) => !OWN_SETTINGS.includes(key))
        .sort()
        .map((key) => [key, canonical(value[key])])
    )
  }
  return value
}

/** 'lossy', 'lossless' or 'custom'. */
export function matchingPreset(ladder, defaults) {
  const mine = JSON.stringify(canonical(ladder))
  for (const id of ['lossy', 'lossless']) {
    const preset = presetLadder(id, ladder, defaults)
    if (JSON.stringify(canonical(preset)) === mine) return id
  }
  return 'custom'
}
