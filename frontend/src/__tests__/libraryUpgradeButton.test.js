import { describe, expect, it } from 'vitest'
import { parse } from '@vue/compiler-sfc'

import source from '../views/LibraryView.vue?raw'

// The Library page is too heavy to mount here, so read its template: the
// "Upgrade library" button goes to Maintenance, which is admin-only.
function walk(node, found = []) {
  found.push(node)
  for (const child of node.children || []) walk(child, found)
  return found
}

function directive(node, name, arg) {
  return (node.props || []).find(
    (p) => p.type === 7 && p.name === name && (!arg || p.arg?.content === arg)
  )
}

describe('Library "Upgrade library" button', () => {
  it('is shown to admins only', () => {
    const { descriptor } = parse(source)
    const button = walk(descriptor.template.ast).find((node) =>
      directive(node, 'bind', 'to')?.exp?.content.includes('#library-upgrade')
    )
    expect(button).toBeTruthy()
    const condition = directive(button, 'if')?.exp?.content || ''
    expect(condition).toMatch(/^auth\.isAdmin\.value &&/)
  })
})
