import { describe, expect, it } from 'vitest'
import { uniqueSongs } from '../lib/quiz'

let file = 0
const song = (artist, title) => ({ file: `${++file}.mp3`, artist, title })
const kept = (...songs) => uniqueSongs(songs.map((s) => song(...s))).length

describe('the same song twice', () => {
  it.each([
    [
      ['Bigflo & Oli', 'Dommage'],
      ['Bigflo & Oli', 'Dommage (Acoustic)'],
    ],
    [
      ['Pink Floyd', 'Time - 2023 Remaster'],
      ['Pink Floyd', 'Time - Live'],
    ],
    [
      ['Lady Gaga', 'Abracadabra'],
      ['LadyGagaVEVO', 'Lady Gaga - Abracadabra (Official Music Video)'],
    ],
    [
      ['Dua Lipa', 'Dance The Night - From Barbie The Album'],
      ['7clouds', 'Dua Lipa - Dance The Night (Lyrics)'],
    ],
    [
      ['Benson Boone', 'Beautiful Things'],
      ['Benson Boone - Topic', 'Beautiful Things'],
    ],
    [
      ['ROSÉ; Bruno Mars', 'APT.'],
      ['ROSÉ', 'ROSÉ & Bruno Mars - APT. (Official Music Video)'],
    ],
    [
      ['Dan Black; Louane', 'Orchestra - 20th Anniversary Version'],
      [
        'Dan Black',
        'Orchestra (20th Anniversary Version) - Dan Black + Louane',
      ],
    ],
    [
      ['disiz; Theodora', 'melodrama'],
      ['disiz', 'disiz - melodrama feat. theodora (audio officiel)'],
    ],
  ])('%j is %j', (a, b) => {
    expect(kept(a, b)).toBe(1)
    expect(kept(b, a)).toBe(1)
  })

  it.each([
    [
      ['Billie Eilish', 'Goodbye'],
      ['Kavinsky', 'Goodbye'],
    ],
    [
      ['Bigflo & Oli', 'Insolent 1'],
      ['Bigflo & Oli', 'Insolent 2'],
    ],
    [
      ['7clouds', 'Dua Lipa - Dance The Night (Lyrics)'],
      ['7clouds', 'Miley Cyrus - Wrecking Ball (Lyrics)'],
    ],
    [
      ['LadyGagaVEVO', 'Lady Gaga - Abracadabra (Official Music Video)'],
      ['LadyGagaVEVO', 'Lady Gaga - Bad Romance (Official Music Video)'],
    ],
    [
      ['', '???'],
      ['', '!!!'],
    ],
  ])('%j is not %j', (a, b) => {
    expect(kept(a, b)).toBe(2)
  })
})
