"""How a start route takes its turn from the coordinator.

A route that starts a heavy job hands its old start code to :func:`run`.
With no coordinator (before startup, or in a test that never built one)
the code just runs, exactly as before. Otherwise the coordinator starts
it now, or keeps it in line and answers 202.
"""

from __future__ import annotations

import asyncio
from typing import Any, Callable, Optional

from fastapi.responses import JSONResponse
from loguru import logger

from downtify.maintenance import coordinator as coordinator_module
from downtify.maintenance import jobs

#: The server's event loop, once a route has run on it. A start that
#: needs the loop (it creates a task) is sent back here when the
#: coordinator's worker thread starts it later.
_loop: Optional[asyncio.AbstractEventLoop] = None
#: Longest a request waits for a fresh reading before it uses the last.
REFRESH_TIMEOUT = 1.0


def set_loop(loop: Optional[asyncio.AbstractEventLoop]) -> None:
    global _loop
    _loop = loop


def _on_loop(start: Callable[[], Any]) -> Callable[[], Any]:
    def call() -> Any:
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is not None or _loop is None or _loop.is_closed():
            return start()
        future = asyncio.run_coroutine_threadsafe(_call(start), _loop)
        return future.result(timeout=60)

    return call


async def _call(start: Callable[[], Any]) -> Any:
    return start()


def waiting_response(out: dict) -> JSONResponse:
    return JSONResponse(
        status_code=202,
        content={
            'waiting': True,
            'position': out['position'],
            'run_id': out['run_id'],
            # The page says "Queued: runs after <title>".
            'ahead_title': out.get('ahead_title'),
        },
    )


async def run(
    kind: str,
    start: Optional[Callable[[], Any]] = None,
    *,
    options: Optional[dict] = None,
    on_loop: Optional[bool] = None,
    scheduled: bool = False,
) -> Any:
    """*start*'s own result when it starts at once, else a 202.

    *start*: when None it is made from the kind's registered ``build``
    (by the coordinator, only when the run starts).

    *on_loop*: *start* creates tasks on the event loop (Doctor, Low
    bitrate). Otherwise it may block, so it runs in a worker thread.
    When None it comes from the kind's spec.

    *scheduled*: see :meth:`Coordinator.request`."""

    spec = jobs.get(kind)
    if on_loop is None:
        on_loop = spec.on_loop if spec is not None else True
    coord = coordinator_module.coordinator
    if coord is None:
        if start is None:
            if spec is None:
                raise ValueError(f'unknown heavy job: {kind}')
            start = spec.build(dict(options or {}))
        if on_loop:
            return start()
        return await asyncio.to_thread(start)
    if on_loop:
        set_loop(asyncio.get_running_loop())
        # The sources and the memory reader are read in a worker thread
        # (and for a second at most); the request then decides from that
        # reading and never calls them on the event loop.
        try:
            await asyncio.wait_for(
                asyncio.to_thread(coord.refresh), REFRESH_TIMEOUT
            )
        except asyncio.TimeoutError:
            pass
        out = coord.request(
            kind,
            _on_loop(start) if start is not None else None,
            options=options,
            use_cache=True,
            scheduled=scheduled,
        )
    else:
        out = await asyncio.to_thread(
            coord.request,
            kind,
            start,
            options=options,
            scheduled=scheduled,
        )
    if out['state'] == 'waiting':
        return waiting_response(out)
    return out['result']


def queue_scheduled(kind: str, options: Optional[dict] = None) -> None:
    """Put a run the timetable asks for at the end of the line.

    Safe from any thread and never blocks on a source (it decides from
    the last reading). Nothing happens without a coordinator, or when a
    run of that kind already waits or runs. Errors are logged, not
    raised."""

    coord = coordinator_module.coordinator
    if coord is None:
        return
    try:
        coord.request(
            kind, None, options=options, scheduled=True, use_cache=True
        )
    except Exception:
        logger.opt(exception=True).warning(
            'maintenance: could not queue scheduled {}', kind
        )


def queue_scheduled_or_start(kind: str, options: Optional[dict] = None) -> Any:
    """What a timetable calls when its run is due: the run joins the end
    of the line (:func:`queue_scheduled`), and None is returned.

    Without a coordinator (a maintenance file that could not be loaded,
    or a test that never built one) nothing would ever start it, so it
    starts at once, as before the line existed, and its start's own
    answer is returned. Call it on the event loop; that start's errors
    are raised. A kind whose start may block (``on_loop`` false) is
    started in a worker thread instead: the answer is then the future of
    its result (its errors are in the future)."""

    if coordinator_module.coordinator is None:
        spec = jobs.get(kind)
        if spec is None:
            raise ValueError(f'unknown heavy job: {kind}')
        start = spec.build(dict(options or {}))
        if spec.on_loop:
            return start()
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return start()  # already off the loop: it may block here
        return loop.run_in_executor(None, start)
    queue_scheduled(kind, options)
    return None
