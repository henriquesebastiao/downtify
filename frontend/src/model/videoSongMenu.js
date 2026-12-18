// What a saved music video's ⋯ menu offers: its song, where it lives, and
// choosing another video for it.
import { useRouter } from 'vue-router'
import { normalizeTrack } from '/src/lib/library'
import { useTrackActions } from '/src/model/trackActions'
import { useChooseMusicVideo } from '/src/model/chooseMusicVideo'
import { libraryOnly } from '/src/model/musicPolicy'
import { useI18n } from '/src/i18n'

export function useVideoSongMenu() {
  const router = useRouter()
  const actions = useTrackActions()
  const chooseVideo = useChooseMusicVideo()
  const { t } = useI18n()

  function items(video, { onLeave = () => {} } = {}) {
    const song = video?.song || { file: video?.file }
    const track = normalizeTrack(song)
    const artist = track.albumArtist || track.artist
    return [
      {
        label: t('videos.listen'),
        icon: 'music',
        action: () => {
          onLeave()
          actions.play([track], 0)
        },
      },
      {
        label: t('videos.goToAlbum'),
        icon: 'disc',
        hidden: !track.album,
        action: () => {
          onLeave()
          router.push({
            name: 'Album',
            query: { artist, title: track.album },
          })
        },
      },
      {
        label: t('videos.goToArtist'),
        icon: 'user',
        hidden: !artist,
        action: () => {
          onLeave()
          router.push({ name: 'Artist', query: { name: artist } })
        },
      },
      {
        // The wrong video: pick the right one. The full-screen player
        // closes first (it sits above dialogs, and the dialog plays too).
        label: t('chooseVideo.menuAnother'),
        icon: 'film',
        // Library-only mode keeps YouTube out of reach.
        hidden: !track.file || libraryOnly.value,
        action: () => {
          onLeave()
          chooseVideo.open(track)
        },
      },
    ]
  }

  return { items }
}
