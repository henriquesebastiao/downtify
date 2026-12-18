import { describe, expect, it } from 'vitest'
import { blockReason, blockText } from './downloadBlocks'

const t = (key) => `<${key}>`

describe('download refusal codes', () => {
  it('says each refusal in words', () => {
    expect(blockText('download_excluded', t)).toBe('<downloadPolicy.blocked>')
    expect(blockText('library_trash_excluded', t)).toBe(
      '<trash.downloadBlocked>'
    )
    expect(blockText('download_already_active', t)).toBe(
      '<downloadPolicy.alreadyActive>'
    )
  })

  it('reads the code a failed queue job was saved with before', () => {
    expect(blockReason('Error: library_trash_excluded')).toBe(
      'library_trash_excluded'
    )
  })

  it('leaves every other message to the caller', () => {
    for (const text of [
      '',
      null,
      undefined,
      'Could not find a YouTube match',
      'Error: boom',
      'constructor',
      'toString',
    ]) {
      expect(blockReason(text)).toBe('')
      expect(blockText(text, t)).toBe('')
    }
  })
})
