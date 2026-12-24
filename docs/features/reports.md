---
icon: lucide/flag
---

# Song Reports

Paired app users can report a problem with a song in the library. Admins see the reports in the web app at **Library → Reports** and close them as resolved or dismissed.

## What users can report

From the app, a user chooses a reason and adds an optional note:

| Reason | Meaning |
| ------ | ------- |
| `wrong_song` | The audio is a different song than expected |
| `wrong_lyrics` | The lyrics are wrong or missing |
| `wrong_cover` | The cover art is wrong |
| `other` | Anything else |

Notes are sanitized on the server: stripped, control characters and Unicode format/control characters (bidi overrides, zero-width spaces, BOM, surrogates) removed, collapsed to a single line and clamped to 2000 characters.

## Reporting a song

Send a device token:

```http
POST /api/v1/reports
Authorization: Bearer <device token>
Content-Type: application/json

{
  "track_id": "q0Zr3k…",
  "reason": "wrong_song",
  "note": "This plays a live version, not the studio track."
}
```

The server snapshots the song's title, artist, album and library path at the time of the report. The same user reporting the same track with the same reason while it is still open returns the existing report instead of a duplicate.

## Managing reports

Admins open **Library → Reports** to see every report, filter by state and load more with a cursor. Each report shows who reported it, the device name, the reason, the note and the song metadata at the time it was reported. Admins can:

- **Resolve** the report when the problem is fixed.
- **Dismiss** the report when it does not need action.

Closing a report records who closed it and when. A report that is already closed cannot be closed again.

## Limits

- A user can have at most **200 open reports** at once. Further attempts get `429` (`too_many_open_reports`).
- Reports are rate-limited per client IP: **30 per hour**. Further attempts get `429` (`too_many_reports`) with a `Retry-After` header.

## Storage

Reports live in the library database (`downtify_library.db` on SQLite, migrated on PostgreSQL). They are not tied to the music file, so a trashed track can still be reported and its report stays visible after the file is gone.

Resolved reports are kept indefinitely so admins can see historical fixes. Dismissed reports are capped: when a report is dismissed, the oldest dismissed reports beyond **5000** are deleted automatically to prevent unbounded table growth.
