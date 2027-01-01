import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createSSRApp, h } from 'vue'
import { renderToString } from 'vue/server-renderer'

const api = vi.hoisted(() => ({
  getSlskdMessages: vi.fn(),
  replySlskdMessage: vi.fn(),
}))
vi.mock('/src/model/api', () => ({ default: api }))
vi.mock('vue-router', () => ({ useRoute: () => ({ hash: '' }) }))

import SlskdMessages from '../components/queue/SlskdMessages.vue'
import { createSlskdMessages, slskdMessages } from '../lib/slskdMessages'
import queueView from '../views/QueueView.vue?raw'

const person = (username, waiting, text = 'type "seed"') => ({
  username,
  waiting,
  messages: [{ at: '2027-01-01T01:08:00+00:00', mine: false, text }],
  songs: [{ name: 'Light', artists: ['Tom Jung'] }],
})
const answer = (...people) => ({ data: { people } })
const page = () =>
  renderToString(createSSRApp({ render: () => h(SlskdMessages) }))

beforeEach(() => {
  vi.resetAllMocks()
  slskdMessages.people.value = []
  slskdMessages.drafts.value = {}
})

describe('Soulseek messages', () => {
  it('splits who waits from who was answered', async () => {
    const chats = createSlskdMessages(api)
    api.getSlskdMessages.mockResolvedValue(
      answer(person('a', true), person('b', false))
    )
    await chats.load()
    expect(chats.waiting.value.map((p) => p.username)).toEqual(['a'])
    expect(chats.answered.value.map((p) => p.username)).toEqual(['b'])
  })

  it('keeps a half-typed reply and the list when a reload comes or fails', async () => {
    const chats = createSlskdMessages(api)
    api.getSlskdMessages.mockResolvedValueOnce(answer(person('a', true)))
    await chats.load()
    chats.drafts.value.a = 'se'
    api.getSlskdMessages.mockResolvedValueOnce(answer(person('a', true)))
    await chats.load()
    api.getSlskdMessages.mockRejectedValueOnce(new Error('down'))
    await chats.load()
    expect(chats.drafts.value.a).toBe('se')
    expect(chats.people.value).toHaveLength(1)
  })

  it('never sends a blank reply, and sends one only once', async () => {
    const chats = createSlskdMessages(api)
    chats.drafts.value.a = '  '
    expect(chats.canSend('a')).toBe(false)
    expect(chats.canSend('never-typed')).toBe(false)
    expect(await chats.send('a')).toBe(null)
    expect(api.replySlskdMessage).not.toHaveBeenCalled()

    chats.drafts.value.a = 'seed'
    api.getSlskdMessages.mockResolvedValue(answer(person('a', false)))
    api.replySlskdMessage.mockResolvedValue({
      data: { sent: true, retried: 2 },
    })
    const [first, second] = await Promise.all([
      chats.send('a'),
      chats.send('a'),
    ])
    expect(first).toEqual({ sent: true, retried: 2 })
    expect(second).toBe(null)
    expect(api.replySlskdMessage.mock.calls).toEqual([['a', 'seed']])
    expect(chats.drafts.value.a).toBe('')
    expect(chats.answered.value).toHaveLength(1)
  })

  it('keeps the text and says so when slskd did not send it', async () => {
    const chats = createSlskdMessages(api)
    chats.drafts.value.a = 'seed'
    api.replySlskdMessage.mockRejectedValue(new Error('502'))
    expect(await chats.send('a')).toBe(null)
    expect(chats.drafts.value.a).toBe('seed')
    expect(chats.failed.value.a).toBe(true)
    expect(chats.canSend('a')).toBe(true)
  })
})

describe('the Messages panel', () => {
  it('shows nothing while nobody wrote', async () => {
    expect(await page()).not.toContain('id="slskd-messages"')
  })

  it('shows a message as plain text beside an empty box', async () => {
    slskdMessages.people.value = [
      person('Bad<b>Daddy', true, '<img src=x onerror=alert(1)> tobby'),
    ]
    const html = await page()
    expect(html).toContain('id="slskd-messages"')
    expect(html).toContain('&lt;img src=x onerror=alert(1)&gt; tobby')
    expect(html).not.toContain('<img')
    expect(html).toContain('Light (Tom Jung)')
    const input = html.match(/<input[^>]*>/)[0]
    // The word is never filled in or suggested.
    expect(input).not.toContain('tobby')
    expect(input).toContain('value=""')
  })

  it('folds away who was answered and wrote nothing since', async () => {
    const mine = { at: '2027-01-01T01:09:00+00:00', mine: true, text: 'seed' }
    const answered = person('b', false)
    answered.messages.push(mine)
    slskdMessages.people.value = [answered]
    const html = await page()
    expect(html).toContain('id="slskd-messages"')
    expect(html).not.toContain('<input')
  })

  it('shows what somebody wrote after the reply, with a box', async () => {
    const b = person('b', false)
    b.messages.push(
      { at: '2027-01-01T01:09:00+00:00', mine: true, text: 'Seed' },
      { at: '2027-01-01T01:10:00+00:00', mine: false, text: 'Wrong word' }
    )
    slskdMessages.people.value = [b]
    const html = await page()
    expect(html).toContain('Wrong word')
    expect(html).toContain('<input')
  })

  it('is on the Queue page for admins only', () => {
    expect(queueView).toMatch(/<SlskdMessages\s+v-if="auth\.isAdmin\.value"/)
  })
})
