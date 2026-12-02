import { afterEach, describe, expect, it, vi } from 'vitest'
import { AVAILABLE_LOCALES, currentLocale, setLocale, t } from '../i18n'

describe('Italian locale', () => {
  afterEach(() => {
    setLocale('en')
    vi.unstubAllGlobals()
  })

  it('is available in the language menu', () => {
    expect(AVAILABLE_LOCALES.find((locale) => locale.code === 'it').name).toBe(
      'Italiano'
    )
  })

  it('translates navigation, login and settings', async () => {
    await setLocale('it')
    expect(currentLocale.value).toBe('it')
    expect(t('nav.library')).toBe('Libreria')
    expect(t('auth.signInTitle')).toBe('Accedi a Downtify')
    expect(t('settings.language')).toBe('Lingua')
    expect(t('likes.playlist')).toBe('Brani che ti piacciono')
    expect(t('savedLinks.title')).toBe('Link salvati')
    expect(t('stats.clear')).toBe('Cancella statistiche')
  })

  it('formats Italian counts and substitutions', async () => {
    await setLocale('it')
    expect(t('common.tracks', { count: 0 })).toBe('0 brani')
    expect(t('common.tracks', { count: 1 })).toBe('1 brano')
    expect(t('common.tracks', { count: 2 })).toBe('2 brani')
    expect(t('common.tracks', { count: 12000 })).toBe('12.000 brani')
    // Italian's CLDR `many` (exact millions) falls back to `other`.
    expect(t('common.tracks', { count: 1000000 })).toBe('1.000.000 brani')
    expect(t('monitor.everyHours', { count: 1 })).toBe('Ogni ora')
    expect(t('monitor.everyHours', { count: 3 })).toBe('Ogni 3 ore')
    expect(t('search.resultsFor', { query: 'Mina' })).toBe(
      'Risultati per “Mina”'
    )
  })

  it('persists the selection and updates the document language', () => {
    const setItem = vi.fn()
    const setAttribute = vi.fn()
    vi.stubGlobal('localStorage', { setItem })
    vi.stubGlobal('document', { documentElement: { setAttribute } })
    setLocale('it')
    expect(setItem).toHaveBeenCalledWith('downtify-locale', 'it')
    expect(setAttribute).toHaveBeenCalledWith('lang', 'it')
  })
})
