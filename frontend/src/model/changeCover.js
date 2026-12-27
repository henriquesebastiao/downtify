// What the "Change cover" dialog is open for (one at a time, for the whole
// app - see ChangeCoverDialog in AppShell): a library song or an album.
import { ref } from 'vue'

import API from '/src/model/api'
import { useLibrary } from '/src/model/library'
import { coverTargetForAlbum, coverTargetForTrack } from '/src/lib/changeCover'

const target = ref(null)

function openTrack(track) {
  if (track?.file) target.value = coverTargetForTrack(track)
}

function openAlbum(album) {
  if (album?.tracks?.length) target.value = coverTargetForAlbum(album)
}

function close() {
  target.value = null
}

/**
 * Give the target's songs *image* (an `https://` address or a `data:`
 * URL) as their cover and show it everywhere; resolves the server's
 * `{changed, failed}`.
 */
async function save(image) {
  const library = useLibrary()
  const { data } = await API.changeCover(target.value.files, image)
  if (data.changed.length) {
    library.coversChanged(data.changed)
    await library.load({ force: true })
  }
  return data
}

export function useChangeCover() {
  return { target, openTrack, openAlbum, close, save }
}
