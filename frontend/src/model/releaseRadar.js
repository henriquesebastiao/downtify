// The Release Radar: a playlist of the newest songs of the artists the
// user watches, which the server keeps up to date
// (downtify/services/release_radar.py). Each account switches it on for
// itself, in Settings > General; its menu switches it off.
import { ref } from 'vue'
import { useRouter } from 'vue-router'

import API from '/src/model/api'
import { useI18n } from '/src/i18n'
import { useAccount } from '/src/model/account'
import { useLibrary } from '/src/model/library'
import { useUi } from '/src/model/ui'

const busy = ref(false)

export function useReleaseRadar() {
  const { t } = useI18n()
  const router = useRouter()
  const ui = useUi()
  const library = useLibrary()
  const { releaseRadar: enabled } = useAccount()

  /** Whether the server took it. Not among the preferences every change
   * saves (model/account.js): another open tab would switch it back. */
  async function set(on) {
    if (busy.value) return false
    busy.value = true
    enabled.value = on
    try {
      await API.setPreferences({ release_radar: on })
      await library.refreshPlaylists()
    } catch (err) {
      enabled.value = !on
      ui.toast(err?.response?.data?.detail || t('toast.actionFailed'), {
        kind: 'error',
      })
      return false
    } finally {
      busy.value = false
    }
    announce(on)
    return true
  }

  function announce(on) {
    if (!on) {
      ui.toast(t('releaseRadar.turnedOff'), { kind: 'success' })
      return
    }
    const playlist = library.playlists.value.find((item) => item.radar)
    if (!playlist) {
      // On, but no artist had anything new: say so, or it looks broken.
      ui.toast(t('releaseRadar.empty'), { kind: 'info' })
      return
    }
    ui.toast(t('releaseRadar.ready'), {
      kind: 'success',
      action: {
        label: t('likes.open'),
        run: () =>
          router.push({ name: 'Playlist', query: { name: playlist.name } }),
      },
    })
  }

  /** From the playlist's own menu: asks first. */
  async function turnOff() {
    const ok = await ui.confirm({
      title: t('releaseRadar.turnOffTitle'),
      body: t('releaseRadar.turnOffBody'),
      confirmLabel: t('releaseRadar.turnOff'),
    })
    return ok ? set(false) : false
  }

  return { enabled, busy, set, turnOff }
}
