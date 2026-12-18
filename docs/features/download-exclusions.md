---
icon: lucide/ban
---

# Download exclusions and attempt budgets

Administrators can stop retrying a track from its active or failed queue row.
This stores an exclusion across restarts without deleting existing audio.
Open the exclusions panel in Queue to allow downloads again; this does not
start a download. A transfer still stopping must finish before it can resume.

Downloads settings optionally set a cumulative attempt budget in minutes.
The default is zero (disabled). Time waiting between monitor checks does not
count. Failed attempts accumulate; successful downloads reset their budget.
Artist releases reset it only after the file validates against that release.
Identity matching preserves remix/live qualifiers and refuses ambiguous matches.

Checks run at provider boundaries, progress updates and Deemix/slskd polling.
They are cooperative: an outstanding network request may finish first.
The setting is not a hard process deadline and does not cancel shared remote
Deemix/slskd transfers, which may be used by another application.

A song kept out this way, whether a watch or the queue asked for it, stays
on the Queue's **Failed** tab with `Downloads suspended for this track.` and
sends no *Download failed* notification. Songs in the
[music trash](music-trash.md#kept-out-of-downloads) are kept out the same way
and say so. A download refused only because the same recording is already
downloading (two watches, or a watch and the queue, asked at once) reads
`An attempt for this track is already in progress.`, in grey rather than as
an error.

Administrators control exclusions globally for this server. Standard users and
signed audio URLs cannot change them. Existing exclusions also apply when the
time budget is disabled. The SQLite journal is in the monitor database. With PostgreSQL, the same records are in the PostgreSQL database.
