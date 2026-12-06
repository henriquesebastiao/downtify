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

from downtify.maintenance import coordinator as coordinator_module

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
        },
    )


async def run(
    kind: str,
    start: Callable[[], Any],
    *,
    options: Optional[dict] = None,
    on_loop: bool = True,
) -> Any:
    """*start*'s own result when it starts at once, else a 202.

    *on_loop*: *start* creates tasks on the event loop (Doctor, Low
    bitrate). Otherwise it may block, so it runs in a worker thread."""

    coord = coordinator_module.coordinator
    if coord is None:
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
            kind, _on_loop(start), options=options, use_cache=True
        )
    else:
        out = await asyncio.to_thread(
            coord.request, kind, start, options=options
        )
    if out['state'] == 'waiting':
        return waiting_response(out)
    return out['result']
