// "Which files should the ZIP hold?", asked before every ZIP download (one
// question at a time, for the whole app - see ZipFormatDialog in
// AppShell). The answer isn't remembered on purpose: MP3s are for a trip
// or a device, not a setting.
import { ref } from 'vue'

// { count, resolve } while the dialog is open.
const question = ref(null)

/**
 * Ask for `count` songs. Resolves to { format: 'original' } or
 * { format: 'mp3', bitrate }, or to null when the dialog was closed.
 */
function ask(count) {
  answer(null)
  return new Promise((resolve) => {
    question.value = { count, resolve }
  })
}

function answer(choice) {
  const open = question.value
  question.value = null
  open?.resolve(choice)
}

export function useZipDownload() {
  return { question, ask, answer }
}
