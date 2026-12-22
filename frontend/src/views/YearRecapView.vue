<template>
  <div
    class="mx-auto flex max-w-[1280px] flex-col gap-6 px-4 pt-6 pb-10 sm:px-6 md:pt-8 lg:px-10"
  >
    <div class="flex flex-col gap-3">
      <RouterLink
        :to="{ name: 'Stats' }"
        class="inline-flex w-fit items-center gap-1 text-[13px] text-muted transition-colors duration-(--dur-fast) ease-out-soft hover:text-fg"
      >
        <AppIcon name="chevron-left" :size="15" />
        {{ t('stats.title') }}
      </RouterLink>
      <PageHeader :title="t('yearRecap.title')" :subtitle="subtitle">
        <UiSelect
          :model-value="year"
          :options="yearOptions"
          :label="t('yearRecap.year')"
          icon="calendar"
          @update:model-value="pickYear"
        />
        <UiButton
          v-if="played"
          :variant="hasStory(report) ? 'secondary' : 'primary'"
          icon="share"
          @click="openShare"
        >
          {{ t('yearRecap.share') }}
        </UiButton>
        <UiButton
          v-if="hasStory(report)"
          variant="primary"
          icon="play"
          @click="storyOpen = true"
        >
          {{ t('yearStory.play') }}
        </UiButton>
      </PageHeader>
      <p v-if="played && !hasStory(report)" class="text-[13px] text-muted">
        {{ t('yearStory.needsPlays', { count: STORY_MIN_PLAYS }) }}
      </p>
    </div>

    <NavidromePlays v-if="isAdmin" offer @changed="load" />

    <p v-if="error" class="text-[13px] text-danger" role="alert">
      {{ t('yearRecap.loadFailed') }}
    </p>

    <Transition name="reveal">
      <div
        v-if="loading && !report"
        key="skeleton"
        class="flex flex-col gap-6"
        aria-busy="true"
      >
        <span class="sr-only" role="status">{{ t('yearRecap.loading') }}</span>
        <UiSkeleton class="h-44 w-full !rounded-panel" />
        <div class="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <UiPanelSkeleton :rows="5" />
          <UiPanelSkeleton :rows="5" />
          <UiPanelSkeleton :rows="5" />
        </div>
      </div>

      <div
        v-else-if="report && !played"
        :key="`empty-${report.year}`"
        class="flex flex-col gap-6"
      >
        <UiEmpty
          icon="chart-column"
          :title="t('yearRecap.emptyTitle', { year: String(report.year) })"
          :body="t('yearRecap.emptyBody')"
        >
          <UiButton
            v-for="other in otherYears"
            :key="other"
            variant="secondary"
            :to="{ name: 'StatsYear', params: { year: other } }"
          >
            {{ other }}
          </UiButton>
        </UiEmpty>
      </div>

      <div v-else-if="report" :key="report.year" class="flex flex-col gap-6">
        <!-- History that starts inside the year: say so. -->
        <div
          v-if="report.since"
          class="flex items-start gap-3 rounded-panel border border-line-2 bg-surface px-4 py-3.5"
        >
          <AppIcon name="info" :size="18" class="mt-0.5 shrink-0 text-accent" />
          <div class="min-w-0">
            <p class="text-sm font-semibold">
              {{ t('yearRecap.since', { date: longDay(report.since) }) }}
            </p>
            <p class="mt-0.5 text-[13px] text-pretty text-muted">
              {{ t('yearRecap.sinceBody', { date: longDay(report.since) }) }}
            </p>
          </div>
        </div>

        <!-- Minutes and totals -->
        <section
          class="relative isolate overflow-hidden rounded-panel border border-line-2 bg-surface px-5 py-6 sm:px-7 sm:py-8"
        >
          <div
            class="pointer-events-none absolute inset-0 -z-10"
            :style="{
              background:
                'radial-gradient(120% 120% at 100% 0%, color-mix(in srgb, var(--c-accent) 24%, transparent), transparent 62%)',
            }"
            aria-hidden="true"
          />
          <div
            class="flex flex-col gap-6 lg:flex-row lg:items-end lg:justify-between"
          >
            <div class="min-w-0">
              <p
                class="text-[11px] font-semibold tracking-[0.06em] text-accent uppercase"
              >
                {{ t('yearRecap.minutesListened') }}
              </p>
              <p
                class="text-display tabular mt-1 text-5xl leading-none font-bold sm:text-7xl"
              >
                {{ formatNumber(minutes) }}
              </p>
              <p class="mt-2 text-sm text-muted">
                {{
                  t('yearRecap.listeningTime', {
                    time: duration(totals.seconds),
                  })
                }}
              </p>
            </div>
            <dl class="grid grid-cols-2 gap-x-8 gap-y-4 sm:grid-cols-4">
              <div v-for="tile in tiles" :key="tile.key" class="min-w-0">
                <dt
                  class="truncate text-[11px] font-semibold tracking-[0.06em] text-faint uppercase"
                >
                  {{ tile.label }}
                </dt>
                <dd class="tabular mt-0.5 truncate text-2xl font-semibold">
                  {{ tile.value }}
                </dd>
              </div>
            </dl>
          </div>
        </section>

        <!-- Top artists, songs and albums -->
        <div class="grid grid-cols-1 gap-6 lg:grid-cols-2 xl:grid-cols-3">
          <UiPanel
            v-for="list in topLists"
            :key="list.key"
            :title="list.title"
            :class="list.wide ? 'lg:col-span-2 xl:col-span-1' : ''"
          >
            <ol class="flex flex-col gap-3">
              <li
                v-for="(row, index) in list.rows"
                :key="index"
                class="flex items-center gap-3 text-sm"
              >
                <span
                  class="tabular w-4 shrink-0 text-right text-[13px] text-faint"
                >
                  {{ index + 1 }}
                </span>
                <CoverArt
                  :src="row.cover"
                  :fallback="row.fallback"
                  :name="row.name"
                  :round="list.round"
                  :icon="list.icon"
                  :thumb="150"
                  :letter-size="18"
                  :icon-size="18"
                  class="size-12"
                />
                <div class="min-w-0 flex-1">
                  <p class="truncate font-medium" :title="row.name">
                    {{ row.name }}
                  </p>
                  <p
                    v-if="row.detail"
                    class="truncate text-[12.5px] text-muted"
                    :title="row.detail"
                  >
                    {{ row.detail }}
                  </p>
                </div>
                <span class="tabular shrink-0 text-[13px] text-muted">
                  {{ t('stats.plays', { count: row.plays }) }}
                </span>
              </li>
            </ol>
          </UiPanel>
        </div>

        <div class="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <!-- Genres -->
          <UiPanel
            :title="t('yearRecap.topGenres')"
            :description="t('stats.genresHint')"
          >
            <ul v-if="genres.length" class="flex flex-col gap-3">
              <li v-for="row in genres" :key="row.name" class="text-sm">
                <div class="flex items-baseline justify-between gap-3">
                  <span class="truncate font-medium">{{ row.name }}</span>
                  <span class="tabular shrink-0 text-[13px] text-muted">
                    {{ percent(row.share) }} ·
                    {{ t('stats.plays', { count: row.plays }) }}
                  </span>
                </div>
                <div
                  class="mt-1 h-1.5 overflow-hidden rounded-full bg-surface-2"
                >
                  <div
                    class="h-full origin-left rounded-full bg-accent"
                    :style="{
                      transform: `scaleX(${Math.max(0.02, row.share)})`,
                    }"
                  />
                </div>
              </li>
            </ul>
            <p v-else class="text-sm text-muted">{{ t('stats.noGenres') }}</p>
          </UiPanel>

          <!-- Month by month -->
          <UiPanel
            :title="t('yearRecap.monthsTitle')"
            :description="biggestLine"
          >
            <svg
              class="h-40 w-full text-accent"
              viewBox="0 0 120 100"
              preserveAspectRatio="none"
              role="img"
              :aria-label="t('yearRecap.monthsTitle')"
            >
              <rect
                v-for="(bar, index) in bars"
                :key="bar.month"
                :x="index * 10 + 1"
                :y="100 - Math.max(2, bar.height * 100)"
                width="8"
                :height="Math.max(2, bar.height * 100)"
                rx="1.5"
                fill="currentColor"
                :opacity="bar.top ? 1 : bar.value ? 0.45 : 0.15"
              >
                <title>{{ bar.title }}</title>
              </rect>
            </svg>
            <div
              class="mt-2 grid grid-cols-12 text-center text-[11px] text-faint"
              aria-hidden="true"
            >
              <span
                v-for="bar in bars"
                :key="bar.month"
                :class="bar.top ? 'font-semibold text-accent' : ''"
              >
                {{ bar.initial }}
              </span>
            </div>
            <div class="sr-only">
              <table :aria-label="t('yearRecap.monthsTitle')">
                <tr v-for="bar in bars" :key="bar.month">
                  <th scope="row">{{ bar.name }}</th>
                  <td>{{ t('stats.plays', { count: bar.value }) }}</td>
                </tr>
              </table>
            </div>
          </UiPanel>
        </div>

        <!-- Highlights -->
        <div class="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <div
            v-if="report.busiest_day"
            class="flex min-w-0 flex-col gap-1 rounded-panel border border-line-2 bg-surface px-4 py-4"
          >
            <p
              class="flex items-center gap-1.5 text-[11px] font-semibold tracking-[0.06em] text-faint uppercase"
            >
              <AppIcon name="calendar" :size="14" class="text-accent" />
              {{ t('yearRecap.busiestDay') }}
            </p>
            <p class="text-display truncate text-lg font-semibold">
              {{ longDay(report.busiest_day.date, false) }}
            </p>
            <p class="tabular text-[13px] text-muted">
              {{ t('stats.plays', { count: report.busiest_day.plays }) }} ·
              {{ duration(report.busiest_day.seconds) }}
            </p>
          </div>

          <div
            v-if="report.streak"
            class="flex min-w-0 flex-col gap-1 rounded-panel border border-line-2 bg-surface px-4 py-4"
          >
            <p
              class="flex items-center gap-1.5 text-[11px] font-semibold tracking-[0.06em] text-faint uppercase"
            >
              <AppIcon name="flame" :size="14" class="text-accent" />
              {{ t('yearRecap.streak') }}
            </p>
            <p class="text-display truncate text-lg font-semibold">
              {{ t('yearRecap.streakDays', { count: report.streak.days }) }}
            </p>
            <p class="text-[13px] text-muted">{{ streakRange }}</p>
          </div>

          <div
            v-if="report.first_song"
            class="flex min-w-0 flex-col gap-2 rounded-panel border border-line-2 bg-surface px-4 py-4"
          >
            <p
              class="flex items-center gap-1.5 text-[11px] font-semibold tracking-[0.06em] text-faint uppercase"
            >
              <AppIcon name="music" :size="14" class="text-accent" />
              {{ t('yearRecap.firstSong') }}
            </p>
            <div class="flex min-w-0 items-center gap-3">
              <CoverArt
                :src="fileCover(report.first_song.cover_file)"
                :name="report.first_song.title"
                :thumb="150"
                :letter-size="16"
                :icon-size="16"
                class="size-11"
              />
              <div class="min-w-0">
                <p
                  class="truncate text-sm font-semibold"
                  :title="report.first_song.title"
                >
                  {{ report.first_song.title }}
                </p>
                <p class="truncate text-[12.5px] text-muted">
                  {{ report.first_song.artist }}
                </p>
              </div>
            </div>
            <p class="text-[12.5px] text-muted">
              {{ longDay(report.first_song.date, false) }}
            </p>
          </div>

          <div
            class="flex min-w-0 flex-col gap-2 rounded-panel border border-line-2 bg-surface px-4 py-4"
          >
            <p
              class="flex items-center gap-1.5 text-[11px] font-semibold tracking-[0.06em] text-faint uppercase"
            >
              <AppIcon name="sparkle" :size="14" class="text-accent" />
              {{ t('yearRecap.newArtists') }}
            </p>
            <template v-if="report.new_artists.count">
              <p class="text-display tabular text-lg font-semibold">
                {{ formatNumber(report.new_artists.count) }}
              </p>
              <p class="text-[13px] text-pretty text-muted">
                {{
                  t('yearRecap.newArtistsBody', {
                    count: report.new_artists.count,
                  })
                }}
              </p>
              <ul class="mt-1 flex flex-wrap gap-1.5">
                <li
                  v-for="artist in newArtists"
                  :key="artist.name"
                  class="flex max-w-full items-center gap-1.5 rounded-full bg-surface-2 py-0.5 pr-2.5 pl-0.5 text-[12.5px]"
                  :title="t('stats.plays', { count: artist.plays })"
                >
                  <CoverArt
                    :src="artist.cover"
                    :fallback="artist.fallback"
                    :name="artist.name"
                    round
                    icon="user"
                    :thumb="150"
                    :letter-size="10"
                    :icon-size="12"
                    class="size-6"
                  />
                  <span class="truncate">{{ artist.name }}</span>
                </li>
              </ul>
            </template>
            <p v-else class="text-[13px] text-muted">
              {{ t('yearRecap.noNewArtists') }}
            </p>
          </div>
        </div>

        <p class="flex items-start gap-2 text-[13px] text-muted">
          <AppIcon name="info" :size="15" class="mt-0.5 shrink-0" />
          {{ t('yearRecap.privateNote') }}
        </p>
      </div>
    </Transition>

    <!-- The year as a story (its code loads on the first play) -->
    <YearStory
      v-if="storyWanted && report"
      :open="storyOpen"
      :label="t('yearRecap.cardTitle', { year: String(report.year) })"
      :stats="makeStory"
      :make-card="storyCard"
      @close="storyOpen = false"
      @save="saveBlob"
      @share="shareBlob"
      @failed="ui.toast(t('yearRecap.makeFailed'), { kind: 'error' })"
    />

    <!-- Share: the card, made here in the browser -->
    <UiModal
      :open="shareOpen"
      :title="t('yearRecap.shareTitle')"
      :description="t('yearRecap.shareBody')"
      @close="closeShare"
    >
      <div class="flex flex-col items-center gap-4">
        <UiSegmented
          v-model="cardFormat"
          :options="formatOptions"
          show-labels
          class="w-fit"
        />
        <div
          class="flex w-full items-center justify-center"
          :class="
            cardFormat === 'square'
              ? 'h-[min(52dvh,420px)]'
              : 'h-[min(56dvh,520px)]'
          "
        >
          <Transition name="reveal">
            <img
              v-if="cardUrl && !making"
              :key="cardUrl"
              :src="cardUrl"
              :alt="t('yearRecap.imageAlt', { year: String(report?.year) })"
              class="h-full w-auto max-w-full rounded-xl object-contain shadow-float"
            />
            <p
              v-else-if="makeFailed"
              key="failed"
              class="text-[13px] text-danger"
              role="alert"
            >
              {{ t('yearRecap.makeFailed') }}
            </p>
            <div
              v-else
              key="making"
              class="h-full"
              :style="{ aspectRatio: cardFormat === 'square' ? '1' : '9 / 16' }"
            >
              <span class="sr-only" role="status">
                {{ t('yearRecap.making') }}
              </span>
              <UiSkeleton class="size-full !rounded-xl" />
            </div>
          </Transition>
        </div>
      </div>
      <template #footer>
        <UiButton
          v-if="canShare"
          variant="secondary"
          icon="share"
          :disabled="!cardBlob || making"
          @click="shareCard"
        >
          {{ t('yearRecap.share') }}
        </UiButton>
        <UiButton
          variant="primary"
          icon="download"
          :disabled="!cardBlob || making"
          @click="saveCard"
        >
          {{ t('yearRecap.saveImage') }}
        </UiButton>
      </template>
    </UiModal>
  </div>
</template>

<script setup>
// Your year in music: one calendar year of the signed-in account's plays
// (GET /api/stats/year) - minutes, top artists, songs, albums and genres,
// month by month, the busiest day, the first song, the artists new that
// year and the longest streak - and a share image made in the browser
// (lib/yearCard.js). Opened from the cards on Stats.
import {
  computed,
  defineAsyncComponent,
  onBeforeUnmount,
  ref,
  watch,
} from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useLocalStorage } from '@vueuse/core'
import AppIcon from '/src/components/ui/AppIcon.vue'
import CoverArt from '/src/components/ui/CoverArt.vue'
import UiButton from '/src/components/ui/UiButton.vue'
import UiEmpty from '/src/components/ui/UiEmpty.vue'
import UiModal from '/src/components/ui/UiModal.vue'
import UiPanel from '/src/components/ui/UiPanel.vue'
import UiPanelSkeleton from '/src/components/ui/UiPanelSkeleton.vue'
import UiSegmented from '/src/components/ui/UiSegmented.vue'
import UiSelect from '/src/components/ui/UiSelect.vue'
import UiSkeleton from '/src/components/ui/UiSkeleton.vue'
import PageHeader from '/src/components/library/PageHeader.vue'
import NavidromePlays from '/src/components/stats/NavidromePlays.vue'
import API from '/src/model/api'
import { useAuth } from '/src/model/auth'
import { useUi } from '/src/model/ui'
import { coverURL } from '/src/lib/paths'
import { artistPhotoSource } from '/src/lib/artistPhotoProxy'
import { versionedArtUrl } from '/src/lib/artistArt'
import { listeningTime, utcOffsetMinutes } from '/src/lib/stats'
import {
  biggestMonth,
  dayLabel,
  hasPlays,
  minutesOf,
  monthBars,
  monthLabel,
  pickerYears,
  routeYear,
  topGenres,
} from '/src/lib/yearRecap'
import {
  CARD_FORMATS,
  DEFAULT_ACCENT,
  DEFAULT_FORMAT,
  canShareFile,
  cardContent,
  cardFileName,
  makeYearCard,
} from '/src/lib/yearCard'
import { STORY_MIN_PLAYS, hasStory, storyStats } from '/src/lib/yearStory'
import { useI18n } from '/src/i18n'

const YearStory = defineAsyncComponent(
  () => import('/src/components/stats/YearStory.vue')
)

const { t, locale } = useI18n()
const ui = useUi()
const { isAdmin } = useAuth()
const route = useRoute()
const router = useRouter()

const report = ref(null)
const loading = ref(false)
const error = ref(false)

const year = computed(
  () => routeYear(route.params.year) ?? new Date().getFullYear()
)
const played = computed(() => hasPlays(report.value))
const totals = computed(() => report.value?.totals || {})
const minutes = computed(() => minutesOf(totals.value.seconds))

const yearOptions = computed(() =>
  pickerYears(report.value?.years, year.value).map((value) => ({
    value,
    label: String(value),
  }))
)
const otherYears = computed(() =>
  pickerYears(report.value?.years).filter((value) => value !== year.value)
)

function pickYear(value) {
  const picked = Number(value)
  if (picked && picked !== year.value) {
    router.push({ name: 'StatsYear', params: { year: picked } })
  }
}

function formatNumber(value) {
  try {
    return new Intl.NumberFormat(locale.value).format(Number(value) || 0)
  } catch {
    return String(Number(value) || 0)
  }
}

function percent(share) {
  try {
    return new Intl.NumberFormat(locale.value, {
      style: 'percent',
      maximumFractionDigits: 0,
    }).format(share || 0)
  } catch {
    return `${Math.round((share || 0) * 100)}%`
  }
}

function duration(seconds) {
  const { hours, minutes: mins } = listeningTime(seconds)
  return hours
    ? t('common.lengthHours', { hours, minutes: mins })
    : t('common.lengthMinutes', { minutes: mins })
}

function longDay(day, withYear = true) {
  return dayLabel(
    day,
    locale.value,
    withYear
      ? { day: 'numeric', month: 'long', year: 'numeric' }
      : { weekday: 'long', day: 'numeric', month: 'long' }
  )
}

const subtitle = computed(() => {
  const shown = report.value
  if (!shown) return ''
  return t('yearRecap.subtitle', {
    from: longDay(shown.since || shown.from),
    to: longDay(shown.to),
  })
})

const tiles = computed(() => [
  {
    key: 'plays',
    label: t('stats.tilePlays'),
    value: formatNumber(totals.value.plays),
  },
  {
    key: 'songs',
    label: t('stats.tileSongs'),
    value: formatNumber(totals.value.songs),
  },
  {
    key: 'artists',
    label: t('stats.tileArtists'),
    value: formatNumber(totals.value.artists),
  },
  {
    key: 'albums',
    label: t('yearRecap.tileAlbums'),
    value: formatNumber(totals.value.albums),
  },
])

// ── Covers and artist photos ─────────────────────────────────────────
// A song's or album's cover is a library file's (`cover_file`); an
// artist's picture is their saved photo, else the display-only photo
// from the backend's proxy, with a song's cover behind it (as on the
// Library's artists tab).
const artistArt = ref({})
const artistArtLoaded = ref(false)

function fileCover(file) {
  return file ? coverURL(file) : ''
}

function artistPicture(row) {
  return artistPhotoSource(
    row.name,
    artistArt.value[row.name],
    artistArtLoaded.value,
    fileCover(row.cover_file)
  )
}

async function loadArtistArt(shown) {
  artistArtLoaded.value = false
  const names = [
    ...(shown?.top_artists || []),
    ...(shown?.new_artists?.top || []),
  ]
    .map((row) => row.name)
    .filter(Boolean)
  if (!names.length) return
  try {
    const res = await API.getArtistArtBulk([...new Set(names)])
    if (report.value === shown) artistArt.value = res.data || {}
  } catch {
    if (report.value === shown) artistArt.value = {}
  }
  if (report.value === shown) artistArtLoaded.value = true
}

const topLists = computed(() => {
  const shown = report.value || {}
  return [
    {
      key: 'artists',
      title: t('stats.topArtists'),
      round: true,
      icon: 'user',
      rows: (shown.top_artists || []).map((row) => {
        const picture = artistPicture(row)
        return {
          ...row,
          cover: picture.cover,
          fallback: picture.fallback,
        }
      }),
    },
    {
      key: 'songs',
      title: t('stats.topTracks'),
      icon: 'music',
      rows: (shown.top_songs || []).map((row) => ({
        ...row,
        name: row.title,
        detail: row.artist,
        cover: fileCover(row.cover_file),
      })),
    },
    {
      key: 'albums',
      title: t('stats.topAlbums'),
      icon: 'disc',
      // The third of three: a row of its own while there are two columns.
      wide: true,
      rows: (shown.top_albums || []).map((row) => ({
        ...row,
        detail: row.artist,
        cover: fileCover(row.cover_file),
      })),
    },
  ]
})

const newArtists = computed(() =>
  (report.value?.new_artists?.top || []).map((row) => ({
    ...row,
    ...artistPicture(row),
  }))
)

const genres = computed(() => topGenres(report.value))

// ── Month by month ───────────────────────────────────────────────────
const bars = computed(() =>
  monthBars(report.value?.months).map((bar) => {
    const name = monthLabel(bar.month, locale.value)
    return {
      ...bar,
      name,
      initial: monthLabel(bar.month, locale.value, 'narrow'),
      title: `${name} · ${t('stats.plays', { count: bar.value })} · ${duration(bar.seconds)}`,
    }
  })
)
const biggestLine = computed(() => {
  const best = biggestMonth(report.value?.months)
  if (!best) return ''
  return `${t('yearRecap.biggestMonth')}: ${monthLabel(best.month, locale.value)} · ${t('stats.plays', { count: best.plays })}`
})

const streakRange = computed(() => {
  const streak = report.value?.streak
  if (!streak) return ''
  const short = { day: 'numeric', month: 'short' }
  if (streak.first === streak.last) {
    return dayLabel(streak.first, locale.value, short)
  }
  return `${dayLabel(streak.first, locale.value, short)} – ${dayLabel(streak.last, locale.value, short)}`
})

// ── Loading ──────────────────────────────────────────────────────────
let request = 0
async function load() {
  const wanted = routeYear(route.params.year)
  if (wanted === null) {
    router.replace({
      name: 'StatsYear',
      params: { year: new Date().getFullYear() },
    })
    return
  }
  const mine = ++request
  loading.value = true
  error.value = false
  try {
    const res = await API.getYearStats(wanted, utcOffsetMinutes())
    if (mine !== request) return
    report.value = res.data
    artistArt.value = {}
    loadArtistArt(res.data)
  } catch {
    if (mine === request) {
      error.value = true
      report.value = null
    }
  } finally {
    if (mine === request) loading.value = false
  }
}

watch(() => route.params.year, load, { immediate: true })

// ── Share ────────────────────────────────────────────────────────────
const shareOpen = ref(false)
const cardFormat = useLocalStorage('downtify-year-card-format', DEFAULT_FORMAT)
if (!CARD_FORMATS[cardFormat.value]) cardFormat.value = DEFAULT_FORMAT
const formatOptions = computed(() => [
  { value: 'story', label: t('yearRecap.formatStory') },
  { value: 'square', label: t('yearRecap.formatSquare') },
])
const cardBlob = ref(null)
const cardUrl = ref('')
const making = ref(false)
const makeFailed = ref(false)
const canShare = ref(false)

function accentColor() {
  try {
    const value = getComputedStyle(document.documentElement)
      .getPropertyValue('--c-accent')
      .trim()
    return value || DEFAULT_ACCENT
  } catch {
    return DEFAULT_ACCENT
  }
}

// The card's picture: the top artist's saved photo, else the cover of one
// of their songs - both from this server's library. The proxy's photo is
// for showing on screen only (lib/artistPhotoProxy.js), so it never goes
// into an image that gets saved.
function cardArtUrls(shown) {
  const top = shown?.top_artists?.[0]
  if (!top) return []
  const saved = artistArt.value[top.name]
  return [
    versionedArtUrl(saved?.photo_url, saved?.photo_version),
    top.cover_file ? `${coverURL(top.cover_file)}&size=600` : '',
  ].filter(Boolean)
}

function forgetCard() {
  if (cardUrl.value) URL.revokeObjectURL(cardUrl.value)
  cardUrl.value = ''
  cardBlob.value = null
}

function yearCard(shown, format) {
  return makeYearCard(
    {
      ...cardContent(shown, t, locale.value),
      accent: accentColor(),
      artUrls: cardArtUrls(shown),
    },
    format
  )
}

let cardRequest = 0
async function makeCard() {
  const shown = report.value
  if (!shown || !shareOpen.value) return
  const mine = ++cardRequest
  making.value = true
  makeFailed.value = false
  try {
    const blob = await yearCard(shown, cardFormat.value)
    if (mine !== cardRequest) return
    forgetCard()
    cardBlob.value = blob
    cardUrl.value = URL.createObjectURL(blob)
    canShare.value = canShareFile(cardFile(blob))
  } catch {
    if (mine === cardRequest) makeFailed.value = true
  } finally {
    if (mine === cardRequest) making.value = false
  }
}

function cardFile(blob) {
  return new File([blob], cardFileName(report.value?.year), {
    type: 'image/png',
  })
}

function openShare() {
  shareOpen.value = true
  makeCard()
}

function closeShare() {
  shareOpen.value = false
  cardRequest += 1
  making.value = false
  forgetCard()
}

watch(cardFormat, () => {
  if (shareOpen.value) makeCard()
})

function saveCard() {
  if (cardBlob.value) saveBlob(cardBlob.value)
}

function saveBlob(blob) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = cardFileName(report.value?.year)
  document.body.appendChild(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), 5000)
}

function shareCard() {
  if (cardBlob.value) shareBlob(cardBlob.value)
}

async function shareBlob(blob) {
  if (!canShareFile(cardFile(blob))) {
    saveBlob(blob)
    return
  }
  try {
    await navigator.share({
      files: [cardFile(blob)],
      title: t('yearRecap.cardTitle', { year: String(report.value?.year) }),
    })
  } catch (err) {
    if (err?.name !== 'AbortError') {
      ui.toast(t('yearRecap.shareFailed'), { kind: 'error' })
    }
  }
}

// ── The story ────────────────────────────────────────────────────────
const storyOpen = ref(false)
// Stays mounted once opened, so it can animate out.
const storyWanted = ref(false)
watch(storyOpen, (open) => {
  if (open) storyWanted.value = true
})
watch(year, () => {
  storyOpen.value = false
})

function bigCover(file) {
  return file ? `${coverURL(file)}&size=600` : ''
}

function makeStory() {
  return storyStats(report.value, t, locale.value, {
    artist: (row) => {
      const { cover } = artistPicture(row)
      return [cover, bigCover(row.cover_file)].filter(Boolean)
    },
    cover: (row) => [bigCover(row.cover_file)].filter(Boolean),
  })
}

function storyCard(format) {
  return yearCard(report.value, format)
}

onBeforeUnmount(forgetCard)
</script>
