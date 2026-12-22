// Music videos in Now playing (issue #680): the video plays muted next to
// the song, which keeps the sound (equalizer, normalization, lyrics
// timing all follow the audio). These rules keep the picture in step.
import { formatDuration } from './format'

/** How far (s) the picture may drift from the song before it jumps. */
export const DRIFT_LIMIT = 0.35

/**
 * What to do to the <video> so it shows the moment the song is at:
 * `{ seek, play, pause }` — `seek` a time or null. Past the video's end
 * (a song longer than its video) it holds the last frame.
 */
export function videoSyncAction({
  audioTime = 0,
  videoTime = 0,
  duration = 0,
  playing = false,
  videoPaused = true,
}) {
  const end = Number(duration) || 0
  const target = Math.max(0, Number(audioTime) || 0)
  if (end && target >= end) {
    return { seek: null, play: false, pause: !videoPaused }
  }
  const drift = Math.abs(target - (Number(videoTime) || 0))
  return {
    seek: drift > DRIFT_LIMIT ? target : null,
    play: playing && videoPaused,
    pause: !playing && !videoPaused,
  }
}

/**
 * Where to put a video whose picture has black bars burnt in, so the
 * picture alone covers a `boxWidth` x `boxHeight` area (like
 * `object-fit: cover`, but on the picture instead of the whole frame):
 * `{left, top, width, height}` in px, or null to just cover the box
 * (no bars, or nothing measured yet).
 */
export function coverPicture(crop, boxWidth, boxHeight) {
  if (!crop || !(boxWidth > 0) || !(boxHeight > 0)) return null
  const {
    width,
    height,
    x,
    y,
    video_width: frameW,
    video_height: frameH,
  } = crop
  if (!(width > 0 && height > 0 && frameW > 0 && frameH > 0)) return null
  const scale = Math.max(boxWidth / width, boxHeight / height)
  return {
    left: boxWidth / 2 - (x + width / 2) * scale,
    top: boxHeight / 2 - (y + height / 2) * scale,
    width: frameW * scale,
    height: frameH * scale,
  }
}

// ── Music videos on the search page ─────────────────────────────────────

/**
 * What saving the search result `video` does (`video.library` is the
 * library song it belongs to, or null):
 * - 'saved': it already is that song's video;
 * - 'save': the song has no video yet, this one is saved next to it;
 * - 'replace': the song has another video, an admin may swap it;
 * - 'taken': the song has another video, only an admin can swap it;
 * - 'song': the song isn't in the library — download it with the video;
 * - 'queued': that download was asked for (`video.song_queued`).
 */
export function videoSaveAction(video, isAdmin = false) {
  const song = video?.library
  if (!song?.file) return video?.song_queued ? 'queued' : 'song'
  if (song.saved) return 'saved'
  if (!song.has_video) return 'save'
  return isAdmin ? 'replace' : 'taken'
}

// What a choice in "Choose music video" is, as badges: the song's video
// now, official, live or lyric, and a warning when the server says it may
// not be the song's video (GET /api/music-video/choices' `reason`).
const KIND_BADGES = {
  live: { key: 'videos.live', tone: 'accent' },
  lyric: { key: 'upgrade.videoLyric', tone: 'neutral' },
}
const REASON_BADGES = {
  about: 'upgrade.videoFlaggedOther',
  audio: 'upgrade.videoFlaggedAudio',
  version: 'chooseVideo.otherVersion',
  length: 'chooseVideo.otherLength',
}

/**
 * The badges of `choice` offered for a song `songSeconds` long:
 * `[{ key, params, tone }]` for `t(key, params)`.
 */
export function choiceBadges(choice, songSeconds = 0) {
  const badges = []
  if (choice?.saved) {
    badges.push({ key: 'search.videoSaved', params: {}, tone: 'accent' })
  }
  if (choice?.official) {
    badges.push({ key: 'chooseVideo.official', params: {}, tone: 'ytm' })
  }
  const kind = KIND_BADGES[choice?.kind]
  if (kind) badges.push({ ...kind, params: {} })
  const reason = REASON_BADGES[choice?.reason]
  if (reason) {
    badges.push({
      key: reason,
      params:
        choice.reason === 'length'
          ? {
              video: formatDuration(Number(choice.duration_seconds) || 0),
              song: formatDuration(Number(songSeconds) || 0),
            }
          : {},
      tone: 'warn',
    })
  }
  return badges
}
