// Soulseek users who wrote after Downtify asked them for a file
// (GET/POST /api/slskd/messages, admins). Some let nobody download
// before a person answered, so the reply is always typed by hand: the
// box starts empty and nothing here fills it in.
import { computed, ref } from 'vue'
import API from '/src/model/api'

export function createSlskdMessages(api) {
  const people = ref([])
  /** What is typed per user, kept over reloads and failed sends. */
  const drafts = ref({})
  const sending = ref({})
  const failed = ref({})

  const waiting = computed(() => people.value.filter((p) => p.waiting))
  const answered = computed(() => people.value.filter((p) => !p.waiting))

  async function load() {
    try {
      people.value = (await api.getSlskdMessages()).data.people
    } catch {
      // The list stays as it is; the next load tries again.
    }
  }

  function canSend(username) {
    return !!drafts.value[username]?.trim() && !sending.value[username]
  }

  /** The server's answer, or `null` when nothing was sent. */
  async function send(username) {
    if (!canSend(username)) return null
    sending.value[username] = true
    failed.value[username] = false
    try {
      const text = drafts.value[username].trim()
      const { data } = await api.replySlskdMessage(username, text)
      drafts.value[username] = ''
      await load()
      return data
    } catch {
      failed.value[username] = true
      return null
    } finally {
      sending.value[username] = false
    }
  }

  return {
    people,
    drafts,
    sending,
    failed,
    waiting,
    answered,
    load,
    canSend,
    send,
  }
}

export const slskdMessages = createSlskdMessages(API)

/** "Light (Tom Jung), Dark", newest first. */
export function songNames(songs, most = 3) {
  return [...(songs || [])]
    .reverse()
    .slice(0, most)
    .map((song) =>
      song.artists?.length
        ? `${song.name} (${song.artists.join(', ')})`
        : song.name
    )
    .join(', ')
}
