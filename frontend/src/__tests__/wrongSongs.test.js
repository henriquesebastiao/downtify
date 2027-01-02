import { beforeEach, describe, expect, it, vi } from 'vitest'
import en from '/src/i18n/locales/en.js'
import {
  NOTES,
  REASONS,
  WHYS,
  introVisible,
  lengthLine,
  noteKey,
  reasonKey,
  statusLine,
  sureReasons,
  whyKey,
} from '/src/lib/wrongSongs'

const api = vi.hoisted(() => ({
  wrongSongsStatus: vi.fn(),
  wrongSongsRows: vi.fn(),
  wrongSongsDecide: vi.fn(),
  wrongSongsCheck: vi.fn(),
  wrongSongsListen: vi.fn(),
  wrongSongsReplace: vi.fn(),
  wrongSongsStop: vi.fn(),
}))
vi.mock('/src/model/api', () => ({ default: api }))

import { useWrongSongs } from '/src/model/wrongSongs'

const at = (key) => key.split('.').reduce((cur, k) => cur?.[k], en)

describe('Wrong songs wording', () => {
  it('has a label for every reason, note and why the server gives', () => {
    for (const reason of REASONS)
      expect(at(reasonKey(reason)), reason).toBeTruthy()
    for (const note of NOTES) expect(at(noteKey(note)), note).toBeTruthy()
    for (const why of WHYS) expect(at(whyKey(why)), why).toBeTruthy()
  })

  it('reads an unknown why as the generic one', () => {
    expect(whyKey('weird')).toBe('wrongSongs.why.failed')
  })

  it('lists the sure reasons apart from "maybe clean"', () => {
    expect(sureReasons(['clean', 'maybe_clean', 'length'])).toEqual([
      'clean',
      'length',
    ])
  })

  it('says both lengths only when length is a reason', () => {
    const row = {
      reasons: ['length'],
      file_seconds: 239,
      reference_seconds: 200,
    }
    expect(lengthLine(row)).toEqual({ file: '3:59', song: '3:20' })
    expect(lengthLine({ ...row, reasons: ['clean'] })).toBeNull()
  })

  it('says the running job, or the last check with the live count', () => {
    const status = {
      ever_checked: true,
      last_checked_at: 1,
      counts: { suspect: 2 },
      check: { state: 'idle' },
      listen: { state: 'running', done: 1, total: 4 },
    }
    expect(statusLine(status, { suspect: 1 })).toEqual({
      key: 'wrongSongs.running.listen',
      params: { done: 1, total: 4 },
    })
    status.listen.state = 'done'
    // After a decision the list's count moved; the status is older.
    expect(statusLine(status, { suspect: 1 }).params.count).toBe(1)
    expect(statusLine({ ever_checked: false }, {}).key).toBe(
      'wrongSongs.neverChecked'
    )
  })

  it('shows the first-run intro only before any check and until dismissed', () => {
    expect(introVisible({ ever_checked: false }, false)).toBe(true)
    expect(introVisible({ ever_checked: false }, true)).toBe(false)
    expect(introVisible({ ever_checked: true }, false)).toBe(false)
    expect(
      introVisible({ ever_checked: false, check: { state: 'running' } }, false)
    ).toBe(false)
    expect(introVisible(null, false)).toBe(false)
  })
})

describe('Wrong songs model', () => {
  beforeEach(() => {
    for (const fn of Object.values(api)) fn.mockReset()
  })

  it('loads a tab and its counts', async () => {
    api.wrongSongsRows.mockResolvedValue({
      data: {
        rows: [{ file: 'a.mp3' }],
        counts: { suspect: 1, wrong: 0, correct: 0 },
      },
    })
    const model = useWrongSongs()
    await model.loadRows('review')
    expect(api.wrongSongsRows).toHaveBeenCalledWith('review', 0, 50)
    expect(model.rows.value).toEqual([{ file: 'a.mp3' }])
    expect(model.counts.value.suspect).toBe(1)
  })

  it('"It\'s wrong" posts the decision, drops the row and moves the count', async () => {
    api.wrongSongsRows.mockResolvedValue({
      data: {
        rows: [{ file: 'a.mp3' }, { file: 'b.mp3' }],
        counts: { suspect: 2, wrong: 0, correct: 0 },
      },
    })
    api.wrongSongsDecide.mockResolvedValue({
      data: {
        row: { file: 'a.mp3', status: 'wrong' },
        counts: { suspect: 1, wrong: 1, correct: 0 },
      },
    })
    const model = useWrongSongs()
    await model.loadRows('review')
    await model.decide('a.mp3', 'wrong')
    expect(api.wrongSongsDecide).toHaveBeenCalledWith('a.mp3', 'wrong')
    expect(model.rows.value.map((r) => r.file)).toEqual(['b.mp3'])
    expect(model.counts.value).toEqual({ suspect: 1, wrong: 1, correct: 0 })
  })

  it('Try again replaces only that song', async () => {
    api.wrongSongsReplace.mockResolvedValue({ data: { started: true } })
    api.wrongSongsStatus.mockResolvedValue({ data: { counts: {} } })
    const model = useWrongSongs()
    await model.replace(['a.mp3'])
    expect(api.wrongSongsReplace).toHaveBeenCalledWith(['a.mp3'])
  })
})
