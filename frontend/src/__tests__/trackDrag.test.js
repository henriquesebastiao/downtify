import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import * as Vue from 'vue'
import { computed, createRenderer, h, ref } from 'vue'
import { compileScript, compileTemplate, parse } from '@vue/compiler-sfc'

// What the drop goes through for real: playlistActions.addFiles and the
// likes model, against a fake server.
const api = vi.hoisted(() => ({
  onMessage: vi.fn(),
  getLikes: vi.fn(),
  setLike: vi.fn(),
  editLibraryPlaylistTracks: vi.fn(),
  trashCapabilities: vi.fn(),
}))
vi.mock('/src/model/api', () => ({ default: api }))
const library = vi.hoisted(() => ({
  load: vi.fn(),
  refreshSoon: vi.fn(),
  findPlaylist: () => null,
  ownPlaylists: { value: [] },
  sharedPlaylists: { value: [] },
}))
vi.mock('/src/model/library', () => ({ useLibrary: () => library }))
vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn() }),
  useRoute: () => ({ query: {}, params: {} }),
}))
vi.mock('/src/model/download', () => ({ syncQueueFromServer: vi.fn() }))
vi.mock('/src/model/monitor', () => ({ default: {} }))
vi.mock('/src/model/trackActions', () => ({
  useTrackActions: () => ({ menuFor: () => [], play: vi.fn() }),
}))
vi.mock('/src/model/player', () => ({
  usePlayer: () => ({
    context: ref(null),
    currentTrack: ref(null),
    isPlaying: ref(false),
  }),
}))
vi.mock('/src/model/history', () => ({ useHistory: () => ({}) }))
vi.mock('/src/model/account', () => ({
  useAccount: () => ({ playlistSharing: ref(true) }),
}))
vi.mock('/src/model/auth', () => ({
  useAuth: () => ({ isAdmin: ref(false) }),
}))
// A mouse (`(pointer: fine)`) unless a test says it's a touch screen.
const finePointer = vi.hoisted(() => ({ value: true }))
vi.mock('@vueuse/core', async (importOriginal) => ({
  ...(await importOriginal()),
  useMediaQuery: () => finePointer,
}))
vi.mock('@tanstack/vue-virtual', () => ({
  useWindowVirtualizer: () =>
    computed(() => ({ getVirtualItems: () => [], getTotalSize: () => 0 })),
}))
// TrackList's and MediaTile's children: only the rows matter here.
const stub = vi.hoisted(() => ({ default: { render: () => null } }))
vi.mock('../components/ui/CoverArt.vue', () => stub)
vi.mock('../components/ui/AppIcon.vue', () => stub)
vi.mock('../components/ui/EqBars.vue', () => stub)
vi.mock('../components/ui/ExplicitBadge.vue', () => stub)
vi.mock('../components/ui/UiMenu.vue', () => stub)
vi.mock('../components/library/MetadataEditor.vue', () => stub)
vi.mock('../components/library/TrackArtistLinks.vue', () => stub)
vi.mock('../components/player/LikeButton.vue', () => stub)
vi.mock('../components/ui/UiButton.vue', () => stub)
vi.mock('../components/ui/UiIconButton.vue', () => stub)

import {
  TRACK_DRAG_TYPE,
  addedMessage,
  carriesTracks,
  cleanFiles,
  decodeTrackDrag,
  draggedTracks,
  dragLabel,
  dropKind,
  encodeTrackDrag,
} from '../lib/trackDrag.js'
import { buildPlaylists } from '../lib/library.js'
import { setLocale, t } from '../i18n'
import { useUi } from '../model/ui.js'
import { useLikes } from '../model/likes.js'
import { usePlaylistActions } from '../model/playlistActions.js'
import {
  openOnHold,
  useTrackDragSource,
  useTrackDropTarget,
} from '../model/trackDrag.js'
import MediaTile from '../components/library/MediaTile.vue'
import mediaTileSource from '../components/library/MediaTile.vue?raw'
import TrackList from '../components/library/TrackList.vue'
import trackListSource from '../components/library/TrackList.vue?raw'
import PlaylistReorder from '../components/library/PlaylistReorder.vue'
import playlistReorderSource from '../components/library/PlaylistReorder.vue?raw'

const track = (file, title = file) => ({ file, title, artist: 'A' })

// The playlists as the app builds them from GET /playlists rows.
const [mine, imported, editor, viewer, liked, othersLiked] = buildPlaylists(
  [
    { name: 'Mix', manual: true, files: [] },
    { name: 'Road', manual: false, files: [] },
    {
      name: 'Ours',
      manual: true,
      mine: false,
      can_edit_tracks: true,
      files: [],
    },
    {
      name: 'Theirs',
      manual: true,
      mine: false,
      can_edit_tracks: false,
      files: [],
    },
    { name: 'Liked', display_name: 'Liked songs', liked: true, files: [] },
    { name: 'Hearts', liked: true, mine: false, files: [] },
  ],
  new Map()
)

/** A DataTransfer as the browser hands it over. */
function transfer(types = [], data = {}) {
  return {
    types,
    dropEffect: 'none',
    effectAllowed: 'uninitialized',
    getData: (type) => data[type] ?? '',
    setData(type, value) {
      data[type] = value
      if (!types.includes(type)) types.push(type)
    },
    setDragImage: vi.fn(),
  }
}

const songs = (files) =>
  transfer([TRACK_DRAG_TYPE], {
    [TRACK_DRAG_TYPE]: encodeTrackDrag(files),
  })
// What PlaylistReorder, Up next and the provider lists drag: no data.
const reorder = () => transfer([])

function fakeEvent(dataTransfer, currentTarget = element()) {
  return {
    dataTransfer,
    currentTarget,
    relatedTarget: null,
    preventDefault: vi.fn(),
  }
}

function element() {
  const attrs = new Map()
  return {
    attrs,
    setAttribute: (key, value) => attrs.set(key, value),
    removeAttribute: (key) => attrs.delete(key),
    contains: () => false,
  }
}

beforeEach(() => {
  vi.clearAllMocks()
  finePointer.value = true
  api.getLikes.mockResolvedValue({ data: { files: [], playlist: 'Liked' } })
  api.trashCapabilities.mockResolvedValue({ data: {} })
  api.setLike.mockResolvedValue({ data: {} })
  library.load.mockResolvedValue()
  useUi().toasts.value = []
})

const lastToast = () => useUi().toasts.value.at(-1)

describe('the drag payload', () => {
  it('carries library files there and back', () => {
    const files = ['a/b.mp3', 'c.flac']
    expect(decodeTrackDrag(encodeTrackDrag(files))).toEqual(files)
  })

  it('drops blanks, junk and repeats, keeping the order', () => {
    expect(cleanFiles(['b.mp3', '', null, 4, 'a.mp3', 'b.mp3'])).toEqual([
      'b.mp3',
      'a.mp3',
    ])
    expect(cleanFiles('a.mp3')).toEqual([])
  })

  it('reads nothing from a drag that is not ours', () => {
    for (const text of [
      '',
      undefined,
      'a.mp3',
      '{"files": "a.mp3"}',
      '["a.mp3"]',
      '{broken',
      'https://example.com/',
    ]) {
      expect(decodeTrackDrag(text)).toEqual([])
    }
  })

  it('tells songs from any other drag by its type alone', () => {
    expect(carriesTracks(songs(['a.mp3']))).toBe(true)
    expect(carriesTracks(reorder())).toBe(false)
    expect(carriesTracks(transfer(['text/plain', 'text/uri-list']))).toBe(false)
    expect(carriesTracks(null)).toBe(false)
  })
})

describe('draggedTracks', () => {
  const list = [track('a'), track('b'), track('c'), track('b')]

  it('takes the whole selection, in the list’s order, from a selected row', () => {
    const picked = draggedTracks(list[2], list, new Set(['c', 'a']))
    expect(picked.map((item) => item.file)).toEqual(['a', 'c'])
  })

  it('takes a song the list repeats once', () => {
    const picked = draggedTracks(list[1], list, new Set(['b', 'c']))
    expect(picked.map((item) => item.file)).toEqual(['b', 'c'])
  })

  it('takes only the row when it is not selected, or nothing is', () => {
    expect(draggedTracks(list[1], list, new Set(['a', 'c']))).toEqual([list[1]])
    expect(draggedTracks(list[0], list, new Set())).toEqual([list[0]])
    expect(draggedTracks(list[0], list, null)).toEqual([list[0]])
  })

  it('takes nothing from a row without a library file', () => {
    expect(draggedTracks({ title: 'Stream' }, list, null)).toEqual([])
  })
})

describe('dropKind', () => {
  it('lets songs onto playlists the user may add to', () => {
    expect(dropKind(mine)).toBe('add')
    expect(dropKind(editor)).toBe('add')
  })

  it('keeps them off imported and view-only playlists', () => {
    expect(dropKind(imported)).toBe('')
    expect(dropKind(viewer)).toBe('')
    expect(dropKind(null)).toBe('')
  })

  it('likes them on the user’s Liked songs, not someone else’s', () => {
    expect(dropKind(liked)).toBe('like')
    expect(dropKind(othersLiked)).toBe('')
  })
})

describe('messages', () => {
  beforeEach(() => setLocale('en'))

  it('says how many went in, and how many were there already', () => {
    expect(addedMessage(t, { added: 1, name: 'Mix' })).toBe('Added to “Mix”')
    expect(addedMessage(t, { added: 3, name: 'Mix' })).toBe(
      '3 songs added to “Mix”'
    )
    expect(addedMessage(t, { added: 2, already: 1, name: 'Mix' })).toBe(
      '2 songs added to “Mix”, 1 already in it'
    )
    expect(addedMessage(t, { added: 0, already: 3, name: 'Mix' })).toBe(
      'Already in “Mix”'
    )
  })

  it('labels the drag with the title, or how many', () => {
    expect(dragLabel(t, [track('a', 'Angel')])).toBe('Angel')
    expect(dragLabel(t, [track('a'), track('b'), track('c')])).toBe('3 tracks')
  })
})

describe('dropping on a playlist', () => {
  beforeEach(() => setLocale('en'))

  it('adds the songs the way Add to playlist does, skipping repeats', async () => {
    api.editLibraryPlaylistTracks.mockResolvedValue({
      data: { added: 2, already: ['b.mp3'] },
    })
    const { target } = useTrackDropTarget()
    const handlers = target(mine)
    expect(handlers['data-drop']).toBe('yes')
    const el = element()
    const enter = fakeEvent(songs(['a.mp3', 'b.mp3', 'c.mp3']), el)
    handlers.onDragenter(enter)
    expect(el.attrs.has('data-drop-over')).toBe(true)
    const over = fakeEvent(enter.dataTransfer, el)
    handlers.onDragover(over)
    expect(over.preventDefault).toHaveBeenCalled()
    expect(over.dataTransfer.dropEffect).toBe('copy')

    const drop = fakeEvent(enter.dataTransfer, el)
    await handlers.onDrop(drop)
    expect(drop.preventDefault).toHaveBeenCalled()
    expect(api.editLibraryPlaylistTracks).toHaveBeenCalledTimes(1)
    expect(api.editLibraryPlaylistTracks).toHaveBeenCalledWith('Mix', {
      add: ['a.mp3', 'b.mp3', 'c.mp3'],
      allowDuplicates: false,
    })
    // No "add them again?" question: a drop just skips them.
    expect(useUi().dialog.value).toBe(null)
    expect(library.load).toHaveBeenCalledWith({ force: true })
    expect(lastToast()).toMatchObject({
      kind: 'success',
      text: '2 songs added to “Mix”, 1 already in it',
    })
    expect(el.attrs.has('data-drop-over')).toBe(false)
  })

  it('still asks from the menu (Add to playlist)', async () => {
    api.editLibraryPlaylistTracks.mockResolvedValue({
      data: { added: 0, already: ['b.mp3'] },
    })
    const adding = usePlaylistActions().addFiles(mine, ['b.mp3'])
    await vi.waitFor(() => expect(useUi().dialog.value).not.toBe(null))
    useUi().closeDialog(false)
    await adding
    expect(lastToast().text).toBe('Already in “Mix”')
  })

  it('shows the server’s refusal as an error', async () => {
    api.editLibraryPlaylistTracks.mockRejectedValue({
      response: { data: { detail: 'Only the owner can change this playlist' } },
    })
    const { target } = useTrackDropTarget()
    await target(editor).onDrop(fakeEvent(songs(['a.mp3'])))
    expect(lastToast()).toMatchObject({
      kind: 'error',
      text: 'Only the owner can change this playlist',
    })
  })

  it('takes nothing on an imported or view-only playlist', async () => {
    const { target } = useTrackDropTarget()
    for (const playlist of [imported, viewer]) {
      const handlers = target(playlist)
      expect(handlers['data-drop']).toBe('no')
      const el = element()
      const event = fakeEvent(songs(['a.mp3']), el)
      handlers.onDragenter(event)
      handlers.onDragover(event)
      await handlers.onDrop(event)
      expect(event.preventDefault).not.toHaveBeenCalled()
      expect(el.attrs.has('data-drop-over')).toBe(false)
    }
    expect(api.editLibraryPlaylistTracks).not.toHaveBeenCalled()
  })

  it('leaves a reorder drag, or any other, alone', async () => {
    const { target } = useTrackDropTarget()
    const handlers = target(mine)
    for (const dataTransfer of [reorder(), transfer(['text/uri-list'])]) {
      const el = element()
      const event = fakeEvent(dataTransfer, el)
      handlers.onDragenter(event)
      handlers.onDragover(event)
      await handlers.onDrop(event)
      expect(event.preventDefault).not.toHaveBeenCalled()
      expect(el.attrs.has('data-drop-over')).toBe(false)
    }
    expect(api.editLibraryPlaylistTracks).not.toHaveBeenCalled()
  })

  it('stays lit while the pointer moves over what is inside it', () => {
    const { target } = useTrackDropTarget()
    const handlers = target(mine)
    const el = element()
    const dataTransfer = songs(['a.mp3'])
    handlers.onDragenter(fakeEvent(dataTransfer, el)) // the row
    handlers.onDragenter(fakeEvent(dataTransfer, el)) // its title, inside
    handlers.onDragleave(fakeEvent(dataTransfer, el)) // left the row itself
    expect(el.attrs.has('data-drop-over')).toBe(true)
    handlers.onDragleave(fakeEvent(dataTransfer, el)) // and the title
    expect(el.attrs.has('data-drop-over')).toBe(false)
  })

  it('likes the songs dropped on Liked songs', async () => {
    const likes = useLikes()
    await likes.load()
    likes.liked.value = new Set(['b.mp3'])
    const { target } = useTrackDropTarget()
    await target(liked).onDrop(fakeEvent(songs(['a.mp3', 'b.mp3', 'c.mp3'])))
    expect(api.setLike.mock.calls).toEqual([
      ['a.mp3', true],
      ['c.mp3', true],
    ])
    expect(api.editLibraryPlaylistTracks).not.toHaveBeenCalled()
    expect(lastToast().text).toBe(
      '2 songs added to “Liked songs”, 1 already in it'
    )
  })
})

describe('a way to the playlists (Playlists tab, See all)', () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => vi.useRealTimers())

  it('opens them once songs are held over it for a moment', () => {
    const go = vi.fn()
    const handlers = openOnHold(go)
    const el = element()
    handlers.onDragenter(fakeEvent(songs(['a.mp3']), el))
    handlers.onDragenter(fakeEvent(songs(['a.mp3']), el)) // a child of it
    vi.advanceTimersByTime(599)
    expect(go).not.toHaveBeenCalled()
    vi.advanceTimersByTime(1)
    expect(go).toHaveBeenCalledTimes(1)
  })

  it('doesn’t when the pointer moves on, or for another drag', () => {
    const go = vi.fn()
    const handlers = openOnHold(go)
    const el = element()
    handlers.onDragenter(fakeEvent(songs(['a.mp3']), el))
    vi.advanceTimersByTime(300)
    handlers.onDragleave(fakeEvent(songs(['a.mp3']), el))
    handlers.onDragenter(fakeEvent(reorder(), el))
    vi.advanceTimersByTime(1000)
    expect(go).not.toHaveBeenCalled()
  })
})

describe('starting a drag', () => {
  beforeEach(() => setLocale('en'))

  it('puts the songs under the drag’s own type', () => {
    const { start } = useTrackDragSource()
    const dataTransfer = transfer()
    const started = start({ dataTransfer }, [
      track('a.mp3', 'Angel'),
      { title: 'no file' },
    ])
    expect(started).toBe(true)
    expect(dataTransfer.types).toEqual([TRACK_DRAG_TYPE])
    expect(decodeTrackDrag(dataTransfer.getData(TRACK_DRAG_TYPE))).toEqual([
      'a.mp3',
    ])
    expect(dataTransfer.effectAllowed).toBe('copy')
  })
})

// Vitest builds the components for the server here (Node, no DOM): give
// one back its template as a browser render function, so it can be
// mounted with the renderer below and the listeners it binds called.
function forClient(component, source) {
  const filename = component.__file
  const { descriptor } = parse(source, { filename })
  const { bindings } = compileScript(descriptor, { id: filename })
  const { code } = compileTemplate({
    source: descriptor.template.content,
    filename,
    id: filename,
    compilerOptions: {
      mode: 'function',
      prefixIdentifiers: true,
      bindingMetadata: bindings,
    },
  })
  const render = new Function('Vue', code)(Vue)
  return { ...component, ssrRender: undefined, render }
}

// A renderer that builds plain objects instead of DOM nodes: enough to
// mount a component in Node and call the listeners it ends up with.
function mount(component, props) {
  const nodeOps = {
    createElement: (tag) => ({
      tag,
      props: {},
      children: [],
      parent: null,
      getBoundingClientRect: () => ({ top: 0 }),
      setAttribute(key, value) {
        this.props[key] = value
      },
      removeAttribute(key) {
        delete this.props[key]
      },
    }),
    createText: (text) => ({ text, parent: null }),
    createComment: (text) => ({ comment: text, parent: null }),
    setText: (node, text) => (node.text = text),
    setElementText: (node, text) => (node.children = [{ text, parent: node }]),
    parentNode: (node) => node.parent,
    nextSibling: (node) =>
      node.parent?.children[node.parent.children.indexOf(node) + 1] || null,
    insert(child, parent, anchor) {
      nodeOps.remove(child)
      const at = anchor ? parent.children.indexOf(anchor) : -1
      if (at >= 0) parent.children.splice(at, 0, child)
      else parent.children.push(child)
      child.parent = parent
    },
    remove(child) {
      const siblings = child.parent?.children
      if (siblings) siblings.splice(siblings.indexOf(child), 1)
      child.parent = null
    },
  }
  const patchProp = (el, key, _prev, next) => {
    if (next === null || next === undefined) delete el.props[key]
    else el.props[key] = next
  }
  const root = nodeOps.createElement('root')
  const app = createRenderer({ ...nodeOps, patchProp }).createApp({
    render: () => h(component, props),
  })
  // The server build of a component asks for this.
  app.provide(Vue.ssrContextKey, {})
  app.component('RouterLink', {
    props: ['to'],
    setup:
      (_, { slots }) =>
      () =>
        h('a', slots.default?.()),
  })
  app.mount(root)
  return root
}

function findAll(node, test, found = []) {
  if (test(node)) found.push(node)
  for (const child of node.children || []) findAll(child, test, found)
  return found
}

describe('components', () => {
  beforeEach(() => {
    setLocale('en')
    vi.stubGlobal('window', { scrollY: 0 })
  })
  afterEach(() => vi.unstubAllGlobals())

  it('a Library playlist tile takes dropped songs on its own element', async () => {
    api.editLibraryPlaylistTracks.mockResolvedValue({
      data: { added: 1, already: [] },
    })
    const { target } = useTrackDropTarget()
    const root = mount(forClient(MediaTile, mediaTileSource), {
      to: '/library/playlist?name=Mix',
      title: 'Mix',
      ...target(mine),
    })
    const [tile] = findAll(root, (node) => node.tag === 'article')
    expect(tile.props['data-drop']).toBe('yes')

    const moving = fakeEvent(reorder(), tile)
    tile.props.onDragover(moving)
    expect(moving.preventDefault).not.toHaveBeenCalled()

    const over = fakeEvent(songs(['x/y.mp3']), tile)
    tile.props.onDragover(over)
    expect(over.preventDefault).toHaveBeenCalled()
    await tile.props.onDrop(fakeEvent(over.dataTransfer, tile))
    expect(api.editLibraryPlaylistTracks).toHaveBeenCalledWith('Mix', {
      add: ['x/y.mp3'],
      allowDuplicates: false,
    })
    expect(lastToast().text).toBe('Added to “Mix”')
  })

  it('a track list row drags the selection it is part of', () => {
    const tracks = [track('a.mp3', 'One'), track('b.mp3'), track('c.mp3')]
    const root = mount(forClient(TrackList, trackListSource), {
      tracks,
      selected: new Set(['c.mp3', 'a.mp3']),
    })
    const rows = findAll(
      root,
      (node) => node.props?.role === 'row' && 'onDragstart' in node.props
    )
    expect(rows).toHaveLength(3)
    expect(rows.every((row) => row.props.draggable === 'true')).toBe(true)

    const fromSelected = transfer()
    rows[2].props.onDragstart({ dataTransfer: fromSelected })
    expect(decodeTrackDrag(fromSelected.getData(TRACK_DRAG_TYPE))).toEqual([
      'a.mp3',
      'c.mp3',
    ])

    const fromOther = transfer()
    rows[1].props.onDragstart({ dataTransfer: fromOther })
    expect(decodeTrackDrag(fromOther.getData(TRACK_DRAG_TYPE))).toEqual([
      'b.mp3',
    ])
  })

  it('a track list row isn’t draggable on a touch screen', () => {
    finePointer.value = false
    const root = mount(forClient(TrackList, trackListSource), {
      tracks: [track('a.mp3')],
    })
    const [row] = findAll(
      root,
      (node) => node.props?.role === 'row' && 'onDragstart' in node.props
    )
    expect(row.props.draggable).toBeUndefined()
    const dataTransfer = transfer()
    row.props.onDragstart({ dataTransfer })
    expect(dataTransfer.types).toEqual([])
  })

  it('a playlist’s Reorder list leaves dragged songs alone', () => {
    const root = mount(forClient(PlaylistReorder, playlistReorderSource), {
      playlist: { ...mine, tracks: [track('a.mp3'), track('b.mp3')] },
    })
    const [first] = findAll(root, (node) => node.tag === 'li')
    const moving = fakeEvent(reorder(), first)
    first.props.onDragover(moving)
    expect(moving.preventDefault).toHaveBeenCalled()
    const dropping = fakeEvent(songs(['x.mp3']), first)
    first.props.onDragover(dropping)
    expect(dropping.preventDefault).not.toHaveBeenCalled()
  })
})
