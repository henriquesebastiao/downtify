---
icon: lucide/circle-pause
---

# Download Queue

Everything you download goes through the **Queue** page: what is downloading (**In progress**), what is **Waiting** for a free slot, what is **Done** and what **Failed**. How many songs download at once is [Parallel downloads](download-settings.md#parallel-downloads). A song only moves to **In progress** once it has a slot: a single song you download, and a failed song you **Retry** (or every one at once with **Retry failed**), waits in **Waiting** like the rest.

## Pausing and resuming

**Pause downloads**, at the top of the Queue page, stops the queue from starting anything new — handy before you change settings, look into a problem, or update and restart Downtify while a long queue is waiting.

- Downloads already running finish normally; nothing is cancelled. Until the last of them is done, the page reads **Pausing downloads…** with how many are left.
- Then it reads **Downloads paused**: no new downloads will start until resumed. The waiting songs stay queued, in the same order, they read **Paused**, and the Queue badge in the sidebar turns grey.
- **Resume downloads** carries on with the waiting songs, with the settings and the [audio source order](download-settings.md#audio-provider) as they are by then.
- After Resume, the first queued song can start immediately. Downtify starts at most one song per second for eight seconds, or longer if you allow more than eight parallel downloads (one second per slot). Your parallel download limit still applies. New watch checks wait until eight seconds after Resume. The hourly file check waits until 15 seconds after Resume and checks at most 500 records at a time, stopping between groups if you pause again (**Forget them** on the Monitor page runs at once).
- When memory gets full, the queue reads **Downloading more slowly** (half the parallel downloads at once) or **Waiting for memory** (no new downloads), and carries on by itself once memory drops; running downloads always finish. Neither is a pause. See [the memory levels](maintenance.md#the-memory-budget).
- Songs added while the queue is paused join it and wait too. A waiting song you remove (or **Clear queue**) never starts.
- [Playlist Monitor](playlist-monitor.md) sweeps wait as well, before each track, and so do [Replace Audio](replace-audio.md) jobs.
- New watch checks and reconciliation sweeps wait before starting. Podcast monitoring stops between episodes; manual episode downloads wait too. Active work finishes normally.
- Library improvement receives its native pause and finishes its current track. Resume improvement separately in its existing screen after resuming the global queue. New runs and crash recovery respect the global pause.

Everyone sees whether the queue is paused; only an admin can pause or resume it, since it holds everyone's downloads.

The same global control is available at the top of Settings → Downloads & files (`/settings/files`) and in Playlist Monitor (`/monitor`), next to Check all. Both read the confirmed server state. They require an administrator's web session; a paired phone token does not grant server administration. On a lost confirmation, use Check status before sending another change.

## While Focus mode is on

An admin can turn on [Focus mode](maintenance.md#focus-mode) on the Maintenance page, to let big library jobs go first. The Queue page then reads **Focus mode is on** instead of **Downloads paused**. Downloads already running finish, and everything else waits in the queue, in the same order.

Downloads start again by themselves when the maintenance queue is empty. An admin who doesn't want to wait can press **Turn off Focus and resume**. Downloads that were paused before Focus stay paused afterwards, unless that button is pressed.

A pause because [the disk is almost full](#when-the-disk-is-almost-full) or [slskd is away](slskd-navidrome.md#when-slskd-is-off-the-soulseek-network) stays in force during Focus mode. **Turn off Focus and resume** lifts that pause too.

## When the disk is almost full

Downtify pauses the queue by itself before the disk runs out, instead of letting every download fail with "No space left on device" (and leave half-written files behind).

- Every 30 seconds it looks at the free space of the download folder and of the data folder (settings and databases).
- When either has less than **Pause downloads below this much free space** (Settings → Downloads & files → Disk space, 5 GB by default, `0` = never), the queue is paused like **Pause downloads** does, and the **Disk space** [notification](notifications.md) says which folder and how much is left. Running downloads finish.
- Once every folder has 1 GB more than the limit again, the queue resumes by itself, with a second message. If the queue is also paused because [slskd is away](slskd-navidrome.md#when-slskd-is-off-the-soulseek-network), it waits for slskd.
- If the queue was already paused when space ran low, it only says so and leaves the pause to you.
- Pausing or resuming by hand takes over: after you resume on a nearly full disk, Downtify won't pause again until space has gone back above the limit and dropped once more.
- The pause is kept across a restart like any other; resume it by hand if Downtify restarted while it was paused.

## Why slskd wasn't used

With [slskd](slskd-navidrome.md) first in the source order, a song it can't serve is downloaded by the next source (YouTube Music, YouTube…) or not at all. For an admin, the **Why slskd wasn't used** panel next to the queue counts why that happened, as bars, most frequent first:

| Reason                                                                    | What it means                                                                                                               |
| ------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------- |
| **Nobody shared it**                                                      | No user had the song with a free upload slot                                                                                |
| **No file matched the song**                                              | Files came back, but none matched the title, artist and length                                                              |
| **Match below the minimum score**                                         | A close file scored below the threshold that keeps remixes and live versions out                                            |
| **Blocked by quality rules**                                              | Matching files fell outside the ticked quality bands or formats (Settings → Downloads & files → slskd quality); the detail names the best band seen, such as **found only Poor**                                        |
| **Search / Download ran out of time**                                     | The search or the transfer took longer than the slskd timeouts                                                              |
| **Transfers failed**                                                      | Every file picked was refused or never arrived complete                                                                     |
| **Wrong song in the file**                                                | The downloaded file's tags named another song; it was kept in slskd's folder                                                |
| **Couldn't reach slskd** / **Search didn't start** / **slskd not set up** | slskd itself wasn't available                                                                                               |
| **slskd was off the Soulseek network**                                    | slskd ran but wasn't logged in to Soulseek ([what happens then](slskd-navidrome.md#when-slskd-is-off-the-soulseek-network)) |

Click a reason to see what to change and the latest songs it happened to, with details such as the best match's score or how many files the quality rules turned down. The line below says what was used instead. Songs slskd served, and songs already in the library, aren't counted. **Reset** starts the count over, so after changing a setting the next downloads show whether it helped. Songs and files are not touched.

## Which watch is downloading a song

A song the [Playlist Monitor](playlist-monitor.md) downloads says which watch it is for: under its title, **From …** with the playlist's cover or the artist's photo. Click it to open that watch's page, where you can pause it or stop watching. The **Downloading for watches** panel next to the queue lists every watch with songs in the queue — how many, and how many are still to go — with a link to the original playlist or artist. It's the quickest way to find the generated mix or playlist that keeps bringing in songs you don't listen to.

Other songs say what else put them in the queue, in the same place: **Playlist: …** or **Album: …** (click it to open the playlist or album), **CSV import**, **Single song**, **Doctor: complete albums**, **Backup restore**, **Replace audio**, **Low-bitrate report**, or **Asked for by a music app** (a Subsonic app such as Symfonium). A song you retry keeps what first queued it.

## Still missing

The **Still missing** tab lists every song that failed and hasn't been downloaded since, whether a [watch](playlist-monitor.md) or the queue was getting it. Unlike **Failed**, it's read from what Downtify saved, so its count stays after you reload the page or restart, and it includes songs a watch check failed on.

Each song shows its last error, how many times it failed, when it first and last failed, and where it came from (**From …** a watch, or the queue). A song leaves the list by itself as soon as any source downloads it, even if an earlier source failed first. A song that left its playlist leaves too.

After an update that may help (a yt-dlp fix, a new or changed audio source), click **Try all again**, or **Try again** on one song. Queue songs go back on the queue; for a watch's songs the watch is checked again. What still fails stays on the list. Watches are checked two at a time, so with many watches the list takes a while to work through, but the songs already downloading keep every free slot busy.

**Remove** takes a song off the list, and **Remove all** empties it. A song from a watch stays off, even if it fails again, but the watch keeps looking for it as before and downloads it if it turns up. A failed song from the queue is simply forgotten. **Bring back removed songs** below the list shows the watches' songs again.

## Restarting or updating

The queue outlives a restart, a crash or a container update. The songs that were waiting — and the ones that were mid-download when Downtify stopped, which start over — are queued again on the next start, and a paused queue comes back paused. The songs that **Failed** come back in that tab with their error, so **Retry failed** still works after an update (they never retry on their own); removing them or **Clear queue** forgets them. So with a long queue:

1. **Pause downloads** and wait for **Downloads paused**.
2. Restart or update Downtify, change what you needed to.
3. **Resume downloads**.

When the songs of a playlist download finish after a restart, its [M3U](m3u-export.md) and Navidrome playlist are refreshed once, as at the end of the original download.

A queue that comes back running (not paused) starts the same way as after **Resume downloads**: at most one song per second at first, with new watch checks and the hourly file check waiting their turn, so a restart with a long queue doesn't start everything in the same moment.

::: info What isn't kept

- Finished songs: after a restart the queue lists what is still to do and what failed.
- [Replace Audio](replace-audio.md) jobs: replace the song again.
- In [library-only mode](library-only.md) nothing is started: the saved songs wait for a start with it off.
  :::

## API

[`GET /api/queue/state`](../api-reference.md#get-apiqueuestate), [`POST /api/queue/pause`](../api-reference.md#post-apiqueuepause) and [`POST /api/queue/resume`](../api-reference.md#post-apiqueueresume); every change is also a `queue_state` [WebSocket](../api-reference.md#websocket) frame.
