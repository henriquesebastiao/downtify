---
icon: lucide/image
---

# Change Cover

A song without a cover, the sleeve of the wrong edition, or a blurry picture: **Change cover** lets you pick another one by hand, for one song or for a whole album. The picture is saved inside the music files, so Navidrome, Jellyfin and every other player show it too.

Only admins can change covers (see [Users & Sign-in](users.md#admins-and-users)).

## Changing a cover

1. Open the menu of a song (right-click, or the **⋯** button) and choose **Change cover…**. For every song of an album at once, open the album's page and choose it in the **⋯** menu there.
2. Downtify searches **YouTube Music** and **iTunes** for the artist and the album (or the title, when the song has no album) and shows the covers it finds. Change the search when the right one isn't among them.
3. Click a picture. It appears next to the results with its size in pixels, so you notice a small one before you use it.
4. Press **Change cover**.

Two other ways to get a picture:

- **A link.** Paste the address of an image (`https://…/cover.jpg`) into the search field and press **Search**.
- **Your own file.** Press **Upload from your device** and pick a JPEG, PNG, WebP or GIF of up to 15 MB. This works in [library-only mode](library-only.md) too, where searching and links are off.

When some songs of an album can't be changed (a read-only music folder, a file that is gone), the dialog says how many kept their cover and why. The others have the new one.

## What changes in the files

- **The picture.** It replaces the pictures embedded in the file. JPEG and PNG are saved as they are, up to 3000 × 3000 pixels and 5 MB. Larger ones, and WebP and GIF, are turned into a JPEG first.
- **Nothing else.** Audio, title, artists, lyrics and all other tags stay as they are. Downtify changes a copy, reads it back, and only then puts it in place of the file, so a file that can't be written stays as it was.
- **`cover.jpg`.** An album folder's `cover.jpg` is replaced as well when all songs of that folder got the new picture. A folder without one doesn't get one.
- **The date.** The file counts as changed now, so other players notice the new cover. In Downtify the songs move to the top of "Recently added".

`.mp3`, `.flac`, `.m4a`, `.ogg` and `.opus` files can be changed, including songs in [existing music folders](external-library.md) that Downtify may write to.

## Your choice is kept

[Upgrade library](library-upgrade.md) leaves a cover you picked by hand alone, even when a source has a larger one. Downtify notes the choice in the file itself (a `DOWNTIFY_COVER` tag), so it also survives moving or renaming the file. You can change the cover again at any time.

The API is in the [API reference](../api-reference.md#get-apicoverssearch).
