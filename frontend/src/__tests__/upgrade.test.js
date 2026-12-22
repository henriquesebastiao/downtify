import { describe, expect, it } from 'vitest'

import {
  ARTWORK_SIZES,
  CATEGORIES,
  MAX_PICKED_VIDEOS,
  artworkSizeFromDetail,
  byteProgress,
  canCancel,
  canPause,
  canResume,
  canScan,
  defaultSelection,
  deezerRecordingId,
  filterVideoFinds,
  foundCategories,
  groupJobs,
  downloadsFor,
  groupVideoFinds,
  besideLive,
  isBusy,
  isVideoCheck,
  isVideoFiles,
  isVideoLookup,
  isWaitingToStart,
  normalizeStatus,
  pickFiles,
  pickedState,
  queuedBytes,
  runLabels,
  scanProgress,
  selectedTrackCount,
  toggleCategory,
  trackProgress,
  flaggedReason,
  videoCheckScan,
  videoDownloadScan,
  videoFilesScan,
  videoLiveScan,
  videoLookupScan,
} from '/src/lib/upgrade'

const counts = (over = {}) => normalizeStatus({ counts: over }).counts

describe('explicit recording links', () => {
  it('accepts only exact Deezer track links', () => {
    expect(
      deezerRecordingId(
        'https://www.deezer.com/fr/track/61542538?utm_source=test'
      )
    ).toBe('61542538')
    expect(deezerRecordingId('https://deezer.com/track/42')).toBe('42')
    for (const url of [
      'https://evil.test/track/42',
      'https://www.deezer.com/album/42',
      'http://deezer.com/track/42',
      'https://user:secret@deezer.com/track/42',
      'https://deezer.com/track/0',
    ])
      expect(deezerRecordingId(url)).toBe('')
  })
})

describe('optional Deemix recording replacement', () => {
  it('keeps native categories unchanged and selects audio only when found', () => {
    expect(CATEGORIES).toEqual(['artwork', 'lyrics', 'metadata'])
    const summary = normalizeStatus({
      summary: { categories: { audio: 4 }, category_bytes: { audio: 2048 } },
    }).summary
    expect(foundCategories(summary)).toEqual(['audio'])
    expect(defaultSelection(summary)).toEqual(['audio'])
    expect(toggleCategory([], 'audio', true)).toEqual(['audio'])
    expect(queuedBytes(summary)).toBe(2048)
  })
  it('lists a ReplayGain scan like any other opt-in category', () => {
    const summary = normalizeStatus({
      summary: {
        categories: { artwork: 0, replaygain: 7 },
        category_bytes: { replaygain: 4096 },
      },
    }).summary
    expect(foundCategories(summary)).toEqual(['replaygain'])
    expect(defaultSelection(summary)).toEqual(['replaygain'])
    expect(toggleCategory(['replaygain'], 'replaygain', false)).toEqual([])
    expect(selectedTrackCount(summary, ['replaygain'])).toBe(7)
    expect(queuedBytes(summary)).toBe(4096)
  })
  it('exposes deferred cleanup rather than claiming the originals were removed', () => {
    const status = normalizeStatus({
      state: 'paused',
      deemix_available: true,
      finalization_error: 'Original changed; retained',
      replacements: { prepared: 2, removed: 0 },
    })
    expect(status.deemixAvailable).toBe(true)
    expect(status.finalizationError).toContain('retained')
    expect(status.replacements.removed).toBe(0)
  })
})

describe('normalizeStatus', () => {
  it('fills in every field for an empty payload', () => {
    const status = normalizeStatus(null)
    expect(status.state).toBe('idle')
    expect(status.run).toBe(null)
    expect(status.counts.total).toBe(0)
    expect(status.summary.libraryTracks).toBe(0)
    expect(status.options).toEqual({})
  })

  it('maps the snake_case fields the backend sends', () => {
    const status = normalizeStatus({
      state: 'ready',
      run: { id: 3, options: { artwork_min_px: 900 } },
      counts: { total: 12, finished: 4 },
      scan: { scanned: 50, total: 100 },
      summary: {
        categories: { artwork: 12 },
        category_bytes: { artwork: 2048 },
        tracks: 12,
        recently_checked: 9,
        library_tracks: 40,
        library_bytes: 4096,
      },
    })

    expect(status.state).toBe('ready')
    expect(status.counts.total).toBe(12)
    expect(status.summary.categoryBytes.artwork).toBe(2048)
    expect(status.summary.recentlyChecked).toBe(9)
    expect(status.summary.libraryTracks).toBe(40)
    expect(status.options.artwork_min_px).toBe(900)
  })
})

describe('run state', () => {
  it('knows when work is happening', () => {
    expect(isBusy('scanning')).toBe(true)
    expect(isBusy('running')).toBe(true)
    expect(isBusy('paused')).toBe(false)
    expect(isBusy('idle')).toBe(false)
  })

  it('only offers a scan when nothing is running', () => {
    expect(canScan('idle')).toBe(true)
    expect(canScan('done')).toBe(true)
    expect(canScan('running')).toBe(false)
    expect(canScan('scanning')).toBe(false)
  })

  it('offers pause while running and resume while paused', () => {
    expect(canPause('running')).toBe(true)
    expect(canPause('paused')).toBe(false)
    expect(canResume('paused')).toBe(true)
    expect(canResume('running')).toBe(false)
  })

  it('can stop a run that started, but not a scan awaiting confirmation', () => {
    expect(canCancel('running')).toBe(true)
    expect(canCancel('paused')).toBe(true)
    expect(canCancel('ready')).toBe(false)
    expect(canCancel('done')).toBe(false)
  })

  it('waits for confirmation only when the scan found something', () => {
    expect(
      isWaitingToStart(
        normalizeStatus({ state: 'ready', counts: { total: 3 } })
      )
    ).toBe(true)
    expect(
      isWaitingToStart(
        normalizeStatus({ state: 'ready', counts: { total: 0 } })
      )
    ).toBe(false)
    expect(
      isWaitingToStart(
        normalizeStatus({ state: 'running', counts: { total: 3 } })
      )
    ).toBe(false)
  })
})

describe('progress', () => {
  it('counts every finished track, whatever the outcome', () => {
    expect(trackProgress(counts({ total: 8, finished: 2 }))).toEqual({
      done: 2,
      total: 8,
      pct: 25,
    })
  })

  it('is 0% rather than NaN on an empty queue', () => {
    expect(trackProgress(counts({})).pct).toBe(0)
    expect(byteProgress(counts({}), 0).pct).toBe(0)
    expect(scanProgress({ scanned: 0, total: 0 }).pct).toBe(0)
  })

  it('never reports more than 100%', () => {
    expect(trackProgress(counts({ total: 2, finished: 5 })).pct).toBe(100)
  })

  it('tracks bytes through the queue', () => {
    const progress = byteProgress(counts({ processed_bytes: 512 }), 2048)
    expect(progress).toEqual({ done: 512, total: 2048, pct: 25 })
  })

  it('reports scan progress', () => {
    expect(scanProgress({ scanned: 25, total: 200 }).pct).toBe(13)
  })
})

describe('what a scan found', () => {
  const summary = normalizeStatus({
    summary: {
      categories: { artwork: 16921, lyrics: 2104, metadata: 0 },
      category_bytes: { artwork: 90_000, lyrics: 12_000 },
    },
  }).summary

  it('lists only the categories with tracks behind', () => {
    expect(foundCategories(summary)).toEqual(['artwork', 'lyrics'])
  })

  it('pre-ticks everything it found', () => {
    expect(defaultSelection(summary)).toEqual(['artwork', 'lyrics'])
  })

  it('estimates the queue size from the biggest category', () => {
    // A track can need several repairs, so the categories overlap and
    // adding them up would overstate the work.
    expect(queuedBytes(summary)).toBe(90_000)
  })

  it('counts the tracks a selection would touch without double-counting', () => {
    expect(selectedTrackCount(summary, ['artwork', 'lyrics'])).toBe(16921)
    expect(selectedTrackCount(summary, ['lyrics'])).toBe(2104)
    expect(selectedTrackCount(summary, [])).toBe(0)
  })
})

describe('toggleCategory', () => {
  it('adds and removes, keeping the canonical order', () => {
    expect(toggleCategory(['lyrics'], 'artwork', true)).toEqual([
      'artwork',
      'lyrics',
    ])
    expect(toggleCategory(['artwork', 'lyrics'], 'artwork', false)).toEqual([
      'lyrics',
    ])
  })

  it('is idempotent', () => {
    expect(toggleCategory(['artwork'], 'artwork', true)).toEqual(['artwork'])
    expect(toggleCategory([], 'artwork', false)).toEqual([])
  })
})

describe('job rows', () => {
  it('groups by status, in the order the list shows them', () => {
    const groups = groupJobs([
      { file: 'a', status: 'done' },
      { file: 'b', status: 'running' },
      { file: 'c', status: 'failed' },
      { file: 'd', status: 'done' },
      { file: 'e', status: 'nonsense' },
    ])

    expect(groups.map((group) => group.status)).toEqual([
      'running',
      'failed',
      'done',
    ])
    expect(groups[2].jobs).toHaveLength(2)
  })

  it('has nothing to group when there are no jobs', () => {
    expect(groupJobs([])).toEqual([])
    expect(groupJobs(undefined)).toEqual([])
  })

  it('pulls the new cover size out of a detail line', () => {
    expect(artworkSizeFromDetail('artwork 1200px (itunes)')).toBe('1200px')
    expect(artworkSizeFromDetail('lyrics')).toBe('')
    expect(artworkSizeFromDetail(undefined)).toBe('')
  })
})

describe('offered choices', () => {
  it('matches the backend categories', () => {
    expect(CATEGORIES).toEqual(['artwork', 'lyrics', 'metadata'])
  })

  it('offers the sizes the issue asked for', () => {
    expect(ARTWORK_SIZES).toContain(300)
    expect(ARTWORK_SIZES).toContain(600)
    expect(ARTWORK_SIZES).toContain(1200)
  })
})

describe('music videos for older songs', () => {
  const finds = [
    {
      file: 'Nora Vale/Harbor Nights/03 - Night Drive.mp3',
      song_title: 'Night Drive',
      song_artist: 'Nora Vale',
      album: 'Harbor Nights',
      video_title: 'Night Drive (Official Video)',
      video_artist: 'Nora Vale',
    },
    {
      file: 'Tessa Quill/Paper Boats.mp3',
      song_title: 'Paper Boats',
      song_artist: 'Tessa Quill',
      video_title: 'Tessa Quill - Paper Boats',
      video_artist: 'Lighthouse Sessions',
    },
  ]

  it('lists the lookup and the download like any other opt-in run', () => {
    const looked = normalizeStatus({
      summary: { categories: { music_video_lookup: 3 } },
    }).summary
    expect(foundCategories(looked)).toEqual(['music_video_lookup'])
    const picked = normalizeStatus({
      summary: { categories: { music_video: 2 } },
    }).summary
    expect(defaultSelection(picked)).toEqual(['music_video'])
  })

  it('reads how many found videos wait, and why a run paused itself', () => {
    const status = normalizeStatus({
      music_videos_found: 4,
      pause_reason: 'Only 2.0 GB free',
    })
    expect(status.musicVideosFound).toBe(4)
    expect(status.pauseReason).toBe('Only 2.0 GB free')
    expect(normalizeStatus({}).musicVideosFound).toBe(0)
    expect(normalizeStatus({}).pauseReason).toBe('')
  })

  it('reads how many artists the video lookup is limited to', () => {
    expect(normalizeStatus({ music_video_artists: 3 }).musicVideoArtists).toBe(
      3
    )
    expect(normalizeStatus({}).musicVideoArtists).toBe(0)
  })

  it('words a lookup as a lookup: it upgraded nothing', () => {
    const lookup = normalizeStatus({
      state: 'running',
      run: { options: { categories: ['music_video_lookup'] } },
    })
    expect(isVideoLookup(lookup)).toBe(true)
    expect(runLabels(lookup)).toEqual({
      working: 'upgrade.videoLookupWorking',
      paused: 'upgrade.videoLookupPaused',
      done: 'upgrade.videoLookupDone',
      cancelled: 'upgrade.videoLookupCancelled',
      completed: 'upgrade.videoLookupFound',
      skipped: 'upgrade.videoLookupNone',
      failed: 'upgrade.failed',
      queued: 'upgrade.queued',
    })
  })

  it('keeps the upgrade wording for every other run', () => {
    for (const categories of [['music_video'], ['artwork', 'lyrics'], []]) {
      const status = normalizeStatus({ run: { options: { categories } } })
      expect(isVideoLookup(status)).toBe(false)
      expect(runLabels(status)).toMatchObject({
        working: 'upgrade.working',
        paused: 'upgrade.paused',
        done: 'upgrade.done',
        cancelled: 'upgrade.cancelled',
        completed: 'upgrade.completed',
        skipped: 'upgrade.skipped',
      })
    }
    expect(isVideoLookup(normalizeStatus(null))).toBe(false)
    expect(runLabels(normalizeStatus(null)).working).toBe('upgrade.working')
  })

  it('looks up first: that scan downloads nothing', () => {
    expect(videoLookupScan(30)).toEqual({
      recheck_days: 30,
      categories: ['music_video_lookup'],
      start_after_scan: true,
    })
  })

  it('looks up again for the songs whose video was removed', () => {
    expect(videoLookupScan(30, ['a.mp3'])).toEqual({
      recheck_days: 30,
      categories: ['music_video_lookup'],
      start_after_scan: true,
      files: ['a.mp3'],
    })
    expect(videoLookupScan(30, [])).toEqual(videoLookupScan(30))
  })

  it('downloads every found video, or only the songs picked', () => {
    expect(videoDownloadScan()).toEqual({
      categories: ['music_video'],
      start_after_scan: true,
    })
    expect(videoDownloadScan([])).toEqual(videoDownloadScan())
    expect(videoDownloadScan(['a.mp3'])).toEqual({
      categories: ['music_video'],
      start_after_scan: true,
      files: ['a.mp3'],
    })
    // The server reads at most this many picked songs from one request.
    expect(MAX_PICKED_VIDEOS).toBe(1000)
  })

  it('filters the found videos by song, artist or video', () => {
    const files = (query) => filterVideoFinds(finds, query).map((f) => f.file)
    expect(files('')).toHaveLength(2)
    expect(files('  ')).toHaveLength(2)
    expect(files('paper')).toEqual(['Tessa Quill/Paper Boats.mp3'])
    expect(files('NORA')).toEqual([
      'Nora Vale/Harbor Nights/03 - Night Drive.mp3',
    ])
    // The uploader of the video counts too, and the song's album.
    expect(files('lighthouse')).toEqual(['Tessa Quill/Paper Boats.mp3'])
    expect(files('harbor')).toEqual([
      'Nora Vale/Harbor Nights/03 - Night Drive.mp3',
    ])
    expect(files('nothing like it')).toEqual([])
  })

  it('groups the songs one video was found for', () => {
    const album = { file: 'A/1.mp3', album: 'Zeit', video_id: 'zeitzeitzei' }
    const other = { file: 'B/2.mp3', album: 'Mutter', video_id: 'muttermutte' }
    const single = {
      file: 'C/3.mp3',
      album: 'Zeit (Single)',
      video_id: 'zeitzeitzei',
    }
    const groups = groupVideoFinds([album, other, single])
    // Where its first song comes; the video's details are that row's.
    expect(groups).toEqual([
      {
        videoId: 'zeitzeitzei',
        video: album,
        files: ['A/1.mp3', 'C/3.mp3'],
        finds: [album, single],
      },
      {
        videoId: 'muttermutte',
        video: other,
        files: ['B/2.mp3'],
        finds: [other],
      },
    ])
    expect(groupVideoFinds([])).toEqual([])
  })

  it('says when a video is the official one of a song with a live one', () => {
    const live = { file: 'A/1.mp3', video_id: 'zeitzeitzei', beside: 'live' }
    const none = { file: 'B/2.mp3', video_id: 'zeitzeitzei', beside: '' }
    expect(besideLive(groupVideoFinds([live, none])[0])).toBe(true)
    expect(besideLive(groupVideoFinds([none])[0])).toBe(false)
    // From a server without the field.
    expect(besideLive(groupVideoFinds([{ file: 'C/3.mp3' }])[0])).toBe(false)
  })

  it('says whether all, some or none of a group is ticked', () => {
    const files = ['A/1.mp3', 'C/3.mp3']
    expect(pickedState(['x', 'A/1.mp3', 'C/3.mp3'], files)).toBe('all')
    expect(pickedState(['C/3.mp3'], files)).toBe('some')
    expect(pickedState(['x'], files)).toBe('none')
    expect(pickedState(['x'], [])).toBe('none')
  })

  it('counts a video ticked songs share once, unless each downloads its own', () => {
    const finds = [
      { file: 'A/1.mp3', video_id: 'zeitzeitzei' },
      { file: 'C/3.mp3', video_id: 'zeitzeitzei' },
      { file: 'B/2.mp3', video_id: 'muttermutte' },
    ]
    const all = ['A/1.mp3', 'C/3.mp3', 'B/2.mp3']
    expect(downloadsFor(finds, all, 'link')).toBe(2)
    expect(downloadsFor(finds, all, 'download')).toBe(3)
    expect(downloadsFor(finds, ['A/1.mp3', 'x'], 'link')).toBe(1)
    expect(downloadsFor(finds, [], 'link')).toBe(0)
  })

  it('ticks and unticks many songs at once, keeping the others', () => {
    expect(pickFiles(['x'], ['a', 'b'], true)).toEqual(['x', 'a', 'b'])
    expect(pickFiles(['a'], ['a', 'b'], true)).toEqual(['a', 'b'])
    expect(pickFiles(['x', 'a', 'b'], ['a', 'b'], false)).toEqual(['x'])
  })
})

describe('checking the saved music videos', () => {
  it('reads their YouTube titles: nothing is downloaded', () => {
    expect(videoCheckScan(30)).toEqual({
      recheck_days: 30,
      categories: ['music_video_check'],
      start_after_scan: true,
    })
    const found = normalizeStatus({
      summary: { categories: { music_video_check: 5 } },
    }).summary
    expect(foundCategories(found)).toEqual(['music_video_check'])
  })

  it('reads how many saved videos wait for a look', () => {
    expect(
      normalizeStatus({ music_videos_flagged: 2 }).musicVideosFlagged
    ).toBe(2)
    expect(normalizeStatus({}).musicVideosFlagged).toBe(0)
  })

  it('words a check as a check', () => {
    const check = normalizeStatus({
      state: 'running',
      run: { options: { categories: ['music_video_check'] } },
    })
    expect(isVideoCheck(check)).toBe(true)
    expect(isVideoLookup(check)).toBe(false)
    expect(runLabels(check)).toEqual({
      working: 'upgrade.videoCheckWorking',
      paused: 'upgrade.videoCheckPaused',
      done: 'upgrade.videoCheckDone',
      cancelled: 'upgrade.videoCheckCancelled',
      completed: 'upgrade.videoCheckChecked',
      skipped: 'upgrade.videoCheckSkipped',
      failed: 'upgrade.failed',
      queued: 'upgrade.queued',
    })
    expect(isVideoCheck(normalizeStatus(null))).toBe(false)
  })

  it('says why a saved video is listed', () => {
    expect(flaggedReason('other')).toBe('upgrade.videoFlaggedOther')
    expect(flaggedReason('audio')).toBe('upgrade.videoFlaggedAudio')
    expect(flaggedReason('video')).toBe('')
    expect(flaggedReason(undefined)).toBe('')
  })
})

describe('more live videos for songs that have theirs', () => {
  it('looks them up and saves them in one go', () => {
    expect(videoLiveScan(30)).toEqual({
      recheck_days: 30,
      categories: ['music_video_live'],
      start_after_scan: true,
    })
    const found = normalizeStatus({
      summary: { categories: { music_video_live: 2 } },
    }).summary
    expect(foundCategories(found)).toEqual(['music_video_live'])
  })

  it('knows whether they are looked for', () => {
    expect(
      normalizeStatus({ music_video_more_live: true }).musicVideoMoreLive
    ).toBe(true)
    expect(normalizeStatus({}).musicVideoMoreLive).toBe(false)
  })
})

describe('files for media servers next to the saved videos', () => {
  it('writes them for the videos that have none yet, or all again', () => {
    expect(videoFilesScan(30)).toEqual({
      recheck_days: 30,
      categories: ['music_video_files'],
      start_after_scan: true,
    })
    expect(videoFilesScan(30, { all: true }).recheck_days).toBe(0)
    const found = normalizeStatus({
      summary: { categories: { music_video_files: 4 } },
    }).summary
    expect(foundCategories(found)).toEqual(['music_video_files'])
  })

  it('knows whether the files are turned on', () => {
    expect(
      normalizeStatus({ music_video_media_files: true }).musicVideoMediaFiles
    ).toBe(true)
    expect(normalizeStatus({}).musicVideoMediaFiles).toBe(false)
  })

  it('words the run as writing files', () => {
    const files = normalizeStatus({
      state: 'running',
      run: { options: { categories: ['music_video_files'] } },
    })
    expect(isVideoFiles(files)).toBe(true)
    expect(isVideoCheck(files)).toBe(false)
    expect(runLabels(files)).toEqual({
      working: 'upgrade.videoFilesWorking',
      paused: 'upgrade.videoFilesPaused',
      done: 'upgrade.videoFilesDone',
      cancelled: 'upgrade.videoFilesCancelled',
      completed: 'upgrade.videoFilesWritten',
      skipped: 'upgrade.videoFilesSkipped',
      failed: 'upgrade.failed',
      queued: 'upgrade.queued',
    })
    expect(isVideoFiles(normalizeStatus(null))).toBe(false)
  })
})
