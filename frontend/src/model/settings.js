import { ref, computed, watch } from 'vue'

import API from '/src/model/api'
import { libraryOnly } from '/src/model/musicPolicy'
import { useAuth } from '/src/model/auth'
import { recheckSoundsLike } from '/src/model/soundsLike'
import { currentLocale } from '/src/i18n'
import { needsLanguageSync, splitUiLanguage } from '/src/lib/uiLanguage'

// The slskd quality ladder of a new install. Keep it equal, key for key,
// to DEFAULT_LADDER in downtify/sources/quality_ladder.py.
export const DEFAULT_SLSKD_LADDER = Object.freeze({
  bands: Object.freeze({
    lossless: false,
    high: true,
    mid: true,
    low: true,
    poor: true,
    trash: false,
    unknown: false,
  }),
  harder_after: 'mid',
  youtube_after: 'low',
  formats: Object.freeze(['mp3', 'm4a', 'ogg', 'opus']),
  band_floors: Object.freeze({
    high: 300,
    mid: 240,
    low: 180,
    poor: 96,
    trash: 0,
  }),
  format_overrides: Object.freeze({}),
  order: 'quality',
  prefer_bitrate: false,
  search_harder: true,
  harder_timeout_seconds: 300,
  backup_timeout_seconds: 180,
})

/** A copy of the default ladder that can be edited. */
export function defaultSlskdLadder() {
  return JSON.parse(JSON.stringify(DEFAULT_SLSKD_LADDER))
}

// Settings saved before slskd existed come back without a ladder (null).
function withLadder(slskd) {
  return slskd.ladder && typeof slskd.ladder === 'object'
    ? slskd
    : { ...slskd, ladder: defaultSlskdLadder() }
}

const settings = ref({
  library_only: false,
  audio_providers: ['youtube-music'],
  deemix: {
    enabled: false,
    base_url: '',
    remote_dir: '/downloads',
    source_dir: '/deemix',
    bitrate: '3',
    download_timeout_seconds: 600,
  },
  audiomuse: { enabled: false, url: '', token: '' },
  slskd: {
    enabled: false,
    base_url: '',
    api_key: '',
    source_dir: '/slskd',
    leave_in_place: true,
    keep_file_cover: false,
    timeout_seconds: 20,
    search_retries: 5,
    search_poll_seconds: 15,
    download_attempts: 5,
    outage_pause_after: 25,
    poll_interval_seconds: 5,
    poll_max_attempts: 60,
    download_timeout_seconds: 600,
    queued_timeout_seconds: 180,
    duration_tolerance_seconds: 10,
    duration_tolerance_percent: 15,
    mix_duration_tolerance_percent: 50,
    extensions: ['mp3', 'flac'],
    strict_format_priority: false,
    extensions_whitelist: false,
    min_bitrate: 256,
    advanced: false,
    unknown_bitrate: 'auto',
    format_min_bitrate: {},
    max_bitrate: 0,
    prefer_bitrate: false,
    ladder: defaultSlskdLadder(),
  },
  external_library: {
    primary_folder: '',
    folders: [],
  },
  lyrics_providers: [''],
  download_lyrics: true,
  lyrics_synced_only: false,
  lyrics_lrc_beside: true,
  lyrics_lrc_dir: '/data/lyrics',
  format: '',
  bitrate: '320',
  cover_min_resolution: 0,
  cover_largest: false,
  output: '',
  generate_m3u: true,
  download_cover_art_playlists: true,
  download_cover_art_artist: true,
  download_cover_art_artist_banner: false,
  sync_navidrome: true,
  allow_playlist_sharing: true,
  per_user_library: false,
  user_folders: false,
  discover_navidrome_plays: false,
  navidrome: {
    enabled: false,
    url: '',
    username: '',
    password: '',
    admin_username: '',
    admin_password: '',
    public_playlist: false,
    m3u_import: false,
    scan_after_download: true,
    scan_when_idle: false,
    scan_wait_seconds: 120,
    scan_poll_seconds: 30,
    client_name: 'Downtify',
    api_version: '1.16.1',
  },
  navidrome_ratings: {
    repeat: 'off',
    skip_rated: true,
    skip_starred: false,
    grading: 'absolute',
  },
  organize_by_artist: true,
  cache_cover_art: false,
  organize_by_album: true,
  match_folder_case: true,
  max_parallel_downloads: 3,
  maintenance_download_slots: 0,
  min_free_space_gb: 5,
  memory_budget_gb: 0,
  download_delay_seconds: 0,
  max_track_duration_seconds: 600,
  external_sync_delay_seconds: 0,
  cover_resolution: 1200,
  download_cover_art: true,
  overwrite_existing_files: true,
  overwrite_keep_better: false,
  artist_watch_deezer: true,
  artist_watch_musicbrainz: true,
  artist_watch_musicbrainz_kinds: ['mixtape', 'soundtrack'],
  artist_watch_complete_albums: false,
  write_isrc: true,
  write_replaygain: false,
  acoustid_enabled: false,
  aurral_enabled: false,
  subsonic_enabled: true,
  subsonic_online_search: true,
  avoid_formats: [],
  keep_youtube_original: false,
  verify_downloaded_audio: true,
  search_albums: true,
  mini_player_enabled: true,
})

const MIN_PARALLEL_DOWNLOADS = 1
const MAX_PARALLEL_DOWNLOADS = 30

const MIN_DOWNLOAD_DELAY_SECONDS = 0
const MAX_DOWNLOAD_DELAY_SECONDS = 300

const MIN_TRACK_DURATION_SECONDS = 0
const MAX_TRACK_DURATION_SECONDS = 21600

const MIN_COVER_RESOLUTION = 300
const MAX_COVER_RESOLUTION = 3000

const settingsOptions = {
  audio_providers: [
    'youtube',
    'youtube-music',
    'soundcloud',
    'slskd',
    'deemix',
  ],
  lyrics_providers: ['lrclib', 'genius', 'musixmatch', 'azlyrics'],
  format: ['mp3', 'flac', 'ogg', 'opus', 'm4a', 'original'],
  bitrate: ['128', '192', '256', '320'],
  max_parallel_downloads_presets: [1, 2, 3, 5, 8],
  max_parallel_downloads_min: MIN_PARALLEL_DOWNLOADS,
  max_parallel_downloads_max: MAX_PARALLEL_DOWNLOADS,
  download_delay_seconds_presets: [0, 5, 15, 30, 60],
  download_delay_seconds_min: MIN_DOWNLOAD_DELAY_SECONDS,
  download_delay_seconds_max: MAX_DOWNLOAD_DELAY_SECONDS,
  max_track_duration_seconds_presets: [0, 300, 600, 900, 1800, 3600],
  max_track_duration_seconds_min: MIN_TRACK_DURATION_SECONDS,
  max_track_duration_seconds_max: MAX_TRACK_DURATION_SECONDS,
  external_sync_delay_seconds_presets: [0, 5, 15, 30, 60],
  external_sync_delay_seconds_min: MIN_DOWNLOAD_DELAY_SECONDS,
  external_sync_delay_seconds_max: MAX_DOWNLOAD_DELAY_SECONDS,
  cover_resolution_presets: [600, 1000, 1200, 1400, 2000],
  cover_min_resolution_presets: [0, 600, 1000, 1200],
  cover_resolution_min: MIN_COVER_RESOLUTION,
  cover_resolution_max: MAX_COVER_RESOLUTION,
  output: '{artists} - {title}.{output-ext}',
}

export function clampParallelDownloads(value) {
  const parsed = Number.parseInt(value, 10)
  if (Number.isNaN(parsed)) {
    return MIN_PARALLEL_DOWNLOADS
  }
  return Math.min(
    MAX_PARALLEL_DOWNLOADS,
    Math.max(MIN_PARALLEL_DOWNLOADS, parsed)
  )
}

export function clampDownloadDelaySeconds(value) {
  const parsed = Number.parseInt(value, 10)
  if (Number.isNaN(parsed)) {
    return MIN_DOWNLOAD_DELAY_SECONDS
  }
  return Math.min(
    MAX_DOWNLOAD_DELAY_SECONDS,
    Math.max(MIN_DOWNLOAD_DELAY_SECONDS, parsed)
  )
}

export const clampExternalSyncDelaySeconds = clampDownloadDelaySeconds

export function clampTrackDurationSeconds(value) {
  const parsed = Number.parseInt(value, 10)
  if (Number.isNaN(parsed)) {
    return 600
  }
  if (parsed <= 0) {
    return MIN_TRACK_DURATION_SECONDS
  }
  return Math.min(MAX_TRACK_DURATION_SECONDS, Math.max(60, parsed))
}

export function clampCoverResolution(value) {
  const parsed = Number.parseInt(value, 10)
  if (Number.isNaN(parsed)) {
    return MIN_COVER_RESOLUTION
  }
  return Math.min(MAX_COVER_RESOLUTION, Math.max(MIN_COVER_RESOLUTION, parsed))
}

// Last state the server confirmed — the settings page compares against
// it to show a "Save changes" bar only when something actually changed.
const saved = ref('')
const loaded = ref(false)

function snapshot() {
  return JSON.stringify(settings.value)
}

// The language the server has on file (`ui_language`). Deliberately not in
// `settings`: the settings page saves that whole object, and the language is
// owned by the language picker, not by the form.
const uiLanguage = ref('')

/**
 * Tell the server the language the page is shown in, when it doesn't have it
 * yet or has an old one. Runs on every page load - so someone who chose a
 * language before the server kept it needs to do nothing - and whenever the
 * language changes. A failure is not worth reporting: the next load or
 * change tries again.
 */
async function syncUiLanguage() {
  const code = currentLocale.value
  if (!needsLanguageSync(uiLanguage.value, code)) return
  try {
    const res = await API.setSettings({ ui_language: code })
    uiLanguage.value = splitUiLanguage(res.data).uiLanguage
  } catch {
    // Retried on the next page load or language change.
  }
}

// Server settings are an admin's: other users never load them (the
// Settings page only shows them General, Apps and About).
let requested = false

function loadServerSettings() {
  if (requested) return
  requested = true
  API.getSettings()
    .then((res) => {
      const { uiLanguage: known, rest } = splitUiLanguage(res.data)
      uiLanguage.value = known
      // Merge nested blocks over the defaults so a settings file saved
      // before slskd/Navidrome existed still binds every form field.
      settings.value = {
        ...settings.value,
        ...rest,
        slskd: withLadder({ ...settings.value.slskd, ...(rest.slskd || {}) }),
        deemix: { ...settings.value.deemix, ...(rest.deemix || {}) },
        audiomuse: { ...settings.value.audiomuse, ...(rest.audiomuse || {}) },
        navidrome: { ...settings.value.navidrome, ...(rest.navidrome || {}) },
        navidrome_ratings: {
          ...settings.value.navidrome_ratings,
          ...(rest.navidrome_ratings || {}),
        },
        external_library: {
          ...settings.value.external_library,
          ...(rest.external_library || {}),
          primary_folder: rest.external_library?.primary_folder || '',
          folders: Array.isArray(rest.external_library?.folders)
            ? rest.external_library.folders
            : settings.value.external_library.folders,
        },
      }
      saved.value = snapshot()
      loaded.value = true
      syncUiLanguage()
    })
    .catch(() => {
      loaded.value = true
    })
}

const auth = useAuth()
watch(
  () => [auth.loaded.value, auth.isAdmin.value],
  ([ready, admin]) => {
    if (!ready) return
    if (admin) {
      loadServerSettings()
    } else {
      // Nothing of the server's to edit: never "unsaved".
      saved.value = snapshot()
      loaded.value = true
    }
  },
  { immediate: true }
)

watch(currentLocale, () => {
  if (loaded.value && auth.isAdmin.value) syncUiLanguage()
})

const dirty = computed(() => loaded.value && snapshot() !== saved.value)
const isSaved = ref()
const saving = ref(false)
// Backend rejection reason (e.g. slskd enabled without an API key).
const saveErrorText = ref('')

function rememberExternalFolders(folders) {
  if (!Array.isArray(folders)) return
  if (!settings.value.external_library) {
    settings.value.external_library = { folders: [] }
  }
  settings.value.external_library.folders = folders
  if (!folders.includes(settings.value.external_library.primary_folder)) {
    settings.value.external_library.primary_folder = ''
  }
  if (!saved.value) return
  try {
    const parsed = JSON.parse(saved.value)
    parsed.external_library = {
      ...(parsed.external_library || {}),
      primary_folder: settings.value.external_library.primary_folder || '',
      folders,
    }
    saved.value = JSON.stringify(parsed)
  } catch {
    /* ignore a corrupt snapshot */
  }
}

function reset() {
  if (saved.value) settings.value = JSON.parse(saved.value)
}

/** Save everything; resolves true on success. */
async function saveSettings() {
  saving.value = true
  saveErrorText.value = ''
  try {
    const res = await API.setSettings(settings.value)
    const { uiLanguage: known, rest } = splitUiLanguage(res.data)
    uiLanguage.value = known
    settings.value = {
      ...settings.value,
      ...rest,
      slskd: withLadder({ ...settings.value.slskd, ...(rest.slskd || {}) }),
      deemix: { ...settings.value.deemix, ...(rest.deemix || {}) },
      audiomuse: { ...settings.value.audiomuse, ...(rest.audiomuse || {}) },
      navidrome: { ...settings.value.navidrome, ...(rest.navidrome || {}) },
      navidrome_ratings: {
        ...settings.value.navidrome_ratings,
        ...(rest.navidrome_ratings || {}),
      },
      external_library: {
        ...settings.value.external_library,
        ...(rest.external_library || {}),
        primary_folder: rest.external_library?.primary_folder || '',
        folders: Array.isArray(rest.external_library?.folders)
          ? rest.external_library.folders
          : settings.value.external_library.folders,
      },
    }
    saved.value = snapshot()
    libraryOnly.value = rest.library_only === true
    recheckSoundsLike()
    isSaved.value = true
    return true
  } catch (error) {
    const detail = error?.response?.data?.detail
    saveErrorText.value =
      typeof detail === 'string' && detail.trim() ? detail : ''
    isSaved.value = false
    return false
  } finally {
    saving.value = false
    setTimeout(() => {
      isSaved.value = null
    }, 3000)
  }
}

/**
 * Save only the Deezer ratings options (the Maintenance page edits them
 * on their own). The settings page keeps its other unsaved edits: the
 * confirmed copy changes for these options only.
 */
async function saveRatingsOptions() {
  const res = await API.setSettings({
    navidrome_ratings: settings.value.navidrome_ratings,
  })
  const confirmed = {
    ...settings.value.navidrome_ratings,
    ...(res.data?.navidrome_ratings || {}),
  }
  settings.value.navidrome_ratings = confirmed
  try {
    const last = JSON.parse(saved.value || '{}')
    last.navidrome_ratings = { ...(last.navidrome_ratings || {}), ...confirmed }
    saved.value = JSON.stringify(last)
  } catch {
    saved.value = snapshot()
  }
}

export function useSettingsManager() {
  return {
    saveSettings,
    saveRatingsOptions,
    reset,
    rememberExternalFolders,
    settings,
    settingsOptions,
    isSaved,
    saving,
    dirty,
    loaded,
    saveErrorText,
  }
}
