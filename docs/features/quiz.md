---
icon: lucide/circle-help
---

# Music quiz

A blind test on your own playlists: Downtify plays a song full screen, counts down, then shows what it was. Made to be read from the sofa, on a television or a tablet.

Open **Quiz** in the sidebar (on a phone, under **More**), pick a playlist, choose a mode and press **Start the quiz**. Only songs that have a file in your library are played, in random order, and never the same song twice in a game: another version (live, acoustic, remix, remaster), another album or a file named after its video counts as the same song.

## The two modes

| Mode | What you hear |
|------|---------------|
| **Classic** | The song plays from the start for the **Listening time**. The answer then appears while the same playback goes on. |
| **Expert** | The first seconds play (**Opening heard**), then silence while the countdown runs (**Time to think**). The song comes back from its middle with the answer. |

The answer (cover, title, artist, album) stays on screen for **Answer shown** seconds, then the next song starts. The music fades out over the last two seconds.

## Settings

| Setting | Default | Range |
|---------|---------|-------|
| **Listening time** (Classic) | 10 s | 3 to 60 s |
| **Opening heard** (Expert) | 5 s | 1 to 30 s |
| **Time to think** (Expert) | 10 s | 3 to 60 s |
| **Answer shown** | 10 s | 3 to 60 s |
| **Hints** (Classic) | Off | On or off |
| **Number of songs** | 10 | 10, 20, 30 or all |

With **Hints** on, the title slowly comes into focus from 25% of the listening time, then the artist from 50%, both sharp when the countdown ends.

The mode, the durations, the hints and the number of songs are remembered in this browser. You can link straight to a playlist with `/quiz?playlist=<name>`.

## Playing

| Action | Keyboard | On screen |
|--------|----------|-----------|
| Pause or resume | `Space` | **Pause** / **Resume** |
| Show the answer, then go to the next song | `→` | **Show the answer** / **Next song** |
| Quit | `Esc` | The cross at the top |

Leaving in the middle of a game first shows the songs whose answer was given; leave again to close the quiz.

The countdown only runs while the song is actually heard: it waits while the song loads. At the end, the list of the songs played is shown, with **Play again** for a new draw. Click a song there to play it, and again to pause it.

The quiz asks the browser for full screen and keeps the screen awake where the browser allows it (the screen wake lock needs HTTPS). Where full screen isn't available, as on an iPhone, the quiz covers the page instead. Leaving the browser's full screen doesn't end the game; while in full screen, the first `Esc` only leaves full screen.

## Sound

The quiz has its own player: your queue is left as it was. It uses the player's volume and mute, but not the equalizer or [volume normalization](playback-normalization.md). The music playing in the [player](player.md) is paused when the quiz starts and stays paused afterwards.

::: info Playing in sync
When this device is in a [synchronized group](player.md#play-in-sync), pausing would pause every device. The quiz only mutes this one instead: the others keep playing.
:::

A song that begins with a blank, or with an intro too faint to hear, starts where it becomes audible (within its first 30 seconds). Your browser works this out as the game goes; the files are never changed.

Browsers on iPhone and iPad don't let a page change the volume: there the song stops without fading out.

A song that can't be read, or that is still loading after 15 seconds, is swapped for another. Several failures in a row stop the quiz with a message. Songs heard in the quiz don't count in your [stats](stats.md).
