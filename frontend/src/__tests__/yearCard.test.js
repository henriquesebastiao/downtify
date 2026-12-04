import { describe, expect, it } from 'vitest'
import {
  CARD_FORMATS,
  canShareFile,
  cardContent,
  cardFileName,
  drawYearCard,
  firstImage,
  fitFontSize,
  fitText,
  withAlpha,
} from '../lib/yearCard'
import { t as translate } from '../i18n'

// A 2D context that records what is drawn. Text is as wide as its
// characters times 0.55 of the font size - close to the real fonts.
function fakeContext() {
  const calls = []
  const gradient = () => ({ stops: [], addColorStop() {} })
  const ctx = {
    calls,
    font: '10px sans-serif',
    fillStyle: '#000',
    textAlign: 'start',
    textBaseline: 'alphabetic',
    measureText(text) {
      const px = Number(/(\d+)px/.exec(this.font)?.[1] || 10)
      return { width: Array.from(String(text)).length * px * 0.55 }
    },
    fillText(text, x, y) {
      calls.push({
        op: 'fillText',
        text,
        x,
        y,
        font: this.font,
        align: this.textAlign,
        width: this.measureText(text).width,
      })
    },
    fillRect(...args) {
      calls.push({ op: 'fillRect', args })
    },
    drawImage(...args) {
      calls.push({ op: 'drawImage', args })
    },
    createRadialGradient: gradient,
    createLinearGradient: gradient,
    beginPath() {},
    moveTo() {},
    arcTo() {},
    arc() {},
    closePath() {},
    fill() {},
    save() {
      calls.push({ op: 'save' })
    },
    restore() {
      calls.push({ op: 'restore' })
    },
    clip() {
      calls.push({ op: 'clip' })
    },
  }
  return ctx
}

const t = (key, values = {}) =>
  `${key}${Object.entries(values)
    .map(([name, value]) => ` ${name}=${value}`)
    .join('')}`

const LONG = 'An Extraordinarily Long Name That Never Ends In Any Layout'

function report(overrides = {}) {
  return {
    year: 2026,
    since: null,
    totals: { plays: 412, seconds: 74_000 },
    genres: [{ name: 'Trip Hop', plays: 90 }],
    top_artists: [
      { name: 'Daft Punk' },
      { name: LONG },
      { name: 'Air' },
      { name: 'Portishead' },
      { name: 'Massive Attack' },
      { name: 'Sixth, never listed' },
    ],
    top_songs: [
      { title: 'One More Time', artist: 'Daft Punk' },
      { title: LONG, artist: LONG },
      { title: 'Roads', artist: 'Portishead' },
      { title: 'Teardrop', artist: 'Massive Attack' },
      { title: 'Sexy Boy', artist: 'Air' },
      { title: 'Sixth song', artist: 'Nobody' },
    ],
    ...overrides,
  }
}

function texts(ctx) {
  return ctx.calls.filter((call) => call.op === 'fillText')
}

function expectInside(ctx, format, margin) {
  const { width, height } = CARD_FORMATS[format]
  for (const call of texts(ctx)) {
    let left = call.x
    if (call.align === 'center') left = call.x - call.width / 2
    if (call.align === 'right') left = call.x - call.width
    expect(left, call.text).toBeGreaterThanOrEqual(margin - 0.01)
    expect(left + call.width, call.text).toBeLessThanOrEqual(
      width - margin + 0.01
    )
    expect(call.y).toBeGreaterThan(0)
    expect(call.y).toBeLessThan(height)
  }
}

describe('fitting text', () => {
  it('keeps what fits and cuts the rest with an ellipsis', () => {
    const ctx = fakeContext()
    ctx.font = '700 20px sans'

    expect(fitText(ctx, 'Air', 200)).toBe('Air')
    const cut = fitText(ctx, LONG, 200)
    expect(cut.endsWith('…')).toBe(true)
    expect(ctx.measureText(cut).width).toBeLessThanOrEqual(200)
    // One more character would not have fitted (11 px each).
    expect(cut).toBe('An Extraordinaril…')
    expect(fitText(ctx, LONG, 5)).toBe('')
    expect(fitText(ctx, null, 100)).toBe('')
  })

  it('never cuts a character in two', () => {
    const ctx = fakeContext()
    ctx.font = '10px sans'

    const cut = fitText(ctx, '🎵🎶🎵🎶🎵🎶🎵🎶', 30)

    expect(cut).toBe('🎵🎶🎵🎶…')
    expect(cut.isWellFormed?.() ?? true).toBe(true)
  })

  it('shrinks a heading before cutting it', () => {
    const ctx = fakeContext()
    const options = { weight: 800, size: 100, min: 40, family: 'x' }

    expect(fitFontSize(ctx, 'My 2026', 1000, options)).toBe(100)
    const size = fitFontSize(ctx, 'My 2026 in music, all of it', 904, options)
    expect(size).toBeLessThan(100)
    expect(27 * size * 0.55).toBeLessThanOrEqual(904)
    expect(fitFontSize(ctx, LONG.repeat(4), 904, options)).toBe(40)
  })
})

describe('the share card', () => {
  it('says what the year was in the page language', () => {
    const content = cardContent(
      report({ since: '2026-03-14', genres: [] }),
      t,
      'en'
    )

    expect(content.heading).toBe('yearRecap.cardHeading year=2026')
    expect(content.since).toBe('yearRecap.since date=March 14')
    expect(content.minutes).toBe('1,233')
    expect(content.genre).toBe('—')
    expect(content.topArtist).toBe('Daft Punk')
    expect(content.artists).toHaveLength(5)
    expect(content.songs).toHaveLength(5)
    expect(cardContent(report(), t).since).toBe('')
    expect(cardContent(report(), t).genre).toBe('Trip Hop')
    expect(cardFileName(2026)).toBe('downtify-2026.png')
  })

  it('prints the year as a year, not as a number', () => {
    const content = cardContent(report(), translate, 'en')

    expect(content.heading).toBe('My 2026 in music')
    expect(content.minutesLabel).toBe('minutes listened')
  })

  for (const [format, margin] of [
    ['story', 88],
    ['square', 72],
  ]) {
    it(`fits every text inside the ${format} card`, () => {
      const ctx = fakeContext()
      const content = {
        ...cardContent(report({ genres: [{ name: LONG }] }), t),
        heading: `${LONG} ${LONG}`,
        since: LONG.repeat(3),
        art: null,
        accent: '#1ad05c',
      }

      drawYearCard(ctx, content, format)

      expectInside(ctx, format, margin)
      const drawn = texts(ctx).map((call) => call.text)
      expect(drawn).toContain('Downtify')
      expect(drawn).toContain('2026')
      expect(drawn).toContain('1,233')
      expect(drawn).toContain('One More Time')
      expect(drawn).toContain('Massive Attack')
      expect(drawn).not.toContain('Sixth song')
      expect(drawn.filter((text) => text.endsWith('…')).length).toBeGreaterThan(
        3
      )
      // Ranks 1 to 5 for both lists.
      expect(drawn.filter((text) => /^[1-5]$/.test(text))).toHaveLength(10)
    })
  }

  it('draws a tile with the initials when there is no picture', () => {
    const ctx = fakeContext()

    drawYearCard(ctx, { ...cardContent(report(), t), art: null }, 'story')

    expect(ctx.calls.some((call) => call.op === 'drawImage')).toBe(false)
    expect(texts(ctx).map((call) => call.text)).toContain('DP')
    const saves = ctx.calls.filter((call) => call.op === 'save').length
    const restores = ctx.calls.filter((call) => call.op === 'restore').length
    expect(saves).toBe(restores)
  })

  it('crops the picture to a square in the middle', () => {
    const ctx = fakeContext()
    const art = { naturalWidth: 800, naturalHeight: 600 }

    drawYearCard(ctx, { ...cardContent(report(), t), art }, 'story')

    const image = ctx.calls.find((call) => call.op === 'drawImage')
    expect(image.args).toEqual([art, 100, 0, 600, 600, 280, 392, 520, 520])
    const clipAt = ctx.calls.findIndex((call) => call.op === 'clip')
    expect(clipAt).toBeGreaterThan(-1)
    expect(clipAt).toBeLessThan(ctx.calls.indexOf(image))
  })

  it("survives an empty report and an accent it can't read", () => {
    const ctx = fakeContext()

    drawYearCard(
      ctx,
      { ...cardContent({ year: 2025 }, t), accent: 'oklch(0.7 0.2 150)' },
      'square'
    )

    expectInside(ctx, 'square', 72)
    expect(withAlpha('oklch(0.7 0.2 150)', 0.5)).toBe('rgba(26, 208, 92, 0.5)')
    expect(withAlpha('#abc', 1)).toBe('rgba(170, 187, 204, 1)')
  })
})

describe('getting the picture and sharing', () => {
  it('takes the first picture that loads', async () => {
    const tried = []
    const load = async (url) => {
      tried.push(url)
      return url === 'b' ? { url } : null
    }

    expect(await firstImage(['a', 'b', 'c'], load)).toEqual({ url: 'b' })
    expect(tried).toEqual(['a', 'b'])
    expect(await firstImage(['a'], load)).toBeNull()
    expect(await firstImage([], load)).toBeNull()
  })

  it('offers the share sheet only where files can be shared', () => {
    const file = { name: 'downtify-2026.png' }

    expect(canShareFile(file, { canShare: () => true })).toBe(true)
    expect(canShareFile(file, { canShare: () => false })).toBe(false)
    expect(canShareFile(file, {})).toBe(false)
    expect(
      canShareFile(file, {
        canShare: () => {
          throw new Error('no')
        },
      })
    ).toBe(false)
  })
})
