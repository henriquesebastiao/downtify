<template>
  <!-- The Calendar tab: what the artists you watch released and have
       announced, a month at a time. GET /api/monitor/calendar -->
  <div class="flex flex-col gap-4">
    <div v-if="loading && !data" class="flex flex-col gap-2">
      <UiSkeleton v-for="n in 4" :key="n" class="h-12 w-full" />
    </div>
    <p v-else-if="error && !data" class="text-[13px] text-danger" role="alert">
      {{ error }}
    </p>
    <UiEmpty
      v-else-if="data && !data.artists"
      icon="calendar"
      :title="t('releaseCalendar.noWatches')"
      :body="t('releaseCalendar.noWatchesBody')"
    />
    <template v-else-if="data">
      <div class="flex flex-wrap items-center gap-x-2 gap-y-3">
        <UiIconButton
          icon="chevron-left"
          :label="t('releaseCalendar.previous')"
          :disabled="fetching"
          @click="go(shiftMonth(month, -1))"
        />
        <h2
          class="min-w-36 text-center text-base font-semibold first-letter:uppercase"
          aria-live="polite"
        >
          {{ monthTitle(month, locale) }}
        </h2>
        <UiIconButton
          icon="chevron-right"
          :label="t('releaseCalendar.next')"
          @click="go(shiftMonth(month, 1))"
        />
        <UiButton
          v-if="month !== thisMonth"
          size="sm"
          variant="ghost"
          @click="go(thisMonth)"
        >
          {{ t('releaseCalendar.today') }}
        </UiButton>
        <label
          class="flex items-center gap-2 text-[13px] text-muted sm:ml-auto"
        >
          <UiSwitch v-model="all" :aria-label="t('releaseCalendar.all')" />
          {{ t('releaseCalendar.all') }}
        </label>
      </div>

      <p
        v-if="!data.musicbrainz"
        class="flex items-start gap-2 text-[13px] text-pretty text-muted"
      >
        <AppIcon name="info" :size="16" class="mt-0.5 shrink-0" />
        {{
          t('releaseCalendar.musicbrainzOff', {
            setting: t('settings.artistWatchMusicbrainz'),
          })
        }}
      </p>

      <!-- The month at a glance; a phone gets the list alone. -->
      <div class="hidden flex-col gap-1 sm:flex">
        <div class="grid grid-cols-7 gap-1" aria-hidden="true">
          <span
            v-for="name in weekdays"
            :key="name"
            class="px-2 text-[11px] font-semibold tracking-[0.06em] text-faint uppercase"
          >
            {{ name }}
          </span>
        </div>
        <div class="grid grid-cols-7 gap-1">
          <template v-for="(day, index) in cells" :key="day || index">
            <span v-if="!day" aria-hidden="true" />
            <component
              :is="releasesOn(day).length ? 'button' : 'div'"
              v-else
              :type="releasesOn(day).length ? 'button' : undefined"
              :aria-pressed="
                releasesOn(day).length ? day === picked : undefined
              "
              :aria-label="
                releasesOn(day).length
                  ? `${dayTitle(day, locale)}: ${releasesOn(day)
                      .map((release) => release.name)
                      .join(', ')}`
                  : undefined
              "
              class="flex min-h-20 min-w-0 flex-col gap-1.5 rounded-control border p-1.5 text-left transition-colors"
              :class="[
                day === picked
                  ? 'border-accent bg-accent/8'
                  : releasesOn(day).length
                    ? 'cursor-pointer border-line-2 bg-surface hover:bg-surface-2'
                    : 'border-line',
              ]"
              @click="releasesOn(day).length && pick(day)"
            >
              <span
                class="tabular flex size-6 items-center justify-center rounded-full text-[12px]"
                :class="
                  day === data.today
                    ? 'bg-accent font-semibold text-on-accent'
                    : releasesOn(day).length
                      ? 'font-semibold text-fg'
                      : 'text-faint'
                "
              >
                {{ Number(day.slice(8)) }}
              </span>
              <span
                v-if="releasesOn(day).length"
                class="flex flex-wrap items-center gap-1"
              >
                <CoverArt
                  v-for="release in releasesOn(day).slice(0, COVERS)"
                  :key="keyOf(release)"
                  :src="release.cover_url"
                  :name="release.name"
                  class="size-8"
                  rounded="rounded-[5px]"
                  :letter-size="12"
                  :icon-size="12"
                />
                <span
                  v-if="releasesOn(day).length > COVERS"
                  class="tabular text-[11px] text-muted"
                >
                  +{{ releasesOn(day).length - COVERS }}
                </span>
              </span>
            </component>
          </template>
        </div>
      </div>

      <UiButton
        v-if="picked"
        class="self-start"
        size="sm"
        variant="ghost"
        icon="calendar"
        @click="picked = ''"
      >
        {{ t('releaseCalendar.wholeMonth') }}
      </UiButton>

      <div
        v-if="nothingThisMonth"
        class="flex flex-col items-start gap-2 text-sm text-muted"
      >
        <p>{{ t('releaseCalendar.empty') }}</p>
        <UiButton
          v-if="upNext"
          size="sm"
          variant="secondary"
          icon="calendar"
          @click="go(upNext)"
        >
          {{ t('releaseCalendar.jump', { month: monthTitle(upNext, locale) }) }}
        </UiButton>
      </div>

      <section
        v-for="group in groups"
        :key="group.title"
        class="flex flex-col gap-1"
      >
        <h3 class="text-[13px] font-semibold text-muted first-letter:uppercase">
          {{ group.title }}
        </h3>
        <ul class="flex flex-col divide-y divide-line-2">
          <li
            v-for="release in group.releases"
            :key="keyOf(release)"
            class="flex items-center gap-3 py-2"
          >
            <CoverArt
              :src="release.cover_url"
              :name="release.name"
              class="size-[52px] shrink-0"
              rounded="rounded-[8px]"
              :letter-size="18"
              :icon-size="18"
            />
            <span class="flex min-w-0 flex-1 flex-col">
              <a
                v-if="release.url"
                :href="release.url"
                target="_blank"
                rel="noopener"
                class="truncate text-sm font-medium hover:underline"
                >{{ release.name }}</a
              >
              <span v-else class="truncate text-sm font-medium">{{
                release.name
              }}</span>
              <span class="truncate text-[12px] text-muted">
                <RouterLink
                  :to="`/monitor/watch/${release.watch.id}`"
                  class="hover:underline"
                  >{{ release.watch.name }}</RouterLink
                >
                · {{ typeLabel(release) }}
              </span>
              <span class="mt-0.5 flex">
                <UiBadge :tone="stateTone(release.state)">
                  {{ stateLabel(release, t, locale) }}
                </UiBadge>
              </span>
            </span>
            <UiSwitch
              v-if="canSwitch(release)"
              :model-value="isOn(release)"
              :aria-label="t('artistReleases.switch', { name: release.name })"
              :disabled="busy.has(keyOf(release))"
              @update:model-value="(on) => toggle(release, on)"
            />
          </li>
        </ul>
      </section>
    </template>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import AppIcon from '../ui/AppIcon.vue'
import CoverArt from '../ui/CoverArt.vue'
import UiBadge from '../ui/UiBadge.vue'
import UiButton from '../ui/UiButton.vue'
import UiEmpty from '../ui/UiEmpty.vue'
import UiIconButton from '../ui/UiIconButton.vue'
import UiSkeleton from '../ui/UiSkeleton.vue'
import UiSwitch from '../ui/UiSwitch.vue'
import monitorAPI from '/src/model/monitor'
import { useUi } from '/src/model/ui'
import {
  SECTIONS,
  canSwitch,
  isOn,
  stateLabel,
  stateTone,
} from '/src/lib/artistReleases'
import {
  dayTitle,
  daysOf,
  firstWeekday,
  monthCells,
  monthOf,
  monthRange,
  monthTitle,
  nextMonthWith,
  shiftMonth,
  shownReleases,
  sometimeIn,
  sometimeInYear,
  weekdayNames,
} from '/src/lib/releaseCalendar'
import { useI18n } from '/src/i18n'

/** Covers a day of the grid has room for. */
const COVERS = 2

const { t, locale } = useI18n()
const ui = useUi()

const data = ref(null)
const loading = ref(true)
const fetching = ref(false)
const error = ref('')
const month = ref('')
const picked = ref('')
const all = ref(false)
const busy = ref(new Set())
// False once the tab is left.
let alive = true

const keyOf = (release) => `${release.watch.id}:${release.id}`
const thisMonth = computed(() => monthOf(data.value?.today))
const releases = computed(() =>
  shownReleases(data.value?.releases || [], all.value)
)
const first = computed(() => firstWeekday(locale.value))
const weekdays = computed(() => weekdayNames(locale.value, first.value))
const cells = computed(() => monthCells(month.value, first.value))
const days = computed(() => daysOf(releases.value, month.value))
const byDay = computed(
  () => new Map(days.value.map(({ day, releases: found }) => [day, found]))
)
const releasesOn = (day) => byDay.value.get(day) || []
const undated = computed(() => sometimeIn(releases.value, month.value))
const nothingThisMonth = computed(
  () => !days.value.length && !undated.value.length
)
const upNext = computed(() => nextMonthWith(releases.value, month.value))

const groups = computed(() => {
  const listed = days.value
    .filter(({ day }) => !picked.value || day === picked.value)
    .map(({ day, releases: found }) => ({
      title: dayTitle(day, locale.value),
      releases: found,
    }))
  if (picked.value) return listed
  return [
    ...listed,
    {
      title: t('releaseCalendar.sometime', {
        when: monthTitle(month.value, locale.value),
      }),
      releases: undated.value,
    },
    {
      title: t('releaseCalendar.sometime', { when: month.value.slice(0, 4) }),
      releases: sometimeInYear(releases.value, month.value),
    },
  ].filter((group) => group.releases.length)
})

function typeLabel(release) {
  const id = SECTIONS.includes(release.section) ? release.section : 'album'
  return t(`artistReleases.section.${id}`)
}

function errorOf(err) {
  const detail = err?.response?.data?.detail
  return typeof detail === 'string' && detail ? detail : t('toast.actionFailed')
}

// From last month on, everything announced included: going forward never
// waits. Reloading keeps the earlier months already looked at.
async function load() {
  try {
    const start = data.value?.start
    const { data: body } = await monitorAPI.getReleaseCalendar(
      start ? { start } : {}
    )
    if (!alive) return
    data.value = body
    month.value = month.value || monthOf(body.today)
    error.value = ''
  } catch (err) {
    if (!alive) return
    if (data.value) ui.toast(errorOf(err), { kind: 'error' })
    else error.value = errorOf(err)
  } finally {
    loading.value = false
  }
}

async function go(to) {
  picked.value = ''
  const { start } = monthRange(to)
  if (start < data.value.start) {
    fetching.value = true
    try {
      // Only what isn't here yet: up to the day before the first one had.
      const { data: body } = await monitorAPI.getReleaseCalendar({
        start,
        end: monthRange(shiftMonth(monthOf(data.value.start), -1)).end,
      })
      if (!alive) return
      const had = new Set(data.value.releases.map(keyOf))
      data.value = {
        ...data.value,
        start,
        releases: [
          ...body.releases.filter((release) => !had.has(keyOf(release))),
          ...data.value.releases,
        ],
      }
    } catch (err) {
      if (alive) ui.toast(errorOf(err), { kind: 'error' })
      return
    } finally {
      fetching.value = false
    }
  }
  month.value = to
}

function pick(day) {
  picked.value = picked.value === day ? '' : day
}

async function toggle(release, on) {
  const key = keyOf(release)
  busy.value = new Set([...busy.value, key])
  try {
    await monitorAPI.switchArtistReleases(
      release.watch.id,
      release.album_ids,
      on ? 'on' : 'off'
    )
    ui.toast(
      t(on ? 'artistReleases.switchedOn' : 'artistReleases.switchedOff', {
        name: release.name,
      }),
      { kind: 'success' }
    )
    await load()
  } catch (err) {
    ui.toast(errorOf(err), { kind: 'error' })
  } finally {
    const next = new Set(busy.value)
    next.delete(key)
    busy.value = next
  }
}

onMounted(load)
onBeforeUnmount(() => {
  alive = false
})
</script>
