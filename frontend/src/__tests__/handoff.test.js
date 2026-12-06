import { describe, expect, it } from 'vitest'

import { playbackReport } from '../lib/auth'
import {
  MAX_REPORTED_QUEUE,
  otherSessions,
  queueReport,
  queueSignature,
  resumePlan,
  sessionLabel,
} from '../lib/handoff'

const song = (n, extra = {}) => ({
  file: `${n}.mp3`,
  title: `Song ${n}`,
  artists: ['Portishead'],
  album: 'Dummy',
  duration: 200,
  ...extra,
})

describe('queueReport', () => {
  it('sends the library songs of the queue and which one plays', () => {
    const tracks = [song(0), { stream: true, title: 'S' }, song(2)]
    expect(queueReport(tracks, 2)).toEqual({
      items: [
        {
          file: '0.mp3',
          title: 'Song 0',
          artist: 'Portishead',
          album: 'Dummy',
          duration: 200,
        },
        {
          file: '2.mp3',
          title: 'Song 2',
          artist: 'Portishead',
          album: 'Dummy',
          duration: 200,
        },
      ],
      index: 1,
    })
  })

  it('sends nothing when the playing song is not a library song', () => {
    expect(queueReport([song(0), { stream: true }], 1)).toBeNull()
    expect(queueReport([song(0, { isPodcast: true })], 0)).toBeNull()
    expect(queueReport([], -1)).toBeNull()
    expect(queueReport(null, 0)).toBeNull()
  })

  it('cuts a long queue around the playing song', () => {
    const tracks = Array.from({ length: MAX_REPORTED_QUEUE + 500 }, (_, n) =>
      song(n)
    )
    const queue = queueReport(tracks, 300)
    expect(queue.items).toHaveLength(MAX_REPORTED_QUEUE)
    expect(queue.items[queue.index].file).toBe('300.mp3')
    expect(queue.index).toBe(50)
  })

  it('tells queues apart by their songs and position', () => {
    const a = queueReport([song(0), song(1)], 0)
    expect(queueSignature(a)).toBe(
      queueSignature(queueReport([song(0), song(1)], 0))
    )
    expect(queueSignature(a)).not.toBe(
      queueSignature(queueReport([song(0), song(1)], 1))
    )
    expect(queueSignature(null)).toBe('')
  })

  it('goes along with a playback report only when given', () => {
    const queue = queueReport([song(0)], 0)
    const report = playbackReport(song(0), {
      player: 'tab',
      state: 'playing',
      queue,
    })
    expect(report.queue).toEqual(queue)
    expect(
      'queue' in playbackReport(song(0), { player: 'tab', state: 'playing' })
    ).toBe(false)
  })
})

describe('resumePlan', () => {
  const session = {
    id: ':tab',
    track: { file: '2.mp3', title: 'Song 2', artist: 'Portishead' },
    position: 42.5,
    paused: false,
    queue: {
      items: [
        { file: '1.mp3' },
        { track_id: 'only-on-the-phone' },
        { file: '2.mp3' },
      ],
      index: 2,
    },
  }

  it('loads the queue at the playing song and its position', () => {
    expect(resumePlan(session)).toEqual({
      rows: [{ file: '1.mp3' }, { file: '2.mp3' }],
      index: 1,
      at: 42.5,
    })
  })

  it('finds the song by its file when the playing entry is not playable', () => {
    const plan = resumePlan({
      ...session,
      queue: { items: session.queue.items, index: 1 },
    })
    expect(plan.index).toBe(1)
    expect(plan.at).toBe(42.5)
  })

  it('starts the queue from the top when the song is not in it', () => {
    const plan = resumePlan({
      ...session,
      track: { track_id: 'x' },
      queue: { items: session.queue.items, index: 1 },
    })
    expect(plan).toEqual({
      rows: [{ file: '1.mp3' }, { file: '2.mp3' }],
      index: 0,
      at: 0,
    })
  })

  it('falls back to the song alone without a queue', () => {
    expect(resumePlan({ ...session, queue: null })).toEqual({
      rows: [session.track],
      index: 0,
      at: 42.5,
    })
    expect(resumePlan({ track: { track_id: 'x' }, queue: null })).toBeNull()
  })
})

describe('otherSessions', () => {
  const phone = {
    id: 'd:app',
    client: 'Pixel 8',
    paused: false,
    track: { file: 'a.mp3', title: 'Roads', artist: 'Portishead' },
  }

  it('lists the other players with something to load', () => {
    const sessions = [
      { ...phone, id: ':me', current: true },
      phone,
      { id: 'd:x', track: { track_id: 'unknown' } },
    ]
    expect(otherSessions(sessions)).toEqual([phone])
    expect(otherSessions(null)).toEqual([])
  })

  it('leaves out the paused player whose song plays here', () => {
    const paused = { ...phone, paused: true }
    expect(otherSessions([paused], { playing: 'a.mp3' })).toEqual([])
    expect(otherSessions([phone], { playing: 'a.mp3' })).toEqual([phone])
    expect(otherSessions([paused], { playing: 'b.mp3' })).toEqual([paused])
  })

  it('labels a session by its song', () => {
    expect(sessionLabel(phone)).toBe('Roads · Portishead')
    expect(sessionLabel({ track: {} })).toBe('')
  })
})
