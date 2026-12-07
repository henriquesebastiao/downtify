// The volume of every device of the account, from the Devices panel: this
// tab's own player is set directly, the others by a `volume` order
// (`POST /api/playback/command`) that the device applies and then reports
// (in its presence and its playback report). What the user picks shows at
// once; the level the device reports takes over once it matches, or
// VOLUME_HOLD_MS after the last move.
import { ref, watch } from 'vue'

import {
  VOLUME_HOLD_MS,
  clampLevel,
  createVolumeSender,
  settled,
} from '/src/lib/volume'
import { useHandoff } from '/src/model/handoff'
import { usePlayer } from '/src/model/player'
import { useSync } from '/src/model/sync'

// id -> { level, name, timer }: what the user asked and hasn't seen yet.
const edits = ref({})
let watching = false

function dropEdit(id) {
  const edit = edits.value[id]
  if (!edit) return
  clearTimeout(edit.timer)
  const { [id]: _gone, ...rest } = edits.value
  edits.value = rest
}

const sender = createVolumeSender((id, level) => {
  const name = edits.value[id]?.name || ''
  useHandoff()
    .command({ id, client: name }, 'volume', { level })
    .then((ok) => {
      if (!ok) dropEdit(id)
    })
})

/** The level a device reported, or `null` (it never said). */
function reported(id) {
  const sync = useSync()
  const known = sync.present.value.find((d) => d.id === id)
  const session = useHandoff().sessions.value.find((s) => s.id === id)
  return clampLevel(known?.volume ?? session?.volume ?? null)
}

// A reported level that is the asked one ends the optimistic state.
function reconcile() {
  for (const id of Object.keys(edits.value)) {
    if (settled(edits.value[id].level, reported(id))) dropEdit(id)
  }
}

function watchReports() {
  if (watching) return
  watching = true
  watch(
    [() => useSync().present.value, () => useHandoff().sessions.value],
    reconcile
  )
}

/**
 * The level (0 to 1) to show for a device: this tab's player, the one the
 * user just picked, else the one the device reported. `null` when unknown
 * (an app that doesn't say): no slider then.
 */
function levelOf(id, self = false) {
  watchReports()
  if (self) return clampLevel(usePlayer().volume.value)
  return clampLevel(edits.value[id]?.level) ?? reported(id)
}

/** Set a device's volume (0 to 1); `name` is what a failure toast calls it. */
function setLevel(id, name, self, value) {
  const level = clampLevel(value)
  if (level === null) return
  if (self) {
    usePlayer().setVolume(level)
    return
  }
  clearTimeout(edits.value[id]?.timer)
  const timer = setTimeout(() => dropEdit(id), VOLUME_HOLD_MS)
  edits.value = { ...edits.value, [id]: { level, name, timer } }
  sender.push(id, level)
}

/** The slider was released: send the last level now. */
function commit(id, self = false) {
  if (!self) sender.flush(id)
}

export function useDeviceVolume() {
  return { levelOf, setLevel, commit }
}
