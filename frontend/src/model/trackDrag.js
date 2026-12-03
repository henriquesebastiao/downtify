// Dragging library songs onto a playlist instead of going through each
// song's menu: a song row (TrackList) starts the drag, the playlists in
// the sidebar and under Library -> Playlists take it. A drop goes the way
// Add to playlist does (playlistActions.addFiles), without asking about
// songs the playlist already has: those are skipped and counted. A drop
// on Liked songs likes the songs.
//
// The drag has a type of its own (lib/trackDrag.js), so it never mixes
// with the lists that reorder by dragging. While one started here is on,
// <html data-track-drag> lets the playlists show which of them take songs,
// and the one under the pointer has data-drop-over (see index.css).
import { ref } from 'vue'
import { useMediaQuery } from '@vueuse/core'

import { useLikes } from '/src/model/likes'
import { usePlaylistActions } from '/src/model/playlistActions'
import { useUi } from '/src/model/ui'
import { useI18n } from '/src/i18n'
import {
  TRACK_DRAG_TYPE,
  addedMessage,
  carriesTracks,
  decodeTrackDrag,
  dragLabel,
  dropKind,
  encodeTrackDrag,
} from '/src/lib/trackDrag'

// How many songs the drag started here carries; 0 while there is none.
const dragging = ref(0)
// The playlist under the pointer. dragenter and dragleave also fire for
// each element inside it, so a count says when the pointer really left.
let overEl = null
let depth = new WeakMap()
// A way to the playlists held under the pointer (see `openOnHold`).
const OPEN_AFTER_MS = 600
let openEl = null
let openTimer = 0

function page() {
  return typeof document === 'undefined' ? null : document
}

function mark(el) {
  if (overEl === el) return
  overEl?.removeAttribute('data-drop-over')
  overEl = el
  overEl?.setAttribute('data-drop-over', '')
}

function cancelOpen() {
  clearTimeout(openTimer)
  openTimer = 0
  openEl = null
}

// Once the button is up the drag is over, even when its row left the
// page meanwhile (a long list only keeps the rows on screen) and so
// never got its dragend.
function onPointerMove(event) {
  if (!event.buttons) finish()
}

function finish() {
  dragging.value = 0
  mark(null)
  depth = new WeakMap()
  cancelOpen()
  const doc = page()
  doc?.documentElement.removeAttribute('data-track-drag')
  doc?.removeEventListener('pointermove', onPointerMove, true)
}

page()?.addEventListener('dragend', finish, true)
page()?.addEventListener('drop', finish, true)

// A small pill with the title, or how many songs, under the pointer. The
// browser takes its picture when the dragstart handler returns.
function setDragImage(dataTransfer, label) {
  const doc = page()
  if (!doc || typeof dataTransfer.setDragImage !== 'function') return
  const pill = doc.createElement('div')
  pill.className = 'track-drag-image'
  pill.textContent = label
  doc.body.append(pill)
  try {
    dataTransfer.setDragImage(pill, 14, 14)
  } catch {
    // The browser's own picture of the row, then.
  }
  setTimeout(() => pill.remove())
}

/** For a song row: what it takes to start a drag of library songs. */
export function useTrackDragSource() {
  const { t } = useI18n()
  // Mouse and trackpad only: on a touch screen a long press keeps the
  // row's menu (and the page's scrolling).
  const enabled = useMediaQuery('(pointer: fine)')

  /** Starts dragging `tracks` (library songs). False when it didn't. */
  function start(event, tracks) {
    const dataTransfer = event?.dataTransfer
    const list = (tracks || []).filter((track) => track?.file)
    if (!enabled.value || !dataTransfer || !list.length) return false
    const files = list.map((track) => track.file)
    dataTransfer.setData(TRACK_DRAG_TYPE, encodeTrackDrag(files))
    dataTransfer.effectAllowed = 'copy'
    setDragImage(dataTransfer, dragLabel(t, list))
    dragging.value = files.length
    // Not in the handler itself: changing the page while a drag starts
    // can cancel it.
    setTimeout(() => {
      const doc = page()
      if (!dragging.value || !doc) return
      doc.documentElement.setAttribute('data-track-drag', '')
      doc.addEventListener('pointermove', onPointerMove, true)
    })
    return true
  }

  return { enabled, dragging, start, end: finish }
}

/** For the playlists: what makes one take dropped songs. */
export function useTrackDropTarget() {
  const actions = usePlaylistActions()
  const likes = useLikes()
  const ui = useUi()
  const { t } = useI18n()

  /** Adds `files` to `playlist` (likes them, on Liked songs). */
  async function drop(playlist, files) {
    const kind = dropKind(playlist)
    if (kind === 'add') {
      return actions.addFiles(playlist, files, { askRepeat: false })
    }
    if (kind !== 'like') return false
    const { added, already, ok } = await likes.likeFiles(files)
    if (ok || added) {
      ui.toast(addedMessage(t, { added, already, name: playlist.title }), {
        kind: 'success',
      })
    }
    return ok
  }

  /**
   * Bound on a playlist's element (`v-bind`): whether it takes songs
   * (`data-drop`) and the listeners that take them. Any other drag
   * passes by untouched.
   */
  function target(playlist) {
    const takes = Boolean(dropKind(playlist))
    const ours = (event) => takes && carriesTracks(event.dataTransfer)
    return {
      'data-drop': takes ? 'yes' : 'no',
      onDragenter(event) {
        if (!ours(event)) return
        event.preventDefault()
        const el = event.currentTarget
        depth.set(el, (depth.get(el) || 0) + 1)
        mark(el)
      },
      onDragover(event) {
        if (!ours(event)) return
        event.preventDefault()
        event.dataTransfer.dropEffect = 'copy'
        mark(event.currentTarget)
      },
      onDragleave(event) {
        if (!ours(event)) return
        const el = event.currentTarget
        const left = (depth.get(el) || 1) - 1
        depth.set(el, left)
        if (left <= 0 && overEl === el) mark(null)
      },
      onDrop(event) {
        if (!ours(event)) return
        event.preventDefault()
        const files = decodeTrackDrag(
          event.dataTransfer.getData(TRACK_DRAG_TYPE)
        )
        finish()
        if (files.length) return drop(playlist, files)
      },
    }
  }

  return { target, drop }
}

/**
 * Bound on a way to the playlists (the Library's Playlists tab, the
 * sidebar's See all): songs held over it for a moment open it with
 * `go`, so the drag can go on to a playlist the sidebar doesn't list.
 * It takes no drop itself.
 */
export function openOnHold(go) {
  return {
    onDragenter(event) {
      const el = event.currentTarget
      if (openEl === el || !carriesTracks(event.dataTransfer)) return
      cancelOpen()
      openEl = el
      openTimer = setTimeout(() => {
        cancelOpen()
        go()
      }, OPEN_AFTER_MS)
    },
    onDragleave(event) {
      const el = event.currentTarget
      // Into an element inside it: still there.
      if (openEl !== el || el.contains?.(event.relatedTarget)) return
      cancelOpen()
    },
  }
}
