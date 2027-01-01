"""Where a downloaded song's file went when it isn't where a watch
recorded it.

A song converted to another format, upgraded, replaced or merged into its
duplicate has a new file under another name, and so may one downloaded
again. Nothing was lost then: the hourly sweep
(:func:`downtify.monitor.core.reconcile_downloaded_tracks`) follows it to
its new file instead of forgetting it, and the Monitor page doesn't list
it as gone.
"""

from __future__ import annotations

from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING, Any, Optional, Sequence

from downtify.library.paths import locate_library_file

if TYPE_CHECKING:
    from downtify.library.track_index import TrackIndex
    from downtify.upgrade.deemix_store import AudioReplacementStore

#: Replacements followed for one song (converted, then upgraded, ...).
_MAX_STEPS = 20


class FileFinder:
    """Looks for songs in the registered library folders. Make one per
    sweep: what replaced what is read once, when first needed."""

    def __init__(
        self,
        download_dir: Path,
        slskd_dir: Optional[Path] = None,
        extra_dirs: Optional[Sequence[Path]] = None,
        *,
        replacements: Optional[AudioReplacementStore] = None,
        track_index: Optional[TrackIndex] = None,
    ) -> None:
        self._dirs = (Path(download_dir), slskd_dir, extra_dirs)
        self._replacements = replacements
        self._track_index = track_index

    @cached_property
    def _aliases(self) -> dict[str, str]:
        store = self._replacements
        return store.path_aliases() if store is not None else {}

    @cached_property
    def _by_track(self) -> dict[str, str]:
        index = self._track_index
        return index.filenames_by_spotify_id() if index is not None else {}

    def exists(self, filename: Any) -> bool:
        return locate_library_file(filename, *self._dirs) is not None

    def replacement(self, filename: str, track_id: str) -> Optional[str]:
        """The file that holds the song of *filename* (which is gone) now:
        the one a finished task replaced it with, else the one the library
        has for *track_id*. ``None`` when there is none on disk."""

        return self._replaced_with(filename) or self._indexed(track_id)

    def _replaced_with(self, filename: str) -> Optional[str]:
        name = filename
        for _step in range(_MAX_STEPS):
            new = self._aliases.get(name)
            if not new:
                return None
            if self.exists(new):
                return new
            name = new
        return None

    def _indexed(self, track_id: str) -> Optional[str]:
        name = self._by_track.get(track_id)
        return name if name and self.exists(name) else None
