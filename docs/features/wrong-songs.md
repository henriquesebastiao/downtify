---
icon: lucide/search-check
---

# Wrong songs

Sometimes a YouTube download is the wrong audio: a **clean version** with the swearing beeped out, a music video with a long intro, a remix, a live recording or a cover. **Wrong songs** finds these among the songs downloaded from YouTube and lists them for you to listen to. Nothing is replaced until you say so.

Only admins can use it (see [Users & Sign-in](users.md#admins-and-users)).

## Checking

Open **Maintenance → Wrong songs** and press **Check YouTube downloads**. The first time, a short message says what the check does before anything starts. The check waits its turn in the [Maintenance](maintenance.md) queue. New YouTube downloads are checked as they finish.

A song goes on the list when:

- **Clean version**: the song is explicit, but the YouTube Music upload is not.
- **Video title names another version**: the YouTube title says _live_, _remix_, _cover_, _karaoke_, _sped up_ and so on, and the song's own title doesn't.
- **Different length**: the file is more than 10 seconds and more than 5 % longer or shorter than the song.
- **Sounds like another recording**: [Listen deeper](#listen-deeper) found a different recording.
- **Maybe clean** (shown greyed): a plain YouTube upload can't say whether it is explicit, so an explicit song from plain YouTube is only marked _maybe_.

For songs downloaded before this check existed, the song's explicit flag and length come from Deezer.

## Deciding

Each song shows its cover, a player and its reasons. Press **It's correct** to keep it: it isn't listed again unless the file changes. Press **It's wrong** to move it to **To replace**. **Undo** puts a song back on **To review**. Marking a song wrong also stops Downtify from picking that same YouTube upload for it again.

## Listen deeper

**Listen deeper** fingerprints each song on the list and asks AcoustID which recording it is. It needs an AcoustID application key ([Identify songs by sound](acoustid.md)). A different recording adds **Sounds like another recording**. The same recording is only a note: a clean edit fingerprints as the same song, so it stays on the list.

## Replacing

On **To replace**, press **Replace now**, or leave the songs there for later. Each song is tried on Soulseek first, the way [Upgrade YouTube downloads](youtube-upgrade.md) does it, when [slskd](slskd-navidrome.md) and the [music trash](music-trash.md) are on. Without a good Soulseek copy, Downtify looks for another YouTube upload, never the one you marked wrong, and swaps the audio the way [Replace audio](replace-audio.md) does. The new copy is checked again: if it still looks wrong, it goes back to **To review**.

A song that couldn't be replaced stays on **To replace** with the reason, and **Try again** tries just that one. While YouTube downloads are paused because the cookies are signed out ([YouTube cookies](youtube-cookies.md)), the YouTube step waits.
