// The "Your year in music" share image: a PNG drawn on a <canvas> in the
// browser, never sent anywhere (the server isn't asked for anything but the
// picture, from the library). `drawYearCard` only talks to a 2D context -
// the tests hand it a fake one that records what is drawn - and
// `makeYearCard` builds the canvas, loads the picture and returns the PNG.
import { dayLabel, minutesOf } from './yearRecap'
import { initials } from './format'

/** The sizes offered: a phone story, and a square post. */
export const CARD_FORMATS = {
  story: { width: 1080, height: 1920 },
  square: { width: 1080, height: 1080 },
}
export const DEFAULT_FORMAT = 'story'
/** The dark theme's accent, for when the page's can't be read. */
export const DEFAULT_ACCENT = '#1ad05c'

// The dark theme's colours (styles/tokens.css): the card looks the same
// whichever theme the page uses, only the accent follows it.
const BACKGROUND = '#0b0c0e'
const TEXT = '#ecedef'
const MUTED = '#8b8f98'
const FAINT = '#5d616a'
const DISPLAY = '"Sora Variable", "Segoe UI", system-ui, sans-serif'
const SANS = '"DM Sans Variable", "Segoe UI", system-ui, sans-serif'
const ELLIPSIS = '…'
/** Songs and artists listed on the card. */
export const CARD_ROWS = 5

/** A canvas `font` value. */
export function font(weight, size, family = SANS) {
  return `${weight} ${size}px ${family}`
}

/** The PNG's file name: `downtify-2026.png`. */
export function cardFileName(year) {
  return `downtify-${year}.png`
}

/**
 * `text` as it fits in `maxWidth` pixels in the context's current font:
 * whole when it does, else cut (between characters, never inside one)
 * with an ellipsis; `''` when not even the ellipsis fits.
 */
export function fitText(ctx, text, maxWidth) {
  const value = String(text ?? '')
  if (ctx.measureText(value).width <= maxWidth) return value
  const chars = Array.from(value)
  let low = 0
  let high = chars.length
  while (low < high) {
    const mid = Math.ceil((low + high) / 2)
    const cut = chars.slice(0, mid).join('').trimEnd() + ELLIPSIS
    if (ctx.measureText(cut).width <= maxWidth) low = mid
    else high = mid - 1
  }
  if (low) return chars.slice(0, low).join('').trimEnd() + ELLIPSIS
  return ctx.measureText(ELLIPSIS).width <= maxWidth ? ELLIPSIS : ''
}

/**
 * The biggest font size from `size` down to `min` (2 px steps) that fits
 * `text` in `maxWidth`; `min` when none does (the text is then cut).
 */
export function fitFontSize(
  ctx,
  text,
  maxWidth,
  { weight, size, min, family }
) {
  for (let px = size; px > min; px -= 2) {
    ctx.font = font(weight, px, family)
    if (ctx.measureText(String(text ?? '')).width <= maxWidth) return px
  }
  return min
}

/** `#rgb` / `#rrggbb` as `rgba(…, alpha)`; anything else as the default. */
export function withAlpha(color, alpha) {
  let hex = String(color || '').trim()
  if (!/^#([0-9a-f]{3}|[0-9a-f]{6})$/i.test(hex)) hex = DEFAULT_ACCENT
  if (hex.length === 4) hex = `#${[...hex.slice(1)].map((c) => c + c).join('')}`
  const [r, g, b] = [1, 3, 5].map((at) => parseInt(hex.slice(at, at + 2), 16))
  return `rgba(${r}, ${g}, ${b}, ${alpha})`
}

function accentOf(color) {
  const value = String(color || '').trim()
  return /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.test(value) ? value : DEFAULT_ACCENT
}

/**
 * What the card says, from a year report (`GET /api/stats/year`) in the
 * page's language (`t`, `locale`).
 */
export function cardContent(report, t, locale = 'en') {
  const year = Number(report?.year) || new Date().getFullYear()
  let minutes = String(minutesOf(report?.totals?.seconds))
  try {
    minutes = new Intl.NumberFormat(locale).format(Number(minutes))
  } catch {
    // The plain number, then.
  }
  const artists = (report?.top_artists || []).slice(0, CARD_ROWS)
  return {
    year,
    // A string: `t` would print a number as 2,026.
    heading: t('yearRecap.cardHeading', { year: String(year) }),
    since: report?.since
      ? t('yearRecap.since', {
          date: dayLabel(report.since, locale, {
            day: 'numeric',
            month: 'long',
          }),
        })
      : '',
    minutes,
    minutesLabel: t('yearRecap.cardMinutes'),
    genre: report?.genres?.[0]?.name || '—',
    genreLabel: t('yearRecap.topGenre'),
    topArtistLabel: t('yearRecap.topArtist'),
    topArtist: artists[0]?.name || '',
    artistsLabel: t('stats.topArtists'),
    songsLabel: t('stats.topTracks'),
    artists: artists.map((row) => row.name || ''),
    songs: (report?.top_songs || [])
      .slice(0, CARD_ROWS)
      .map((row) => ({ title: row.title || '', artist: row.artist || '' })),
  }
}

// Where everything goes, per format (px, baselines for text).
const LAYOUTS = {
  story: {
    margin: 88,
    brandY: 150,
    heading: { y: 290, size: 100, min: 56 },
    since: { y: 350, size: 36 },
    art: { x: 280, y: 392, size: 520, radius: 44 },
    topArtist: {
      x: 540,
      align: 'center',
      labelY: 992,
      nameY: 1068,
      size: 64,
      width: 904,
    },
    minutes: { x: 88, y: 1192, size: 84, labelY: 1242, width: 432 },
    genre: { x: 560, y: 1192, size: 54, labelY: 1242, width: 432 },
    artists: { x: 88, y: 1340, first: 70, step: 88, size: 38, width: 432 },
    songs: {
      x: 560,
      y: 1340,
      first: 70,
      step: 88,
      size: 38,
      sub: 28,
      width: 432,
    },
  },
  square: {
    margin: 72,
    brandY: 112,
    heading: { y: 214, size: 80, min: 48 },
    since: { y: 266, size: 30 },
    art: { x: 72, y: 306, size: 360, radius: 32 },
    topArtist: {
      x: 72,
      align: 'left',
      labelY: 720,
      nameY: 772,
      size: 46,
      width: 360,
    },
    minutes: { x: 72, y: 868, size: 60, labelY: 906, width: 360 },
    genre: { x: 72, y: 968, size: 40, labelY: 1004, width: 360 },
    artists: { x: 488, y: 330, first: 56, step: 50, size: 32, width: 520 },
    songs: {
      x: 488,
      y: 650,
      first: 56,
      step: 66,
      size: 32,
      sub: 24,
      width: 520,
    },
  },
}

function write(ctx, value, x, y, style) {
  const {
    size,
    weight = 600,
    family = SANS,
    color = TEXT,
    align = 'left',
    width = Infinity,
  } = style
  ctx.font = font(weight, size, family)
  ctx.fillStyle = color
  ctx.textAlign = align
  ctx.textBaseline = 'alphabetic'
  const shown = fitText(ctx, value, width)
  if (shown) ctx.fillText(shown, x, y)
  return shown
}

function roundedRect(ctx, x, y, width, height, radius) {
  const r = Math.min(radius, width / 2, height / 2)
  ctx.beginPath()
  ctx.moveTo(x + r, y)
  ctx.arcTo(x + width, y, x + width, y + height, r)
  ctx.arcTo(x + width, y + height, x, y + height, r)
  ctx.arcTo(x, y + height, x, y, r)
  ctx.arcTo(x, y, x + width, y, r)
  ctx.closePath()
}

function drawBackground(ctx, width, height, accent) {
  ctx.fillStyle = BACKGROUND
  ctx.fillRect(0, 0, width, height)
  const glow = ctx.createRadialGradient(
    width * 0.85,
    0,
    0,
    width * 0.85,
    0,
    width
  )
  glow.addColorStop(0, withAlpha(accent, 0.42))
  glow.addColorStop(1, withAlpha(accent, 0))
  ctx.fillStyle = glow
  ctx.fillRect(0, 0, width, height)
  const low = ctx.createRadialGradient(0, height, 0, 0, height, width * 0.8)
  low.addColorStop(0, withAlpha(accent, 0.16))
  low.addColorStop(1, withAlpha(accent, 0))
  ctx.fillStyle = low
  ctx.fillRect(0, 0, width, height)
}

/** Draw the picture cropped to a square, or a tile with the initials. */
function drawArt(ctx, art, name, box, accent) {
  const { x, y, size, radius } = box
  const width = art?.naturalWidth || art?.width || 0
  const height = art?.naturalHeight || art?.height || 0
  ctx.save()
  roundedRect(ctx, x, y, size, size, radius)
  ctx.clip()
  if (art && width && height) {
    const side = Math.min(width, height)
    ctx.drawImage(
      art,
      (width - side) / 2,
      (height - side) / 2,
      side,
      side,
      x,
      y,
      size,
      size
    )
  } else {
    const fill = ctx.createLinearGradient(x, y, x + size, y + size)
    fill.addColorStop(0, accent)
    fill.addColorStop(1, withAlpha(accent, 0.35))
    ctx.fillStyle = fill
    ctx.fillRect(x, y, size, size)
    write(ctx, initials(name) || '♪', x + size / 2, y + size * 0.62, {
      size: Math.round(size * 0.34),
      weight: 800,
      family: DISPLAY,
      color: BACKGROUND,
      align: 'center',
      width: size * 0.8,
    })
  }
  ctx.restore()
}

function drawList(ctx, heading, rows, box, accent) {
  const { x, y, first, step, size, sub, width } = box
  write(ctx, heading, x, y, {
    size: Math.round(size * 0.8),
    weight: 700,
    color: accent,
    width,
  })
  const indent = Math.round(size * 1.35)
  rows.forEach((row, index) => {
    const line = y + first + index * step
    write(ctx, String(index + 1), x, line, {
      size,
      weight: 700,
      family: DISPLAY,
      color: FAINT,
      width: indent,
    })
    const title = typeof row === 'string' ? row : row.title
    write(ctx, title, x + indent, line, {
      size,
      weight: 600,
      width: width - indent,
    })
    if (sub && typeof row !== 'string' && row.artist) {
      write(ctx, row.artist, x + indent, line + Math.round(sub * 1.25), {
        size: sub,
        weight: 500,
        color: MUTED,
        width: width - indent,
      })
    }
  })
}

/**
 * Draw the card for `content` (`cardContent`, plus `art`: a loaded image
 * or `null`, and `accent`: a `#rrggbb` colour) on `ctx`, in `format`
 * (`story` or `square`). Every text is cut to the room it has.
 */
export function drawYearCard(ctx, content, format = DEFAULT_FORMAT) {
  const { width, height } = CARD_FORMATS[format] || CARD_FORMATS.story
  const layout = LAYOUTS[format] || LAYOUTS.story
  const accent = accentOf(content.accent)
  const inner = width - layout.margin * 2
  drawBackground(ctx, width, height, accent)

  // Brand and year
  ctx.fillStyle = accent
  ctx.beginPath()
  ctx.arc(layout.margin + 14, layout.brandY - 13, 14, 0, Math.PI * 2)
  ctx.fill()
  write(ctx, 'Downtify', layout.margin + 42, layout.brandY, {
    size: 40,
    weight: 700,
    family: DISPLAY,
    width: inner / 2,
  })
  write(ctx, String(content.year), width - layout.margin, layout.brandY, {
    size: 40,
    weight: 700,
    family: DISPLAY,
    color: MUTED,
    align: 'right',
    width: inner / 2 - 60,
  })

  // Heading
  const { heading, since } = layout
  const headingSize = fitFontSize(ctx, content.heading, inner, {
    weight: 800,
    size: heading.size,
    min: heading.min,
    family: DISPLAY,
  })
  write(ctx, content.heading, layout.margin, heading.y, {
    size: headingSize,
    weight: 800,
    family: DISPLAY,
    width: inner,
  })
  if (content.since) {
    write(ctx, content.since, layout.margin, since.y, {
      size: since.size,
      weight: 500,
      color: MUTED,
      width: inner,
    })
  }

  // The top artist
  drawArt(ctx, content.art, content.topArtist, layout.art, accent)
  const top = layout.topArtist
  write(ctx, content.topArtistLabel, top.x, top.labelY, {
    size: Math.round(top.size * 0.5),
    weight: 700,
    color: accent,
    align: top.align,
    width: top.width,
  })
  write(ctx, content.topArtist, top.x, top.nameY, {
    size: fitFontSize(ctx, content.topArtist, top.width, {
      weight: 800,
      size: top.size,
      min: Math.round(top.size * 0.6),
      family: DISPLAY,
    }),
    weight: 800,
    family: DISPLAY,
    align: top.align,
    width: top.width,
  })

  // Minutes and the top genre
  const { minutes, genre } = layout
  write(ctx, content.minutes, minutes.x, minutes.y, {
    size: minutes.size,
    weight: 800,
    family: DISPLAY,
    color: accent,
    width: minutes.width,
  })
  write(ctx, content.minutesLabel, minutes.x, minutes.labelY, {
    size: 30,
    weight: 500,
    color: MUTED,
    width: minutes.width,
  })
  write(ctx, content.genre, genre.x, genre.y, {
    size: fitFontSize(ctx, content.genre, genre.width, {
      weight: 700,
      size: genre.size,
      min: Math.round(genre.size * 0.6),
      family: DISPLAY,
    }),
    weight: 700,
    family: DISPLAY,
    width: genre.width,
  })
  write(ctx, content.genreLabel, genre.x, genre.labelY, {
    size: 30,
    weight: 500,
    color: MUTED,
    width: genre.width,
  })

  // Top artists and songs
  drawList(
    ctx,
    content.artistsLabel,
    (content.artists || []).slice(0, CARD_ROWS),
    layout.artists,
    accent
  )
  drawList(
    ctx,
    content.songsLabel,
    (content.songs || []).slice(0, CARD_ROWS),
    layout.songs,
    accent
  )
}

/** An image at `url` once it has loaded, or `null` (error, timeout). */
export function loadImage(url, timeout = 8000) {
  return new Promise((resolve) => {
    if (!url) {
      resolve(null)
      return
    }
    const image = new Image()
    const timer = setTimeout(() => resolve(null), timeout)
    image.decoding = 'async'
    image.onload = () => {
      clearTimeout(timer)
      resolve(image.naturalWidth ? image : null)
    }
    image.onerror = () => {
      clearTimeout(timer)
      resolve(null)
    }
    image.src = url
  })
}

/** The first of `urls` that loads, or `null`. */
export async function firstImage(urls, load = loadImage) {
  for (const url of urls || []) {
    const image = await load(url)
    if (image) return image
  }
  return null
}

/**
 * The card as a PNG blob, drawn on a fresh canvas once the app's fonts
 * and the picture (the first of `content.artUrls` that loads - same-origin
 * library URLs, so the canvas can still be exported) are in.
 */
export async function makeYearCard(content, format = DEFAULT_FORMAT) {
  const { width, height } = CARD_FORMATS[format] || CARD_FORMATS.story
  const canvas = document.createElement('canvas')
  canvas.width = width
  canvas.height = height
  const ctx = canvas.getContext('2d')
  try {
    await Promise.all([
      document.fonts?.load(font(800, 64, DISPLAY)),
      document.fonts?.load(font(700, 40, DISPLAY)),
      document.fonts?.load(font(600, 36)),
      document.fonts?.load(font(500, 30)),
    ])
  } catch {
    // The fallback fonts then.
  }
  const art = await firstImage(content.artUrls)
  drawYearCard(ctx, { ...content, art }, format)
  return new Promise((resolve, reject) => {
    canvas.toBlob(
      (blob) => (blob ? resolve(blob) : reject(new Error('No image'))),
      'image/png'
    )
  })
}

/**
 * Whether this browser can hand `file` to the system's share sheet (most
 * phones; few desktop browsers).
 */
export function canShareFile(file, nav = globalThis.navigator) {
  try {
    return Boolean(nav?.canShare?.({ files: [file] }))
  } catch {
    return false
  }
}
