"""``/api/slskd/messages`` (admins): what Soulseek users Downtify asked
for a file wrote, and answering them.

* ``GET  /api/slskd/messages`` - who wrote, who waits for a reply first.
* ``POST /api/slskd/messages`` (``{username, text}``) - send the reply an
  admin typed. The name is in the body: it may hold a slash.

Only users Downtify asked for a file are listed and can be answered (see
:mod:`downtify.sources.slskd_contacts`). Nothing is sent without this
request.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from downtify.services import slskd_messages
from downtify.web.admin_access import admin_user

router = APIRouter(
    prefix='/api/slskd/messages', dependencies=[Depends(admin_user)]
)

#: Longest reply, in characters.
REPLY_LIMIT = 1000


class Reply(BaseModel):
    username: str
    text: str


@router.get('')
def slskd_messages_list() -> dict[str, Any]:
    return {'people': slskd_messages.rows()}


@router.post('')
async def slskd_messages_reply(body: Reply) -> dict[str, Any]:
    text = body.text.strip()
    if not text or len(text) > REPLY_LIMIT:
        raise HTTPException(400, detail={'code': 'bad_text'})
    if not any(
        row['username'] == body.username for row in slskd_messages.rows()
    ):
        raise HTTPException(404, detail={'code': 'unknown_user'})
    retried = await slskd_messages.reply(body.username, text)
    if retried is None:
        raise HTTPException(502, detail={'code': 'not_sent'})
    return {'sent': True, 'retried': retried}
