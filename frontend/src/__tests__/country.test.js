import { describe, expect, it } from 'vitest'
import { browserCountry, countryName } from '../lib/country'

describe('browserCountry', () => {
  it('is the first country the languages name', () => {
    expect(browserCountry(['en', 'hi-IN', 'en-US'])).toBe('in')
    expect(browserCountry(['zh-Hant-TW'])).toBe('tw')
  })

  it('is empty when none does', () => {
    expect(browserCountry(['en', 'es-419', '??'])).toBe('')
    expect(browserCountry([])).toBe('')
  })
})

describe('countryName', () => {
  it("is in the page's language, else the code", () => {
    expect(countryName('DE', 'en')).toBe('Germany')
    expect(countryName('DE', 'de')).toBe('Deutschland')
    expect(countryName('nonsense', 'en')).toBe('nonsense')
  })
})
