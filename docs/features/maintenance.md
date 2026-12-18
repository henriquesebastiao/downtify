---
icon: lucide/activity
---

# Maintenance

Some jobs touch every song in your library: scanning for missing lyrics, looking for broken files, measuring loudness. On a big library they can use a lot of memory, and on a small server several of them at once can use all of it. The **Maintenance** page puts these jobs in one place and makes them **take turns**, so Downtify stays inside the memory you give it.

Only admins see the page (see [Users & Sign-in](users.md#admins-and-users)). It is in the sidebar, right after **Queue**. The sidebar entry shows a number while jobs are running or waiting. The **Upgrade library** button in the **Library** opens the page at its **Upgrade library** section.

## What the page shows

- **Memory**: how much memory Downtify is using, the **budget** it tries to stay under, and the container's limit when there is one. A message appears when memory is getting full.
- **Recommended container limit**: how much memory to give the container. **Why?** shows what each part of that number is for. Once Downtify has measured itself, a **Measured** figure follows, worked out from the highest use it has seen.
- **Memory by task**: how much memory Downtify uses idle, while downloading, with every download slot busy, during watch checks and during each job (see [Memory by task](#memory-by-task)).
- **Queue**: the big jobs, one at a time.
  - **Focus mode**: makes normal downloads wait while the jobs work. See [Focus mode](#focus-mode).
  - **Running now**: every big job that is running, with its progress and, once there is enough to go on, about how long it will take. **Details** opens the job's own screen. For the jobs that have a section on this page (**Upgrade library**, **Upgrade YouTube downloads**, **Low-bitrate report**, **Doctor**, **Loudness**, **Ratings from Deezer** and **Artist pictures**), that is their section further down. **Stop** ends the running job after the item it is on (a file, a song, an artist). What it already did stays done, and the next job in line starts. A job with no stop of its own (finding low-bitrate songs, the library upgrade's scan) shows **Pause or stop** instead, which opens its section.
  - **Next**, then the numbered jobs: the jobs waiting their turn, in order. **↑** and **↓** move a job up or down, and **✕** takes it out. The order is saved, so it survives a restart.
  - **Pause queue**: the running job finishes, then nothing new starts until you press **Resume queue**. This is separate from pausing downloads.
  - **Held: low memory**: memory is too full for the next job to start. The queue goes on by itself when memory allows.
- **Stopped by a restart**: jobs that could not carry on by themselves after Downtify restarted. Where the page can start the job itself, **Start again** does it, from the beginning. Otherwise **Open** takes you to the job's screen, or to its section on this page for the jobs that have one.
- **Start a job**: the jobs that need no choices (the Doctor's health check, finding broken songs, finding formats to convert, the loudness scan, star ratings from Deezer with the saved options, and sharpening artist pictures). Jobs that need choices, such as the [library upgrade](library-upgrade.md) and the [low-bitrate report](low-bitrate-report.md), have their own sections on this page instead: **Upgrade library**, **Upgrade YouTube downloads** and **Low-bitrate report**. A job that is already running or waiting shows **Running** or **Waiting** instead of a button.
- **Ratings from Deezer**: gives your songs in Navidrome stars from how popular they are on Deezer, with its options and its **Run now** button. It used to be in **Settings → Navidrome**; see [Ratings from Deezer](navidrome-ratings.md).
- **Doctor**: the [Doctor](doctor.md)'s checks and repairs: the health check, formats to convert, broken songs and incomplete albums. It used to be in **Settings → Doctor**. Its header says how many problems the last health check found.
- **Loudness**: measures the loudness of every song for [Volume normalization](playback-normalization.md), and shows how far it got. The switch that turns normalization on stays in **Settings → General**.
- **Artist pictures**: when the daily sharpening of [artist pictures](artist-images.md) last ran, how far the running pass got (pictures checked out of all of them, made sharper, already the sharpest, skipped), a **Stop** button while it runs, a **Sharpen now** button, and whether artist photos and banners are downloaded. **Edit in Settings** takes you to those two switches.
- **AI helper**: starts and stops the Doctor's [AI helper](doctor.md#ai-helper) and lists its suggestions. Its header says **Running** while it is on.
- **Recent**: the last jobs that finished, stopped, failed, were skipped or were stopped by a restart. A job is **skipped** when a job it needed failed or was stopped first, for example **Convert to MP3** after **Find formats to convert**. Its line says why.

The page refreshes by itself every few seconds, so it is right after you reload it or open it on another device. The page's sections fold: press a section's title to open or close it, and the page remembers which ones are open. A closed section still shows how far its job got or how many songs it found. The screens of the other jobs stay where they are; they now say when a job is waiting its turn. In the sidebar, **Maintenance** has a small arrow that opens a list of its sections, so each one is a single click away (the list is also open while you are on the page). A dot marks a section that has a job running or waiting. On a phone or tablet, a row of chips at the top of the page does the same.

## Which jobs wait in line

Every job that checks or changes your whole library goes through the queue, wherever you start it from:

- the [library upgrade](library-upgrade.md), its scan and its run (lyrics, artwork, tags and so on);
- [Upgrade YouTube downloads](youtube-upgrade.md);
- [Recheck songs with no slskd copy](youtube-upgrade.md#rechecking);
- every [Doctor](doctor.md) job, such as the health check, finding broken songs, converting to MP3, the slskd and Navidrome checks, and merging duplicates;
- the [low-bitrate](low-bitrate-report.md) search, and replacing songs with better copies;
- the loudness scan ([Volume normalization](playback-normalization.md));
- [Ratings from Deezer](navidrome-ratings.md);
- sharpening [artist pictures](artist-images.md).

Only one runs at a time. When you start one while another runs, it joins the end of the queue, and the screen says **Queued: runs after** and the job ahead of it. It starts by itself when its turn comes. A fix to one song, such as [Replace audio](replace-audio.md), is short, so it goes to the front of the queue instead. Scheduled runs (the nightly YouTube upgrade, repeated star ratings and the daily sharpening of artist pictures) join the end of the queue when they are due, even while it is paused. They are never added twice. Carrying on a paused job is a start too: resuming the loudness scan, or a library upgrade whose last step failed, waits its turn the same way. Asking for the loudness scan or star ratings again while one waits changes the waiting one: your newest choice is used.

Nothing is lost: the queue is saved. After a restart it carries on by itself, in the same order, and a job that was running starts again first. When a job fails or is stopped, the queue moves on. Only the jobs that needed it are skipped.

These do **not** wait, and are never held back:

- **Downloads and watch checks.** A job waiting its turn never slows or stops a download, and **Pause queue** doesn't pause downloads. To make downloads wait, turn on [Focus mode](#focus-mode).
- **Backups and the Wanted check.** They use the network more than memory, and a backup should never wait behind a long scan. While they run, the Queue panel lists them apart, under **Also running, outside the queue**.

## Focus mode

**Focus mode**, at the top of the **Queue** panel, gives the maintenance jobs the right of way: normal downloads wait until the queue is empty. Use it when you want a big job done sooner. It is off until you turn it on, and it stays on after a restart. It never starts a job by itself, but turning it on does resume a paused queue.

While it is on:

- **What waits:** normal downloads, watch checks, podcast episodes and songs asked for through [Aurral](aurral.md). Downloads already running finish first. Nothing is lost: waiting songs stay in the [download queue](download-queue.md), in the same order.
- **What goes on:** the jobs in the queue, one at a time as always.
- **Who gets the extra slots:** only jobs that download. These are [Upgrade YouTube downloads](youtube-upgrade.md), **Replace** in the [Low-bitrate report](low-bitrate-report.md) and [Replace audio](replace-audio.md). They can use every download slot, [Parallel downloads](download-settings.md#parallel-downloads) and [Slots for maintenance](download-settings.md#slots-for-maintenance) together. Other jobs run at their normal speed, without downloads competing.

Focus turns itself off about 15 seconds after the last job is done. Downloads then start again, and a [notification](notifications.md) tells you. If you turn it on with an empty queue, it waits for your first job. It also ends when:

- you turn the switch off, or press **Pause queue**;
- an admin presses **Turn off Focus and resume** on the **Queue** page. Downloads then start again, even if you had paused them before;
- a job has been left paused for 10 minutes, so that downloads don't wait for it forever.

If downloads were already paused when you turned Focus on:

- **You paused them:** the jobs can still download while Focus is on. Downloads stay paused afterwards, as they were.
- **Downtify paused them** (the disk is almost full, slskd is off the Soulseek network, or the Doctor is checking slskd): that pause stays in force, so the jobs that download wait too.
- **A Library upgrade was running:** pausing downloads paused it too, and Focus does not resume it. Press **Resume** on it yourself, or Focus ends after 10 minutes.

## The memory budget

The **budget** is the memory Downtify tries to stay under. Under **Memory** on the page, choose:

- **Automatic** (the default): 85% of the container's memory limit. With no container limit, half of the machine's memory, and the page says that no limit was found and suggests you set one.
- **Set by hand**: a number of GB, from 0.1 to 1024. Use it when the automatic number is wrong for your setup. A number of 0 means automatic.

The number shown as "used" is the memory the container really needs, which is what counts toward running out. It includes the programs Downtify starts (ffmpeg, yt-dlp, Deno), even with no container limit. It leaves out the cache your system fills just by reading music files, and that cache is freed when memory is needed. A dashboard that counts the cache, such as a NAS's, may show a larger number.

Downtify looks at memory every few seconds and sorts it into three levels. The big jobs on this page, the [download queue](download-queue.md) and the [watch checks](playlist-monitor.md) all follow them:

| Level   | Memory used             | Big jobs               | Downloads and watch checks                                                                                                    |
| ------- | ----------------------- | ---------------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| Normal  | Under 70% of the budget | Run one after another. | As set in Settings.                                                                                                           |
| Careful | 70% to 85%              | One at a time.         | Half the [parallel downloads](download-settings.md#parallel-downloads) at once, and one watch check at a time instead of two. |
| Hold    | Above 85%               | None start; they wait. | No new download, watch check or hourly file check starts.                                                                     |

Nothing that is already running is stopped: a level only holds back what would start next, and everything goes on by itself when memory comes back down. The Queue page says when it is waiting for memory or downloading more slowly; neither counts as a pause.

A short spike is not taken for a climb. A level counts only once memory has stayed at its mark for about 10 seconds (a few readings in a row), so a burst of a second or two that one reading happens to catch changes nothing. The exception is 95% of the budget: there, hold begins at the first reading, because waiting could be too late.

The levels have a gap, so jobs do not start and stop every few seconds near a limit. Careful is left only below 65%. Hold is left only below 60%, and never sooner than 30 seconds after it began.

When a hold begins, a **Memory nearly full** message goes to your [notification](notifications.md) channels. It says how much memory Downtify used, what was running (for example "downloading (all 6 slots busy) and running Doctor") and how much memory to give Downtify instead: a container limit of so many GB, or a higher budget if you set it by hand. If that would be more than the computer has, it suggests fewer parallel downloads instead. The same advice for the same work is sent at most once a day. The first time a hold starts with big jobs waiting, a separate **Memory is high** message says they wait.

Every job on this page also tells those channels when it starts, how far it got, and when it finishes or fails: the Doctor jobs, the Library upgrade, the loudness scan, the low-bitrate search and star ratings (you pick the moments for each task). The line of jobs has a **Maintenance** message of its own: a job waits its turn, a waiting job could not start, or a restart stopped jobs (sent a minute after startup, leaving out any that came back by themselves).

::: info Not yet in the middle of a job
For now the budget decides when jobs **start**. A job that is already running is not paused part-way; each job learns to do that when it is changed to work in small batches. Until then, set the container limit with some room (see below).
:::

## Memory by task

Downtify notes its memory every few seconds and keeps it per kind of work, over the last 20 runs of each, across restarts:

| Row                      | When it counts                                                     |
| ------------------------ | ------------------------------------------------------------------ |
| Idle (nothing running)   | No download, watch check or big job running.                       |
| Downloading              | At least one download running.                                     |
| Every download slot busy | As many downloads running as **Parallel downloads** allows.        |
| Watch checks             | At least one watch being checked.                                  |
| Each big job             | While that job runs (Doctor, Library upgrade, loudness and so on). |

For each row the table shows the **average**, the **usual peak** (the average of each run's highest, with how far it is above idle), the **highest** ever seen and how many **runs** it is based on. A row that is happening now also shows its current peak. Each number is all of Downtify's memory while that work ran, programs it starts included, so work that ran at the same time counts in it too.

To size the container, give Downtify at least the **highest** number with room to spare. The **Measured** figure under the recommended limit does that for you: the highest use seen, kept under the Careful level (70%) of the automatic budget (85% of the limit), rounded up to a whole GB. A run must be seen in at least two readings to count, so the table starts filling a few seconds after Downtify starts.

## The recommended container limit

The page adds up four parts and rounds the total up to a whole GB:

| Part                       | Size                                                                              |
| -------------------------- | --------------------------------------------------------------------------------- |
| Downtify itself            | About 340 MB                                                                      |
| Your library               | About 12 MB for every 1,000 songs                                                 |
| Downloads at the same time | About 60 MB for each [parallel download](download-settings.md#parallel-downloads) |
| Room for one big job       | About 840 MB                                                                      |

The sizes come from measuring Downtify on a library of 70,000 songs; the download size is an estimate, since no downloads were run in that test. For example, 70,000 songs and 8 parallel downloads give 340 + 840 + 480 + 840 = 2,500 MB, so the page recommends **3 GB**. Slots for maintenance downloads (Settings → Downloads) count as parallel downloads here. Treat it as a good starting point, not a promise: real libraries have longer tags, bigger covers and more duplicates than the test library.

## Setting a container memory limit

Without a limit, Downtify can use all the memory of the server, and everything else on it suffers. With a limit, Downtify can see how much room it has and keep jobs inside it.

### Docker Compose

Add `mem_limit` to the `downtify` service of your `docker-compose.yml` ([Docker Compose](../getting-started/docker-compose.md)), then run `docker compose up -d` to apply it:

```yaml
services:
  downtify:
    image: ghcr.io/henriquesebastiao/downtify:latest
    mem_limit: 3g
```

With plain `docker run`, add `--memory`:

```bash
docker run -d --memory 3g -p 8000:8000 ghcr.io/henriquesebastiao/downtify:latest
```

### ZimaOS and other NAS screens

Open the Downtify app's menu and choose **Settings** (on some versions, **Edit** or **Configure**). Find the memory limit, which is usually a slider or a field in MB or GB near the CPU setting, set it to the recommended size and save. The app restarts with the new limit. The names differ between versions and between NAS brands; any field that sets a memory limit on the container does the same thing as `mem_limit`.

After the restart, open the Maintenance page: it should show the limit next to the budget, and the budget under **Automatic** should be 85% of it.

## Good to know

- A job does not run faster because you gave it more memory; the budget only decides how many run at once and when a new one may start.
- A paused library upgrade still holds its turn until you resume or stop it, so other big jobs wait behind it.
- Search and the player never wait for memory. Downloads and watch checks only run fewer at once, or wait, while memory is high (see the levels above).
- If memory is never read on your system (for example Downtify runs outside a container on Windows), the page says it cannot read memory use, and jobs only take turns, one at a time.
