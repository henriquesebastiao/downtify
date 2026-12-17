// What the slskd line above the YouTube upgrade and Low-bitrate sections
// says (SlskdSettingsLine.vue). Both jobs pick copies with
// low_bitrate.pick_candidates: a fixed floor and the lossy formats, minus
// Formats to avoid, with slskd's length tolerances. The slskd minimum
// bitrate and format list don't apply, so they aren't shown.

/** low_bitrate.ACCEPTED_KBPS: the lowest bitrate a copy may list. */
export const ACCEPTED_KBPS = 256

/** The rules from the server settings (GET /api/settings):
 * `{kbps, avoid: ['OGG', ...], seconds, percent}`; null without them. */
export function slskdRules(settings) {
  if (!settings || typeof settings !== 'object') return null
  const slskd = settings.slskd || {}
  const number = (value, fallback) =>
    Number.isFinite(Number(value)) && value !== null && value !== ''
      ? Number(value)
      : fallback
  return {
    kbps: ACCEPTED_KBPS,
    avoid: (Array.isArray(settings.avoid_formats) ? settings.avoid_formats : [])
      .map((name) => String(name).toUpperCase())
      .filter(Boolean),
    seconds: number(slskd.duration_tolerance_seconds, 10),
    percent: number(slskd.duration_tolerance_percent, 15),
  }
}
