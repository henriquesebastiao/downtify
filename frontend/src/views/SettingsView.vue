<template>
  <div
    class="mx-auto flex max-w-[1280px] flex-col gap-6 px-4 pt-6 sm:px-6 md:pt-8 lg:px-10"
  >
    <PageHeader :title="t('settings.title')" :subtitle="t('settings.subtitle')">
      <SettingsSearch
        v-if="sm.loaded.value"
        :sections="sections"
        @go="goToSetting"
      />
    </PageHeader>

    <div class="grid items-start gap-8 lg:grid-cols-[220px_minmax(0,1fr)]">
      <!-- Section navigation -->
      <nav
        class="-mx-4 flex gap-1 overflow-x-auto px-4 [scrollbar-width:none] lg:sticky lg:top-[96px] lg:mx-0 lg:flex-col lg:px-0"
        :aria-label="t('settings.sections')"
      >
        <RouterLink
          v-for="item in sections"
          :key="item.id"
          :to="{ name: 'Settings', params: { section: item.id } }"
          replace
          class="flex h-10 shrink-0 items-center gap-2.5 rounded-control px-3 text-sm whitespace-nowrap transition-colors"
          :class="
            section === item.id
              ? 'bg-surface-2 font-semibold text-fg'
              : 'font-medium text-muted hover:bg-surface-2/60 hover:text-fg'
          "
        >
          <AppIcon
            :name="item.icon"
            :size="17"
            :class="section === item.id ? 'text-accent' : ''"
          />
          {{ item.label }}
          <ExperimentalBadge v-if="item.experimental" class="lg:ml-auto" />
        </RouterLink>
      </nav>

      <UiPanelSkeleton v-if="!sm.loaded.value" :count="2" />

      <Transition v-else name="page" mode="out-in">
        <div
          :key="section"
          :data-settings-section="section"
          class="flex min-w-0 flex-col gap-8"
        >
          <!-- General -->
          <template v-if="section === 'general'">
            <AccountSettings v-if="!auth.authDisabled.value" />
            <SettingGroup
              v-if="auth.isAdmin.value"
              :title="t('libraryOnly.title')"
              :description="t('libraryOnly.hint')"
            >
              <SettingRow
                :label="t('libraryOnly.enable')"
                :description="t('libraryOnly.serverHint')"
              >
                <UiSwitch
                  v-model="s.library_only"
                  :aria-label="t('libraryOnly.enable')"
                />
              </SettingRow>
            </SettingGroup>
            <SettingGroup
              :title="t('settings.appearance')"
              :description="t('settings.personalHint')"
            >
              <SettingRow
                :label="t('settings.theme')"
                :description="t('settings.themeHint')"
              >
                <UiSegmented
                  :model-value="theme.mode.value"
                  show-labels
                  :options="[
                    {
                      value: 'dark',
                      icon: 'moon',
                      label: t('settings.themeDark'),
                    },
                    {
                      value: 'grey',
                      icon: 'contrast',
                      label: t('settings.themeGrey'),
                    },
                    {
                      value: 'light',
                      icon: 'sun',
                      label: t('settings.themeLight'),
                    },
                    {
                      value: 'system',
                      icon: 'monitor',
                      label: t('settings.themeSystem'),
                    },
                  ]"
                  @update:model-value="theme.setMode"
                />
              </SettingRow>
              <SettingRow
                :label="t('settings.language')"
                :description="t('settings.languageHint')"
              >
                <UiSelect
                  :model-value="locale"
                  :options="
                    locales.map((l) => ({ value: l.code, label: l.name }))
                  "
                  :label="t('settings.language')"
                  icon="globe"
                  @update:model-value="setLocale"
                />
              </SettingRow>
            </SettingGroup>
            <SettingGroup :title="t('settings.playerGroup')">
              <!-- Yours, and applied at once like the theme: it isn't part
                   of what "Save" sends to the server (model/account.js). -->
              <SettingRow
                :label="t('settings.showLyrics')"
                :description="t('settings.showLyricsHint')"
              >
                <UiSwitch
                  v-model="showLyrics"
                  :aria-label="t('settings.showLyrics')"
                />
              </SettingRow>
              <SettingRow
                :label="t('settings.playVideos')"
                :description="t('settings.playVideosHint')"
              >
                <UiSwitch
                  v-model="playVideos"
                  :aria-label="t('settings.playVideos')"
                />
              </SettingRow>
            </SettingGroup>
            <RadioSettings v-if="auth.isAdmin.value" />
            <NormalizationSettings />
            <SettingGroup
              v-if="auth.isAdmin.value"
              :title="t('maintenance.sectionLoudness')"
            >
              <SettingRow
                :label="t('settings.loudnessMoved')"
                :description="t('settings.loudnessMovedHint')"
              >
                <UiButton
                  variant="ghost"
                  size="sm"
                  :to="{ name: 'Maintenance', hash: '#loudness' }"
                  icon-right="arrow-up-right"
                >
                  {{ t('settings.ratingsOpenMaintenance') }}
                </UiButton>
              </SettingRow>
            </SettingGroup>
            <SettingGroup :title="t('settings.playlistsGroup')">
              <SettingRow
                :label="t('settings.showPublicPlaylists')"
                :description="t('settings.showPublicPlaylistsHint')"
              >
                <UiSwitch
                  v-model="account.showPublicPlaylists.value"
                  :aria-label="t('settings.showPublicPlaylists')"
                />
              </SettingRow>
            </SettingGroup>
            <SettingGroup :title="t('settings.searchGroup')">
              <SettingRow
                :label="t('settings.searchAlbums')"
                :description="t('settings.searchAlbumsHint')"
              >
                <UiSwitch
                  v-model="account.searchAlbums.value"
                  :aria-label="t('settings.searchAlbums')"
                />
              </SettingRow>
            </SettingGroup>
            <SettingGroup :title="t('settings.shortcutsGroup')">
              <SettingRow
                :label="t('shortcuts.title')"
                :description="t('settings.shortcutsHint')"
              >
                <UiButton
                  variant="ghost"
                  icon="keyboard"
                  @click="openShortcuts"
                >
                  {{ t('settings.showShortcuts') }}
                </UiButton>
              </SettingRow>
            </SettingGroup>
          </template>

          <!-- Audio sources -->
          <template v-else-if="section === 'sources'">
            <SettingGroup
              :title="t('settings.sourcesTitle')"
              :description="t('settings.sourcesHint')"
            >
              <SourceOrder
                v-model="s.audio_providers"
                @enable-slskd="s.slskd.enabled = true"
                @enable-deemix="s.deemix.enabled = true"
              />
              <p
                v-if="onlyOwnServers"
                class="px-4 pt-3 text-[13px] text-pretty text-warn"
                role="status"
              >
                {{ t('settings.sourcesOwnServersOnly') }}
              </p>
              <div class="px-4 pt-4 pb-1 text-[13px] text-pretty text-muted">
                <p class="font-semibold text-fg">
                  {{ t('settings.sourceNeedsTitle') }}
                </p>
                <ul class="mt-1.5 flex list-disc flex-col gap-1 pl-5">
                  <li>{{ t('settings.sourceNeedsSlskd') }}</li>
                  <li>{{ t('settings.sourceNeedsDeemix') }}</li>
                  <li>{{ t('settings.sourceNeedsYoutube') }}</li>
                  <li>{{ t('settings.sourceNeedsSoundcloud') }}</li>
                </ul>
                <p class="mt-1.5">{{ t('settings.sourceNeedsCover') }}</p>
              </div>
            </SettingGroup>

            <SettingGroup
              :title="t('settings.slskdTitle')"
              :description="t('settings.slskdHint')"
            >
              <SettingRow
                :label="t('settings.slskdEnabled')"
                :description="t('settings.slskdEnabledHint')"
              >
                <UiSwitch
                  v-model="s.slskd.enabled"
                  :aria-label="t('settings.slskdEnabled')"
                />
              </SettingRow>
              <template v-if="s.slskd.enabled">
                <div class="grid gap-4 px-5 py-4 sm:grid-cols-2">
                  <UiInput
                    v-model.trim="s.slskd.base_url"
                    :label="t('settings.slskdUrl')"
                    placeholder="http://slskd:5030"
                    type="url"
                    :error="needsValue(s.slskd.base_url)"
                  />
                  <UiInput
                    v-model.trim="s.slskd.api_key"
                    :label="t('settings.slskdKey')"
                    type="password"
                    :error="needsValue(s.slskd.api_key)"
                  />
                  <UiInput
                    v-model.trim="s.slskd.source_dir"
                    :label="t('settings.slskdFolder')"
                    :hint="t('settings.slskdFolderHint')"
                    placeholder="/slskd"
                    mono
                  />
                </div>
                <div class="grid gap-4 px-5 py-4 sm:grid-cols-2">
                  <UiInput
                    v-model="s.slskd.outage_pause_after"
                    :label="t('settings.slskdOutagePause')"
                    :hint="t('settings.slskdOutagePauseHint')"
                    type="number"
                    min="0"
                    max="1000"
                  />
                </div>
                <div class="px-5 py-4">
                  <ConnectionTest
                    kind="slskd"
                    :config="s.slskd"
                    :url="s.slskd.base_url"
                  />
                </div>
                <SettingRow
                  :label="t('settings.slskdInPlace')"
                  :description="t('settings.slskdInPlaceHint')"
                >
                  <UiSwitch
                    v-model="s.slskd.leave_in_place"
                    :aria-label="t('settings.slskdInPlace')"
                  />
                </SettingRow>
                <SettingRow
                  :label="t('settings.slskdKeepCover')"
                  :description="t('settings.slskdKeepCoverHint')"
                >
                  <UiSwitch
                    v-model="s.slskd.keep_file_cover"
                    :aria-label="t('settings.slskdKeepCover')"
                  />
                </SettingRow>
              </template>
            </SettingGroup>

            <SettingGroup
              :title="t('settings.deemixTitle')"
              :description="t('settings.deemixHint')"
            >
              <SettingRow
                :label="t('settings.deemixEnabled')"
                :description="t('settings.deemixInPlace')"
              >
                <UiSwitch
                  v-model="s.deemix.enabled"
                  :aria-label="t('settings.deemixEnabled')"
                />
              </SettingRow>
              <template v-if="s.deemix.enabled">
                <div class="grid gap-4 px-5 py-4 sm:grid-cols-2">
                  <UiInput
                    v-model.trim="s.deemix.base_url"
                    :label="t('settings.deemixUrl')"
                    placeholder="http://deemix:6595"
                    type="url"
                  />
                  <UiInput
                    v-model.trim="s.deemix.remote_dir"
                    :label="t('settings.deemixRemote')"
                    placeholder="/downloads"
                    mono
                  />
                  <UiInput
                    v-model.trim="s.deemix.source_dir"
                    :label="t('settings.deemixLocal')"
                    placeholder="/deemix"
                    mono
                  />
                  <label class="grid gap-2 text-sm"
                    >{{ t('settings.deemixQuality') }}
                    <select
                      v-model="s.deemix.bitrate"
                      class="rounded border border-line bg-surface p-2"
                    >
                      <option value="1">MP3 128 kbps</option>
                      <option value="3">MP3 320 kbps</option>
                      <option value="9">FLAC</option>
                    </select>
                  </label>
                </div>
                <div class="px-5 py-4">
                  <ConnectionTest
                    kind="deemix"
                    :config="s.deemix"
                    :url="s.deemix.base_url"
                  />
                </div>
              </template>
            </SettingGroup>

            <SettingGroup :title="t('settings.youtubeTitle')">
              <YtdlpCard />
              <CookiesCard />
            </SettingGroup>
          </template>

          <!-- Downloads & files -->
          <template v-else-if="section === 'files'">
            <GlobalQueueControl />
            <SettingGroup :title="t('settings.diskSpaceGroup')">
              <div class="grid gap-4 px-5 py-4 sm:grid-cols-2">
                <UiInput
                  v-model="s.min_free_space_gb"
                  :label="t('settings.minFreeSpace')"
                  :hint="t('settings.minFreeSpaceHint')"
                  type="number"
                  min="0"
                  max="10000"
                />
              </div>
            </SettingGroup>
            <SettingGroup :title="t('settings.audioGroup')">
              <SettingRow
                :label="t('settings.format')"
                :description="
                  s.format === 'original'
                    ? t('settings.formatOriginalHint')
                    : s.keep_youtube_original
                      ? t('settings.formatKeepYoutubeHint')
                      : t('settings.formatHint')
                "
              >
                <UiSegmented
                  v-model="s.format"
                  show-labels
                  :options="
                    sm.settingsOptions.format.map((f) => ({
                      value: f,
                      label:
                        f === 'original'
                          ? t('settings.formatOriginal')
                          : f.toUpperCase(),
                    }))
                  "
                />
              </SettingRow>
              <SettingRow
                :label="t('settings.bitrate')"
                :description="
                  s.format === 'original'
                    ? t('settings.bitrateOriginal')
                    : s.format === 'flac'
                      ? t('settings.bitrateLossless')
                      : s.keep_youtube_original
                        ? t('settings.bitrateKeepYoutubeHint')
                        : t('settings.bitrateHint')
                "
              >
                <UiSegmented
                  v-model="s.bitrate"
                  show-labels
                  :class="
                    s.format === 'flac' || s.format === 'original'
                      ? 'pointer-events-none opacity-40'
                      : ''
                  "
                  :options="
                    sm.settingsOptions.bitrate.map((b) => ({
                      value: b,
                      label: `${b}k`,
                    }))
                  "
                />
              </SettingRow>
              <SettingRow
                :label="t('settings.keepYoutubeOriginal')"
                :description="
                  s.format === 'original'
                    ? t('settings.keepYoutubeOriginalCovered')
                    : t('settings.keepYoutubeOriginalHint')
                "
              >
                <UiSwitch
                  v-model="s.keep_youtube_original"
                  :class="
                    s.format === 'original'
                      ? 'pointer-events-none opacity-40'
                      : ''
                  "
                  :aria-label="t('settings.keepYoutubeOriginal')"
                />
              </SettingRow>
              <YoutubeQualityInfo />
              <SettingRow
                id="avoid-formats"
                :label="t('settings.avoidFormats')"
                :description="t('settings.avoidFormatsHint')"
                stacked
              >
                <FormatPicker
                  v-model="s.avoid_formats"
                  :locked="lockedAvoidFormats"
                  :locked-hint="t('settings.avoidFormatsLocked')"
                  :label="t('settings.avoidFormats')"
                />
              </SettingRow>
              <SettingRow
                :label="t('settings.verifyAudio')"
                :description="t('settings.verifyAudioHint')"
              >
                <UiSwitch
                  v-model="s.verify_downloaded_audio"
                  :aria-label="t('settings.verifyAudio')"
                />
              </SettingRow>
            </SettingGroup>

            <!-- Which Soulseek files slskd may pick (the quality ladder,
                 downtify/sources/quality_ladder.py). Always shown, so the
                 settings search can reach it; it only applies with slskd
                 on. -->
            <SettingGroup
              id="slskd-quality"
              :title="t('settings.slskdLadderGroup')"
              :description="t('settings.slskdLadderGroupHint')"
            >
              <p
                v-if="!s.slskd.enabled"
                class="px-5 pt-4 text-[13px] text-pretty text-muted"
                role="status"
              >
                {{ t('settings.slskdLadderOffHint') }}
              </p>
              <SlskdQualityLadder
                v-model="s.slskd.ladder"
                :avoid-formats="s.avoid_formats"
                @show-avoid="goToAnchor('#avoid-formats')"
              />
              <SettingRow
                :label="t('settings.slskdPreferBitrate')"
                :description="t('settings.slskdPreferBitrateHint')"
              >
                <UiSwitch
                  v-model="s.slskd.ladder.prefer_bitrate"
                  :aria-label="t('settings.slskdPreferBitrate')"
                />
              </SettingRow>
              <SettingRow
                :label="t('settings.slskdLadderSearchHarder')"
                :description="t('settings.slskdLadderSearchHarderHint')"
              >
                <UiSwitch
                  v-model="s.slskd.ladder.search_harder"
                  :aria-label="t('settings.slskdLadderSearchHarder')"
                />
              </SettingRow>
              <SettingRow
                :label="t('settings.slskdLadderTimers')"
                :description="t('settings.slskdLadderTimersHint')"
                stacked
              >
                <div class="grid w-full gap-4 sm:grid-cols-2">
                  <UiInput
                    v-model="s.slskd.download_timeout_seconds"
                    :label="t('settings.slskdLadderNormalTimeout')"
                    :hint="t('settings.slskdLadderNormalTimeoutHint')"
                    type="number"
                    min="30"
                    max="3600"
                    suffix="s"
                  />
                  <UiInput
                    v-model="s.slskd.ladder.harder_timeout_seconds"
                    :label="t('settings.slskdLadderHarderTimeout')"
                    :hint="t('settings.slskdLadderHarderTimeoutHint')"
                    type="number"
                    min="1"
                    max="3600"
                    suffix="s"
                  />
                  <UiInput
                    v-model="s.slskd.ladder.backup_timeout_seconds"
                    :label="t('settings.slskdLadderBackupTimeout')"
                    :hint="t('settings.slskdLadderBackupTimeoutHint')"
                    type="number"
                    min="1"
                    max="3600"
                    suffix="s"
                  />
                  <UiInput
                    v-model="s.slskd.queued_timeout_seconds"
                    :label="t('settings.slskdQueuedTimeout')"
                    :hint="t('settings.slskdQueuedTimeoutHint')"
                    type="number"
                    min="15"
                    max="3600"
                    suffix="s"
                  />
                  <UiInput
                    v-model="s.slskd.download_attempts"
                    :label="t('settings.slskdAttempts')"
                    :hint="t('settings.slskdLadderAttemptsHint')"
                    type="number"
                    min="1"
                    max="10"
                  />
                </div>
              </SettingRow>
            </SettingGroup>

            <SettingGroup :title="t('settings.filesGroup')">
              <SettingRow
                :label="t('settings.template')"
                :description="t('settings.templateHint')"
                stacked
              >
                <div class="flex w-full flex-col gap-2">
                  <div class="flex gap-2">
                    <UiInput
                      v-model.trim="s.output"
                      class="flex-1"
                      :placeholder="sm.settingsOptions.output"
                      mono
                    />
                    <UiButton
                      variant="ghost"
                      @click="s.output = sm.settingsOptions.output"
                    >
                      {{ t('settings.reset') }}
                    </UiButton>
                  </div>
                  <div class="flex flex-wrap gap-1.5">
                    <button
                      v-for="token in templateTokens"
                      :key="token"
                      type="button"
                      class="rounded-md border border-line-3 bg-surface-2 px-2 py-1 font-mono text-xs text-fg-3 hover:border-accent hover:text-accent"
                      @click="addToken(token)"
                    >
                      {{ token }}
                    </button>
                  </div>
                  <p class="text-xs text-muted">
                    {{ t('settings.templatePreview') }}
                    <span class="font-mono text-fg-3">{{
                      templatePreview
                    }}</span>
                  </p>
                </div>
              </SettingRow>
              <SettingRow
                :label="t('settings.byArtist')"
                :description="t('settings.byArtistHint')"
              >
                <UiSwitch
                  v-model="s.organize_by_artist"
                  :aria-label="t('settings.byArtist')"
                />
              </SettingRow>
              <SettingRow
                :label="t('settings.byAlbum')"
                :description="t('settings.byAlbumHint')"
              >
                <UiSwitch
                  v-model="s.organize_by_album"
                  :aria-label="t('settings.byAlbum')"
                />
              </SettingRow>
              <SettingRow
                :label="t('settings.matchFolderCase')"
                :description="t('settings.matchFolderCaseHint')"
              >
                <UiSwitch
                  v-model="s.match_folder_case"
                  :aria-label="t('settings.matchFolderCase')"
                />
              </SettingRow>
              <SettingRow
                :label="t('settings.overwrite')"
                :description="t('settings.overwriteHint')"
              >
                <UiSwitch
                  v-model="s.overwrite_existing_files"
                  :aria-label="t('settings.overwrite')"
                />
              </SettingRow>
              <SettingRow
                v-if="s.overwrite_existing_files"
                :label="t('settings.overwriteKeepBetter')"
                :description="t('settings.overwriteKeepBetterHint')"
              >
                <UiSwitch
                  v-model="s.overwrite_keep_better"
                  :aria-label="t('settings.overwriteKeepBetter')"
                />
              </SettingRow>
              <SettingRow
                :label="t('settings.completeAlbums')"
                :description="t('settings.completeAlbumsHint')"
              >
                <UiSwitch
                  v-model="s.artist_watch_complete_albums"
                  :aria-label="t('settings.completeAlbums')"
                />
              </SettingRow>
              <SettingRow
                :label="t('settings.artistWatchDeezer')"
                :description="t('settings.artistWatchDeezerHint')"
              >
                <UiSwitch
                  v-model="s.artist_watch_deezer"
                  :aria-label="t('settings.artistWatchDeezer')"
                />
              </SettingRow>
              <SettingRow
                :label="t('settings.artistWatchMusicbrainz')"
                :description="t('settings.artistWatchMusicbrainzHint')"
              >
                <UiSwitch
                  v-model="s.artist_watch_musicbrainz"
                  :aria-label="t('settings.artistWatchMusicbrainz')"
                />
              </SettingRow>
              <SettingRow
                v-if="s.artist_watch_musicbrainz"
                :label="t('settings.artistWatchKinds')"
                :description="t('settings.artistWatchKindsHint')"
                stacked
              >
                <div class="flex flex-wrap gap-2">
                  <button
                    v-for="kind in MUSICBRAINZ_KINDS"
                    :key="kind"
                    type="button"
                    class="inline-flex h-8 items-center gap-1.5 rounded-full px-3 text-[13px] font-medium transition-colors"
                    :class="
                      musicbrainzKinds.includes(kind)
                        ? 'bg-fg text-bg'
                        : 'bg-surface-2 text-fg-3 hover:bg-raised'
                    "
                    :aria-pressed="musicbrainzKinds.includes(kind)"
                    @click="
                      s.artist_watch_musicbrainz_kinds = toggledKinds(
                        musicbrainzKinds,
                        kind
                      )
                    "
                  >
                    <AppIcon
                      v-if="musicbrainzKinds.includes(kind)"
                      name="check"
                      :size="14"
                    />
                    {{ t(`artistReleases.kind.${kind}`) }}
                  </button>
                </div>
              </SettingRow>
              <SettingRow
                :label="t('settings.m3u')"
                :description="t('settings.m3uHint')"
              >
                <UiSwitch
                  v-model="s.generate_m3u"
                  :aria-label="t('settings.m3u')"
                />
              </SettingRow>
              <!-- The cover is saved next to the .m3u, so it only has
                   somewhere to go while playlist files are written. -->
              <SettingRow
                v-if="s.generate_m3u"
                :label="t('settings.playlistCover')"
                :description="t('settings.playlistCoverHint')"
              >
                <UiSwitch
                  v-model="s.download_cover_art_playlists"
                  :aria-label="t('settings.playlistCover')"
                />
              </SettingRow>
              <!-- Same check as the Doctor's and the Maintenance page's. -->
              <SettingRow
                stacked
                :label="t('covers.settingsLabel')"
                :description="t('covers.hint')"
              >
                <CoverUpgradePanel compact />
              </SettingRow>
              <!-- Saved once, the first time an artist's page is opened;
                   the artist edit modal can always pick either by hand. -->
              <SettingRow
                id="artist-photos"
                :label="t('settings.artistCover')"
                :description="t('settings.artistCoverHint')"
              >
                <UiSwitch
                  v-model="s.download_cover_art_artist"
                  :aria-label="t('settings.artistCover')"
                />
              </SettingRow>
              <SettingRow
                :label="t('settings.artistCoverBanner')"
                :description="t('settings.artistCoverBannerHint')"
              >
                <UiSwitch
                  v-model="s.download_cover_art_artist_banner"
                  :aria-label="t('settings.artistCoverBanner')"
                />
              </SettingRow>
            </SettingGroup>

            <!-- Music videos (issue #680, downtify/downloads/music_video.py) -->
            <SettingGroup :title="t('settings.musicVideosGroup')">
              <SettingRow
                :label="t('settings.musicVideos')"
                :description="t('settings.musicVideosHint')"
              >
                <UiSwitch
                  v-model="s.download_music_videos"
                  :aria-label="t('settings.musicVideos')"
                />
              </SettingRow>
              <SettingRow
                v-if="s.download_music_videos"
                :label="t('settings.musicVideoName')"
                :description="
                  t('settings.musicVideoNameHint', {
                    variables: MUSIC_VIDEO_VARIABLES,
                  })
                "
                stacked
              >
                <UiInput
                  v-model="s.music_video_name"
                  class="w-full"
                  mono
                  :aria-label="t('settings.musicVideoName')"
                  placeholder="{filename}-video"
                />
              </SettingRow>
              <SettingRow
                v-if="s.download_music_videos"
                :label="t('settings.musicVideoFormat')"
                :description="t('settings.musicVideoFormatHint')"
              >
                <UiSegmented
                  v-model="s.music_video_format"
                  show-labels
                  :options="[
                    { value: 'mp4', label: 'MP4' },
                    { value: 'mkv', label: 'MKV' },
                  ]"
                />
              </SettingRow>
              <SettingRow
                v-if="s.download_music_videos"
                :label="t('settings.musicVideoQuality')"
                :description="t('settings.musicVideoQualityHint')"
              >
                <UiSelect
                  v-model="s.music_video_quality"
                  :options="musicVideoQualityOptions"
                  :label="t('settings.musicVideoQuality')"
                />
              </SettingRow>
              <!-- These three also steer the music videos for older songs
                   (Maintenance), so they show with the switch off too. -->
              <SettingRow
                :label="t('settings.musicVideoShared')"
                :description="t('settings.musicVideoSharedHint')"
              >
                <UiSelect
                  v-model="s.music_video_shared"
                  :options="musicVideoSharedOptions"
                  :label="t('settings.musicVideoShared')"
                />
              </SettingRow>
              <SettingRow
                :label="t('settings.musicVideoLyric')"
                :description="t('settings.musicVideoLyricHint')"
              >
                <UiSwitch
                  v-model="s.music_video_lyric_videos"
                  :aria-label="t('settings.musicVideoLyric')"
                />
              </SettingRow>
              <SettingRow
                :label="t('settings.musicVideoArtists')"
                :description="t('settings.musicVideoArtistsHint')"
                stacked
              >
                <ArtistPicker
                  v-model="s.music_video_artists"
                  :label="t('settings.musicVideoArtists')"
                />
              </SettingRow>
            </SettingGroup>

            <SettingGroup :title="t('settings.pacingGroup')">
              <SettingRow
                :label="t('downloadPolicy.budget')"
                :description="t('downloadPolicy.budgetHelp')"
                stacked
              >
                <PresetPicker
                  :model-value="s.download_retry_budget_minutes"
                  :presets="[0, 30, 60, 120]"
                  :min="0"
                  :max="1440"
                  unit="min"
                  :format="
                    (v) => (v === 0 ? t('settings.unlimited') : `${v} min`)
                  "
                  :custom-label="t('settings.custom')"
                  @update:model-value="
                    (v) =>
                      (s.download_retry_budget_minutes = Math.max(
                        0,
                        Math.min(1440, Number(v) || 0)
                      ))
                  "
                />
              </SettingRow>
              <SettingRow
                :label="t('settings.parallel')"
                :description="t('settings.parallelHint')"
                stacked
              >
                <PresetPicker
                  :model-value="s.max_parallel_downloads"
                  :presets="sm.settingsOptions.max_parallel_downloads_presets"
                  :min="sm.settingsOptions.max_parallel_downloads_min"
                  :max="sm.settingsOptions.max_parallel_downloads_max"
                  :custom-label="t('settings.custom')"
                  @update:model-value="
                    (v) =>
                      (s.max_parallel_downloads = clampParallelDownloads(v))
                  "
                />
              </SettingRow>
              <SettingRow
                :label="t('settings.maintenanceSlots')"
                :description="t('settings.maintenanceSlotsHint')"
              >
                <UiSelect
                  v-model="s.maintenance_download_slots"
                  :options="maintenanceSlotOptions"
                  :label="t('settings.maintenanceSlots')"
                />
              </SettingRow>
              <SettingRow
                :label="t('settings.delay')"
                :description="t('settings.delayHint')"
                stacked
              >
                <PresetPicker
                  :model-value="s.download_delay_seconds"
                  :presets="sm.settingsOptions.download_delay_seconds_presets"
                  :min="sm.settingsOptions.download_delay_seconds_min"
                  :max="sm.settingsOptions.download_delay_seconds_max"
                  unit="s"
                  :format="(v) => `${v}s`"
                  :custom-label="t('settings.custom')"
                  @update:model-value="
                    (v) =>
                      (s.download_delay_seconds = clampDownloadDelaySeconds(v))
                  "
                />
              </SettingRow>
              <SettingRow
                :label="t('settings.maxDuration')"
                :description="t('settings.maxDurationHint')"
                stacked
              >
                <PresetPicker
                  :model-value="s.max_track_duration_seconds"
                  :presets="
                    sm.settingsOptions.max_track_duration_seconds_presets
                  "
                  :min="sm.settingsOptions.max_track_duration_seconds_min"
                  :max="sm.settingsOptions.max_track_duration_seconds_max"
                  unit="s"
                  :format="
                    (v) =>
                      v === 0
                        ? t('settings.unlimited')
                        : `${Math.round(v / 60)} min`
                  "
                  :custom-label="t('settings.custom')"
                  @update:model-value="
                    (v) =>
                      (s.max_track_duration_seconds =
                        clampTrackDurationSeconds(v))
                  "
                />
              </SettingRow>
              <SettingRow
                :label="t('settings.syncDelay')"
                :description="t('settings.syncDelayHint')"
                stacked
              >
                <PresetPicker
                  :model-value="s.external_sync_delay_seconds"
                  :presets="
                    sm.settingsOptions.external_sync_delay_seconds_presets
                  "
                  :min="sm.settingsOptions.external_sync_delay_seconds_min"
                  :max="sm.settingsOptions.external_sync_delay_seconds_max"
                  unit="s"
                  :format="(v) => `${v}s`"
                  :custom-label="t('settings.custom')"
                  @update:model-value="
                    (v) =>
                      (s.external_sync_delay_seconds =
                        clampExternalSyncDelaySeconds(v))
                  "
                />
              </SettingRow>
            </SettingGroup>
            <SettingGroup
              v-if="auth.isAdmin.value"
              :title="t('settings.quietGroup')"
              :description="t('settings.quietGroupHint')"
            >
              <SettingRow :label="t('settings.quietOn')">
                <UiSwitch
                  v-model="s.quiet_hours.enabled"
                  :aria-label="t('settings.quietOn')"
                />
              </SettingRow>
              <template v-if="s.quiet_hours.enabled">
                <SettingRow
                  :label="t('settings.quietTime')"
                  :description="t('settings.quietTimeHint')"
                >
                  <div class="flex items-end gap-2">
                    <UiInput
                      v-model="s.quiet_hours.start"
                      type="time"
                      class="w-32"
                      required
                      :label="t('settings.quietFrom')"
                    />
                    <UiInput
                      v-model="s.quiet_hours.end"
                      type="time"
                      class="w-32"
                      required
                      :label="t('settings.quietUntil')"
                    />
                  </div>
                </SettingRow>
                <SettingRow
                  :label="t('settings.quietWatches')"
                  :description="t('settings.quietWatchesHint')"
                >
                  <UiSwitch
                    v-model="s.quiet_hours.watches"
                    :aria-label="t('settings.quietWatches')"
                  />
                </SettingRow>
                <SettingRow
                  :label="t('settings.quietJobs')"
                  :description="t('settings.quietJobsHint')"
                >
                  <UiSwitch
                    v-model="s.quiet_hours.jobs"
                    :aria-label="t('settings.quietJobs')"
                  />
                </SettingRow>
              </template>
            </SettingGroup>
          </template>

          <!-- Tags, art, lyrics -->
          <template v-else-if="section === 'tags'">
            <SettingGroup :title="t('settings.artGroup')">
              <SettingRow
                :label="t('settings.coverArt')"
                :description="t('settings.coverArtHint')"
              >
                <UiSwitch
                  v-model="s.download_cover_art"
                  :aria-label="t('settings.coverArt')"
                />
              </SettingRow>
              <SettingRow
                v-if="s.download_cover_art"
                :label="t('settings.coverSize')"
                :description="coverSizeHint"
                stacked
              >
                <PresetPicker
                  :model-value="s.cover_resolution"
                  :floor="coverFloor"
                  :floor-title="
                    t('settings.coverSizeRaisedShort', { px: coverFloor })
                  "
                  :presets="sm.settingsOptions.cover_resolution_presets"
                  :min="sm.settingsOptions.cover_resolution_min"
                  :max="sm.settingsOptions.cover_resolution_max"
                  unit="px"
                  :custom-label="t('settings.custom')"
                  @update:model-value="
                    (v) => (s.cover_resolution = clampCoverResolution(v))
                  "
                />
              </SettingRow>
              <SettingRow
                v-if="s.download_cover_art"
                :label="t('settings.coverMin')"
                :description="t('settings.coverMinHint')"
                stacked
              >
                <PresetPicker
                  :model-value="s.cover_min_resolution || 0"
                  :presets="sm.settingsOptions.cover_min_resolution_presets"
                  :min="0"
                  :max="3000"
                  unit="px"
                  :custom-label="t('settings.custom')"
                  :format="(v) => (v ? String(v) : t('settings.coverMinOff'))"
                  @update:model-value="(v) => (s.cover_min_resolution = v)"
                />
              </SettingRow>
              <SettingRow
                v-if="s.download_cover_art"
                :label="t('settings.coverLargest')"
                :description="t('settings.coverLargestHint')"
              >
                <UiSwitch
                  v-model="s.cover_largest"
                  :aria-label="t('settings.coverLargest')"
                />
              </SettingRow>
            </SettingGroup>
            <SettingGroup :title="t('settings.lyricsGroup')">
              <SettingRow
                :label="t('settings.lyrics')"
                :description="t('settings.lyricsHint')"
              >
                <UiSwitch
                  v-model="s.download_lyrics"
                  :aria-label="t('settings.lyrics')"
                />
              </SettingRow>
              <SettingRow
                v-if="s.download_lyrics"
                :label="t('settings.lyricsSyncedOnly')"
                :description="t('settings.lyricsSyncedOnlyHint')"
              >
                <UiSwitch
                  v-model="s.lyrics_synced_only"
                  :aria-label="t('settings.lyricsSyncedOnly')"
                />
              </SettingRow>
              <SettingRow
                v-if="s.download_lyrics"
                :label="t('settings.lyricsLrcBeside')"
                :description="t('settings.lyricsLrcBesideHint')"
              >
                <UiSwitch
                  v-model="s.lyrics_lrc_beside"
                  :aria-label="t('settings.lyricsLrcBeside')"
                />
              </SettingRow>
              <SettingRow
                v-if="s.download_lyrics && !s.lyrics_lrc_beside"
                :label="t('settings.lyricsLrcFolder')"
                :description="t('settings.lyricsLrcFolderHint')"
                stacked
              >
                <PathSuggestInput
                  v-model="s.lyrics_lrc_dir"
                  :placeholder="t('settings.lyricsLrcFolderPlaceholder')"
                />
              </SettingRow>
              <SettingRow
                v-if="s.download_lyrics"
                :label="t('settings.lyricsProviders')"
                :description="t('settings.lyricsProvidersHint')"
                stacked
              >
                <LyricsOrder
                  v-model="s.lyrics_providers"
                  class="-mx-4 w-full"
                />
              </SettingRow>
            </SettingGroup>
            <SettingGroup :title="t('settings.idsGroup')">
              <SettingRow
                :label="t('settings.isrc')"
                :description="t('settings.isrcHint')"
              >
                <UiSwitch
                  v-model="s.write_isrc"
                  :aria-label="t('settings.isrc')"
                />
              </SettingRow>
              <SettingRow
                :label="t('settings.acoustid')"
                :description="t('settings.acoustidHint')"
              >
                <UiSwitch
                  v-model="s.acoustid_enabled"
                  :aria-label="t('settings.acoustid')"
                />
              </SettingRow>
              <AcoustidSettings v-if="s.acoustid_enabled" />
            </SettingGroup>
            <SettingGroup :title="t('settings.loudnessGroup')">
              <SettingRow
                :label="t('settings.replaygain')"
                :description="t('settings.replaygainHint')"
              >
                <UiSwitch
                  v-model="s.write_replaygain"
                  :aria-label="t('settings.replaygain')"
                />
              </SettingRow>
            </SettingGroup>
          </template>

          <!-- Navidrome -->
          <template v-else-if="section === 'navidrome'">
            <SettingGroup
              :title="t('settings.navidromeTitle')"
              :description="t('settings.navidromeHint')"
            >
              <SettingRow
                :label="t('settings.navidromeEnabled')"
                :description="t('settings.navidromeEnabledHint')"
              >
                <UiSwitch
                  v-model="s.navidrome.enabled"
                  :aria-label="t('settings.navidromeEnabled')"
                />
              </SettingRow>
              <template v-if="s.navidrome.enabled">
                <div class="grid gap-4 px-5 py-4 sm:grid-cols-2">
                  <UiInput
                    v-model.trim="s.navidrome.url"
                    class="sm:col-span-2"
                    :label="t('settings.navidromeUrl')"
                    placeholder="http://navidrome:4533"
                    type="url"
                    :error="needsValue(s.navidrome.url)"
                  />
                  <UiInput
                    v-model.trim="s.navidrome.username"
                    :label="t('settings.navidromeUser')"
                    autocomplete="username"
                    :error="needsValue(s.navidrome.username)"
                  />
                  <UiInput
                    v-model="s.navidrome.password"
                    :label="t('settings.navidromePassword')"
                    type="password"
                    autocomplete="current-password"
                    :error="needsValue(s.navidrome.password)"
                  />
                  <UiInput
                    v-model.trim="s.navidrome.admin_username"
                    :label="t('settings.navidromeAdminUser')"
                    :hint="t('settings.navidromeAdminHint')"
                  />
                  <UiInput
                    v-model="s.navidrome.admin_password"
                    :label="t('settings.navidromeAdminPassword')"
                    type="password"
                  />
                </div>
                <div class="px-5 py-4">
                  <ConnectionTest
                    kind="navidrome"
                    :config="s.navidrome"
                    :url="s.navidrome.url"
                  />
                </div>
                <SettingRow
                  :label="t('settings.navidromeSync')"
                  :description="t('settings.navidromeSyncHint')"
                >
                  <UiSwitch
                    v-model="s.sync_navidrome"
                    :aria-label="t('settings.navidromeSync')"
                  />
                </SettingRow>
                <SettingRow :label="t('settings.navidromePublic')">
                  <UiSwitch
                    v-model="s.navidrome.public_playlist"
                    :aria-label="t('settings.navidromePublic')"
                  />
                </SettingRow>
                <SettingRow
                  :label="t('settings.navidromeM3uImport')"
                  :description="t('settings.navidromeM3uImportHint')"
                >
                  <UiSwitch
                    v-model="s.navidrome.m3u_import"
                    :aria-label="t('settings.navidromeM3uImport')"
                  />
                </SettingRow>
                <SettingRow
                  :label="t('settings.navidromeScanWhenIdle')"
                  :description="t('settings.navidromeScanWhenIdleHint')"
                >
                  <UiSwitch
                    v-model="s.navidrome.scan_when_idle"
                    :aria-label="t('settings.navidromeScanWhenIdle')"
                  />
                </SettingRow>
                <SettingRow
                  :label="t('settings.discoverNavidromePlays')"
                  :description="t('settings.discoverNavidromePlaysHint')"
                >
                  <UiSwitch
                    v-model="s.discover_navidrome_plays"
                    :aria-label="t('settings.discoverNavidromePlays')"
                  />
                </SettingRow>
              </template>
            </SettingGroup>
            <SettingGroup
              v-if="s.navidrome.enabled"
              :title="t('settings.ratingsGroup')"
            >
              <SettingRow
                :label="t('settings.ratingsMoved')"
                :description="t('settings.ratingsMovedHint')"
              >
                <UiButton
                  variant="ghost"
                  size="sm"
                  :to="{ name: 'Maintenance', hash: '#ratings' }"
                  icon-right="arrow-up-right"
                >
                  {{ t('settings.ratingsOpenMaintenance') }}
                </UiButton>
              </SettingRow>
            </SettingGroup>
          </template>

          <!-- Library -->
          <template v-else-if="section === 'library'">
            <SettingGroup :title="t('settings.libraryGroup')">
              <SettingRow
                :label="t('settings.coverCache')"
                :description="t('settings.coverCacheHint')"
              >
                <UiSwitch
                  v-model="s.cache_cover_art"
                  :aria-label="t('settings.coverCache')"
                />
              </SettingRow>
              <SettingRow
                :label="t('settings.allowPlaylistSharing')"
                :description="t('settings.allowPlaylistSharingHint')"
              >
                <UiSwitch
                  v-model="s.allow_playlist_sharing"
                  :aria-label="t('settings.allowPlaylistSharing')"
                />
              </SettingRow>
              <SettingRow
                :label="t('settings.perUserLibrary')"
                :description="t('settings.perUserLibraryHint')"
              >
                <UiSwitch
                  v-model="s.per_user_library"
                  :aria-label="t('settings.perUserLibrary')"
                />
              </SettingRow>
              <SettingRow
                :label="t('settings.userFolders')"
                :description="t('settings.userFoldersHint')"
              >
                <UiSwitch
                  v-model="s.user_folders"
                  :aria-label="t('settings.userFolders')"
                />
              </SettingRow>
              <SettingRow
                :label="t('settings.reconcile')"
                :description="t('settings.reconcileHint')"
                stacked
              >
                <UiButton
                  variant="secondary"
                  icon="wand"
                  :loading="reconciling"
                  @click="reconcile"
                >
                  {{ t('settings.reconcileButton') }}
                </UiButton>
                <p
                  v-if="reconcileResult"
                  class="text-[13px]"
                  :class="reconcileFailed ? 'text-danger' : 'text-accent'"
                >
                  {{ reconcileResult }}
                </p>
              </SettingRow>
            </SettingGroup>
            <SettingGroup v-if="auth.isAdmin.value" :title="t('doctor.title')">
              <SettingRow
                :label="t('settings.doctorMoved')"
                :description="t('settings.doctorMovedHint')"
              >
                <UiButton
                  variant="ghost"
                  size="sm"
                  :to="{ name: 'Maintenance', hash: '#doctor' }"
                  icon-right="arrow-up-right"
                >
                  {{ t('settings.ratingsOpenMaintenance') }}
                </UiButton>
              </SettingRow>
            </SettingGroup>
            <SettingGroup
              :title="t('settings.primaryLibrary')"
              :description="t('settings.primaryLibraryHint')"
            >
              <label class="grid gap-2 px-5 py-4 text-sm">
                {{ t('settings.primaryLibrary') }}
                <select
                  v-model="s.external_library.primary_folder"
                  class="rounded-lg border border-line-3 bg-surface-2 p-2"
                >
                  <option value="">Downtify</option>
                  <option
                    v-for="folder in s.external_library.folders"
                    :key="folder"
                    :value="folder"
                  >
                    {{ folder }}
                  </option>
                </select>
              </label>
            </SettingGroup>
            <ExternalLibrarySettings />
          </template>

          <!-- Apps: pairing, sign-in, the server's name -->
          <template v-else-if="section === 'users'">
            <div class="flex min-w-0 flex-col gap-8">
              <UsersSettings />
              <HiddenLibrarySettings />
            </div>
          </template>

          <template v-else-if="section === 'activity'">
            <ActivitySettings />
          </template>

          <template v-else-if="section === 'notifications'">
            <NotificationSettings />
          </template>

          <template v-else-if="section === 'server'">
            <SettingGroup
              :title="t('settings.networkGroup')"
              :description="t('settings.networkHint')"
            >
              <ServerPortSetting />
            </SettingGroup>
            <BackupSettings />
          </template>

          <template v-else-if="section === 'apps'">
            <AppsSettings />
          </template>

          <!-- About -->
          <template v-else-if="section === 'about'">
            <div
              class="flex items-center gap-4 rounded-panel border border-line-2 bg-surface p-6"
            >
              <AppLogo :size="56" />
              <div class="min-w-0">
                <p class="text-display text-2xl font-bold">Downtify</p>
                <p class="tabular text-sm text-muted">
                  {{ t('settings.version', { version: version || '—' }) }}
                </p>
              </div>
              <UiButton
                v-if="update?.update_available"
                variant="primary"
                icon="sparkle"
                class="ml-auto"
                :href="update.release_url"
              >
                {{
                  t('nav.updateAvailable', { version: update.latest_version })
                }}
              </UiButton>
              <UiBadge
                v-else-if="update"
                tone="accent"
                icon="check"
                class="ml-auto"
              >
                {{ t('settings.upToDate') }}
              </UiBadge>
            </div>
            <SettingGroup>
              <SettingRow
                :label="t('whatsNew.reopen')"
                :description="t('whatsNew.reopenHint')"
              >
                <UiButton variant="ghost" icon="sparkle" @click="whatsNew.show">
                  {{ t('whatsNew.reopen') }}
                </UiButton>
              </SettingRow>
              <SettingRow
                :label="t('settings.source')"
                :description="t('settings.sourceHint')"
              >
                <UiButton
                  variant="ghost"
                  icon="arrow-up-right"
                  href="https://github.com/henriquesebastiao/downtify"
                >
                  GitHub
                </UiButton>
              </SettingRow>
              <SettingRow
                :label="t('settings.docs')"
                :description="t('settings.docsHint')"
              >
                <UiButton
                  variant="ghost"
                  icon="arrow-up-right"
                  href="https://downtify.henriquesebastiao.com/"
                >
                  {{ t('settings.openDocs') }}
                </UiButton>
              </SettingRow>
              <SettingRow
                v-if="auth.isAdmin.value"
                :label="t('settings.diagnostics')"
                :description="t('settings.diagnosticsHint')"
              >
                <UiButton
                  variant="ghost"
                  icon="download"
                  :href="API.diagnosticsExportURL()"
                >
                  {{ t('settings.diagnosticsDownload') }}
                </UiButton>
              </SettingRow>
            </SettingGroup>
            <SettingGroup
              :title="t('settings.supportTitle')"
              :description="t('settings.supportHint')"
            >
              <SettingRow
                :label="t('settings.supportSponsor')"
                :description="t('settings.supportSponsorHint')"
              >
                <UiButton
                  icon="heart"
                  href="https://github.com/sponsors/henriquesebastiao"
                >
                  {{ t('settings.supportSponsorButton') }}
                </UiButton>
              </SettingRow>
              <SettingRow
                :label="t('settings.supportCoffee')"
                :description="t('settings.supportCoffeeHint')"
              >
                <UiButton
                  icon="coffee"
                  href="https://www.buymeacoffee.com/henriquesebastiao"
                >
                  {{ t('settings.supportCoffeeButton') }}
                </UiButton>
              </SettingRow>
              <SettingRow
                :label="t('settings.supportStar')"
                :description="t('settings.supportStarHint')"
              >
                <UiButton
                  variant="ghost"
                  icon="star"
                  href="https://github.com/henriquesebastiao/downtify"
                >
                  {{ t('settings.supportStarButton') }}
                </UiButton>
              </SettingRow>
              <SettingRow
                :label="t('settings.supportFeedback')"
                :description="t('settings.supportFeedbackHint')"
              >
                <UiButton
                  variant="ghost"
                  icon="message"
                  href="https://github.com/henriquesebastiao/downtify/issues/new/choose"
                >
                  {{ t('settings.supportFeedbackButton') }}
                </UiButton>
              </SettingRow>
              <SettingRow
                :label="t('settings.supportTranslate')"
                :description="t('settings.supportTranslateHint')"
              >
                <UiButton
                  variant="ghost"
                  icon="globe"
                  href="https://downtify.henriquesebastiao.com/features/internationalization/#contributing-a-translation"
                >
                  {{ t('settings.supportTranslateButton') }}
                </UiButton>
              </SettingRow>
            </SettingGroup>
          </template>
        </div>
      </Transition>
    </div>

    <!-- Save bar -->
    <Transition name="now-playing">
      <div
        v-if="sm.dirty.value || sm.saveErrorText.value"
        class="sticky z-30 mx-auto flex w-full max-w-2xl flex-wrap items-center gap-3 rounded-panel border border-line-3 bg-surface-2/95 py-3 pr-3 pl-5 shadow-float backdrop-blur-xl"
        :class="
          hasTrack
            ? 'bottom-[calc(10rem+env(safe-area-inset-bottom))] md:bottom-28'
            : 'bottom-[calc(5.75rem+env(safe-area-inset-bottom))] md:bottom-6'
        "
        role="status"
      >
        <p
          class="min-w-0 flex-1 text-sm"
          :class="sm.saveErrorText.value ? 'text-danger' : 'text-fg-2'"
        >
          {{ sm.saveErrorText.value || t('settings.unsaved') }}
        </p>
        <UiButton
          variant="plain"
          :disabled="sm.saving.value"
          @click="discard"
          >{{ t('settings.discard') }}</UiButton
        >
        <UiButton
          variant="primary"
          icon="check"
          :loading="sm.saving.value"
          @click="save"
        >
          {{ t('settings.save') }}
        </UiButton>
      </div>
    </Transition>
  </div>
</template>

<script setup>
import GlobalQueueControl from '/src/components/queue/GlobalQueueControl.vue'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import SettingsSearch from '/src/components/settings/SettingsSearch.vue'
import {
  findSettingTarget,
  followSettingTarget,
  jumpState,
  scrollToAnchor,
} from '/src/lib/settingsSearch'
import AppIcon from '/src/components/ui/AppIcon.vue'
import AppLogo from '/src/components/ui/AppLogo.vue'
import UiBadge from '/src/components/ui/UiBadge.vue'
import UiButton from '/src/components/ui/UiButton.vue'
import UiInput from '/src/components/ui/UiInput.vue'
import UiSegmented from '/src/components/ui/UiSegmented.vue'
import UiSelect from '/src/components/ui/UiSelect.vue'
import UiPanelSkeleton from '/src/components/ui/UiPanelSkeleton.vue'
import UiSwitch from '/src/components/ui/UiSwitch.vue'
import ExperimentalBadge from '/src/components/ui/ExperimentalBadge.vue'
import PageHeader from '/src/components/library/PageHeader.vue'
import CookiesCard from '/src/components/settings/CookiesCard.vue'
import YtdlpCard from '/src/components/settings/YtdlpCard.vue'
import AcoustidSettings from '/src/components/settings/AcoustidSettings.vue'
import ArtistPicker from '/src/components/settings/ArtistPicker.vue'
import FormatPicker from '/src/components/settings/FormatPicker.vue'
import { downloadsFormat } from '/src/lib/audioFormats'
import ConnectionTest from '/src/components/settings/ConnectionTest.vue'
import PathSuggestInput from '/src/components/settings/PathSuggestInput.vue'
import PresetPicker from '/src/components/settings/PresetPicker.vue'
import AccountSettings from '/src/components/settings/AccountSettings.vue'
import NormalizationSettings from '/src/components/settings/NormalizationSettings.vue'
import RadioSettings from '/src/components/settings/RadioSettings.vue'
import NavidromeRatings from '/src/components/settings/NavidromeRatings.vue'
import ServerPortSetting from '/src/components/settings/ServerPortSetting.vue'
import { lazyComponent } from '/src/components/ui/lazy'
import SettingGroup from '/src/components/settings/SettingGroup.vue'
import CoverUpgradePanel from '/src/components/covers/CoverUpgradePanel.vue'
import SettingRow from '/src/components/settings/SettingRow.vue'
import SlskdQualityLadder from '/src/components/settings/SlskdQualityLadder.vue'
import YoutubeQualityInfo from '/src/components/settings/YoutubeQualityInfo.vue'
import SourceOrder from '/src/components/settings/SourceOrder.vue'
import { onlyOwnServers as onlyOwnServersEnabled } from '/src/lib/providerOrder'
import LyricsOrder from '/src/components/settings/LyricsOrder.vue'
import API from '/src/model/api'
import { MUSICBRAINZ_KINDS, toggledKinds } from '/src/lib/artistReleases'
import {
  clampCoverResolution,
  clampDownloadDelaySeconds,
  clampExternalSyncDelaySeconds,
  clampParallelDownloads,
  clampTrackDurationSeconds,
  useSettingsManager,
} from '/src/model/settings'
import { usePlayer } from '/src/model/player'
import { useAccount } from '/src/model/account'
import { useAuth } from '/src/model/auth'
import { settingsSectionsFor } from '/src/lib/auth'
import { usePlayerPrefs } from '/src/model/playerPrefs'
import { useTheme } from '/src/model/theme'
import { useUi } from '/src/model/ui'
import { useUpdateCheck } from '/src/model/updateCheck'
import { useWhatsNew } from '/src/model/whatsNew'
import { useI18n } from '/src/i18n'

// Sections only some visits open: loaded when shown, a skeleton meanwhile.
const ExternalLibrarySettings = lazyComponent(
  () => import('/src/components/settings/ExternalLibrarySettings.vue')
)
const ActivitySettings = lazyComponent(
  () => import('/src/components/settings/ActivitySettings.vue')
)
const AppsSettings = lazyComponent(
  () => import('/src/components/settings/AppsSettings.vue')
)
const BackupSettings = lazyComponent(
  () => import('/src/components/settings/BackupSettings.vue')
)
const NotificationSettings = lazyComponent(
  () => import('/src/components/settings/NotificationSettings.vue')
)
const HiddenLibrarySettings = lazyComponent(
  () => import('/src/components/settings/HiddenLibrarySettings.vue')
)
const UsersSettings = lazyComponent(
  () => import('/src/components/settings/UsersSettings.vue')
)

const { t, locale, setLocale, locales } = useI18n()
const route = useRoute()
const router = useRouter()
const sm = useSettingsManager()
const auth = useAuth()
const account = useAccount()
const theme = useTheme()
const { showLyrics, playVideos } = usePlayerPrefs()
// What a music video's file name may use (downtify/downloads/music_video.py).
const MUSIC_VIDEO_VARIABLES = [
  'filename',
  'title',
  'artist',
  'album',
  'track_number',
]
  .map((name) => `{${name}}`)
  .join(' ')
const ui = useUi()
const player = usePlayer()
const update = useUpdateCheck().status
const whatsNew = useWhatsNew()

const hasTrack = computed(() => !!player.currentTrack.value)
const s = sm.settings
// The Downloads format can't be one to avoid (the server drops it too).
const lockedAvoidFormats = computed(() => {
  const own = downloadsFormat(s.value.format)
  return own ? [own] : []
})
// Artist Watch's default MusicBrainz kinds (a watch can pick its own).
const musicbrainzKinds = computed(() =>
  Array.isArray(s.value.artist_watch_musicbrainz_kinds)
    ? s.value.artist_watch_musicbrainz_kinds
    : []
)
// The minimum cover size raises the first cover request too (capped at
// the largest cover size), so cover sizes below it make no difference.
const coverFloor = computed(() =>
  Math.min(
    s.value.cover_min_resolution || 0,
    sm.settingsOptions.cover_resolution_max || 1200
  )
)
const coverSizeHint = computed(() =>
  coverFloor.value > (s.value.cover_resolution || 0)
    ? `${t('settings.coverSizeHint')} ${t('settings.coverSizeRaised', { px: coverFloor.value })}`
    : t('settings.coverSizeHint')
)
// "Slots for maintenance": off (they share Parallel downloads), or 1-8
// slots of their own.
const maintenanceSlotOptions = computed(() => [
  { value: 0, label: t('settings.maintenanceSlotsOff') },
  ...Array.from({ length: 8 }, (_, i) => ({
    value: i + 1,
    label: String(i + 1),
  })),
])
// "Video quality": how tall a music video may be saved.
const musicVideoQualityOptions = computed(() => [
  { value: '720', label: '720p' },
  { value: '1080', label: '1080p' },
  { value: '1440', label: '1440p' },
  { value: '2160', label: '4K' },
  { value: 'best', label: t('settings.musicVideoQualityBest') },
])
// "Same video for several songs": one download and hard links, or a
// download for each song.
const musicVideoSharedOptions = computed(() => [
  { value: 'link', label: t('settings.musicVideoSharedLink') },
  { value: 'download', label: t('settings.musicVideoSharedDownload') },
])
// slskd / Deemix alone: a song they don't have fails (issue #471).
const onlyOwnServers = computed(() =>
  onlyOwnServersEnabled(s.value.audio_providers)
)
const version = localStorage.getItem('version')

// Normal users see General, Apps and About; the rest is the server's,
// an admin's to change.
const sections = computed(() =>
  settingsSectionsFor(
    auth.user.value?.role,
    [
      { id: 'general', icon: 'sliders', label: t('settings.general') },
      {
        id: 'sources',
        icon: 'download',
        label: t('settings.sources'),
        admin: true,
      },
      { id: 'files', icon: 'folder', label: t('settings.files'), admin: true },
      { id: 'tags', icon: 'tag', label: t('settings.tags'), admin: true },
      { id: 'navidrome', icon: 'server', label: 'Navidrome', admin: true },
      {
        id: 'library',
        icon: 'library',
        label: t('settings.library'),
        admin: true,
      },
      {
        id: 'users',
        icon: 'users',
        label: t('settings.users'),
        admin: true,
        accounts: true,
      },
      {
        id: 'activity',
        icon: 'activity',
        label: t('settings.activity'),
        admin: true,
      },
      {
        id: 'notifications',
        icon: 'bell',
        label: t('settings.notifications'),
        admin: true,
      },
      {
        id: 'server',
        icon: 'hard-drive',
        label: t('settings.server'),
        admin: true,
      },
      {
        id: 'apps',
        icon: 'monitor',
        label: t('settings.apps'),
        // The apps themselves are still being built (AppsSettings).
        experimental: true,
      },
      { id: 'about', icon: 'info', label: t('settings.about') },
    ],
    { authDisabled: auth.authDisabled.value }
  )
)

const section = computed(() => {
  const requested = String(route.params.section || '')
  return sections.value.some((item) => item.id === requested)
    ? requested
    : 'general'
})

// Search box: opens the section, then scrolls to the setting and lights it
// up for a moment. The section's contents swap in with a short animation
// and some load their data first, so it looks for a little while.
const jumps = jumpState()

async function goToSetting(item) {
  const current = jumps.start()
  if (item.section !== section.value) {
    await router.replace({
      name: 'Settings',
      params: { section: item.section },
    })
  }
  if (item.kind === 'section') {
    window.scrollTo({ top: 0, behavior: 'smooth' })
    return
  }
  const texts = [item.text, item.group ? item.where.split(' › ').pop() : '']
  await followSettingTarget(
    () =>
      findSettingTarget(
        document.querySelector(`[data-settings-section="${item.section}"]`),
        texts
      ),
    current
  )
}

// A link to one setting (#artist-photos, from Maintenance → Artist
// pictures): scroll to it and light it up like a search result, once its
// section has loaded. Only on Settings: the page stays mounted while it
// fades out, and the next page's hash (#doctor) is not a setting.
function goToAnchor(hash) {
  const id = String(hash || '').replace(/^#/, '')
  if (!id || jumps.leaving || route.name !== 'Settings') return
  const current = jumps.start()
  scrollToAnchor(
    id,
    () => !jumps.leaving && current() && route.name === 'Settings'
  )
}
onMounted(() => goToAnchor(route.hash))
watch(() => route.hash, goToAnchor)
onBeforeUnmount(() => jumps.leave())

function needsValue(value) {
  return String(value ?? '').trim() ? '' : t('settings.required')
}

const templateTokens = [
  '{artists}',
  '{artist}',
  '{title}',
  '{album}',
  '{tracknumber}',
  '{year}',
  '/',
]

function addToken(token) {
  const current = String(s.value.output || sm.settingsOptions.output)
  const extIndex = current.lastIndexOf('.{output-ext}')
  const base = extIndex >= 0 ? current.slice(0, extIndex) : current
  const sep = token === '/' || base.endsWith('/') ? '' : ' - '
  s.value.output = `${base}${base ? sep : ''}${token}.{output-ext}`
}

const templatePreview = computed(() => {
  const template = String(s.value.output || sm.settingsOptions.output)
  const previewTemplate =
    s.value.format === 'original'
      ? template.replace('.{output-ext}', '')
      : template
  const values = {
    '{artists}': 'Kenji Aoki, Mira Kovač',
    '{artist}': 'Kenji Aoki',
    '{title}': 'Harbor Lights',
    '{album}': 'Glass Harbor',
    '{tracknumber}': '01',
    '{year}': '2025',
    '{output-ext}': s.value.format || 'mp3',
  }
  return Object.entries(values).reduce(
    (text, [token, value]) => text.split(token).join(value),
    previewTemplate
  )
})

async function save() {
  if (!String(s.value.output || '').trim())
    s.value.output = sm.settingsOptions.output
  const ok = await sm.saveSettings()
  if (ok) ui.toast(t('settings.saved'), { kind: 'success' })
}

function discard() {
  sm.reset()
  sm.saveErrorText.value = ''
}

function openShortcuts() {
  window.dispatchEvent(new KeyboardEvent('keydown', { key: '?' }))
}

const reconciling = ref(false)
const reconcileResult = ref('')
const reconcileFailed = ref(false)

async function reconcile() {
  reconciling.value = true
  reconcileResult.value = ''
  reconcileFailed.value = false
  try {
    const { data } = await API.reconcileLibrary()
    const parts = []
    if (data.paths_updated)
      parts.push(t('settings.reconcilePaths', { count: data.paths_updated }))
    if (data.pruned_stale)
      parts.push(t('settings.reconcilePruned', { count: data.pruned_stale }))
    if (data.content_keys_backfilled) {
      parts.push(
        t('settings.reconcileIndexed', { count: data.content_keys_backfilled })
      )
    }
    const refreshed = data.playlists_affected || []
    if (refreshed.length && (data.refresh_m3u || data.refresh_navidrome)) {
      parts.push(
        t('settings.reconcilePlaylists', { playlists: refreshed.join(', ') })
      )
    }
    reconcileResult.value = parts.length
      ? parts.join(' ')
      : t('settings.reconcileNone')
  } catch {
    reconcileFailed.value = true
    reconcileResult.value = t('settings.reconcileError')
  } finally {
    reconciling.value = false
  }
}

onBeforeRouteLeave(async (to) => {
  if (!sm.dirty.value || to.name === 'Settings') return true
  const leave = await ui.confirm({
    title: t('settings.leaveTitle'),
    body: t('settings.leaveBody'),
    confirmLabel: t('settings.discard'),
    danger: true,
  })
  if (leave) sm.reset()
  return leave
})
</script>
