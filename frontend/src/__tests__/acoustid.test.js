import { describe, expect, it } from 'vitest'

import {
  acoustidBlocker,
  fingerprinterKey,
  keyTestMessage,
  looksLikeKey,
  normalizeAcoustid,
} from '/src/lib/acoustid'

describe('acoustid', () => {
  it('fills in a missing or partial status', () => {
    expect(normalizeAcoustid(null)).toEqual({
      enabled: false,
      keySet: false,
      keyHint: '',
      userKeySet: false,
      userKeyHint: '',
      fingerprinter: '',
      ready: false,
    })
    const normalized = normalizeAcoustid({
      enabled: true,
      key_set: true,
      key_hint: '••••abcd',
      user_key_set: true,
      user_key_hint: '••••wxyz',
    })
    expect(normalized.keyHint).toBe('••••abcd')
    expect(normalized.userKeyHint).toBe('••••wxyz')
  })

  it('says what stops a run, in order', () => {
    const status = normalizeAcoustid({})
    expect(acoustidBlocker(status)).toBe('acoustidOff')
    status.enabled = true
    expect(acoustidBlocker(status)).toBe('acoustidNoKey')
    status.keySet = true
    expect(acoustidBlocker(status)).toBe('acoustidNoUserKey')
    status.userKeySet = true
    expect(acoustidBlocker(status)).toBe('acoustidNoTool')
    status.fingerprinter = 'ffmpeg'
    expect(acoustidBlocker(status)).toBe('')
  })

  it('names the fingerprint tool', () => {
    expect(fingerprinterKey({ fingerprinter: 'fpcalc' })).toBe(
      'acoustidToolFpcalc'
    )
    expect(fingerprinterKey({ fingerprinter: 'ffmpeg' })).toBe(
      'acoustidToolFfmpeg'
    )
    expect(fingerprinterKey({ fingerprinter: '' })).toBe('acoustidToolMissing')
  })

  it('accepts only key-shaped text', () => {
    expect(looksLikeKey(' AbC-12_x ')).toBe(true)
    expect(looksLikeKey('has space')).toBe(false)
    expect(looksLikeKey('ab')).toBe(false)
    expect(looksLikeKey('')).toBe(false)
  })

  it('explains refused or missing keys and passes other errors through', () => {
    expect(keyTestMessage({ ok: true })).toEqual({ key: 'acoustidKeyWorks' })
    expect(
      keyTestMessage({ ok: false, reason: 'invalid_key', detail: 'x' })
    ).toEqual({ key: 'acoustidKeyRefused' })
    expect(
      keyTestMessage({ ok: false, reason: 'invalid_user_key', detail: 'x' })
    ).toEqual({ key: 'acoustidUserKeyRefused' })
    expect(
      keyTestMessage({ ok: false, reason: 'missing_user_key', detail: 'x' })
    ).toEqual({ key: 'acoustidUserKeyMissing' })
    expect(
      keyTestMessage({ ok: false, detail: 'Could not reach AcoustID' })
    ).toEqual({ text: 'Could not reach AcoustID' })
    expect(keyTestMessage(null)).toEqual({ text: '' })
  })
})
