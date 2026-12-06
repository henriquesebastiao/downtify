// What a saved music video's ⋯ menu offers: its song, and where it lives.
import { useRouter } from 'vue-router'
import { normalizeTrack } from '/src/lib/library'
import { useTrackActions } from '/src/model/trackActions'
import { useI18n } from '/src/i18n'

export function useVideoSongMenu() {
  const router = useRouter()
  const actions = useTrackActions()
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
    ]
  }

  return { items }
}
