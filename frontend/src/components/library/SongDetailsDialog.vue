<template>
  <UiModal
    :open="Boolean(target)"
    :title="t('songDetails.title')"
    :description="t('songDetails.body')"
    width="sm:max-w-2xl"
    @close="close"
  >
    <div v-if="target" class="flex flex-col gap-5">
      <p class="truncate text-sm font-semibold" :title="target.file">
        {{ heading }}
      </p>

      <div v-if="loading" class="flex flex-col gap-2" aria-busy="true">
        <UiSkeleton v-for="n in 3" :key="n" class="h-[72px] !rounded-[12px]" />
      </div>
      <div
        v-else-if="error"
        class="flex items-center justify-between gap-3"
        role="alert"
      >
        <p class="text-[13px] text-danger">{{ t('songDetails.failed') }}</p>
        <UiButton variant="ghost" size="sm" icon="refresh" @click="fetch">
          {{ t('common.retry') }}
        </UiButton>
      </div>

      <div v-else-if="details" class="flex animate-reveal flex-col gap-5">
        <section class="flex flex-col gap-2">
          <h3 :class="headingClass">{{ t('songDetails.fileTitle') }}</h3>
          <dl :class="boxClass">
            <div :class="rowClass">
              <dt :class="labelClass">{{ t('songDetails.stored') }}</dt>
              <dd class="min-w-0 font-mono text-[12px] break-all">
                {{ details.file.stored }}
              </dd>
            </div>
            <div :class="rowClass">
              <dt :class="labelClass">{{ t('songDetails.onDisk') }}</dt>
              <dd class="min-w-0">
                <span
                  v-if="details.file.path"
                  class="font-mono text-[12px] break-all"
                  >{{ details.file.path }}</span
                >
                <UiBadge
                  v-if="!details.file.exists"
                  tone="danger"
                  :class="details.file.path ? 'ml-2' : ''"
                  >{{ t('songDetails.missing') }}</UiBadge
                >
              </dd>
            </div>
            <div v-if="details.file.exists" :class="rowClass">
              <dt :class="labelClass">{{ t('songDetails.size') }}</dt>
              <dd>
                {{ formatBytes(details.file.size)
                }}<template v-if="format"> · {{ format }}</template>
              </dd>
            </div>
            <div v-if="details.file.modified" :class="rowClass">
              <dt :class="labelClass">{{ t('songDetails.modified') }}</dt>
              <dd :title="fullDate(details.file.modified)">
                {{ when(details.file.modified) }}
              </dd>
            </div>
          </dl>
        </section>

        <section v-if="hasTags" class="flex flex-col gap-2">
          <h3 :class="headingClass">{{ t('songDetails.tagsTitle') }}</h3>
          <dl :class="boxClass">
            <div v-for="row in tagRows" :key="row.key" :class="rowClass">
              <dt :class="labelClass">{{ t(`songDetails.tag.${row.key}`) }}</dt>
              <dd class="min-w-0 break-words">{{ row.value }}</dd>
            </div>
          </dl>
        </section>

        <section class="flex flex-col gap-2">
          <h3 :class="headingClass">{{ t('songDetails.savedTitle') }}</h3>
          <dl :class="boxClass">
            <div :class="rowClass">
              <dt :class="labelClass">{{ t('songDetails.spotify') }}</dt>
              <dd class="min-w-0">
                <a
                  v-if="spotifyUrl"
                  :href="spotifyUrl"
                  target="_blank"
                  rel="noopener"
                  class="font-mono text-[12px] hover:underline"
                  >{{ details.ids.spotify }}</a
                >
                <span v-else class="text-muted">{{
                  t('songDetails.none')
                }}</span>
              </dd>
            </div>
            <div :class="rowClass">
              <dt :class="labelClass">{{ t('songDetails.provider') }}</dt>
              <dd>
                <template v-if="details.provider">{{
                  providerName(details.provider)
                }}</template>
                <span v-else class="text-muted">{{
                  t('songDetails.unknown')
                }}</span>
              </dd>
            </div>
            <div :class="rowClass">
              <dt :class="labelClass">{{ t('songDetails.watches') }}</dt>
              <dd v-if="details.watches">
                {{ t('songDetails.watchCount', { count: details.watches }) }}
              </dd>
              <dd v-else class="text-muted">{{ t('songDetails.none') }}</dd>
            </div>
            <div v-if="details.ids.content_key" :class="rowClass">
              <dt :class="labelClass">{{ t('songDetails.contentKey') }}</dt>
              <dd class="min-w-0 font-mono text-[12px] break-all text-muted">
                {{ details.ids.content_key }}
              </dd>
            </div>
          </dl>
        </section>

        <section class="flex flex-col gap-2">
          <h3 :class="headingClass">{{ t('songDetails.navidromeTitle') }}</h3>
          <div :class="boxClass">
            <p v-if="!details.navidrome.enabled" class="text-muted">
              {{ t('songDetails.navidromeOff') }}
            </p>
            <template v-else>
              <p v-if="details.navidrome.saved_id">
                {{ t('songDetails.savedId') }}
                <span class="font-mono text-[12px]">{{
                  details.navidrome.saved_id
                }}</span>
                <span class="text-muted">
                  · {{ t(savedByKey(details.navidrome.saved_by)) }}</span
                >
              </p>
              <p v-else class="text-muted">{{ t('songDetails.noSavedId') }}</p>

              <div class="mt-3 flex flex-wrap items-center gap-3">
                <UiButton
                  size="sm"
                  variant="secondary"
                  icon="server"
                  :loading="checking"
                  @click="checkNavidrome"
                >
                  {{ t('songDetails.check') }}
                </UiButton>
                <p v-if="checkError" class="text-[13px] text-danger">
                  {{ checkError }}
                </p>
              </div>

              <div v-if="check" class="mt-4 flex flex-col gap-3">
                <p
                  v-if="check.saved"
                  class="text-[13px]"
                  :class="check.saved.found ? '' : 'text-warn'"
                >
                  {{
                    check.saved.found
                      ? t('songDetails.savedFound', {
                          title: check.saved.title || check.saved.id,
                        })
                      : t('songDetails.savedGone')
                  }}
                </p>
                <p
                  class="text-[13px] font-semibold"
                  :class="verdictTone"
                  role="status"
                >
                  {{ t(`songDetails.verdict.${verdict}`) }}
                </p>
                <p v-if="matched" class="text-[13px]">
                  {{ matched.title }} · {{ matched.artist }}
                  <span class="font-mono text-[11.5px] text-faint"
                    >#{{ matched.id }}</span
                  >
                  <UiBadge tone="accent" class="ml-2">{{
                    t(matchMethodKey(matched.method))
                  }}</UiBadge>
                </p>

                <div>
                  <h4 :class="headingClass">
                    {{ t('songDetails.searches') }}
                  </h4>
                  <ul class="mt-1 flex flex-col gap-1 text-[12.5px]">
                    <li
                      v-for="(q, i) in check.match.queries"
                      :key="i"
                      class="flex flex-wrap items-center gap-2"
                    >
                      <span class="font-mono">"{{ q.query }}"</span>
                      <span class="text-muted">{{
                        t('songDetails.found', { count: q.found })
                      }}</span>
                      <UiBadge v-if="q.phase === 'fallback'">{{
                        t('songDetails.fallback')
                      }}</UiBadge>
                    </li>
                  </ul>
                </div>

                <div v-if="check.match.candidates.length">
                  <h4 :class="headingClass">
                    {{ t('songDetails.offered') }}
                  </h4>
                  <ul class="mt-1 flex flex-col gap-2">
                    <li
                      v-for="song in check.match.candidates"
                      :key="song.id"
                      class="rounded-[10px] border border-line-2 px-3 py-2 text-[12.5px]"
                      :class="matched?.id === song.id ? 'border-accent' : ''"
                    >
                      <p class="truncate font-semibold">
                        {{ song.title }}
                        <span class="font-normal text-muted"
                          >· {{ song.artist
                          }}<template v-if="song.duration">
                            · {{ formatDuration(song.duration) }}</template
                          ></span
                        >
                      </p>
                      <p
                        v-if="song.path"
                        class="truncate font-mono text-[11.5px] text-faint"
                        :title="song.path"
                      >
                        {{ song.path }}
                      </p>
                      <div class="mt-1 flex flex-wrap gap-1.5">
                        <UiBadge
                          v-for="c in candidateChecks(song)"
                          :key="c.key"
                          :tone="c.ok ? 'accent' : 'neutral'"
                        >
                          {{ c.ok ? '✓' : '✗' }}
                          {{ t(`songDetails.checks.${c.key}`) }}
                        </UiBadge>
                      </div>
                    </li>
                  </ul>
                </div>
              </div>
            </template>
          </div>
        </section>
      </div>
    </div>
  </UiModal>
</template>

<script setup>
// "Song details" (admins): everything Downtify saved about one library
// file, and - on request - how it matches in Navidrome, to answer "why
// isn't this song in my Navidrome playlist?" (#394, item 3). See
// downtify/library/song_details.py.
import { computed, ref, watch } from 'vue'
import UiBadge from '../ui/UiBadge.vue'
import UiButton from '../ui/UiButton.vue'
import UiModal from '../ui/UiModal.vue'
import UiSkeleton from '../ui/UiSkeleton.vue'
import API from '/src/model/api'
import { useSongDetails } from '/src/model/songDetails'
import { formatBytes, formatDuration, timeAgo } from '/src/lib/format'
import { providerLabelKey } from '/src/lib/watchStats'
import {
  candidateChecks,
  formatLine,
  matchMethodKey,
  navidromeVerdict,
  savedByKey,
  spotifyTrackUrl,
} from '/src/lib/songDetails'
import { useI18n } from '/src/i18n'

const { t, locale } = useI18n()
const { target, close } = useSongDetails()

const headingClass =
  'text-[11px] font-semibold tracking-[0.06em] text-faint uppercase'
const boxClass =
  'rounded-[12px] border border-line-2 bg-surface px-4 py-3 text-sm'
const rowClass = 'grid grid-cols-[8.5rem_1fr] gap-3 py-1'
const labelClass = 'text-[12.5px] text-muted'

const details = ref(null)
const loading = ref(false)
const error = ref(false)
const check = ref(null)
const checking = ref(false)
const checkError = ref('')

const heading = computed(() => {
  const track = target.value
  if (!track) return ''
  return track.artist ? `${track.title} · ${track.artist}` : track.title
})
const format = computed(() => formatLine(details.value?.tags))
const spotifyUrl = computed(() => spotifyTrackUrl(details.value?.ids.spotify))
const hasTags = computed(() => Object.keys(details.value?.tags || {}).length)
const tagRows = computed(() => {
  const tags = details.value?.tags || {}
  const rows = [
    ['title', tags.title],
    ['artists', (tags.artists || []).join(', ')],
    ['album', tags.album],
    ['album_artist', tags.album_artist],
    ['track_number', tags.track_number || ''],
    ['year', tags.year],
    ['duration', tags.duration ? formatDuration(tags.duration) : ''],
    ['isrc', tags.isrc],
  ]
  return rows
    .filter(
      ([, value]) => value !== undefined && value !== null && value !== ''
    )
    .map(([key, value]) => ({ key, value }))
})
const matched = computed(() => check.value?.match?.matched || null)
const verdict = computed(() => navidromeVerdict(check.value))
const verdictTone = computed(() =>
  verdict.value === 'matched' || verdict.value === 'moved'
    ? 'text-accent'
    : 'text-warn'
)

function when(at) {
  return at ? timeAgo(at, locale.value) : ''
}

function fullDate(at) {
  const date = new Date(at)
  return Number.isNaN(date.getTime()) ? '' : date.toLocaleString(locale.value)
}

function providerName(id) {
  const key = providerLabelKey(id)
  return key ? t(key) : id
}

async function fetch() {
  const track = target.value
  if (!track) return
  loading.value = true
  error.value = false
  try {
    const res = await API.getSongDetails(track.file)
    // Another song may have been opened meanwhile.
    if (target.value === track) details.value = res.data
  } catch {
    if (target.value === track) error.value = true
  } finally {
    if (target.value === track) loading.value = false
  }
}

async function checkNavidrome() {
  const track = target.value
  if (!track) return
  checking.value = true
  checkError.value = ''
  try {
    const res = await API.checkSongInNavidrome(track.file)
    if (target.value === track) check.value = res.data
  } catch (err) {
    if (target.value !== track) return
    const detail = err?.response?.data?.detail
    checkError.value =
      detail === 'navidrome_off'
        ? t('songDetails.navidromeOff')
        : t('songDetails.unreachable')
  } finally {
    if (target.value === track) checking.value = false
  }
}

watch(target, (track) => {
  details.value = null
  check.value = null
  checkError.value = ''
  if (track) fetch()
})
</script>
