// The country a chart is asked for. Pure, so it's unit-testable.

/**
 * The two-letter country of the first of the browser's `languages` that
 * names one (`en-IN` -> `in`), or `''`.
 */
export function browserCountry(
  languages = globalThis.navigator?.languages || []
) {
  for (const language of languages) {
    try {
      const region = new Intl.Locale(language).region || ''
      if (/^[A-Z]{2}$/.test(region)) return region.toLowerCase()
    } catch {
      // Not a language tag: the next one.
    }
  }
  return ''
}

/** A country's name in the page's language, or its code. */
export function countryName(code, locale) {
  try {
    return new Intl.DisplayNames([locale], { type: 'region' }).of(code) || code
  } catch {
    return code
  }
}
