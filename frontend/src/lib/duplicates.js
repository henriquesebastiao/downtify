// Duplicate songs in the Doctor: which copy each group keeps, and what
// merging the selected groups sends (DoctorSettings, DuplicateGroupCard).

/** A group's identity on the page: its copies, as the check listed them. */
export function groupKey(group) {
  return (group?.files || []).map((f) => f.file).join('|')
}

/**
 * The copy suggested to keep: the one in the most playlists, then the
 * biggest (usually the best quality; the check lists copies biggest
 * first, and the first of equals wins).
 */
export function suggestedKeep(group) {
  let best = null
  for (const file of group?.files || []) {
    const playlists = file.playlists?.length || 0
    if (!best || playlists > (best.playlists?.length || 0)) best = file
  }
  return best?.file || ''
}

/** The copy a group keeps: *picked* when it is one of its copies, else
 * the suggested one. */
export function keptCopy(group, picked) {
  const files = (group?.files || []).map((f) => f.file)
  return picked && files.includes(picked) ? picked : suggestedKeep(group)
}

/**
 * What merging the *selected* groups (a Set of group keys) sends: each
 * group keeps the copy picked on its card (*choices*: key → file), or the
 * suggested one when its card was never shown or changed. Groups no
 * longer listed are left out.
 */
export function mergesFor(groups, selected, choices = {}) {
  const merges = []
  for (const group of groups || []) {
    const key = groupKey(group)
    if (!selected.has(key)) continue
    const keep = keptCopy(group, choices[key])
    const remove = group.files.map((f) => f.file).filter((f) => f !== keep)
    if (keep && remove.length) merges.push({ keep, remove })
  }
  return merges
}

/** How many groups and copies *merges* touch (for the confirmation). */
export function mergeCounts(merges) {
  return {
    groups: merges.length,
    copies: merges.reduce((sum, m) => sum + m.remove.length, 0),
  }
}

/** *selected* without the groups that are no longer listed (merged,
 * kept apart, or not found by a new check). */
export function stillListed(selected, groups) {
  const listed = new Set((groups || []).map(groupKey))
  return new Set([...selected].filter((key) => listed.has(key)))
}

/** A merge job's result, as the page shows it: one group's (`kept`) or
 * many groups' (`merged`), with the figures both need. */
export function mergeOutcome(result) {
  if (!result) return null
  if (!Array.isArray(result.merged)) {
    return { many: false, copies: result.removed?.length || 0, ...result }
  }
  return {
    many: true,
    groups: result.merged.length,
    copies: result.merged.reduce((sum, m) => sum + m.removed.length, 0),
    ...result,
  }
}
