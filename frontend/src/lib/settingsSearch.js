// Search box on the Settings page.
//
// The list of things to search is read from the Settings page's own
// templates (SettingsView.vue and the components it shows), so a new
// setting is found as soon as it is added, with nothing to keep in step.
// Only translation keys are kept; the text shown is looked up in the
// current language when searching.

// Tags that carry a title or label worth finding, and what the entry is.
const LABELLED = {
  SettingGroup: { kind: 'group', label: 'title' },
  DoctorSection: { kind: 'group', label: 'title' },
  SettingRow: { kind: 'row', label: 'label' },
}
const GROUPS = new Set(['SettingGroup', 'DoctorSection'])

// Cards drawn once per finding (a duplicate group, an AI suggestion):
// their buttons act on that one finding, not on a setting.
const SKIP = new Set([
  'AiSuggestionCard',
  'DuplicateGroupCard',
  'PlaylistGroupCard',
  'DoctorCover',
  'CheckLine',
])

// Buttons too general to be worth a result of their own.
function plainButton(key) {
  return key.startsWith('common.') || /\.showMore$/.test(key)
}

// t('some.key') with no values to fill in: keys with placeholders would
// show "{count}" in the results.
const T_CALL = /\bt\(\s*'([\w.-]+)'\s*\)/

function templateOf(source) {
  const start = source.indexOf('<template>')
  const end = source.lastIndexOf('</template>')
  if (start < 0 || end < 0) return ''
  return source.slice(start + '<template>'.length, end)
}

// Reads one tag starting at `at` (the "<"). Returns its name, attributes,
// whether it closes itself and where it ends. Quotes are skipped as a
// whole, so `@click="() => x > 1"` does not end the tag early.
function readTag(text, at) {
  const nameMatch = /^<\/?([A-Za-z][\w-]*)/.exec(text.slice(at, at + 80))
  if (!nameMatch) return null
  let i = at + nameMatch[0].length
  let quote = ''
  while (i < text.length) {
    const ch = text[i]
    if (quote) {
      if (ch === quote) quote = ''
    } else if (ch === '"' || ch === "'") {
      quote = ch
    } else if (ch === '>') {
      break
    }
    i += 1
  }
  const attrs = text.slice(at + nameMatch[0].length, i)
  return {
    name: nameMatch[1],
    closing: text[at + 1] === '/',
    selfClosing: attrs.trimEnd().endsWith('/'),
    attrs,
    end: i + 1,
  }
}

// The text of one attribute: a translation key ({ key }) or plain text
// ({ text }); null when neither.
function attrText(attrs, name) {
  const bound = new RegExp(`(?:^|\\s):${name}="([^"]*)"`).exec(attrs)
  if (bound) {
    const call = T_CALL.exec(bound[1])
    if (call) return { key: call[1] }
    const literal = /^\s*'([^']+)'\s*$/.exec(bound[1])
    return literal ? { text: literal[1] } : null
  }
  const plain = new RegExp(`(?:^|\\s)${name}="([^"]+)"`).exec(attrs)
  return plain ? { text: plain[1] } : null
}

function sameText(a, b) {
  return !!a && !!b && a.key === b.key && a.text === b.text
}

// Walks one template, adding what it finds to `out`. `components` maps a
// component's name to its source, so components shown in a section are
// walked too, with the section and the group around them.
function walk(template, section, groups, components, seen, out) {
  let i = 0
  while (i < template.length) {
    const at = template.indexOf('<', i)
    if (at < 0) break
    if (template.startsWith('<!--', at)) {
      const close = template.indexOf('-->', at)
      i = close < 0 ? template.length : close + 3
      continue
    }
    const tag = readTag(template, at)
    if (!tag) {
      i = at + 1
      continue
    }
    i = tag.end
    if (tag.closing) {
      if (GROUPS.has(tag.name)) groups.pop()
      continue
    }
    const group = groups[groups.length - 1] || null
    const labelled = LABELLED[tag.name]
    if (labelled) {
      const label = attrText(tag.attrs, labelled.label)
      if (label) {
        out.push({
          section,
          kind: labelled.kind,
          label,
          description: attrText(tag.attrs, 'description'),
          group: sameText(group, label) ? null : group,
        })
      }
      if (GROUPS.has(tag.name) && !tag.selfClosing) groups.push(label)
      continue
    }
    if (tag.name === 'UiButton' && !tag.selfClosing) {
      const close = template.indexOf('</UiButton>', tag.end)
      const inner = template.slice(tag.end, close < 0 ? undefined : close)
      const call = T_CALL.exec(inner)
      if (call && !plainButton(call[1])) {
        out.push({
          section,
          kind: 'button',
          label: { key: call[1] },
          description: null,
          group,
        })
      }
      continue
    }
    const child = components[tag.name]
    if (child && !SKIP.has(tag.name) && !seen.includes(tag.name)) {
      const depth = groups.length
      walk(
        templateOf(child),
        section,
        groups,
        components,
        [...seen, tag.name],
        out
      )
      groups.length = depth
    }
  }
}

/**
 * Builds the search list from the Settings page's sources.
 *
 * @param {Record<string, string>} sources component name (file name
 *   without ".vue") to its source; must include "SettingsView".
 * @returns {Array<{section: string, kind: string, label: object,
 *   description: object|null, group: object|null}>}
 */
export function parseSettingsSources(sources) {
  const view = templateOf(sources.SettingsView || '')
  const marks = [...view.matchAll(/section === '([\w-]+)'/g)]
  const out = []
  marks.forEach((mark, n) => {
    const from = mark.index + mark[0].length
    const to = n + 1 < marks.length ? marks[n + 1].index : view.length
    // The first block's end is where the section blocks stop: whatever
    // follows the last one (the save bar) belongs to no section.
    const block = view.slice(from, to).split('<!-- Save bar -->')[0]
    walk(block, mark[1], [], sources, ['SettingsView'], out)
  })
  // One entry per thing: the same button text twice in one group is one
  // result.
  const unique = new Map()
  for (const entry of out) {
    const id = [
      entry.section,
      entry.kind,
      entry.label.key || entry.label.text,
      entry.group?.key || entry.group?.text || '',
    ].join('|')
    if (!unique.has(id)) unique.set(id, entry)
  }
  return [...unique.values()]
}

export function normalize(text) {
  return String(text || '')
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .replace(/\s+/g, ' ')
    .trim()
}

function show(t, part) {
  if (!part) return ''
  return part.key ? t(part.key) : part.text
}

const KIND_ORDER = { section: 0, group: 1, row: 2, button: 3 }

/**
 * Finds settings matching `query`. Every word must appear in the name,
 * its explanation, its group or its section; a match in the name ranks
 * higher.
 *
 * @param {Array} entries from parseSettingsSources
 * @param {string} query
 * @param {Function} t the i18n translate function
 * @param {Array<{id: string, label: string}>} sections the sections this
 *   user can open, in order
 * @param {number} limit
 */
export function searchSettings(entries, query, t, sections, limit = 30) {
  const words = normalize(query).split(' ').filter(Boolean)
  if (!words.length) return []
  const order = new Map(sections.map((s, n) => [s.id, n]))
  const names = new Map(sections.map((s) => [s.id, s.label]))
  const all = [
    ...sections.map((s) => ({
      section: s.id,
      kind: 'section',
      label: { text: s.label },
      description: null,
      group: null,
    })),
    ...entries.filter((e) => order.has(e.section)),
  ]
  const found = []
  for (const entry of all) {
    const label = show(t, entry.label)
    const description = show(t, entry.description)
    const group = show(t, entry.group)
    const sectionName = names.get(entry.section) || ''
    const name = normalize(label)
    const rest = normalize(`${description} ${group} ${sectionName}`)
    let score = 0
    let ok = true
    for (const word of words) {
      if (name.startsWith(word)) score += 6
      else if (name.includes(` ${word}`)) score += 5
      else if (name.includes(word)) score += 3
      else if (rest.includes(word)) score += 1
      else {
        ok = false
        break
      }
    }
    if (!ok || !label) continue
    found.push({
      ...entry,
      score,
      text: label,
      hint: description,
      where: [sectionName, group].filter(Boolean).join(' › '),
    })
  }
  found.sort(
    (a, b) =>
      b.score - a.score ||
      KIND_ORDER[a.kind] - KIND_ORDER[b.kind] ||
      order.get(a.section) - order.get(b.section)
  )
  // A button and a row with the same name in one place: keep the row.
  const shown = new Set()
  const results = []
  for (const item of found) {
    const id = `${item.section}|${normalize(item.text)}|${item.where}`
    if (shown.has(id)) continue
    shown.add(id)
    results.push(item)
    if (results.length >= limit) break
  }
  return results
}

function visible(el) {
  return !!el && el.getClientRects().length > 0
}

/**
 * Which jump to a setting is the current one, for one copy of the
 * Settings page: `start()` begins a jump and returns whether it is still
 * the newest; `leave()` is called when this copy unmounts. Leaving doesn't
 * end a jump: a search pick in another section mounts a new copy of the
 * page, and the old copy's jump finds the row there (it looks only inside
 * `[data-settings-section]`, which is only on Settings).
 */
export function jumpState() {
  let finding = 0
  let leaving = false
  return {
    start() {
      const run = ++finding
      return () => run === finding
    },
    leave() {
      leaving = true
    },
    get leaving() {
      return leaving
    },
  }
}

/**
 * A search result: scrolls to the row `find()` returns and lights it up,
 * waiting for it up to 4 s while `stillCurrent()`. A new section mounts
 * the whole page again, and parts of it swap in once their data has
 * loaded: until things settle, a lit-up row can be replaced by a fresh
 * copy, so the light follows it.
 */
export async function followSettingTarget(find, stillCurrent) {
  let target = null
  let litAt = 0
  const started = Date.now()
  while (stillCurrent() && Date.now() - started < 4000) {
    if (!target?.isConnected) {
      target = find()
      if (target) {
        const lit = target
        lit.scrollIntoView({ behavior: 'smooth', block: 'center' })
        lit.classList.add('setting-found')
        setTimeout(() => lit.classList.remove('setting-found'), 2000)
        litAt = Date.now()
      }
    } else if (Date.now() - litAt > 1500) {
      return
    }
    await new Promise((resolve) => setTimeout(resolve, 80))
  }
}

/**
 * A link to one setting (#artist-photos): waits for the row with that id
 * (its section loads its data first), then scrolls to it and lights it up
 * like a search result. Gives up after 4 s, and as soon as `stillHere()`
 * says the page was left: the next page may have an element with the same
 * id. Resolves true when it scrolled.
 */
export async function scrollToAnchor(
  id,
  stillHere,
  find = (wanted) => document.getElementById(wanted)
) {
  const started = Date.now()
  while (stillHere() && Date.now() - started < 4000) {
    // Waits first: the router's own scroll to the top comes after mount.
    await new Promise((resolve) => setTimeout(resolve, 80))
    if (!stillHere()) return false
    const target = find(id)
    if (target) {
      target.scrollIntoView({ behavior: 'smooth', block: 'center' })
      target.classList.add('setting-found')
      setTimeout(() => target.classList.remove('setting-found'), 2000)
      return true
    }
  }
  return false
}

/**
 * Finds the element showing one of `texts` (tried in order) inside
 * `root`, and returns the row or box around it to scroll to.
 */
export function findSettingTarget(root, texts) {
  if (!root) return null
  for (const text of texts) {
    const want = normalize(text)
    if (!want) continue
    const walker = root.ownerDocument.createTreeWalker(root, 4) // text nodes
    let node = walker.nextNode()
    while (node) {
      const el = node.parentElement
      if (normalize(node.nodeValue) === want && visible(el)) {
        return (
          el.closest('[data-setting-row]') ||
          el.closest('section') ||
          el.closest('button') ||
          el
        )
      }
      node = walker.nextNode()
    }
  }
  return null
}
