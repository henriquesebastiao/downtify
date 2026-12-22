"""Send a long list of library rows without stopping the server.

FastAPI checks a returned list against the route's type and then writes it
as JSON, each in one go. For the 80,000 rows of a large library those are
two pauses of a fifth of a second in which no other request gets a turn -
the covers of the very page that asked, or a song being streamed. Library
rows come from the server's own snapshot, so there is nothing to check,
and written some at a time every other thread gets its turn in between.
"""

from __future__ import annotations

from typing import Any

from pydantic_core import to_json
from starlette.responses import Response

#: Rows written before other threads get a turn (some milliseconds).
ROWS_AT_ONCE = 2000


def rows_response(rows: list[dict[str, Any]]) -> Response:
    """*rows* as the JSON answer FastAPI would have sent for them. Call it
    from the route's worker thread (a plain ``def`` route)."""

    parts = [
        # Without the brackets of its own list.
        to_json(rows[start : start + ROWS_AT_ONCE], inf_nan_mode='null')[1:-1]
        for start in range(0, len(rows), ROWS_AT_ONCE)
    ]
    return Response(
        b'[' + b','.join(parts) + b']', media_type='application/json'
    )
