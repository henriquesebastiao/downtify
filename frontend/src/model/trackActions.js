// Play / queue / delete actions shared by every track list and page.
import { useRouter } from 'vue-router'

import { usePlayer } from '/src/model/player'
import { useLibrary } from '/src/model/library'
import { useHistory } from '/src/model/history'
import { useUi } from '/src/model/ui'
import { useAuth } from '/src/model/auth'
import { useReplaceAudio } from '/src/model/replaceAudio'
import { useBuyLinks } from '/src/model/buyLinks'
import { useTrackOrigin } from '/src/model/trackOrigin'
import { useSongDetails } from '/src/model/songDetails'
import { useZipDownload } from '/src/model/zipDownload'
import { buyTargetForTrack } from '/src/lib/buyLinks'
import { useVisibility } from '/src/model/visibility'
import { canReplace } from '/src/lib/replaceAudio'
import { groupingArtistName } from '/src/lib/library'
import { saveName } from '/src/lib/paths'
import { ORIGINAL, hasFormatChoice } from '/src/lib/zipFormat'
import { useI18n } from '/src/i18n'
import API from '/src/model/api'
import { previewLines, trashError, useTrashCapability } from '/src/lib/trash'

export function useTrackActions() {
  const trashCapability = useTrashCapability()
  const player = usePlayer()
  const library = useLibrary()
  const history = useHistory()
  const ui = useUi()
  const auth = useAuth()
  const replaceAudio = useReplaceAudio()
  const buyLinks = useBuyLinks()
  const trackOrigin = useTrackOrigin()
  const songDetails = useSongDetails()
  const zipDownload = useZipDownload()
  const visibility = useVisibility()
  const router = useRouter()
  const { t } = useI18n()

  /**
   * Play `tracks` from `index`. `context`: { type, title, subtitle,
   * route, cover } — remembered for "Jump back in".
   */
  function play(tracks, index = 0, context = null, { shuffled = false } = {}) {
    if (!tracks.length) return
    if (shuffled) {
      player.playList(tracks, { context, shuffled: true })
    } else {
      player.setPlaylist(tracks, { startIndex: index, context })
    }
    if (context && context.type !== 'library') history.remember(context)
  }

  function playNext(tracks) {
    player.playNext(tracks)
    ui.toast(t('toast.playingNext', { count: tracks.length }), {
      kind: 'success',
    })
  }

  function enqueue(tracks) {
    player.enqueue(tracks)
    ui.toast(t('toast.addedToQueue', { count: tracks.length }), {
      kind: 'success',
    })
  }

  function saveToDevice(track) {
    const a = document.createElement('a')
    a.href = track.url
    a.download = saveName(track.file)
    document.body.appendChild(a)
    a.click()
    a.remove()
  }

  /**
   * Ask whether the ZIP should hold the files as they are or MP3s, then
   * start it. `busy`: a ref that is true while the server prepares it.
   */
  async function downloadZip(tracks, busy = null) {
    const files = tracks.map((track) => track.file)
    const choice = hasFormatChoice(files)
      ? await zipDownload.ask(tracks.length)
      : ORIGINAL
    if (!choice) return
    if (busy) busy.value = true
    try {
      await library.downloadZip(files, choice)
      ui.toast(t('toast.zipStarted', { count: tracks.length }), {
        kind: 'success',
      })
    } catch (err) {
      ui.toast(err?.response?.data?.detail || t('toast.zipFailed'), {
        kind: 'error',
      })
    } finally {
      if (busy) busy.value = false
    }
  }

  /** Confirm, delete for good and report; resolves the deleted files. */
  async function legacyRemove(tracks) {
    if (!tracks.length) return []
    const ok = await ui.confirm({
      title:
        tracks.length === 1
          ? t('confirm.deleteTrackTitle', { title: tracks[0].title })
          : t('confirm.deleteTracksTitle', { count: tracks.length }),
      body: t('confirm.deleteTracksBody'),
      confirmLabel: t('common.delete'),
      danger: true,
    })
    if (!ok) return []
    try {
      const { deleted, released, failed } = await library.deleteFiles(
        tracks.map((track) => track.file)
      )
      if (failed) {
        ui.toast(t('toast.deletePartial', { count: failed }), { kind: 'error' })
      } else if (deleted.length) {
        ui.toast(t('toast.deleted', { count: deleted.length }), {
          kind: 'success',
        })
      }
      // Others downloaded these too: they stay in the shared library.
      if (released.length) {
        ui.toast(t('toast.releasedShared', { count: released.length }))
      }
      return deleted
    } catch {
      ui.toast(t('toast.deleteFailed'), { kind: 'error' })
      return []
    }
  }

  /** Confirm, delete and report; resolves the files that left the
   * library. With the music trash on, they go there instead (admins
   * only), after the server has checked exactly what will move. */
  async function remove(tracks) {
    await trashCapability.refresh()
    if (!trashCapability.enabled.value) return legacyRemove(tracks)
    if (!tracks.length) return []
    if (!auth.isAdmin.value) {
      ui.toast(t('trash.errors.admin_required'), { kind: 'error' })
      return []
    }
    let preview
    try {
      ui.toast(t('trash.preparing'))
      preview = (await API.trashPreview(tracks.map((track) => track.file))).data
    } catch (error) {
      ui.toast(trashError(error, t), { kind: 'error' })
      return []
    }
    const { lines, more } = previewLines(preview.items)
    const ok = await ui.confirm({
      title: t('trash.confirmTitle', { count: preview.items.length }),
      body: [
        t('trash.confirmBody', { days: trashCapability.retentionDays.value }),
        '',
        ...lines,
        ...(more ? [t('trash.confirmMore', { count: more })] : []),
      ].join('\n'),
      confirmLabel: t('trash.move'),
      danger: true,
    })
    if (!ok) return []
    try {
      await API.trashConfirm(preview.confirmation)
      await library.load({ force: true })
      ui.toast(t('trash.pending', { count: preview.items.length }), {
        kind: 'success',
      })
      return preview.items.map((item) => item.file)
    } catch (error) {
      ui.toast(trashError(error, t), { kind: 'error' })
      return []
    }
  }

  /** Context-menu items for one track inside `list`. */
  function menuFor(
    track,
    { list = [track], index = 0, context = null, hide = [] } = {}
  ) {
    return [
      {
        label: t('actions.play'),
        icon: 'play',
        action: () => play(list, index, context),
      },
      {
        label: t('actions.playNext'),
        icon: 'play-next',
        action: () => playNext([track]),
      },
      {
        label: t('actions.addToQueue'),
        icon: 'queue',
        action: () => enqueue([track]),
      },
      { divider: true },
      {
        label: t('actions.goToAlbum'),
        icon: 'disc',
        hidden: !track.album || hide.includes('album'),
        action: () =>
          router.push({
            name: 'Album',
            query: { artist: track.albumArtist, title: track.album },
          }),
      },
      {
        label: t('actions.goToArtist'),
        icon: 'user',
        hidden: !groupingArtistName(track) || hide.includes('artist'),
        action: () =>
          router.push({
            name: 'Artist',
            query: { name: groupingArtistName(track) },
          }),
      },
      {
        label: t('similar.findSimilar'),
        icon: 'wand',
        hidden: !track.artist || !track.title,
        action: () =>
          router.push({
            name: 'Similar',
            query: { artist: track.artist, track: track.title },
          }),
      },
      {
        // Where to buy it, to support the artist.
        label: t('buy.menu'),
        icon: 'tag',
        hidden: !track.artist,
        action: () => buyLinks.open(buyTargetForTrack(track)),
      },
      {
        // Which Playlist Monitor watch brought it in, and which hold it.
        label: t('origin.menu'),
        icon: 'radar',
        action: () => trackOrigin.open(track),
      },
      {
        // Admins: everything saved about the file, and its Navidrome match.
        label: t('songDetails.menu'),
        icon: 'info',
        hidden: !auth.isAdmin.value,
        action: () => songDetails.open(track),
      },
      {
        label: t('library.saveToDevice'),
        icon: 'download',
        action: () => saveToDevice(track),
      },
      {
        // Wrong song or version: pick the right one by hand (admins).
        label: t('replace.menu'),
        icon: 'retry',
        hidden: !auth.isAdmin.value || !canReplace(track),
        action: () => replaceAudio.open(track),
      },
      // Admins: take the song out of (or back into) what users see.
      ...visibility.trackMenu(track),
      { divider: true },
      {
        label: trashCapability.enabled.value
          ? t('trash.move')
          : t('actions.delete'),
        icon: 'trash',
        danger: true,
        hidden: trashCapability.enabled.value && !auth.isAdmin.value,
        action: () => remove([track]),
      },
    ]
  }

  return { play, playNext, enqueue, saveToDevice, downloadZip, remove, menuFor }
}
