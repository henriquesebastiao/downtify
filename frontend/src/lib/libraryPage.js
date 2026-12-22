/**
 * What the Library page shows under its tabs:
 *
 * - `loading`: a skeleton, until the tab's own list is here - or, for a
 *   list that came back empty, until the counts say what that means;
 * - `failed`: nothing could be read, and there is nothing to show;
 * - `empty`: the library has no songs at all;
 * - `no-matches`: the filter left nothing;
 * - `list`: the list. It never waits for another tab's.
 *
 * `loading`/`loaded` are the library's (model/library.js), `ready` whether
 * the tab's own list arrived, `failed` whether the last load failed.
 */
export function libraryPageState({
  tab,
  loading,
  loaded,
  ready,
  failed,
  trackCount,
  playlistCount,
  itemCount,
  filtered,
}) {
  if (itemCount && ready) return 'list'
  if (loading && !(ready && loaded)) return 'loading'
  const playlists = tab === 'playlists'
  if (failed && (!trackCount || (playlists && !loaded))) return 'failed'
  if (!playlists && !trackCount && !playlistCount) return 'empty'
  if (!itemCount && !(playlists && !filtered)) return 'no-matches'
  return 'list'
}

/**
 * Whether the newest songs are what the Tracks tab's list starts with, so
 * they can be shown before the rest of it is here: sorted by date added,
 * newest first ("ascending" is, see TRACK_SORTS), and nothing filtered out.
 */
export function startsWithNewest({ sort, filter, format }) {
  return (
    sort?.key === 'added' &&
    sort.dir !== 'desc' &&
    !String(filter || '').trim() &&
    format === 'all'
  )
}
