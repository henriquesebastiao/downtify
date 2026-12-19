<template>
  <div
    class="mx-auto flex max-w-[1680px] flex-col gap-6 px-4 pt-6 sm:px-6 md:pt-8 lg:px-10"
  >
    <PageHeader :title="t('monitor.title')" :subtitle="t('monitor.subtitle')">
      <UiButton
        v-if="tab !== 'wanted' && enabledInTab.length"
        variant="ghost"
        icon="retry"
        :loading="checkingAll"
        @click="checkAll"
      >
        {{ t('monitor.checkAll') }}
      </UiButton>
      <GlobalQueueControl compact />
    </PageHeader>

    <UiTabs :items="tabs" :model-value="tab" />

    <ReconcileSummary />

    <form
      v-if="tab !== 'wanted'"
      ref="watchForm"
      class="flex flex-col gap-2 rounded-panel border border-line-2 bg-surface p-2 sm:flex-row sm:items-center"
      @submit.prevent="add"
    >
      <label
        class="flex h-11 min-w-0 flex-none items-center gap-3 px-3 sm:flex-1"
      >
        <AppIcon name="link" :size="18" class="text-faint" />
        <span class="sr-only">{{ copy.urlLabel }}</span>
        <input
          v-model="newUrl[tab]"
          :type="tab === 'artist' ? 'text' : 'url'"
          :placeholder="copy.urlPlaceholder"
          class="h-full min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-faint"
        />
      </label>
      <div class="flex gap-2 px-1 pb-1 sm:p-0">
        <UiSelect
          v-model="newInterval"
          :options="intervalOptions(t)"
          :label="t('monitor.interval')"
          icon="clock"
          class="flex-1 sm:flex-none"
        />
        <UiButton
          type="submit"
          variant="primary"
          :icon="artistQuery ? 'search' : tab === 'artist' ? 'user' : 'radar'"
          :loading="adding"
          :disabled="!newUrl[tab].trim()"
        >
          {{ artistQuery ? t('monitor.searchArtists') : copy.add }}
        </UiButton>
      </div>
    </form>
    <ArtistNameSearch
      v-if="tab === 'artist'"
      ref="nameSearch"
      :query="artistQuery"
      :busy="adding"
      @choose="followSearched"
    />
    <SpotifyUserLinkDialog
      :user-id="userLink.id"
      :link="userLink.url"
      @back="userLink = { id: '', url: '' }"
      @search="searchUserLinkName"
    />
    <div
      v-if="tab === 'artist'"
      class="-mt-3 rounded-panel border border-line-2 bg-surface px-4 py-3"
    >
      <ReleaseFilters
        v-model:types="newReleaseTypes"
        v-model:new-only="newOnly"
      />
    </div>
    <p
      v-if="addError[tab]"
      class="-mt-3 flex flex-wrap items-center gap-x-3 gap-y-1 text-[13px] text-danger"
      role="alert"
    >
      {{ addError[tab] }}
      <UiButton
        v-if="wrongKind"
        size="sm"
        variant="ghost"
        :icon-right="'chevron-right'"
        @click="moveToOtherTab"
      >
        {{
          wrongKind === 'artist'
            ? t('monitor.addUnderArtists')
            : t('monitor.addUnderPlaylists')
        }}
      </UiButton>
    </p>

    <p
      v-if="tab !== 'wanted'"
      class="flex items-start gap-2 text-[13px] text-pretty text-muted"
    >
      <AppIcon name="info" :size="16" class="mt-0.5 shrink-0" />{{
        copy.explainer
      }}
    </p>

    <UiSkeletonRows
      v-if="tab !== 'wanted' && loading && !items.length"
      :count="4"
      cover="size-12"
      :round="tab === 'artist'"
      action
      row-class="h-[72px] px-4"
      gap="gap-0"
    />

    <UiEmpty
      v-else-if="tab !== 'wanted' && !inTab.length"
      :icon="tab === 'artist' ? 'user' : 'playlist'"
      :title="copy.emptyTitle"
      :body="copy.emptyBody"
    />

    <template v-else-if="tab !== 'wanted'">
      <!-- How far the tab's watches have got, all together. -->
      <section
        class="flex flex-wrap items-center gap-x-8 gap-y-4 rounded-panel border border-line-2 bg-surface px-4 py-4"
        :aria-label="t('watchProgress.title')"
      >
        <template v-if="tabProgress">
          <ProgressRing
            :part="tabProgress"
            :size="96"
            :stroke="10"
            show-percent
            percent-class="text-xl"
            :label="progressTitle(tabProgress)"
          />
          <div class="flex min-w-0 flex-col gap-2">
            <p
              class="text-[11px] font-semibold tracking-[0.06em] text-faint uppercase"
            >
              {{
                tab === 'artist'
                  ? t('watchProgress.titleArtists')
                  : t('watchProgress.titlePlaylists')
              }}
            </p>
            <ul class="flex flex-wrap gap-x-6 gap-y-2">
              <li
                v-for="part in RING_PARTS"
                :key="part.key"
                class="flex items-center gap-2"
              >
                <span
                  class="size-2.5 shrink-0 rounded-full bg-current"
                  :class="part.tone"
                  aria-hidden="true"
                />
                <span class="text-[13px] text-muted">{{ t(part.label) }}</span>
                <RouterLink
                  v-if="part.key === 'failed' && tabProgress.failed"
                  :to="{ name: 'Queue', params: { tab: 'missing' } }"
                  class="tabular text-sm font-semibold hover:underline"
                  :title="t('watchProgress.failedHint')"
                  >{{ formatCount(tabProgress[part.key]) }}</RouterLink
                >
                <span v-else class="tabular text-sm font-semibold">{{
                  formatCount(tabProgress[part.key])
                }}</span>
              </li>
            </ul>
            <p class="text-[13px] text-muted">
              {{
                t('watchProgress.summary', {
                  done: formatCount(tabProgress.done),
                  total: formatCount(tabProgress.total),
                  complete: tabCompleteCount,
                  watches: inTab.length,
                })
              }}
            </p>
            <p
              v-if="tabProgress.unread"
              class="flex items-start gap-1.5 text-[12px] text-faint"
              :title="t('watchProgress.unreadHint')"
            >
              <AppIcon name="info" :size="14" class="mt-0.5 shrink-0" />{{
                t('watchProgress.unread', {
                  count: formatCount(tabProgress.unread),
                })
              }}
            </p>
            <p
              v-if="tabProgress.repeats"
              class="flex items-start gap-1.5 text-[12px] text-warn"
              :title="t('watchProgress.repeatsHint')"
            >
              <AppIcon name="retry" :size="14" class="mt-0.5 shrink-0" />{{
                t('watchProgress.repeats', {
                  count: formatCount(tabProgress.repeats),
                })
              }}
            </p>
          </div>
        </template>
        <p
          v-else-if="progressError"
          class="text-[13px] text-danger"
          role="alert"
        >
          {{ t('watchProgress.loadFailed') }}
        </p>
        <UiSkeleton v-else class="h-24 w-80" />
        <UiButton
          v-if="tabProgress || progressError"
          class="ml-auto self-start"
          size="sm"
          variant="ghost"
          icon="retry"
          :loading="progressRefreshing"
          :title="t('watchProgress.refreshHint')"
          @click="refreshProgress"
        >
          {{ t('watchProgress.refresh') }}
        </UiButton>
      </section>

      <div
        class="flex flex-wrap items-center gap-x-6 gap-y-3 rounded-panel border border-line-2 bg-surface px-4 py-3"
      >
        <template v-if="totals">
          <div v-for="total in totalItems" :key="total.key" class="min-w-0">
            <p
              class="text-[11px] font-semibold tracking-[0.06em] text-faint uppercase"
            >
              {{ total.label }}
            </p>
            <p class="tabular text-lg font-semibold">{{ total.value }}</p>
          </div>
        </template>
        <p v-else-if="statsError" class="text-[13px] text-danger" role="alert">
          {{ t('watchStats.statsFailed') }}
        </p>
        <UiSkeleton v-else class="h-11 w-64" />
        <UiSegmented
          v-model="days"
          :options="periodOptions"
          show-labels
          class="ml-auto"
          :aria-label="t('watchStats.period')"
        />
      </div>

      <div class="flex flex-wrap items-center gap-2">
        <label
          class="flex h-10 w-full items-center gap-2.5 rounded-control border border-line-2 bg-surface px-3 transition-colors focus-within:border-accent sm:w-72"
        >
          <AppIcon name="filter" :size="16" class="text-faint" />
          <span class="sr-only">{{ t('monitor.searchPlaceholder') }}</span>
          <input
            v-model="query"
            type="search"
            :placeholder="t('monitor.searchPlaceholder')"
            class="h-full min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-faint"
          />
        </label>
        <UiChips v-model="show" :items="showFilters" />
        <div class="ml-auto flex items-center gap-2">
          <UiButton
            size="sm"
            :variant="selecting ? 'secondary' : 'ghost'"
            :icon="selecting ? 'x' : 'check'"
            :aria-pressed="selecting"
            @click="setSelecting(!selecting)"
          >
            {{ selecting ? t('monitor.selectDone') : t('monitor.select') }}
          </UiButton>
          <span class="hidden lg:inline-flex">
            <UiMenu :items="tableColumnMenu" :label="t('monitor.tableColumns')"
              ><template #trigger
                ><UiButton size="sm" variant="ghost" icon="filter">{{
                  t('monitor.tableColumns')
                }}</UiButton></template
              ></UiMenu
            >
          </span>
          <UiSelect
            v-model="sortKey"
            :options="sortOptions"
            :label="t('library.sortBy')"
            icon="sort"
          />
          <UiIconButton
            :icon="sortDir === 'asc' ? 'chevron-up' : 'chevron-down'"
            :label="
              sortDir === 'asc'
                ? t('monitor.ascending')
                : t('monitor.descending')
            "
            @click="sortDir = sortDir === 'asc' ? 'desc' : 'asc'"
          />
        </div>
      </div>

      <div
        v-if="selecting"
        class="sticky top-[76px] z-20 flex flex-wrap items-center gap-x-3 gap-y-2 rounded-[14px] border border-accent/40 bg-surface-2/95 px-4 py-3 shadow-float backdrop-blur-xl md:top-[84px]"
        role="toolbar"
        :aria-label="t('monitor.selectedCount', { count: selectedIds.length })"
      >
        <label class="flex cursor-pointer items-center gap-2.5 text-sm">
          <input
            ref="selectAllBox"
            type="checkbox"
            class="size-4 cursor-pointer accent-accent"
            :checked="shownSelection === 'all'"
            :disabled="!visibleIds.length"
            @change="selected = toggleShown(selected, visibleIds)"
          />
          {{ t('monitor.selectAllShown') }}
        </label>
        <span class="tabular text-sm font-semibold">
          {{ t('monitor.selectedCount', { count: selectedIds.length }) }}
        </span>
        <span class="hidden text-[12px] text-faint xl:inline">
          {{ t('monitor.selectRangeHint') }}
        </span>
        <div
          class="flex w-full flex-wrap items-center gap-2 sm:ml-auto sm:w-auto"
        >
          <UiSelect
            :model-value="''"
            :options="bulkIntervalOptions"
            :label="t('monitor.bulkInterval')"
            icon="clock"
            size="sm"
            :class="
              selectedIds.length && !bulkBusy
                ? ''
                : 'pointer-events-none opacity-50'
            "
            @update:model-value="
              (value) => value && bulkUpdate({ interval_minutes: value })
            "
          />
          <UiButton
            size="sm"
            variant="ghost"
            icon="pause"
            :disabled="!selectedEnabled.length || bulkBusy"
            @click="bulkUpdate({ enabled: false })"
          >
            {{ t('monitor.pause') }}
          </UiButton>
          <UiButton
            size="sm"
            variant="ghost"
            icon="play"
            :disabled="
              selectedEnabled.length === selectedIds.length || bulkBusy
            "
            @click="bulkUpdate({ enabled: true })"
          >
            {{ t('monitor.resume') }}
          </UiButton>
          <UiButton
            size="sm"
            variant="ghost"
            icon="retry"
            :disabled="!selectedEnabled.length || bulkBusy"
            @click="bulkCheck"
          >
            {{ t('monitor.checkNow') }}
          </UiButton>
          <UiButton
            size="sm"
            variant="ghost"
            icon="trash"
            class="text-danger"
            :disabled="!selectedIds.length || bulkBusy"
            @click="bulkStop"
          >
            {{ t('monitor.stop') }}
          </UiButton>
        </div>
      </div>

      <UiEmpty
        v-if="!visible.length"
        icon="filter"
        :title="t('library.noMatches')"
        :body="t('library.noMatchesHint')"
      >
        <UiButton variant="secondary" @click="clearFilters">
          {{ t('library.clearFilters') }}
        </UiButton>
      </UiEmpty>

      <template v-else>
        <div
          class="monitor-table-scroll rounded-panel focus-visible:outline-accent"
          tabindex="0"
          role="region"
          :aria-label="
            tab === 'artist' ? t('monitor.colArtist') : t('monitor.colPlaylist')
          "
          :style="tableStyle"
          :class="resizingTable ? 'select-none cursor-col-resize' : ''"
        >
          <div
            class="monitor-table-grid hidden items-center gap-4 border-b border-line px-4 pb-2.5 text-[11px] font-semibold tracking-[0.06em] text-faint uppercase lg:grid"
          >
            <div
              v-for="column in tableColumns"
              :key="column.key"
              class="relative min-w-0 py-1"
            >
              <span :class="column.key === 'actions' ? 'sr-only' : ''">{{
                column.label
              }}</span>
              <div
                v-if="column.key !== 'actions'"
                role="separator"
                aria-orientation="vertical"
                tabindex="0"
                :aria-label="`${t('finder.resizeColumn')}: ${column.label}`"
                :title="t('finder.resizeHint')"
                :aria-valuemin="column.min"
                :aria-valuemax="column.max"
                :aria-valuenow="layout.widths[column.key]"
                class="absolute inset-y-0 -right-2 flex w-3 cursor-col-resize touch-none items-stretch justify-center outline-none group"
                @pointerdown="startTableResize(column.key, $event)"
                @dblclick="resetTableColumn(column.key)"
                @keydown.left.prevent="
                  nudgeTableColumn(column.key, $event.shiftKey ? -40 : -16)
                "
                @keydown.right.prevent="
                  nudgeTableColumn(column.key, $event.shiftKey ? 40 : 16)
                "
                @keydown.home.prevent="resetTableColumn(column.key)"
              >
                <span
                  class="w-0.5 bg-line-2 group-hover:bg-accent group-focus-visible:bg-accent"
                />
              </div>
            </div>
          </div>

          <TransitionGroup name="list" tag="ul" class="-mt-3 flex flex-col">
            <li
              v-for="item in visible"
              :key="item.id"
              class="grid cursor-pointer grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-2 rounded-[12px] px-4 py-3 transition-colors hover:bg-surface monitor-table-grid"
              :class="
                selecting && selected.has(item.id)
                  ? 'bg-surface ring-1 ring-accent/40 ring-inset'
                  : ''
              "
              @click="openRow(item, $event)"
            >
              <div class="flex min-w-0 items-center gap-3">
                <input
                  v-if="selecting"
                  type="checkbox"
                  class="size-4 shrink-0 cursor-pointer accent-accent"
                  :checked="selected.has(item.id)"
                  :aria-label="t('monitor.selectWatch', { name: item.name })"
                  @click="pick(item, $event)"
                />
                <div
                  class="flex min-w-0 items-center gap-3 transition-opacity"
                  :class="item.enabled ? '' : 'opacity-50'"
                >
                  <CoverArt
                    :src="
                      tab === 'artist' ? artistCover(item) : watchCoverUrl(item)
                    "
                    :name="item.name"
                    :round="tab === 'artist'"
                    :icon="tab === 'artist' ? 'user' : 'playlist'"
                    rounded="rounded-[8px]"
                    :letter-size="16"
                    class="size-11"
                  />
                  <div class="min-w-0">
                    <RouterLink
                      :to="watchRouteFor(item)"
                      class="block max-w-full whitespace-normal break-words text-left text-sm font-semibold hover:underline"
                      :title="item.name"
                    >
                      {{ item.name }}
                    </RouterLink>
                    <a
                      :href="item.url"
                      target="_blank"
                      rel="noopener"
                      :title="item.url"
                      class="block truncate font-mono text-[11.5px] text-muted hover:text-fg hover:underline"
                      >{{ displayUrl(item.url) }}</a
                    >
                    <span
                      v-if="
                        item.read_failure ||
                        releaseFilterSummary(item).types.length ||
                        releaseFilterSummary(item).newOnly
                      "
                      class="mt-1 flex flex-wrap gap-1"
                    >
                      <UiBadge
                        v-if="item.read_failure"
                        tone="danger"
                        icon="alert"
                        :title="readFailureTitle(item.read_failure)"
                      >
                        {{ t('monitor.cantRead') }}
                      </UiBadge>
                      <UiBadge v-if="releaseFilterSummary(item).types.length">
                        {{
                          releaseFilterSummary(item)
                            .types.map((type) => t(`monitor.release.${type}`))
                            .join(' · ')
                        }}
                      </UiBadge>
                      <UiBadge
                        v-if="releaseFilterSummary(item).newOnly"
                        tone="accent"
                      >
                        {{ t('monitor.newOnlyBadge') }}
                      </UiBadge>
                    </span>
                  </div>
                </div>
              </div>

              <div class="flex items-center justify-end gap-1 lg:order-last">
                <UiIconButton
                  icon="retry"
                  :label="t('monitor.checkNow')"
                  size="sm"
                  :disabled="checking.has(item.id)"
                  :class="checking.has(item.id) ? 'animate-spin' : ''"
                  @click="check(item)"
                />
                <UiIconButton
                  icon="pencil"
                  :label="t('monitor.edit')"
                  size="sm"
                  @click="editing = item"
                />
                <UiMenu
                  :items="menuFor(item)"
                  :label="t('common.more')"
                  size="sm"
                />
              </div>

              <div
                class="col-span-2 flex flex-wrap items-center gap-2 lg:contents"
              >
                <RouterLink
                  :to="watchRouteFor(item)"
                  class="flex min-w-0 items-center gap-2 text-[13px] text-muted hover:text-fg"
                  :class="
                    layout.hidden.includes('progress')
                      ? 'monitor-column-hidden'
                      : ''
                  "
                  :title="
                    progress.get(item.id)
                      ? progressTitle(progress.get(item.id))
                      : ''
                  "
                >
                  <template v-if="progress.get(item.id)">
                    <ProgressRing
                      :part="progress.get(item.id)"
                      :size="24"
                      :stroke="4"
                      :label="progressTitle(progress.get(item.id))"
                    />
                    <span class="tabular font-semibold text-fg">{{
                      percentDone(progress.get(item.id)) === null
                        ? '—'
                        : `${percentDone(progress.get(item.id))}%`
                    }}</span>
                    <span
                      v-if="progress.get(item.id).failed"
                      class="tabular truncate text-danger"
                      >{{
                        t('watchProgress.failedShort', {
                          count: formatCount(progress.get(item.id).failed),
                        })
                      }}</span
                    >
                    <AppIcon
                      v-if="progress.get(item.id).repeats"
                      name="retry"
                      :size="14"
                      class="shrink-0 text-warn"
                    />
                  </template>
                  <span v-else class="text-faint">—</span>
                </RouterLink>
                <span
                  class="lg:block"
                  :class="
                    layout.hidden.includes('source')
                      ? 'monitor-column-hidden'
                      : ''
                  "
                >
                  <WatchSourceBadge
                    :source="item.source"
                    :url="item.url"
                    :watch-id="item.source === 'spotify' ? item.id : null"
                  />
                </span>
                <UiSelect
                  :class="
                    layout.hidden.includes('checks')
                      ? 'monitor-column-hidden'
                      : ''
                  "
                  :model-value="item.interval_minutes"
                  :options="intervalOptions(t, item.interval_minutes)"
                  :label="t('monitor.interval')"
                  size="sm"
                  @update:model-value="
                    (value) => update(item, { interval_minutes: value })
                  "
                />
                <span
                  class="flex items-center gap-1.5 text-[13px] text-muted"
                  :class="
                    layout.hidden.includes('checked')
                      ? 'monitor-column-hidden'
                      : ''
                  "
                >
                  <AppIcon name="clock" :size="14" class="lg:hidden" />
                  {{
                    item.last_checked
                      ? timeAgo(item.last_checked, locale)
                      : t('monitor.never')
                  }}
                </span>
                <span
                  class="tabular text-[13px] text-muted"
                  :class="
                    layout.hidden.includes('size')
                      ? 'monitor-column-hidden'
                      : ''
                  "
                >
                  {{
                    tab === 'artist'
                      ? t('monitor.releases', { count: item.last_track_count })
                      : t('common.tracks', { count: item.last_track_count })
                  }}
                </span>
                <RouterLink
                  :to="watchRouteFor(item)"
                  class="flex min-w-0 items-center gap-2 text-[13px] text-muted hover:text-fg"
                  :class="
                    layout.hidden.includes('activity')
                      ? 'monitor-column-hidden'
                      : ''
                  "
                  :title="activityTitle(item)"
                >
                  <template v-if="stats.get(item.id)">
                    <AppIcon
                      :name="
                        trendDisplay(stats.get(item.id).trend.direction).icon
                      "
                      :size="14"
                      :class="[
                        trendDisplay(stats.get(item.id).trend.direction).flip
                          ? '-scale-y-100'
                          : '',
                        stats.get(item.id).trend.direction === 'up'
                          ? 'text-accent'
                          : '',
                      ]"
                    />
                    <span class="tabular font-semibold text-fg"
                      >+{{ stats.get(item.id).period.added }}</span
                    >
                    <span class="tabular truncate">{{
                      t('watchStats.rateWeekShort', {
                        rate: formatRate(
                          stats.get(item.id).rate.per_week,
                          locale
                        ),
                      })
                    }}</span>
                    <svg
                      v-if="stats.get(item.id).series.length > 1"
                      class="hidden h-4 w-12 shrink-0 text-accent xl:block"
                      :viewBox="`0 0 ${stats.get(item.id).series.length * 4} 16`"
                      preserveAspectRatio="none"
                      aria-hidden="true"
                    >
                      <rect
                        v-for="(height, index) in sparkline(
                          stats.get(item.id).series
                        )"
                        :key="index"
                        :x="index * 4 + 0.5"
                        :y="16 - Math.max(1, height * 16)"
                        width="3"
                        :height="Math.max(1, height * 16)"
                        fill="currentColor"
                        :opacity="height ? 1 : 0.25"
                      />
                    </svg>
                  </template>
                  <span v-else class="text-faint">—</span>
                </RouterLink>
                <span
                  class="tabular truncate text-[13px] text-muted"
                  :class="
                    layout.hidden.includes('storage')
                      ? 'monitor-column-hidden'
                      : ''
                  "
                  :title="storageTitle(item)"
                >
                  <template v-if="stats.get(item.id)">
                    {{ formatBytes(stats.get(item.id).storage.unique_bytes) }}
                    <span
                      v-if="stats.get(item.id).storage.shared_files"
                      class="text-faint"
                      >{{
                        t('watchStats.sharedShort', {
                          count: stats.get(item.id).storage.shared_files,
                        })
                      }}</span
                    >
                  </template>
                  <span v-else class="text-faint">—</span>
                </span>
                <UiSwitch
                  :model-value="item.enabled"
                  class="ml-auto lg:ml-0"
                  :class="
                    layout.hidden.includes('active')
                      ? 'monitor-column-hidden'
                      : ''
                  "
                  :aria-label="`${t('monitor.colActive')}: ${item.name}`"
                  @update:model-value="
                    (value) => update(item, { enabled: value })
                  "
                />
              </div>
            </li>
          </TransitionGroup>
        </div>
      </template>
    </template>

    <!-- Everything the watched artists are missing. -->
    <WantedReleases v-if="tab === 'wanted'" @totals="wantedCount = $event" />

    <ArtistSuggestions
      v-if="tab === 'artist' && listed"
      :revision="watchesRevision"
      :busy="adding"
      :follow-error="addError.artist"
      @select="chooseSuggestedArtist"
    />

    <WatchEditDialog
      :watch="editing"
      :cover="
        editing
          ? tab === 'artist'
            ? artistCover(editing)
            : watchCoverUrl(editing)
          : ''
      "
      @close="editing = null"
      @saved="onSaved"
    />
  </div>
</template>

<script setup>
import GlobalQueueControl from '/src/components/queue/GlobalQueueControl.vue'
import {
  computed,
  nextTick,
  onBeforeUnmount,
  onMounted,
  reactive,
  ref,
  watch,
} from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useLocalStorage } from '@vueuse/core'
import AppIcon from '/src/components/ui/AppIcon.vue'
import CoverArt from '/src/components/ui/CoverArt.vue'
import UiButton from '/src/components/ui/UiButton.vue'
import UiBadge from '/src/components/ui/UiBadge.vue'
import UiChips from '/src/components/ui/UiChips.vue'
import UiEmpty from '/src/components/ui/UiEmpty.vue'
import UiIconButton from '/src/components/ui/UiIconButton.vue'
import UiMenu from '/src/components/ui/UiMenu.vue'
import UiSelect from '/src/components/ui/UiSelect.vue'
import UiSegmented from '/src/components/ui/UiSegmented.vue'
import UiSkeleton from '/src/components/ui/UiSkeleton.vue'
import UiSkeletonRows from '/src/components/ui/UiSkeletonRows.vue'
import UiSwitch from '/src/components/ui/UiSwitch.vue'
import UiTabs from '/src/components/ui/UiTabs.vue'
import PageHeader from '/src/components/library/PageHeader.vue'
import ReconcileSummary from '/src/components/monitor/ReconcileSummary.vue'
import ReleaseFilters from '/src/components/monitor/ReleaseFilters.vue'
import ArtistSuggestions from '/src/components/monitor/ArtistSuggestions.vue'
import ArtistNameSearch from '/src/components/monitor/ArtistNameSearch.vue'
import SpotifyUserLinkDialog from '/src/components/monitor/SpotifyUserLinkDialog.vue'
import WantedReleases from '/src/components/monitor/WantedReleases.vue'
import WatchEditDialog from '/src/components/monitor/WatchEditDialog.vue'
import WatchSourceBadge from '/src/components/monitor/WatchSourceBadge.vue'
import ProgressRing from '/src/components/monitor/ProgressRing.vue'
import { intervalOptions } from '/src/components/monitor/intervals'
import API from '/src/model/api'
import monitorAPI from '/src/model/monitor'
import { useUi } from '/src/model/ui'
import { artistPhotoSource } from '/src/lib/artistPhotoProxy'
import { confirmWatchMix } from '/src/lib/spotifyMix'
import { checkToastKey } from '/src/lib/spotifyCompanion'
import { formatBytes, timeAgo } from '/src/lib/format'
import {
  STAT_PERIODS,
  formatRate,
  sparkline,
  statsById,
  trendDisplay,
  watchRouteFor,
} from '/src/lib/watchStats'
import { RING_PARTS, percentDone, progressById } from '/src/lib/watchProgress'
import {
  WATCH_SORT_KEYS,
  countWatches,
  filterWatches,
  sortWatches,
  RELEASE_TYPES,
  releaseFilterSummary,
  watchCoverUrl,
  watchKind,
  watchKindOfUrl,
  artistNameQuery,
  nameFromSpotifyUser,
  spotifyUserOf,
} from '/src/lib/watches'
import {
  keepExisting,
  shownState,
  toggleShown,
  toggleWatch,
} from '/src/lib/watchSelection'
import { useI18n } from '/src/i18n'
import {
  MONITOR_COLUMNS,
  monitorLayout,
  resizeMonitorColumn,
  toggleMonitorColumn,
} from '/src/lib/monitorColumns'

const { t, locale } = useI18n()
const ui = useUi()
const route = useRoute()
const router = useRouter()

const items = ref([])
const watchForm = ref(null)
const loading = ref(false)
// The watches have been listed once (the suggestions wait for it, and stay
// mounted when the list is loaded again).
const listed = ref(false)
const adding = ref(false)
// Per tab, so switching tabs keeps what was typed in each.
const newUrl = reactive({ playlist: '', artist: '' })
const addError = reactive({ playlist: '', artist: '' })
const wrongKind = ref(null)
// A name typed in the Artists box (not a link): its matches show under it.
const artistQuery = computed(() =>
  tab.value === 'artist' ? artistNameQuery(newUrl.artist) : ''
)
const nameSearch = ref(null)
// A pasted Spotify user link waiting on the warning dialog.
const userLink = ref({ id: '', url: '' })
const newInterval = ref(360)
// A new artist watch's filters (the artists tab's form).
const newReleaseTypes = ref([...RELEASE_TYPES])
const newOnly = ref(false)
const checking = ref(new Set())
const checkingAll = ref(false)
const query = ref('')
const show = ref('all')
const editing = ref(null)
const sortKey = useLocalStorage('downtify-monitor-sort', 'created_at')
const sortDir = useLocalStorage('downtify-monitor-sort-dir', 'desc')
if (!WATCH_SORT_KEYS.includes(sortKey.value)) sortKey.value = 'created_at'

// What each watch holds and adds (GET /api/monitor/stats), over the
// period picked here (shared with a watch's own page).
const days = useLocalStorage('downtify-monitor-period', 30)
if (!STAT_PERIODS.includes(days.value)) days.value = 30
const stats = ref(new Map())
const totals = ref(null)
const statsError = ref(false)
let statsRequest = 0

async function loadStats() {
  const request = ++statsRequest
  statsError.value = false
  try {
    const res = await monitorAPI.getMonitorStats(days.value)
    if (request !== statsRequest) return
    stats.value = statsById(res.data)
    totals.value = res.data?.totals || null
  } catch {
    if (request === statsRequest) statsError.value = true
  }
}

watch(days, loadStats)

// How far each watch has got (GET /api/monitor/progress): its songs in the
// library, still to try and failing. Read again every two minutes while
// the page is open, as the watches keep downloading. The server keeps its
// last answer and hands it back at once; when it says a newer one is on
// its way (`refreshing`), it is read again shortly.
const progress = ref(new Map())
const progressTotals = ref(null)
const progressError = ref(false)
let progressRequest = 0
let progressRetry = null
const PROGRESS_REFRESH_MS = 10_000
// The Refresh button: spinning until a newly worked out answer arrives.
const progressRefreshing = ref(false)

async function loadProgress({ refresh = false } = {}) {
  const request = ++progressRequest
  clearTimeout(progressRetry)
  progressRetry = null
  progressError.value = false
  try {
    const res = await monitorAPI.getMonitorProgress({ refresh })
    if (request !== progressRequest) return
    progress.value = progressById(res.data)
    progressTotals.value = res.data?.totals || null
    progressRefreshing.value = Boolean(res.data?.refreshing)
    if (res.data?.refreshing) {
      progressRetry = setTimeout(() => {
        if (!document.hidden) loadProgress()
      }, PROGRESS_REFRESH_MS)
    }
  } catch {
    if (request === progressRequest) {
      progressError.value = true
      progressRefreshing.value = false
    }
  }
}

function refreshProgress() {
  progressRefreshing.value = true
  loadProgress({ refresh: true })
}

const progressTimer = setInterval(() => {
  if (!document.hidden) loadProgress()
}, 120_000)
onBeforeUnmount(() => {
  clearInterval(progressTimer)
  clearTimeout(progressRetry)
})

const tabProgress = computed(() =>
  tab.value === 'wanted' ? null : progressTotals.value?.[tab.value] || null
)
const tabCompleteCount = computed(
  () =>
    inTab.value.filter((item) => {
      const row = progress.value.get(item.id)
      return row && row.total && row.done >= row.total
    }).length
)

function formatCount(value) {
  return Number(value || 0).toLocaleString(locale.value)
}

function progressTitle(part) {
  return t('watchProgress.tooltip', {
    done: formatCount(part.done),
    total: formatCount(part.total),
    toGo: formatCount(part.to_go),
    failed: formatCount(part.failed),
  })
}

// The sort keys read the statistics and the progress of each watch.
const sortFacts = computed(() => {
  const facts = new Map()
  for (const item of items.value) {
    facts.set(item.id, {
      ...(stats.value.get(item.id) || {}),
      progress: progress.value.get(item.id) || null,
    })
  }
  return facts
})

const periodOptions = computed(() =>
  STAT_PERIODS.map((value) => ({
    value,
    label: t('watchStats.days', { count: value }),
  }))
)

const totalItems = computed(() => {
  const added = inTab.value.reduce(
    (sum, item) => sum + (stats.value.get(item.id)?.period.added || 0),
    0
  )
  return [
    {
      key: 'new',
      label: t('watchStats.totalNew', { count: days.value }),
      value: added,
    },
    {
      key: 'songs',
      label: t('watchStats.totalSongs'),
      value: totals.value.files,
    },
    {
      key: 'size',
      label: t('watchStats.totalSize'),
      value: formatBytes(totals.value.bytes),
    },
    {
      key: 'shared',
      label: t('watchStats.totalShared'),
      value: totals.value.shared_files,
    },
  ]
})

function activityTitle(item) {
  const row = stats.value.get(item.id)
  if (!row) return ''
  return t('watchStats.activityTooltip', {
    added: row.period.added,
    count: days.value,
    rate: formatRate(row.rate.per_week, locale.value),
    trend: t(trendDisplay(row.trend.direction).label),
  })
}

function storageTitle(item) {
  const row = stats.value.get(item.id)
  if (!row) return ''
  return t('watchStats.storageTooltip', {
    unique: formatBytes(row.storage.unique_bytes),
    shared: formatBytes(row.storage.shared_bytes),
  })
}

const counts = computed(() => countWatches(items.value))

// /monitor/playlists and /monitor/artists; plain /monitor opens the tab
// that has something in it.
// The releases the Wanted tab last listed (it is read only when opened).
const wantedCount = ref(null)

const tab = computed(() => {
  if (route.params.tab === 'artists') return 'artist'
  if (route.params.tab === 'playlists') return 'playlist'
  if (route.params.tab === 'wanted') return 'wanted'
  return !counts.value.playlist && counts.value.artist ? 'artist' : 'playlist'
})

// A drag updates only the grid at animation-frame cadence. Save once on
// release, not on every pointer move; resizing performs no API requests.
const savedTableLayouts = useLocalStorage(
  'downtify-monitor-table-layout-v1',
  {}
)
const dragLayout = ref(null)
const resizingTable = ref(false)
let stopTableResize = null
const layout = computed(() =>
  monitorLayout(dragLayout.value || savedTableLayouts.value?.[tab.value])
)
const tableColumns = computed(() =>
  MONITOR_COLUMNS.filter((col) => !layout.value.hidden.includes(col.key)).map(
    (col) => ({
      ...col,
      label:
        col.key === 'name'
          ? tab.value === 'artist'
            ? t('monitor.colArtist')
            : t('monitor.colPlaylist')
          : t(col.label),
    })
  )
)
const tableStyle = computed(() => ({
  '--monitor-columns': tableColumns.value
    .map((col) => `${layout.value.widths[col.key]}px`)
    .join(' '),
  '--monitor-width': `${tableColumns.value.reduce((sum, col) => sum + layout.value.widths[col.key], 32 + 16 * (tableColumns.value.length - 1))}px`,
}))
function saveTableLayout(value) {
  savedTableLayouts.value = {
    ...(savedTableLayouts.value || {}),
    [tab.value]: value,
  }
}
const tableColumnMenu = computed(() => [
  ...MONITOR_COLUMNS.slice(1, -1).map((col) => ({
    label: t(col.label),
    checked: !layout.value.hidden.includes(col.key),
    action: () => saveTableLayout(toggleMonitorColumn(layout.value, col.key)),
  })),
  { divider: true },
  {
    label: t('monitor.resetTableColumns'),
    icon: 'retry',
    action: () => saveTableLayout(monitorLayout({})),
  },
])
function nudgeTableColumn(key, delta) {
  saveTableLayout(
    resizeMonitorColumn(layout.value, key, layout.value.widths[key] + delta)
  )
}
function resetTableColumn(key) {
  saveTableLayout(
    resizeMonitorColumn(
      layout.value,
      key,
      MONITOR_COLUMNS.find((col) => col.key === key).width
    )
  )
}
function startTableResize(key, event) {
  if (event.button !== 0) return
  stopTableResize?.(false)
  event.preventDefault()
  const grip = event.currentTarget
  const from = monitorLayout(layout.value)
  const startX = event.clientX
  let latestX = startX
  let frame = null
  resizingTable.value = true
  grip.setPointerCapture(event.pointerId)
  const apply = () => {
    frame = null
    dragLayout.value = resizeMonitorColumn(
      from,
      key,
      from.widths[key] + latestX - startX
    )
  }
  const move = (e) => {
    if (e.pointerId !== event.pointerId) return
    latestX = e.clientX
    if (frame === null) frame = requestAnimationFrame(apply)
  }
  const finish = (commit) => {
    if (frame !== null) {
      cancelAnimationFrame(frame)
      apply()
    }
    if (commit && dragLayout.value) saveTableLayout(dragLayout.value)
    window.removeEventListener('pointermove', move, true)
    window.removeEventListener('pointerup', up, true)
    window.removeEventListener('pointercancel', cancel, true)
    if (grip.hasPointerCapture(event.pointerId))
      grip.releasePointerCapture(event.pointerId)
    resizingTable.value = false
    dragLayout.value = null
    stopTableResize = null
  }
  const up = (e) => {
    if (e.pointerId === event.pointerId) finish(true)
  }
  const cancel = (e) => {
    if (e.pointerId === event.pointerId) finish(false)
  }
  stopTableResize = finish
  window.addEventListener('pointermove', move, true)
  window.addEventListener('pointerup', up, true)
  window.addEventListener('pointercancel', cancel, true)
}
watch(tab, () => stopTableResize?.(false))
onBeforeUnmount(() => stopTableResize?.(false))

// Photos saved for the watched artists via the artist page's picker (see
// artist_profile.py), asked for in one call whenever the artists tab opens or
// its list changes. An artist is in here once the lookup has answered for
// them: only then does one with no saved photo get the display-only photo
// from the proxy (see lib/artistPhotoProxy.js) - and if the lookup fails,
// they keep the initials, as before.
const artistPhotos = ref({})
const artistNames = computed(() =>
  items.value.filter((i) => watchKind(i) === 'artist').map((i) => i.name)
)
let photosRequest = 0
watch(
  () => [tab.value, artistNames.value.join('\n')],
  async ([currentTab]) => {
    if (currentTab !== 'artist' || !artistNames.value.length) return
    const request = ++photosRequest
    try {
      const res = await API.getArtistArtBulk(artistNames.value)
      if (request === photosRequest) {
        artistPhotos.value = { ...artistPhotos.value, ...(res.data || {}) }
      }
    } catch {
      // No saved photos known: those artists keep their initials.
    }
  },
  { immediate: true }
)

function artistCover(item) {
  const entry = artistPhotos.value[item.name]
  return artistPhotoSource(item.name, entry, entry !== undefined).cover
}

const tabs = computed(() => [
  {
    id: 'playlist',
    label: t('monitor.filterPlaylists'),
    count: counts.value.playlist,
    to: { name: 'Monitor', params: { tab: 'playlists' } },
  },
  {
    id: 'artist',
    label: t('monitor.filterArtists'),
    count: counts.value.artist,
    to: { name: 'Monitor', params: { tab: 'artists' } },
  },
  {
    id: 'wanted',
    label: t('monitor.filterWanted'),
    // Known once the Wanted tab has been opened in this visit.
    count: wantedCount.value,
    to: { name: 'Monitor', params: { tab: 'wanted' } },
  },
])

// Wording that depends on the tab.
const copy = computed(() =>
  tab.value === 'artist'
    ? {
        urlLabel: t('monitor.urlLabelArtist'),
        urlPlaceholder: t('monitor.urlPlaceholderArtist'),
        add: t('monitor.watchArtist'),
        explainer: newOnly.value
          ? t('monitor.explainerArtistsNewOnly')
          : t('monitor.explainerArtists'),
        emptyTitle: t('monitor.emptyArtistsTitle'),
        emptyBody: t('monitor.emptyArtistsBody'),
      }
    : {
        urlLabel: t('monitor.urlLabelPlaylist'),
        urlPlaceholder: t('monitor.urlPlaceholderPlaylist'),
        add: t('monitor.watchPlaylist'),
        explainer: t('monitor.explainerPlaylists'),
        emptyTitle: t('monitor.emptyPlaylistsTitle'),
        emptyBody: t('monitor.emptyPlaylistsBody'),
      }
)

const inTab = computed(() => filterWatches(items.value, { kind: tab.value }))
const enabledInTab = computed(() => inTab.value.filter((i) => i.enabled))

// Hover text of the "Can't read" badge: why, since when, the error.
function readFailureTitle(failure) {
  return t('monitor.cantReadTitle', {
    reason: failure.reason || '',
    count: failure.failures || 0,
    when: failure.since ? timeAgo(failure.since, locale.value) : '?',
    error: failure.error || '',
  })
}

const showFilters = computed(() => {
  const paused = inTab.value.filter((i) => !i.enabled).length
  const failing = inTab.value.filter((i) => i.read_failure).length
  const songsFailing = inTab.value.filter(
    (i) => progress.value.get(i.id)?.failed
  ).length
  return [
    { id: 'all', label: t('monitor.filterAll'), count: inTab.value.length },
    { id: 'paused', label: t('monitor.filterPaused'), count: paused },
    { id: 'failing', label: t('monitor.filterCantRead'), count: failing },
    {
      id: 'songsFailing',
      label: t('watchProgress.filterFailing'),
      count: songsFailing,
    },
  ].filter((item) => item.id === 'all' || item.count || show.value === item.id)
})

const visible = computed(() =>
  sortWatches(
    filterWatches(items.value, {
      kind: tab.value,
      query: query.value,
      paused: show.value === 'paused',
      failing: show.value === 'failing',
    }).filter(
      (item) =>
        show.value !== 'songsFailing' || progress.value.get(item.id)?.failed
    ),
    sortKey.value,
    sortDir.value,
    sortFacts.value
  )
)

const sortOptions = computed(() => [
  { value: 'created_at', label: t('monitor.sortAdded') },
  { value: 'name', label: t('monitor.sortName') },
  { value: 'last_checked', label: t('monitor.sortChecked') },
  { value: 'interval_minutes', label: t('monitor.sortInterval') },
  {
    value: 'last_track_count',
    label:
      tab.value === 'artist'
        ? t('monitor.sortReleases')
        : t('monitor.sortSize'),
  },
  { value: 'activity', label: t('watchStats.sortActivity') },
  { value: 'rate', label: t('watchStats.sortRate') },
  { value: 'growth', label: t('watchStats.sortGrowth') },
  { value: 'storage', label: t('watchStats.sortStorage') },
  { value: 'contributed', label: t('watchStats.sortContributed') },
  { value: 'progress', label: t('watchProgress.sortProgress') },
  { value: 'failed', label: t('watchProgress.sortFailed') },
])

watch(tab, () => {
  query.value = ''
  show.value = 'all'
  wrongKind.value = null
  setSelecting(false)
})

// Picking several watches of the tab to change together ("Select").
// What's picked stays picked when the filter hides it; the actions apply
// to every picked watch of the tab.
const selecting = ref(false)
const selected = ref(new Set())
const selectAllBox = ref(null)
const bulkBusy = ref(false)
let lastPicked = null

const visibleIds = computed(() => visible.value.map((item) => item.id))
const selectedItems = computed(() =>
  inTab.value.filter((item) => selected.value.has(item.id))
)
const selectedIds = computed(() => selectedItems.value.map((item) => item.id))
const selectedEnabled = computed(() =>
  selectedItems.value.filter((item) => item.enabled)
)
const shownSelection = computed(() =>
  shownState(selected.value, visibleIds.value)
)
const bulkIntervalOptions = computed(() => [
  { value: '', label: t('monitor.bulkInterval') },
  ...intervalOptions(t),
])

watch([shownSelection, selectAllBox], ([state, box]) => {
  if (box) box.indeterminate = state === 'some'
})
watch(
  () => inTab.value.map((item) => item.id),
  (ids) => {
    selected.value = keepExisting(selected.value, ids)
  }
)

function setSelecting(on) {
  selecting.value = on
  selected.value = new Set()
  lastPicked = null
}

function pick(item, event) {
  selected.value = toggleWatch(selected.value, visibleIds.value, item.id, {
    anchor: lastPicked,
    range: event.shiftKey,
  })
  lastPicked = item.id
}

// A click on the row's empty space opens the watch's page (in "Select",
// it picks the row). Its buttons, links and menus keep their own clicks,
// and dragging to select text opens nothing.
const ROW_CONTROLS =
  'a, button, input, select, textarea, label, [role="button"], [role="menu"], [role="menuitem"], [role="listbox"], [role="option"]'

function openRow(item, event) {
  if (event.target.closest?.(ROW_CONTROLS)) return
  if (window.getSelection?.()?.toString()) return
  if (selecting.value) pick(item, event)
  else router.push(watchRouteFor(item))
}

// Escape leaves "Select", unless it is closing a dialog (the capture
// phase sees the dialog before Escape closes it).
function onSelectKey(event) {
  if (event.key !== 'Escape' || !selecting.value) return
  if (editing.value || ui.dialog.value || ui.modals.value.length) return
  setSelecting(false)
}
onMounted(() => window.addEventListener('keydown', onSelectKey, true))
onBeforeUnmount(() => window.removeEventListener('keydown', onSelectKey, true))

async function bulkUpdate(changes) {
  const ids = selectedIds.value
  if (!ids.length || bulkBusy.value) return
  bulkBusy.value = true
  try {
    const res = await monitorAPI.updateMonitoredPlaylists(ids, changes)
    const byId = new Map((res.data?.updated || []).map((w) => [w.id, w]))
    for (const item of items.value) {
      if (byId.has(item.id)) Object.assign(item, byId.get(item.id))
    }
    ui.toast(t('monitor.bulkUpdated', { count: byId.size }), {
      kind: 'success',
    })
  } catch {
    ui.toast(t('toast.actionFailed'), { kind: 'error' })
  } finally {
    bulkBusy.value = false
  }
}

async function bulkCheck() {
  const targets = selectedEnabled.value
  if (!targets.length || bulkBusy.value) return
  bulkBusy.value = true
  ui.toast(t('monitor.bulkChecking', { count: targets.length }))
  try {
    for (const item of targets) {
      await monitorAPI.checkMonitoredPlaylist(item.id).catch(() => {})
    }
  } finally {
    bulkBusy.value = false
    setTimeout(load, 4000)
  }
}

async function bulkStop() {
  const targets = selectedItems.value
  if (!targets.length || bulkBusy.value) return
  const ok = await ui.confirm({
    title: t('confirm.stopWatchingManyTitle', { count: targets.length }),
    body: t('confirm.stopWatchingBody'),
    confirmLabel: t('monitor.stop'),
    danger: true,
  })
  if (!ok) return
  bulkBusy.value = true
  const stopped = new Set()
  try {
    for (const item of targets) {
      try {
        await monitorAPI.deleteMonitoredPlaylist(item.id)
        stopped.add(item.id)
      } catch {
        // Left in the list (and picked) to try again.
      }
    }
  } finally {
    items.value = items.value.filter((item) => !stopped.has(item.id))
    bulkBusy.value = false
  }
  if (stopped.size === targets.length) {
    ui.toast(t('monitor.bulkStopped', { count: stopped.size }), {
      kind: 'success',
    })
  } else {
    ui.toast(t('toast.actionFailed'), { kind: 'error' })
  }
}

function clearFilters() {
  query.value = ''
  show.value = 'all'
}

/** open.spotify.com/playlist/… without the scheme and tracking query. */
function displayUrl(url) {
  try {
    const parsed = new URL(url)
    parsed.searchParams.delete('si')
    const search = parsed.searchParams.toString()
    return `${parsed.host}${parsed.pathname}${search ? `?${search}` : ''}`
  } catch {
    return url
  }
}

async function load() {
  loading.value = true
  try {
    const res = await monitorAPI.listMonitoredPlaylists()
    items.value = res.data || []
  } finally {
    loading.value = false
    listed.value = true
  }
  loadStats()
  loadProgress()
}

// What the artist suggestions leave out: they load again when it changes.
const watchesRevision = computed(() =>
  JSON.stringify(items.value.map((item) => [item.id, item.name, item.kind]))
)

function tabRoute(kind) {
  return {
    name: 'Monitor',
    params: { tab: kind === 'artist' ? 'artists' : 'playlists' },
  }
}

async function add() {
  const kind = tab.value
  const url = newUrl[kind].trim()
  addError[kind] = ''
  wrongKind.value = null
  const userId = spotifyUserOf(url)
  if (userId) {
    userLink.value = { id: userId, url }
    return
  }
  if (kind === 'artist' && artistQuery.value) {
    nameSearch.value?.now()
    return
  }
  const detected = watchKindOfUrl(url)
  if (detected && detected !== kind) {
    addError[kind] =
      detected === 'artist'
        ? t('monitor.isArtistLink')
        : t('monitor.isPlaylistLink')
    wrongKind.value = detected
    return
  }
  if (kind === 'playlist' && !(await confirmWatchMix(url, { ui, t }))) return
  adding.value = true
  try {
    const res = await monitorAPI.addMonitoredPlaylist(
      url,
      newInterval.value,
      kind === 'artist'
        ? { release_types: newReleaseTypes.value, new_only: newOnly.value }
        : {}
    )
    items.value = [res.data, ...items.value]
    newUrl[kind] = ''
    ui.toast(t('toast.watching', { name: res.data.name }), { kind: 'success' })
    // A link the page couldn't classify turned out to be the other kind.
    if (watchKind(res.data) !== kind) router.push(tabRoute(watchKind(res.data)))
  } catch (err) {
    addError[kind] = err?.response?.data?.detail || t('monitor.addFailed')
  } finally {
    adding.value = false
  }
}

// A suggested artist picked under the list (ArtistSuggestions), followed
// through the link box as a pasted link would be. "Paste a link", or a
// follow straight from the list that failed, brings the link box into view
// instead (its error shows there; the dialog shows its own).
async function chooseSuggestedArtist(artist) {
  if (adding.value) return
  if (artist.url) {
    newUrl.artist = artist.url
    await add()
    if (!addError.artist || artist.fromDialog) return
  }
  await nextTick()
  watchForm.value?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  watchForm.value?.querySelector('input')?.focus({ preventScroll: true })
}

// An artist picked from the name search: followed by its link.
async function followSearched(candidate) {
  newUrl.artist = candidate.url
  await add()
}

// "Find the artist instead" in the Spotify user link dialog: the Artists
// tab, searching the account's handle when it reads like a name.
async function searchUserLinkName() {
  const name = nameFromSpotifyUser(userLink.value.id)
  const from = tab.value
  userLink.value = { id: '', url: '' }
  newUrl[from] = ''
  newUrl.artist = name
  if (from !== 'artist') await router.push(tabRoute('artist'))
  await nextTick()
  watchForm.value?.querySelector('input')?.focus({ preventScroll: true })
}

function moveToOtherTab() {
  const target = wrongKind.value
  const from = tab.value
  newUrl[target] = newUrl[from]
  newUrl[from] = ''
  addError[from] = ''
  wrongKind.value = null
  router.push(tabRoute(target))
}

async function update(item, changes) {
  const before = { ...item }
  Object.assign(item, changes)
  try {
    const res = await monitorAPI.updateMonitoredPlaylist(item.id, changes)
    Object.assign(item, res.data)
  } catch {
    Object.assign(item, before)
    ui.toast(t('toast.actionFailed'), { kind: 'error' })
  }
}

function onSaved(updated) {
  const item = items.value.find((i) => i.id === updated.id)
  if (item) Object.assign(item, updated)
  // A retargeted watch downloads again: refresh its counts shortly.
  setTimeout(load, 4000)
}

async function check(item) {
  checking.value = new Set([...checking.value, item.id])
  try {
    const res = await monitorAPI.checkMonitoredPlaylist(item.id)
    ui.toast(t(checkToastKey(res), { name: item.name }))
    setTimeout(load, 4000)
  } catch {
    ui.toast(t('toast.actionFailed'), { kind: 'error' })
  } finally {
    setTimeout(() => {
      const next = new Set(checking.value)
      next.delete(item.id)
      checking.value = next
    }, 4000)
  }
}

async function checkAll() {
  checkingAll.value = true
  const kind = tab.value
  for (const item of enabledInTab.value) {
    await monitorAPI.checkMonitoredPlaylist(item.id).catch(() => {})
  }
  ui.toast(
    kind === 'artist'
      ? t('monitor.checkingAllArtists')
      : t('monitor.checkingAllPlaylists')
  )
  setTimeout(() => {
    checkingAll.value = false
    load()
  }, 4000)
}

async function copyLink(item) {
  try {
    await navigator.clipboard.writeText(item.url)
    ui.toast(t('monitor.linkCopied'), { kind: 'success' })
  } catch {
    ui.toast(t('toast.actionFailed'), { kind: 'error' })
  }
}

async function remove(item) {
  const ok = await ui.confirm({
    title: t('confirm.stopWatchingTitle', { name: item.name }),
    body: t('confirm.stopWatchingBody'),
    confirmLabel: t('monitor.stop'),
    danger: true,
  })
  if (!ok) return
  try {
    await monitorAPI.deleteMonitoredPlaylist(item.id)
    items.value = items.value.filter((i) => i.id !== item.id)
  } catch {
    ui.toast(t('toast.actionFailed'), { kind: 'error' })
  }
}

function menuFor(item) {
  return [
    {
      label: t('monitor.edit'),
      icon: 'pencil',
      action: () => (editing.value = item),
    },
    {
      label: t('watchStats.details'),
      icon: 'activity',
      action: () => router.push(watchRouteFor(item)),
    },
    {
      label: item.enabled ? t('monitor.pause') : t('monitor.resume'),
      icon: item.enabled ? 'pause' : 'play',
      action: () => update(item, { enabled: !item.enabled }),
    },
    {
      label: t('monitor.copyLink'),
      icon: 'copy',
      action: () => copyLink(item),
    },
    {
      label: t('monitor.openSource'),
      icon: 'arrow-up-right',
      action: () => window.open(item.url, '_blank', 'noopener'),
    },
    { divider: true },
    {
      label: t('monitor.stop'),
      icon: 'trash',
      danger: true,
      action: () => remove(item),
    },
  ]
}

onMounted(load)
</script>

<style scoped>
@media (min-width: 1024px) {
  .monitor-table-scroll {
    overflow-x: auto;
  }
  .monitor-table-grid {
    grid-template-columns: var(--monitor-columns);
    min-width: var(--monitor-width);
  }
  .monitor-column-hidden {
    display: none !important;
  }
}
</style>
