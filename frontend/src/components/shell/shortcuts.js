// Global keyboard shortcuts (ignored while typing in a field).
import { onBeforeUnmount, onMounted } from 'vue'
import { stepLevel } from '/src/lib/volume'

// One key press moves the volume slider by this many percent (not the gain).
const VOLUME_STEP = 5

export const SHORTCUTS = [
  { keys: ['Space'], label: 'shortcuts.playPause' },
  { keys: ['→', '←'], label: 'shortcuts.seek' },
  { keys: ['Shift', '→'], label: 'shortcuts.next' },
  { keys: ['Shift', '←'], label: 'shortcuts.previous' },
  { keys: ['↑', '↓'], label: 'shortcuts.volume' },
  { keys: ['M'], label: 'shortcuts.mute' },
  { keys: ['S'], label: 'shortcuts.shuffle' },
  { keys: ['R'], label: 'shortcuts.repeat' },
  { keys: ['L'], label: 'shortcuts.lyrics', needs: 'lyrics' },
  { keys: ['Q'], label: 'shortcuts.queue' },
  { keys: ['E'], label: 'shortcuts.equalizer' },
  { keys: ['Ctrl', 'K'], label: 'shortcuts.search' },
  // Handled by the playlist page itself (PlaylistView).
  { keys: ['Ctrl', 'F'], label: 'shortcuts.findInPlaylist' },
  { keys: ['G', 'L'], label: 'shortcuts.goLibrary' },
  { keys: ['G', 'D'], label: 'shortcuts.goQueue' },
  { keys: ['Esc'], label: 'shortcuts.close' },
  { keys: ['?'], label: 'shortcuts.help' },
]

/** The shortcuts worth listing: none for a panel that's turned off. */
export function visibleShortcuts({ lyrics = true } = {}) {
  return SHORTCUTS.filter((item) => item.needs !== 'lyrics' || lyrics)
}

function isTyping(event) {
  const el = event.target
  if (!el) return false
  const tag = el.tagName
  return (
    el.isContentEditable ||
    tag === 'INPUT' ||
    tag === 'TEXTAREA' ||
    tag === 'SELECT'
  )
}

/** Builds the window `keydown` handler (separate from the component
 * lifecycle so it can be tested). */
export function createShortcutHandler({
  player,
  nowPlaying,
  focusSearch,
  openHelp,
  goTo,
  closeModal = () => false,
  hasModal = () => false,
  lyricsEnabled = () => true,
}) {
  let pendingG = 0

  function onKeydown(event) {
    if (hasModal()) {
      if (event.key === 'Escape' && closeModal()) event.preventDefault()
      return
    }
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
      event.preventDefault()
      focusSearch()
      return
    }
    if (isTyping(event) || event.altKey || event.ctrlKey || event.metaKey) {
      return
    }
    const key = event.key
    if (pendingG && Date.now() - pendingG < 1200) {
      pendingG = 0
      const target = {
        l: 'Library',
        d: 'Queue',
        h: 'Home',
        m: 'Monitor',
        s: 'Settings',
      }[key.toLowerCase()]
      if (target) {
        event.preventDefault()
        goTo(target)
        return
      }
    }
    switch (key) {
      case ' ':
        if (event.target?.tagName === 'BUTTON') return
        event.preventDefault()
        player.toggle()
        break
      case 'ArrowRight':
        event.preventDefault()
        if (event.shiftKey) player.next()
        else player.seekBy(5)
        break
      case 'ArrowLeft':
        event.preventDefault()
        if (event.shiftKey) player.prev()
        else player.seekBy(-5)
        break
      case 'ArrowUp':
        if (!player.currentTrack.value) return
        event.preventDefault()
        player.setVolume(stepLevel(player.volume.value, VOLUME_STEP))
        break
      case 'ArrowDown':
        if (!player.currentTrack.value) return
        event.preventDefault()
        player.setVolume(stepLevel(player.volume.value, -VOLUME_STEP))
        break
      default:
        handleLetter(event)
    }
  }

  function handleLetter(event) {
    switch (event.key.toLowerCase()) {
      case 'm':
        player.toggleMute()
        break
      case 's':
        player.toggleShuffle()
        break
      case 'r':
        player.cycleRepeat()
        break
      case 'l':
        if (lyricsEnabled() && player.currentTrack.value) {
          nowPlaying.open('lyrics')
        }
        break
      case 'q':
        if (player.currentTrack.value) nowPlaying.open('queue')
        break
      case 'e':
        if (player.currentTrack.value) nowPlaying.open('equalizer')
        break
      case '/':
        event.preventDefault()
        focusSearch()
        break
      case '?':
        openHelp()
        break
      case 'g':
        pendingG = Date.now()
        break
      case 'escape':
        nowPlaying.close()
        break
      default:
    }
  }

  return onKeydown
}

export function useShortcuts(options) {
  const onKeydown = createShortcutHandler(options)
  onMounted(() => window.addEventListener('keydown', onKeydown))
  onBeforeUnmount(() => window.removeEventListener('keydown', onKeydown))
}
