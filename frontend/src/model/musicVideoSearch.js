// Music videos found by a search (issue #680): saving one next to its
// library song, or downloading the song with it. Which videos are being
// saved is shared, so the card and its preview agree.
import { ref } from 'vue'
import API from '/src/model/api'
import { forgetMusicVideos } from '/src/model/musicVideo'
import { useVideoLibrary } from '/src/model/videoLibrary'
import { useDownloadManager } from '/src/model/download'
import { useUi } from '/src/model/ui'
import { useI18n } from '/src/i18n'
import { videoSaveAction } from '/src/lib/musicVideo'

const busy = ref(new Set())

function setBusy(videoId, on) {
  const next = new Set(busy.value)
  if (on) next.add(videoId)
  else next.delete(videoId)
  busy.value = next
}

export function useMusicVideoSearch() {
  const { t } = useI18n()
  const ui = useUi()
  const dm = useDownloadManager()

  function isBusy(video) {
    return busy.value.has(video?.video_id)
  }

  function failed(err, fallback) {
    ui.toast(err?.response?.data?.detail || fallback, { kind: 'error' })
  }

  async function saveNextToSong(video) {
    const song = video.library
    const { data } = await API.downloadMusicVideo(video.video_id, song.file)
    video.library = { ...song, has_video: true, saved: true }
    forgetMusicVideos(data?.file || song.file)
    useVideoLibrary().invalidate()
    ui.toast(t('toast.musicVideoSaved', { title: song.title }), {
      kind: 'success',
    })
  }

  async function downloadWithSong(video) {
    let row
    try {
      row = (await API.musicVideoSong(video)).data
    } catch (err) {
      if (err?.response?.status === 404) {
        ui.toast(t('toast.musicVideoNoSong'), { kind: 'error' })
        return
      }
      throw err
    }
    ui.toast(
      t('toast.musicVideoSongQueued', {
        title: row.name || video.song_title,
      }),
      { kind: 'success' }
    )
    // The song goes through the download queue like any other; the
    // server saves the video once the song is in (`music_video_id`).
    video.song_queued = true
    useVideoLibrary().invalidate()
    dm.queue(row)
  }

  /** Save `video` the way videoSaveAction says; `isAdmin` decides a swap. */
  async function save(video, isAdmin = false) {
    const action = videoSaveAction(video, isAdmin)
    if (!['save', 'replace', 'song'].includes(action) || isBusy(video)) {
      return
    }
    setBusy(video.video_id, true)
    try {
      if (action === 'song') await downloadWithSong(video)
      else await saveNextToSong(video)
    } catch (err) {
      failed(err, t('toast.actionFailed'))
    } finally {
      setBusy(video.video_id, false)
    }
  }

  return { save, isBusy }
}
