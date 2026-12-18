---
icon: lucide/clapperboard
---

# Music Videos

Downtify can save each song's official music video next to it, for media servers like Plex and Jellyfin, and show that video in the built-in player while the song plays. Saving them with every download is off until an admin turns it on; anyone who can download can also [pick a video from the search results](#from-the-search-results), for a song already in the library too, or [choose a library song's video themselves](#choosing-a-video-yourself) by search or by a pasted link, and an admin can [look up the videos of every song already there](#for-songs-already-in-the-library) and choose which to save.

## Turning it on

In **Settings → Downloads & files → Music videos** (admins), turn on **Download music videos**. From then on, every song Downtify finishes downloading gets its video too:

- **Video file name** — the name of the video file, without the extension. It can use `{filename}` (the song's own file name, without extension), `{title}`, `{artist}`, `{album}` and `{track_number}` (two digits). The default, `{filename}-video`, is the name Plex links to the track as its music video: `03 - Night Drive.mp3` gets `03 - Night Drive-video.mp4` beside it, in the same album folder. Other Plex types work the same way, e.g. `{filename}-live`.
- **Video format** — **MP4** (H.264 video and AAC sound, which every browser and media server plays) or **MKV**. Pick MKV if your media server lists MP4 files as songs.
- **Video quality** — how tall the picture may be: **720p**, **1080p** (the default), **1440p**, **4K** or **Best available**, the tallest picture YouTube has for the video. A video that isn't offered that tall is saved as tall as it comes. Up to 1080p the picture is H.264. Above that YouTube has no H.264, so a taller picture is VP9 or AV1, which not every browser, TV or media server plays, in a file several times the size; **MKV** is the safer **Video format** for those. Changing the setting leaves the videos already saved as they are.
- **Same video for several songs** — a single, its album and a best-of often have one and the same music video. **Download once, hard links for the others** (the default) downloads it for the first of them; every other song gets the same file under its own name, as a hard link that takes no room of its own, or as a copy where the two folders can't share a file (another disk, a share without links). **Download for each song** gives every song a download of its own, for a media server or a backup that doesn't handle hard links.
- **Lyric videos too** — off by default: only music videos are saved. Turned on, a song that has no music video gets its lyric video instead; a music video still comes first when there is one.
- **Files for media servers (Plex, Jellyfin, Kodi)** — off by default. Turned on, every video gets an `.nfo`, a poster and the song's tags, and a live or lyric video Plex's name for it: see [Media servers](#media-servers-plex-jellyfin-kodi).
- **Only for these artists** — leave it empty for every artist. With names in it, only songs by one of them get a video: a song counts when any of its artists, or its album artist, is on the list, whatever the case. Click into the field to pick from the artists on your [Monitor](playlist-monitor.md#artist-watch) list; typing narrows them down, **Enter** adds the marked one, and each added artist shows as a chip with an **×** to take it out again (so does **Backspace** in the empty field). An artist you don't watch is added by typing the name and pressing **Enter**; pasting several names with a semicolon between them (`AC/DC; Earth, Wind & Fire`) adds them all, since a comma can be part of a name. A video you pick yourself [from the search results](#from-the-search-results) is saved whoever the artist is.
- **Also load the official video when only a live one is saved** — off by default. Turned on, the lookup for older songs also looks for the official video of a studio song whose saved video is a live one, and saves it next to it: see [The official video next to a live one](#the-official-video-next-to-a-live-one).

**Same video for several songs**, **Lyric videos too**, **Files for media servers** and **Only for these artists** also steer the music videos [for songs already in the library](#for-songs-already-in-the-library) and the ones [chosen by hand](#choosing-a-video-yourself), so they are there whether **Download music videos** is on or off.

Videos are downloaded in the **Video quality** you picked (YouTube offers more than 360p only to a downloader with a JavaScript runtime, which the Docker image includes), one at a time, after their song is done — they never hold up the download queue, and a song whose video can't be found or downloaded is simply left without one (the server log says why). A video another song already has (the same song on an album and on a single) isn't downloaded again while **Same video for several songs** is on **Download once, hard links for the others**: the new song gets that file under its own name. Turning the setting on doesn't go back over songs already in the library — [look theirs up in one go](#for-songs-already-in-the-library), or give a single song its video [from the search results](#from-the-search-results).

::: info Which video is picked
Downtify looks the song up among YouTube Music's videos and only takes one whose title and artist match the song's. Lyric videos, covers, remixes, visualizers and "official audio" uploads are left out, unless the song itself is one, and so is a video about the song rather than its music video: a drum, guitar, bass or vocal playthrough or cam, a making-of, behind the scenes, a rehearsal, an interview, a studio diary or report, a lesson, an isolated track, a snippet or a story video (the history behind the song, told over pictures). A live video of the song (filmed on stage, "Live at Wacken", "Live in Berlin") is the song too: it is taken when there is no music video, and marked **Live**. A remix, live, instrumental, piano, acoustic, orchestral, a cappella, demo or slowed version of a song only gets a video of that same version, never the original's, and the original gets none of theirs — except a live video, which it takes when nothing better turns up; a live song takes only a live video. A version with a name of its own ("History Edition", "English Version", "LaBrassBanda Version") is another one as well — as long as the video's own title on YouTube names it too: YouTube Music sometimes lists a video under the edition of the album it comes from ("(Gold Edition)") while its uploader named no version, and then it is the song's video — while "Single Version", "Radio Edit", "Extended Version" or "Remastered" is the same recording; the artist's name in a video's title ("Little Mix", "Electric Light Orchestra") names no version. The length has to fit: an artist's official video may be up to 45 seconds shorter than the song, or up to twice as long and 45 seconds more (many open with a scene before the song starts), and anyone else's upload must be within 30 seconds of the song's length. A music video comes first, then a live video, then — with **Lyric videos too** on — a lyric video; among videos of one kind, an artist's official one comes first, then the one whose length is closest to the song's. YouTube Music lists an artist's lyric video, "official audio" upload or playthrough under the song's plain name, as if it were the music video, so Downtify also reads the title the video has on YouTube itself: one called a playthrough (or any of the kinds above), official audio or a visualizer there is passed over, one called a lyric video or lyrics is kept only for when nothing better turns up and **Lyric videos too** is on, and one called live waits for a music video. An upload that shows one picture from start to end (a logo, the album cover, also with dust or a shimmer drifting over it) is the song again, not its video: Downtify compares the three preview frames YouTube keeps of each video, and when they are the same picture it moves on to the next match, up to three. A song whose only matches are such uploads gets no video. What neither the title nor those three frames give away still gets through: a cover animated from start to end and titled like any video looks like a filmed one, so look at a video before saving it when it matters. Downloads use the same [YouTube cookies](youtube-cookies.md) and connection settings as songs.
:::

The Library doesn't list video files as songs: they have a tab of their own, [**Videos**](#the-videos-tab). Deleting a song deletes its video too; when another song shares that video's file, only the deleted song's name for it goes, and the other song keeps its video.

## From the search results

A search also lists YouTube Music's **Music videos**, after the songs, albums and artists (the **Music videos** chip shows them all). Each card has the video's picture, its length, an **Official** badge for an artist's own video, and — when the video belongs to a song you already have — **In library**, or **Video saved** when it is the one saved with that song.

- **Watch it first.** Click the picture: the video plays in a window, with sound, before anything is saved. The server fetches a small copy of it (360p, a few seconds the first time) and the browser plays it from there, so it works where the browser itself can't reach YouTube; the player pauses meanwhile and carries on once the window closes. Previews are kept in a cache (`<data>/video_preview_cache`, 512 MB by default, `DOWNTIFY_VIDEO_PREVIEW_CACHE_MB` to change it, oldest dropped first) and count toward the same length limit as streamed songs.
- **Save video** — the song is in your library and has no video yet: the video is saved next to it, named and formatted like the ones saved with downloads (the **Video file name**, **Video format** and **Video quality** settings above), and shows in Now playing from then on. The button spins until the video is in.
- **Replace video** (admins) — the song already has another video: this one takes its place, and the old file is deleted once the new one has been downloaded (a failed download leaves the old one as it was). Other users see **Has a video** instead.
- **Download song + video** — the song isn't in your library yet: Downtify finds it on YouTube Music (same title and artist; for a fan's upload titled "Artist - Title", that artist and title), queues it like any other download, and saves this video next to it once the song is in. When YouTube Music has no such song, it says so and nothing is queued.

This works whether **Download music videos** is on or off: the setting only decides whether every download looks its video up by itself. In [library-only mode](library-only.md) the search lists no music videos.

## Choosing a video yourself

When Downtify picked the wrong video for a song, or none, pick it yourself. **Choose music video…** is in the **⋯** menu of every song in the Library (and of every list of songs: an album, a playlist, the queue), **Choose another video…** in the **⋯** menu of a video on the [Videos tab](#the-videos-tab), and the film button on each row of [Saved videos to look at](#checking-the-videos-already-saved) opens it for that row's song.

The dialog shows the song, whether it has a video already, and YouTube Music's videos for its artist and title, the same search a download makes:

- **Search** with other words, or paste a YouTube or YouTube Music link to the video you want: `youtube.com/watch?v=…`, `youtu.be/…`, `music.youtube.com/watch?v=…`, `youtube.com/shorts/…`, `youtube.com/live/…`, or the video's 11-character id. A link to anything else (a playlist, a channel, another site) is refused with _That link is not a YouTube video_.
- Each video shows its picture, uploader and length, with **Official** for an artist's own video, **Live** or **Lyric video** when its title says so, and a warning when it may not be the song's video: **Playthrough or the like**, **Audio only**, **Another version**, or a length far from the song's (**5:20 long, the song 3:20**), by the same rules as [_Which video is picked_](#turning-it-on). A warning doesn't stop you: the choice is yours. The length of a pasted link's video isn't known, so it gets no length warning.
- **Watch first** plays the selected video in the dialog, with sound, the same small copy the [search results](#from-the-search-results) play; the music player pauses meanwhile.
- **Use this video** saves it next to the song, named and formatted like every other music video, in place of the one the song had. As on the search page, anyone who can download can give a song without a video one, and only an admin can replace a video a song already has; for anyone else the dialog says so.
- **In place of** (for an admin, on a song that has a video) says where it goes: in place of the video the song plays first (**…, played first**, the default), in place of one of its [other videos](#several-videos-for-one-song), or **None: add it as another video**, beside the ones it has.

A video you choose is **kept as it is**: [Check saved videos](#checking-the-videos-already-saved) never lists it to look at, even when its title calls it a playthrough or official audio, and a [lookup](#for-songs-already-in-the-library) doesn't look for another, since the song has a video. Choosing one from the list of saved videos to look at takes the row off that list. The same goes for a video saved [from the search results](#from-the-search-results): it was picked by hand too.

In [library-only mode](library-only.md) the menu entries aren't shown.

## For songs already in the library

**Maintenance → Upgrade library → Music videos for older songs** (admins) gives the songs that were in the library before **Download music videos** was turned on their videos. It works in two steps, so nothing is downloaded before you have seen what it would be:

1. **Look up music videos (downloads nothing)** goes through every song without a video and looks one up on YouTube Music, by the same rules as for a new download (see _Which video is picked_ above). What it finds goes on a list: the song, the video's title and uploader, its length, whether it is the artist's official video, and whether it is a live or lyric video (**Live**, **Lyric video**). In the run's list of tracks, each song a video was found for has a YouTube button that opens it.
2. **Choose videos** opens that list. Filter it by song, artist, album or video, open a video on YouTube to check it, tick the songs whose video you want and press **Download selected** — or **Remove from list** for the ones you don't want. **Download all** saves every video on the list without opening it.

A video found for several songs (an album's, a single's and a best-of's) is one row, **for 3 songs**, with those songs under it, each with its album. Ticking the video ticks them all, and each song can still be unticked. It is downloaded once: the other songs get the same file, [as with new downloads](#turning-it-on). When the ticked songs share videos, the count above the list says how many downloads they make (**Selected: 12 · 9 downloads**). With **Same video for several songs** on **Download for each song**, every ticked song downloads its own copy instead.

Both steps are runs of [Upgrade library](library-upgrade.md): they show their progress there, can be paused, resumed and stopped, and carry on after a restart. The videos are saved one at a time, named and formatted by **Video file name**, **Video format** and **Video quality** above; a video file already lying next to its song under that name is taken as it is.

- **The list stays** until its videos are saved or removed, across restarts and other upgrade runs. A song that gets a video another way (from the search results) or is deleted leaves it by itself.
- **A song isn't asked about twice.** A song with no matching video, and one you took off the list, is skipped by the next lookup until [Don't check a track again for](library-upgrade.md#dont-check-a-track-again-for) has passed. A search that failed (YouTube Music couldn't be reached) is not remembered, so the next lookup asks again. The lookup asks about one song a second, so a large library takes hours; stop it whenever you like, what it found so far stays on the list and the next lookup carries on with the rest.
- **Checked again before downloading.** A video on the list is checked once more before it is downloaded: one that the rules in force reject (another version of the song, or a length that doesn't fit, see _Which video is picked_ — a list made by an older Downtify can hold such videos), or that turns out to be a still image, an "official audio" upload, or a lyric video while **Lyric videos too** is off, is taken off the list instead, and the next lookup looks for another video for that song. A video another song has saved already skips the YouTube checks: it was checked when it was downloaded.
- **Only some artists.** With names in **Only for these artists** (Settings → Downloads & files → Music videos), the lookup only goes through songs by those artists, and the card says so. The list and the download keep to them too: a video found earlier for a song by an artist no longer named is neither shown nor downloaded, and the next lookup or download takes it off the list.
- **Free space.** A video takes far more room than a song. Before each one, Downtify checks the folder it is saved to against **Pause downloads below this much free space** (Settings → Downloads & files → Disk space, see [When the disk is almost full](download-queue.md#when-the-disk-is-almost-full)); below it, the run pauses itself and says so. Make room or lower the limit, then **Resume** — if the download queue paused for the same reason, it resumes by itself first, within half a minute.
- **When YouTube refuses.** A "Sign in to confirm you're not a bot" answer pauses the run at once, with the song still in its queue, instead of failing every video after it: check the [YouTube cookies](youtube-cookies.md), then **Resume**. A video that has been removed, made private or blocked is taken off the list. Three other failures in a row (searches or downloads) pause the run too.
- **Download selected** takes up to 1,000 ticked songs at a time; **Download all** has no limit.

It works whether **Download music videos** is on or off.

### The official video next to a live one

A studio song can end up with a live video: it had no official video when it was looked up, or a live one was all that matched. With **Also load the official video when only a live one is saved** on (Settings → Downloads & files → Music videos, off by default), **Look up music videos** also goes through the songs whose video [a check](#checking-the-videos-already-saved) found to be live, and looks for their official music video only. A song that is a live recording itself ("Live at Wacken" in its title) keeps its live video and isn't looked up again. Songs looked up shortly before are asked about too: that lookup was for a video of any kind. A song with no official video, or whose official video you took off the list, isn't asked about again until [Don't check a track again for](library-upgrade.md#dont-check-a-track-again-for) has passed.

What it finds goes on the same list, marked **Next to the live video**. Saved, the official video takes the video's usual name (`03 - Night Drive-video.mp4`) and the live one stays beside it, renamed `03 - Night Drive-live.mp4` (a name of your own gets `-live` added) — the name Plex gives a live video. When the song has a live video by that name already, the one moved aside gets its concert in its name, as under [Several videos for one song](#several-videos-for-one-song).

- **Now playing** shows the official video, and a **Live video** button in its top bar switches to the live one and back; each song starts with its official video again.
- The [Videos tab](#the-videos-tab) keeps one tile per song, with the official video.
- **Remove** in the list of [saved videos to look at](#checking-the-videos-already-saved) takes the official video away and gives the song its live video back; a video you [choose yourself](#choosing-a-video-yourself) takes the official one's place and leaves the live one. Deleting the song deletes both.
- Both count in [how much room they take](#how-much-room-they-take), and with **Files for media servers** on both get their `.nfo`, poster and tags.
- [Checking the videos already saved](#checking-the-videos-already-saved) checks the official one.

A video found while the switch was on is still saved after it is turned off; turning it off only stops the lookup from looking for more.

### Several videos for one song

A song can keep more than one video: its official video and the live videos of two concerts, say. Add them yourself with [**Choose music video…**](#choosing-a-video-yourself): pick the video, set **In place of** to **None: add it as another video**, and **Use this video**. Only an admin can add a video to a song that has one.

- The video the song plays first stays as it was. An official video added to a song that plays a live or lyric one takes its place, and that one moves aside.
- Each is saved beside the song, named for its kind: the first live video `03 - Night Drive-live.mp4`, the next with its concert, from its YouTube title, before the suffix (`03 - Night Drive - Harbor Hall-live.mp4`; the video's id when the title names no concert) — the track's file name first and the kind last, the way Plex takes more than one video of a track.
- A video added this way is kept as it is, like any video you choose: a [check](#checking-the-videos-already-saved) never lists it and a [lookup](#for-songs-already-in-the-library) never replaces it.
- **Now playing** switches between them: with one other video a button in its top bar, with several a menu of every video of the song (**Live video · Harbor Hall**). Each song starts with its first video again.
- To swap one of them for another video, choose that video and set **In place of** to the one to replace: it is deleted once the new one is in, and a failed download leaves it as it was.
- **Remove** takes away the video the song plays first, and the next one takes its place (an official video before a live one before a lyric one, the oldest first); deleting the song deletes them all. All of them count in [how much room they take](#how-much-room-they-take), another song that wants the same video gets the same file, and with **Files for media servers** on each gets its own `.nfo`, poster and tags.

New live videos also come on their own, for the artists you name: see [More live videos on their own](#more-live-videos-on-their-own).

### More live videos on their own

A band keeps playing its songs, and a concert uploaded today is one no lookup would ask about: the song has its video. With **Look for more live videos every night** on (Settings → Downloads & files → Music videos, off by default), every night at 04:00 Downtify looks again for the songs filmed on stage — only for the songs by the artists in **Only for these artists**, and only those that have their video; with no artist in that list nothing happens.

- One search a song ("Kanonenfieber Z-Vor! live"), a second apart, at most 100 songs a night; the next night takes the next ones. A song looked at isn't asked about again until [Don't check a track again for](library-upgrade.md#dont-check-a-track-again-for) has passed, so a concert uploaded later is found then.
- It takes only what the rules take for a new download's video: the artist's or their label's upload, filmed on stage by its own YouTube title, of the song's length, not another version and not one picture. Fan recordings, playthroughs, "official audio" uploads and lyric videos stay out, and so does a song that is a live recording itself.
- Each new live video is saved beside the song's videos, named as under [Several videos for one song](#several-videos-for-one-song), up to 3 live videos a song (counting the ones you added). The video the song plays first, chosen by you or not, stays first; a video the song has is never fetched again, and one another song has is given to it as the same file (unless **Same video for several songs** says to download it for each song).
- Downloads stop when free space falls below [the download queue's limit](download-queue.md#when-the-disk-is-almost-full), and when YouTube refuses them; the run waits on the Maintenance page to be resumed.
- **Look for more live videos** on the Maintenance page ([Upgrade library](library-upgrade.md), under **Music videos for older songs**, shown while the switch is on) does the night's look at once.

A live video found this way can be listed by a [check](#checking-the-videos-already-saved) like any video the rules picked; one you add yourself is kept as it is.

### Checking the videos already saved

A video saved before Downtify told playthroughs and "official audio" uploads apart may be one. **Check saved videos**, on the same card, reads the title each saved video has on YouTube, downloads and changes nothing, and sorts them by it:

- A video about the song rather than its music video (a playthrough, a making-of, an interview: see _Which video is picked_), or only the song's audio with a picture ("official audio", a visualizer), goes on a list. **Saved videos to look at** opens it.
- A live video gets the **Live** mark on the [Videos tab](#the-videos-tab).
- A music video or a lyric video stays as it is.

On that list, open a video on YouTube to look at it, tick it and choose:

- **Remove video** deletes the video file; the song stays, without a video until a lookup finds one.
- **Look for another** removes it and looks that song up again at once, by the rules in force.
- **Keep** leaves it as it is and takes it off the list.
- The film button at the end of a row [chooses the right video yourself](#choosing-a-video-yourself), by search or by link; once it is saved, the row leaves the list.

The check is a run of [Upgrade library](library-upgrade.md) like the lookup. It asks YouTube about one video a second, and doesn't ask about a video again until [Don't check a track again for](library-upgrade.md#dont-check-a-track-again-for) has passed. A video whose title YouTube doesn't give (removed, made private) is asked about again next time. A video saved later in a song's place starts afresh: what the check said about the one before goes with it.

## The Videos tab

**Library → Videos** (`/library/videos`) lists every music video saved in the library, to watch on their own, the way Plex or Jellyfin show films:

- **The latest video** fills a banner at the top, with **Play** and **Shuffle all**.
- **Continue watching** holds the videos you stopped halfway, the most recent first. Where you stopped is kept by the browser (not your account), for the last 200 videos; a video watched to the end, or for less than ten seconds, starts from the beginning again.
- **All videos** comes after, as a grid of pictures with each one's length (and **Live** on a live video, once [checked](#checking-the-videos-already-saved)). **Filter videos** narrows it by title, artist or album, and the sort menu orders it by **Recently added**, **Name** or **Artist** (grouped under each artist). Each video's **⋯** menu plays its song instead, opens its album or artist, or [chooses another video](#choosing-a-video-yourself) for the song.

The picture of each video is a frame from the video itself (a third of the way in, black bars cropped away), made by ffmpeg on the server the first time the tab is opened and kept in `<data>/video_posters`. Until it is ready, the song's cover stands in.

Clicking a video opens it full window, **with its own sound**: the music player pauses meanwhile and carries on when you close it. The controls step aside while it plays and come back when you move the mouse or touch the screen. A video you had stopped halfway picks up where you left it (**Start over** goes back to the beginning). When it ends, the next one of the list you opened it from begins; during its last ten seconds a card shows what comes next, and **Up next** lists the whole queue to jump around in.

| Key                   | Does                       |
| --------------------- | -------------------------- |
| `Space` / `K`         | Play or pause              |
| `←` / `→`             | Back or forward 5 seconds  |
| `J` / `L`             | Back or forward 10 seconds |
| `↑` / `↓`             | Volume                     |
| `M`                   | Mute                       |
| `F`                   | Full screen                |
| `Shift+N` / `Shift+P` | Next or previous video     |
| `Esc`                 | Close                      |

The address carries the video playing (`/library/videos?watch=…`), so the browser's Back button closes it and the link opens it again. The tab lists the same videos the Library shows you: a song [hidden from you](users.md#hiding-from-users) hides its video too.

## Watching in the player

When the song playing has a music video, **Now playing** shows it as its **background**, on wide screens and phones alike: the cover, the title and the lyrics stay where they are, over a dark veil that keeps them readable. The video fades in once it can play.

It always fills the whole screen, whatever the screen's shape: its edges are cropped like a cover image, and black bars burnt into the video itself (an old 4:3 clip inside a widescreen frame, a letterboxed "cinematic" one) are measured once and zoomed out of view.

The video plays **without sound**: you keep hearing the song itself, so the [equalizer](player.md#equalizer), volume normalization and the lyrics' timing all work as usual. The picture follows the song — pausing, seeking, skipping and the playback speed — and a song longer than its video holds the video's last frame. A video with an intro or ending of its own may not line up exactly with the song.

A video saved while the song was already playing shows up within half a minute, without reloading the page.

To keep the usual background, turn off **Play music videos** in **Settings → General → Player**. It is yours: it follows your account to every browser you sign in to, and changes nothing for anyone else.

## Media servers (Plex, Jellyfin, Kodi)

Plex finds a song's music video by its name next to the song: the default **Video file name** is enough. Jellyfin, Kodi and Emby want a little more. Turn on **Files for media servers (Plex, Jellyfin, Kodi)** in **Settings → Downloads & files → Music videos**, and every music video gets, next to it:

- `03 - Night Drive-video.nfo`, the description Jellyfin, Kodi and Emby read: the song's title, its artists (one `<artist>` each), album, year and genre, from the song's own tags; `Live` or `Lyric video` as a tag for a live or lyric video; the length; and the YouTube id.
- `03 - Night Drive-video-poster.jpg`, a frame from the video, the picture the [Videos tab](#the-videos-tab) shows for it.
- In an MP4, the same title, artists, album, year and genre as the file's own tags, the song's cover, and the YouTube link as its comment, for players that read nothing beside the file. An MKV gets the `.nfo` and the poster only.

With the default **Video file name**, a live video is renamed `03 - Night Drive-live.mp4` and a lyric video `03 - Night Drive-lyrics.mp4`, the names Plex gives those kinds; a name of your own is left as it is. What kind a video is, [the check of the saved videos](#checking-the-videos-already-saved) says; a video no check has read yet is asked about by its title on YouTube when it is saved, or by **Write media server files** below — never when you edit a song's tags.

The files follow the song. Editing its tags (the tag editor, the artwork and tag repairs of [Upgrade library](library-upgrade.md), replacing its audio), saving another video in its place or deleting the video rewrites or removes them, and a file that already says the same is left alone, so the video keeps its date and a media server doesn't list it as new. New tags go into a copy of the MP4 that takes its place once complete — a crash halfway leaves the video as it was — so writing them needs room for one more copy of that video for a moment. Songs that share one video as hard links share its MP4 tags (the song written last wins), but each gets an `.nfo` with its own album.

For the videos saved before the switch was on, **Write media server files** on the **Music videos for older songs** card writes the ones that have none; **Write all again** rewrites them for every video. Both show while the switch is on, download nothing, and ask YouTube only about a video no check has read yet, one a second. Turning the switch off writes no more of them and keeps the ones already there; delete the `.nfo` and `-poster.jpg` beside a video by hand if you don't want them.

## How much room they take

Once there are any, the **Your library** panel on the Home page counts them: **Music videos** is how many video files there are, **Music videos on disk** how much room they take. Each account counts the videos of the songs it sees in its Library. Admins find more on the [Storage and usage](storage-usage.md) page: a **Music videos** tile with their size, how many files and for how many songs, and **Music videos** as a kind of its own in each folder's breakdown. A file several songs share as hard links counts once everywhere, since it takes its room once; a copy made where no link was possible is a file of its own.

## API

[`GET /api/music-video`](../api-reference.md#get-apimusic-video) answers `{video, url, crop, video_id}` for a library song that has a video, and `GET /api/music-video/file` streams it. The Videos tab lists them with [`GET /api/music-videos`](../api-reference.md#get-apimusic-videos), and takes each one's picture from [`GET /api/music-video/poster`](../api-reference.md#get-apimusic-videoposter). The search page uses [`GET /api/music-video/search`](../api-reference.md#get-apimusic-videosearch), [`GET /api/music-video/preview`](../api-reference.md#get-apimusic-videopreview), [`GET /api/music-video/song`](../api-reference.md#get-apimusic-videosong) and [`POST /api/music-video/download`](../api-reference.md#post-apimusic-videodownload).

Videos for songs already in the library are looked up and saved by [`POST /api/library/upgrade/scan`](../api-reference.md#post-apilibraryupgradescan) with the categories `music_video_lookup` and `music_video`; the list in between is [`GET /api/library/upgrade/music-videos`](../api-reference.md#get-apilibraryupgrademusic-videos), and [`POST /api/library/upgrade/music-videos/discard`](../api-reference.md#post-apilibraryupgrademusic-videosdiscard) takes videos off it. The category `music_video_files` writes the [files for media servers](#media-servers-plex-jellyfin-kodi) next to the saved ones. The category `music_video_check` checks the saved ones; what it lists is [`GET /api/library/upgrade/music-videos/flagged`](../api-reference.md#get-apilibraryupgrademusic-videosflagged), and [`POST /api/library/upgrade/music-videos/remove`](../api-reference.md#post-apilibraryupgrademusic-videosremove) or [`POST /api/library/upgrade/music-videos/keep`](../api-reference.md#post-apilibraryupgrademusic-videoskeep) settles them.
