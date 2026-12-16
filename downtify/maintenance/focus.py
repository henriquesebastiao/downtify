"""Focus mode: normal downloads wait while the maintenance queue works.

While it is on, normal downloads and watch checks wait and the running
job gets every download slot (:mod:`downtify.maintenance.slots`). It
never starts, queues or moves a job, and it ends by itself once the queue
has been empty for a moment.

Focus has its own hold (``queue_pause.focus_on``) beside the ordinary
pause. A pause the user made before it is taken over while it is on,
because the jobs that download wait for that one too, and put back at its
end. A pause by the disk guard, the slskd outage guard or the Doctor is
never touched.

The state is one saved row (:data:`KEY`). It is written before a pause is
taken over, and a pause is put back before the row says Focus is off, so
a stop in between never loses the user's pause.
"""

from __future__ import annotations

import asyncio
import json
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Optional

from loguru import logger

from downtify.downloads.queue import queue_pause
from downtify.integrations import notifications
from downtify.maintenance import coordinator as coordinator_module
from downtify.maintenance import slots
from downtify.services import downloads as download_service
from downtify.services import state as app_state

#: The saved row, in ``download_queue_state``.
KEY = 'maintenance_focus'
#: The queue must have been empty this long: some jobs queue their next
#: step only once they are done.
IDLE_SECONDS = 15
#: A job paused by hand this long ends Focus: downloads would wait for it.
PAUSED_JOB_SECONDS = 600

_STAYS = 'Downloads stay paused, as they were.'


class NotSaved(Exception):
    """The state could not be saved, so Focus stays off."""


@dataclass
class _State:
    on: bool = False
    since: Optional[str] = None
    #: A job has run since Focus was turned on.
    ran: bool = False
    done: int = 0
    failed: int = 0
    #: Downloads are paused again when Focus ends. Saved with ``on``
    #: false, the put-back pause itself could not be saved yet.
    restore_pause: bool = False


def _read(raw: Optional[str]) -> _State:
    """The saved row; anything unreadable means off."""

    if raw is None:
        return _State()
    try:
        data = json.loads(raw)
    except ValueError:
        data = None
    if not isinstance(data, dict):
        logger.warning('Focus mode: the saved state is unreadable; off')
        return _State()

    def count(name: str) -> int:
        value = data.get(name)
        return value if type(value) is int and value > 0 else 0

    since = data.get('since')
    restore_pause = data.get('restore_pause') is True
    if data.get('on') is not True:
        return _State(restore_pause=restore_pause)
    return _State(
        on=True,
        since=since if isinstance(since, str) else None,
        ran=data.get('ran') is True,
        done=count('done'),
        failed=count('failed'),
        restore_pause=restore_pause,
    )


def _users_pause() -> bool:
    """Whether downloads are paused, and by the user."""

    return queue_pause.paused and not download_service.paused_by_feature()


class Focus:
    """The switch. Every change takes one lock, so a click and the tick
    never cross. :meth:`keep_paused_after` and :meth:`resume_downloads`
    don't wait for it: they note the user's last word on downloads at
    once. Event loop only, except :meth:`restore`."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._reset()

    def _reset(self) -> None:
        self._lock = asyncio.Lock()
        self._state = _State()
        #: The row in the database isn't :attr:`_state`: tried again at
        #: the next tick. Likewise the ordinary pause.
        self._unsaved = False
        self._pause_unsaved = False
        self._write_log = download_service.FailureLog(
            'Focus mode: could not save its state'
        )
        self._idle_since: Optional[float] = None
        self._job_paused_since: Optional[float] = None

    # -- saving ----------------------------------------------------------

    def restore(self) -> None:
        """At startup, right after the saved pause and before anything can
        download: hold downloads again if Focus was on."""

        self._reset()
        store = app_state.state.pending_downloads
        if store is not None:
            try:
                self._state = _read(store.state_value(KEY))
            except Exception:
                logger.exception('Focus mode: could not read its state')
        if self._state.on:
            queue_pause.focus_on()
            logger.info('Focus mode is on, as before the restart')
            return
        queue_pause.focus_off()
        if self._state.restore_pause:
            queue_pause.pause()
            self._pause_unsaved = True

    async def _write(self, state: _State) -> bool:
        store = app_state.state.pending_downloads
        if store is None:
            return True
        try:
            await asyncio.to_thread(
                store.set_state_value, KEY, json.dumps(asdict(state))
            )
        except Exception as exc:
            self._write_log.failed(exc)
            return False
        self._write_log.worked()
        return True

    async def _save(self) -> None:
        # Cleared first: keep_paused_after may set it during the write.
        self._unsaved = False
        if not await self._write(self._state):
            self._unsaved = True

    async def _catch_up(self) -> None:
        """Save what could not be saved before."""

        if self._pause_unsaved:
            self._pause_unsaved = not await download_service.save_pause()
        state = self._state
        if not state.on and state.restore_pause and not self._pause_unsaved:
            # The put-back pause is saved by itself now.
            self._state = _State()
            self._unsaved = True
        if self._unsaved:
            await self._save()

    # -- switching -------------------------------------------------------

    async def turn_on(self) -> dict[str, Any]:
        """Hold normal downloads; :class:`NotSaved` when that can't be
        saved. Already on, nothing changes."""

        coord = coordinator_module.coordinator
        line_changes = coord.pause_changes if coord is not None else 0
        async with self._lock:
            if self._state.on:
                return self.view()
            state = _State(
                on=True,
                since=datetime.now(timezone.utc).isoformat(timespec='seconds'),
            )
            while True:
                taking = _users_pause()
                state.restore_pause = taking or self._state.restore_pause
                if not await self._write(state):
                    # An earlier round may have saved "on".
                    self._unsaved = True
                    raise NotSaved
                now = _users_pause()
                owed = now or self._state.restore_pause
                if (taking, state.restore_pause) == (now, owed):
                    break
                # Paused or resumed during the save: the row must say so.
                # Resuming may only have cleared a pause still owed.
            self._state = state
            self._unsaved = False
            self._idle_since = self._job_paused_since = None
            queue_pause.focus_on()
            if coord is not None:
                coord.take_ended()  # these ended before Focus
            if taking:
                queue_pause.resume()
                self._pause_unsaved = not await download_service.save_pause()
            slots.refresh()
            if (
                coord is not None
                and coord.paused
                # Paused since this was asked for: that click wins.
                and coord.pause_changes == line_changes
            ):
                coord.set_paused(False)
            logger.info('Focus mode is on')
            self._tell()
            self._notify(
                'Focus mode is on',
                'Normal downloads and watch checks wait until the queue is '
                'empty.',
            )
            return self.view()

    async def turn_off(self, reason: str) -> dict[str, Any]:
        """Let downloads go on, unless they stay paused for another
        reason. *reason*: ``done``, ``admin``, ``queue_paused``,
        ``downloads_resumed``, ``job_paused`` or ``unavailable``. Already
        off, nothing changes."""

        async with self._lock:
            await self._end(reason)
            return self.view()

    async def _end(self, reason: str, job: str = '') -> None:
        state = self._state
        if not state.on:
            if self._unsaved:
                await self._save()
            return
        owed = False
        # Also after a resume by hand, which cleared it: set again, the
        # user paused downloads since.
        if state.restore_pause:
            # First, so that no download slips through. It is the user's
            # from here: no feature may lift it later.
            download_service.admin_took_over()
            # Only the flag: the running Library upgrade goes on.
            queue_pause.pause()
            self._pause_unsaved = not await download_service.save_pause()
            # Not when the user resumed meanwhile.
            owed = self._pause_unsaved and queue_pause.paused
        self._state = _State(restore_pause=owed)
        self._idle_since = self._job_paused_since = None
        queue_pause.focus_off()
        await self._save()
        slots.refresh()
        logger.info('Focus mode is off ({})', reason)
        self._tell()
        paused = queue_pause.paused
        if reason == 'done':
            title = 'Focus finished'
            if state.done or state.failed:
                jobs = 'job' if state.done == 1 else 'jobs'
                title += f': {state.done} {jobs} done'
            if state.failed:
                title += f', {state.failed} failed'
            self._notify(
                title, _STAYS if paused else 'Downloads have resumed.'
            )
        elif reason == 'job_paused':
            self._notify(
                'Focus mode turned off',
                f'{job} has been paused for 10 minutes'
                + (
                    f'. {_STAYS}' if paused else ', so downloads have resumed.'
                ),
            )

    def keep_paused_after(self) -> None:
        """The user paused downloads during Focus: they stay paused when
        it ends."""

        if self._state.on and not self._state.restore_pause:
            self._state.restore_pause = True
            self._unsaved = True

    def resume_downloads(self) -> None:
        """The user resumed downloads: no pause comes back. Focus itself
        still holds them until :meth:`turn_off`."""

        if self._state.restore_pause:
            self._state.restore_pause = False
            self._unsaved = True
        queue_pause.resume()

    # -- the loop --------------------------------------------------------

    async def tick(self, coord: coordinator_module.Coordinator) -> None:
        """After each look of the coordinator: count what ended, and end
        Focus once the queue is empty or held up."""

        async with self._lock:
            ended = coord.take_ended()
            state = self._state
            if state.on:
                state.done += ended.count('done')
                state.failed += ended.count('failed')
                if ended or (not state.ran and coord.working()):
                    state.ran = True
                    self._unsaved = True
            await self._catch_up()
            if not state.on:
                return
            # Otherwise an empty queue is looked at only every 30 s.
            coord.touch()
            if coord.paused:
                # Stopped halfway through pausing the queue.
                await self._end('queue_paused')
                return
            now = self._clock()
            if not (state.ran and coord.idle()):
                self._idle_since = None
            elif self._idle_since is None:
                self._idle_since = now
            elif now - self._idle_since >= IDLE_SECONDS:
                await self._end('done')
                return
            job = None if queue_pause.paused else coord.paused_job()
            if job is None:
                self._job_paused_since = None
            elif self._job_paused_since is None:
                self._job_paused_since = now
            elif now - self._job_paused_since >= PAUSED_JOB_SECONDS:
                await self._end('job_paused', job)

    # -- reading ---------------------------------------------------------

    def view(self) -> dict[str, Any]:
        state = self._state
        return {
            'on': state.on,
            'since': state.since,
            'done': state.done,
            'failed': state.failed,
            'waiting_for_job': state.on and not state.ran,
            'downloads_stay_paused': state.restore_pause or queue_pause.paused,
        }

    @staticmethod
    def _tell() -> None:
        """Send everyone the new queue state, without waiting: one slow
        client must not hold up the lock or the tick."""

        app_state.spawn_task(
            download_service._broadcast_queue_state(), name='focus-queue-state'
        )

    @staticmethod
    def _notify(title: str, text: str) -> None:
        notifications.emit(coordinator_module.EVENT, title, text)


#: The one switch of this process.
focus = Focus()
