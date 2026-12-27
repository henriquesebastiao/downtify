// What the ZIP download can hand out: the files as they are, or MP3s
// for a player that can't read the library's formats.

/** MP3 bitrates (kbps) the server converts to, best first. */
export const MP3_BITRATES = [320, 256, 192, 128]

export const ORIGINAL = { format: 'original' }

export function mp3(bitrate) {
  return { format: 'mp3', bitrate }
}

/**
 * Whether there is anything to choose for `files` (library paths): MP3s go
 * into the ZIP as they are either way, so a selection of nothing else
 * would be the same download whatever the answer.
 */
export function hasFormatChoice(files) {
  return files.some((file) => !/\.mp3$/i.test(String(file || '')))
}
