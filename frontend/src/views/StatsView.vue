<template>
  <div
    class="mx-auto flex max-w-[1280px] flex-col gap-6 px-4 pt-6 pb-10 sm:px-6 md:pt-8 lg:px-10"
  >
    <PageHeader :title="t('stats.title')" :subtitle="t('stats.subtitle')">
      <UiButton
        v-if="report?.tracked_since"
        variant="ghost"
        icon="trash"
        :loading="clearing"
        @click="clearStatistics"
      >
        <span class="max-sm:sr-only">{{ t('stats.clear') }}</span>
      </UiButton>
      <UiButton
        variant="ghost"
        icon="refresh"
        :loading="loading && Boolean(report)"
        @click="load"
      >
        <span class="max-sm:sr-only">{{ t('common.refresh') }}</span>
      </UiButton>
    </PageHeader>

    <div class="-mx-1 max-w-full overflow-x-auto px-1 pb-1">
      <UiSegmented
        v-model="days"
        :options="periodOptions"
        show-labels
        class="w-fit"
      />
    </div>

    <p v-if="error" class="text-[13px] text-danger" role="alert">
      {{ t('stats.loadFailed') }}
    </p>

    <Transition name="reveal">
      <div
        v-if="!report && loading"
        class="flex flex-col gap-6"
        aria-busy="true"
      >
        <span class="sr-only" role="status">{{ t('stats.loading') }}</span>
        <div class="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-6">
          <UiSkeleton v-for="n in 6" :key="n" class="h-[84px] !rounded-panel" />
        </div>
        <UiSkeleton class="h-64 w-full !rounded-panel" />
        <div class="grid gap-6 lg:grid-cols-2">
          <UiPanelSkeleton :rows="4" />
          <UiPanelSkeleton :rows="4" />
        </div>
      </div>

      <div v-else-if="report" class="flex flex-col gap-6">
        <!-- No play recorded yet: say why, and that downloads go back. -->
        <div
          v-if="!report.tracked_since"
          class="flex items-start gap-3 rounded-panel border border-line-2 bg-surface px-4 py-3.5"
        >
          <AppIcon name="info" :size="18" class="mt-0.5 shrink-0 text-accent" />
          <div class="min-w-0">
            <p class="text-sm font-semibold">{{ t('stats.startsNowTitle') }}</p>
            <p class="mt-0.5 text-[13px] text-pretty text-muted">
              {{ t('stats.startsNowBody') }}
            </p>
          </div>
        </div>

        <NavidromePlays v-if="isAdmin" @changed="load" />

        <!-- Your year in music: this year's, and last year's in January -->
        <div
          v-if="recapYears.length"
          class="grid gap-3"
          :class="recapYears.length > 1 ? 'md:grid-cols-2' : ''"
        >
          <RouterLink
            v-for="year in recapYears"
            :key="year"
            :to="{ name: 'StatsYear', params: { year } }"
            class="press transition-press group relative isolate flex items-center gap-4 overflow-hidden rounded-panel border border-line-2 bg-surface px-4 py-4 sm:px-5"
          >
            <div
              class="pointer-events-none absolute inset-0 -z-10"
              :style="{
                background:
                  'radial-gradient(120% 140% at 0% 0%, color-mix(in srgb, var(--c-accent) 26%, transparent), transparent 70%)',
              }"
              aria-hidden="true"
            />
            <span
              class="flex size-11 shrink-0 items-center justify-center rounded-full bg-accent text-on-accent"
            >
              <AppIcon name="sparkle" :size="20" />
            </span>
            <span class="min-w-0 flex-1">
              <span class="text-display block text-base font-semibold">
                {{ t('yearRecap.cardTitle', { year: String(year) }) }}
              </span>
              <span class="mt-0.5 block text-[13px] text-pretty text-muted">
                {{ t('yearRecap.cardBody') }}
              </span>
            </span>
            <AppIcon
              name="chevron-right"
              :size="18"
              class="shrink-0 text-muted transition-transform duration-(--dur-fast) ease-out-soft group-hover:translate-x-0.5"
            />
          </RouterLink>
        </div>

        <div class="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-6">
          <div
            v-for="tile in tiles"
            :key="tile.key"
            class="min-w-0 rounded-panel border border-line-2 bg-surface px-4 py-3"
          >
            <p
              class="truncate text-[11px] font-semibold tracking-[0.06em] text-faint uppercase"
            >
              {{ tile.label }}
            </p>
            <p class="tabular mt-1 truncate text-xl font-semibold">
              {{ tile.value }}
            </p>
            <p
              v-if="tile.hint"
              class="mt-0.5 text-[12px] text-pretty text-muted"
            >
              {{ tile.hint }}
            </p>
          </div>
        </div>

        <!-- Plays and downloads over the period -->
        <UiPanel :title="t('stats.activityTitle')" :description="unitHint">
          <p
            class="mb-2 text-[11px] font-semibold tracking-[0.06em] text-faint uppercase"
          >
            {{ t('stats.playsRow') }}
          </p>
          <svg
            class="h-36 w-full text-accent"
            :viewBox="`0 0 ${playBars.length * 10} 100`"
            preserveAspectRatio="none"
            role="img"
            :aria-label="t('stats.playsRow')"
          >
            <rect
              v-for="(bar, index) in playBars"
              :key="index"
              :x="index * 10 + 1"
              :y="100 - Math.max(2, bar.height * 100)"
              width="8"
              :height="Math.max(2, bar.height * 100)"
              rx="1.5"
              fill="currentColor"
              :opacity="bar.value ? 1 : 0.18"
            >
              <title>{{ bar.title }}</title>
            </rect>
          </svg>
          <p v-if="!listening.plays" class="mt-2 text-[12.5px] text-muted">
            {{ t('stats.noPlays') }}
          </p>
          <p
            class="mt-5 mb-2 text-[11px] font-semibold tracking-[0.06em] text-faint uppercase"
          >
            {{ t('stats.downloadsRow') }}
          </p>
          <svg
            class="h-12 w-full text-fg-3"
            :viewBox="`0 0 ${downloadBars.length * 10} 100`"
            preserveAspectRatio="none"
            role="img"
            :aria-label="t('stats.downloadsRow')"
          >
            <rect
              v-for="(bar, index) in downloadBars"
              :key="index"
              :x="index * 10 + 1"
              :y="100 - Math.max(3, bar.height * 100)"
              width="8"
              :height="Math.max(3, bar.height * 100)"
              rx="1.5"
              fill="currentColor"
              :opacity="bar.value ? 0.85 : 0.15"
            >
              <title>{{ bar.title }}</title>
            </rect>
          </svg>
          <div class="mt-3 flex justify-between gap-3 text-[11px] text-faint">
            <span>{{ firstLabel }}</span>
            <span>{{ lastLabel }}</span>
          </div>
          <div class="sr-only">
            <table :aria-label="t('stats.activityTitle')">
              <tr v-for="row in seriesRows" :key="row.key">
                <th scope="row">{{ row.label }}</th>
                <td>{{ row.plays }}</td>
                <td>{{ row.songs }}</td>
              </tr>
            </table>
          </div>
        </UiPanel>

        <div class="grid gap-6 lg:grid-cols-2 xl:grid-cols-3">
          <UiPanel
            v-for="list in topLists"
            :key="list.key"
            :title="list.title"
            :class="list.wide ? 'lg:col-span-2 xl:col-span-1' : ''"
          >
            <ol v-if="list.rows.length" class="flex flex-col gap-3">
              <li
                v-for="row in list.rows"
                :key="row.rank"
                class="grid grid-cols-[1.5rem_minmax(0,1fr)] items-start gap-2 text-sm"
              >
                <span class="tabular pt-px text-right text-[13px] text-faint">
                  {{ row.rank }}
                </span>
                <div class="min-w-0">
                  <div class="flex items-baseline justify-between gap-3">
                    <span
                      class="min-w-0 truncate font-medium"
                      :title="row.name"
                    >
                      {{ row.name }}
                    </span>
                    <span class="tabular shrink-0 text-[13px] text-muted">
                      {{ row.figure }}
                    </span>
                  </div>
                  <p
                    v-if="row.detail"
                    class="truncate text-[12.5px] text-muted"
                    :title="row.detail"
                  >
                    {{ row.detail }}
                  </p>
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
                </div>
              </li>
            </ol>
            <p v-else class="text-sm text-muted">{{ list.empty }}</p>
          </UiPanel>
        </div>

        <div class="grid gap-6 lg:grid-cols-2">
          <!-- Genres -->
          <UiPanel
            :title="t('stats.genresTitle')"
            :description="t('stats.genresHint')"
          >
            <ul v-if="genres.rows.length" class="flex flex-col gap-3">
              <li v-for="row in genres.rows" :key="row.name" class="text-sm">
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
            <p
              v-if="genres.other.count"
              class="tabular mt-3 text-[12.5px] text-muted"
            >
              {{ t('stats.otherGenres', { count: genres.other.count }) }} ·
              {{ percent(genres.other.share) }}
            </p>
            <p v-if="genres.none" class="tabular mt-1 text-[12.5px] text-muted">
              {{ t('stats.noGenre', { count: genres.none }) }}
            </p>
          </UiPanel>

          <!-- Downloads -->
          <UiPanel
            :title="t('stats.downloadsTitle')"
            :description="t('stats.downloadsHint')"
          >
            <ol v-if="downloadArtists.length" class="flex flex-col gap-3">
              <li
                v-for="row in downloadArtists"
                :key="row.rank"
                class="grid grid-cols-[1.5rem_minmax(0,1fr)] items-start gap-2 text-sm"
              >
                <span class="tabular pt-px text-right text-[13px] text-faint">
                  {{ row.rank }}
                </span>
                <div class="min-w-0">
                  <div class="flex items-baseline justify-between gap-3">
                    <span
                      class="min-w-0 truncate font-medium"
                      :title="row.name"
                    >
                      {{ row.name }}
                    </span>
                    <span class="tabular shrink-0 text-[13px] text-muted">
                      {{ t('stats.songs', { count: row.songs }) }} ·
                      {{ formatBytes(row.bytes) }}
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
                </div>
              </li>
            </ol>
            <p v-else class="text-sm text-muted">
              {{ t('stats.noDownloads') }}
            </p>
          </UiPanel>
        </div>

        <p
          v-if="report.tracked_since"
          class="flex items-start gap-2 text-[13px] text-muted"
        >
          <AppIcon name="info" :size="15" class="mt-0.5 shrink-0" />
          {{
            t('stats.trackedSince', {
              date: new Date(report.tracked_since).toLocaleDateString(locale),
            })
          }}
        </p>
      </div>
    </Transition>
  </div>
</template>

<script setup>
// The signed-in account's own stats: what it played (top artists,
// albums, songs and genres, plays over time) and what it downloaded, over
// 7, 30, 90 or 365 days or all time. Reads GET /api/stats; Clear
// statistics is DELETE /api/stats/listens (the play history only). The
// cards on top open Your year in music (YearRecapView).
import { computed, onMounted, ref, watch } from 'vue'
import { useLocalStorage } from '@vueuse/core'
import AppIcon from '/src/components/ui/AppIcon.vue'
import UiButton from '/src/components/ui/UiButton.vue'
import UiPanel from '/src/components/ui/UiPanel.vue'
import UiPanelSkeleton from '/src/components/ui/UiPanelSkeleton.vue'
import UiSegmented from '/src/components/ui/UiSegmented.vue'
import UiSkeleton from '/src/components/ui/UiSkeleton.vue'
import PageHeader from '/src/components/library/PageHeader.vue'
import NavidromePlays from '/src/components/stats/NavidromePlays.vue'
import API from '/src/model/api'
import { useAuth } from '/src/model/auth'
import { useUi } from '/src/model/ui'
import { formatBytes } from '/src/lib/format'
import {
  ALL_TIME,
  STATS_PERIODS,
  bucketLabel,
  cleanPeriod,
  genreRows,
  listeningTime,
  rankRows,
  seriesBars,
  utcOffsetMinutes,
} from '/src/lib/stats'
import { recapCardYears } from '/src/lib/yearRecap'
import { useI18n } from '/src/i18n'

const { t, locale } = useI18n()
const ui = useUi()
const { isAdmin } = useAuth()

const days = useLocalStorage('downtify-stats-period', 30)
days.value = cleanPeriod(days.value)

const report = ref(null)
const loading = ref(false)
const error = ref(false)
const clearing = ref(false)

const periodOptions = computed(() =>
  STATS_PERIODS.map((value) => ({
    value,
    label:
      value === ALL_TIME
        ? t('stats.allTime')
        : t('watchStats.days', { count: value }),
  }))
)

function duration(seconds) {
  const { hours, minutes } = listeningTime(seconds)
  return hours
    ? t('common.lengthHours', { hours, minutes })
    : t('common.lengthMinutes', { minutes })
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

const listening = computed(() => report.value?.listening || {})
const recapYears = computed(() => recapCardYears(report.value?.years))
const downloads = computed(() => report.value?.downloads || {})

const tiles = computed(() => [
  {
    key: 'plays',
    label: t('stats.tilePlays'),
    value: formatNumber(listening.value.plays),
  },
  {
    key: 'time',
    label: t('stats.tileTime'),
    value: duration(listening.value.seconds),
  },
  {
    key: 'songs',
    label: t('stats.tileSongs'),
    value: formatNumber(listening.value.tracks),
  },
  {
    key: 'artists',
    label: t('stats.tileArtists'),
    value: formatNumber(listening.value.artists),
  },
  {
    key: 'downloads',
    label: t('stats.tileDownloads'),
    value: formatNumber(downloads.value.songs),
    hint: t('stats.downloadsTileHint'),
  },
  {
    key: 'disk',
    label: t('stats.tileDisk'),
    value: formatBytes(downloads.value.bytes),
    hint: t('stats.diskTileHint'),
  },
])

function formatNumber(value) {
  try {
    return new Intl.NumberFormat(locale.value).format(Number(value) || 0)
  } catch {
    return String(Number(value) || 0)
  }
}

// ── Over time ────────────────────────────────────────────────────────
const unitHint = computed(() => {
  const unit = report.value?.unit
  if (unit === 'month') return t('stats.perMonth')
  if (unit === 'week') return t('stats.perWeek')
  return t('stats.perDay')
})

function label(bucket) {
  return bucketLabel(bucket, report.value?.unit, locale.value)
}

const playBars = computed(() =>
  seriesBars(report.value?.series, 'plays').map((bar) => ({
    ...bar,
    title: `${label(bar.bucket)} · ${t('stats.plays', {
      count: bar.value,
    })} · ${duration(bar.bucket.seconds)}`,
  }))
)
const downloadBars = computed(() =>
  seriesBars(report.value?.series, 'songs').map((bar) => ({
    ...bar,
    title: `${label(bar.bucket)} · ${t('stats.songs', {
      count: bar.value,
    })} · ${formatBytes(bar.bucket.bytes)}`,
  }))
)
const seriesRows = computed(() =>
  (report.value?.series || []).map((bucket) => ({
    key: bucket.start,
    label: label(bucket),
    plays: t('stats.plays', { count: bucket.plays }),
    songs: t('stats.songs', { count: bucket.songs }),
  }))
)
const firstLabel = computed(() => {
  const first = report.value?.series?.[0]
  return first ? label(first) : ''
})
const lastLabel = computed(() => {
  const last = report.value?.series?.at(-1)
  return last ? label(last) : ''
})

// ── Top lists ────────────────────────────────────────────────────────
function figure(row) {
  return `${t('stats.plays', { count: row.plays })} · ${duration(row.seconds)}`
}

const topLists = computed(() => {
  const empty = t('stats.noPlays')
  return [
    {
      key: 'artists',
      title: t('stats.topArtists'),
      empty,
      rows: rankRows(listening.value.top_artists).map((row) => ({
        ...row,
        figure: figure(row),
      })),
    },
    {
      key: 'tracks',
      title: t('stats.topTracks'),
      empty,
      rows: rankRows(listening.value.top_tracks).map((row) => ({
        ...row,
        name: row.title,
        detail: [row.artist, row.album].filter(Boolean).join(' · '),
        figure: figure(row),
      })),
    },
    {
      key: 'albums',
      title: t('stats.topAlbums'),
      // The third of three: a row of its own while there are two columns.
      wide: true,
      empty,
      rows: rankRows(listening.value.top_albums).map((row) => ({
        ...row,
        detail: row.artist,
        figure: figure(row),
      })),
    },
  ]
})

const genres = computed(() => genreRows(listening.value))
const downloadArtists = computed(() =>
  rankRows(downloads.value.top_artists, 'songs')
)

// ── Loading ──────────────────────────────────────────────────────────
let request = 0
async function load() {
  const mine = ++request
  loading.value = true
  error.value = false
  try {
    const res = await API.getStats(days.value, utcOffsetMinutes())
    if (mine === request) report.value = res.data
  } catch {
    if (mine === request) error.value = true
  } finally {
    if (mine === request) loading.value = false
  }
}

async function clearStatistics() {
  const ok = await ui.confirm({
    title: t('stats.clearTitle'),
    body: t('stats.clearBody'),
    confirmLabel: t('stats.clear'),
    danger: true,
  })
  if (!ok) return
  clearing.value = true
  try {
    await API.clearStats()
    ui.toast(t('stats.cleared'), { kind: 'success' })
    await load()
  } catch {
    ui.toast(t('stats.clearFailed'), { kind: 'error' })
  } finally {
    clearing.value = false
  }
}

watch(days, load)
onMounted(load)
</script>
