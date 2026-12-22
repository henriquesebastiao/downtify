---
icon: lucide/audio-waveform
---

# Sounds like this

[AudioMuse-AI](https://github.com/NeptuneHub/AudioMuse-AI) is a free server you run yourself. It listens to every song of your Navidrome, Jellyfin or other media server and works out which ones sound alike, whatever their genre tags say. Connect it to Downtify and every song's menu gets **Sounds like this**: a mix of the songs in your library that come closest to it, to play or to save as a playlist.

It only picks from music you already have. To find songs you don't have yet, use [Similar](similar.md).

## Connecting AudioMuse-AI

AudioMuse-AI has to be running already, with its first analysis of your library done.

1. As an admin, open **Settings → Apps → AudioMuse-AI** in Downtify and switch on **Use AudioMuse-AI**.
2. In **AudioMuse-AI URL**, enter the address Downtify's server reaches it at, like `http://audiomuse:8000`.
3. In **API token**, enter the one from AudioMuse-AI's setup. Leave it empty if sign-in is turned off there.
4. Press **Test connection**, then save.

## Making a mix

Open a song's menu and choose **Sounds like this**. The mix starts with that song, followed by the others, closest first. Choose **25**, **50** or **100** songs, then play it or press **Save as playlist**. A saved mix is an ordinary playlist: edit it as you like, it doesn't change by itself.

## Good to know

- Everyone signed in can make mixes, each from the songs their account can see.
- AudioMuse-AI knows a new song only after its next analysis. Until then, Downtify says that the song hasn't been analysed yet.
- Downtify finds the songs AudioMuse-AI names by artist and title. Songs that aren't in Downtify's library are left out, so a mix can be shorter than you asked for.
- Downtify sends a song's title and artist to your own AudioMuse-AI and nowhere else. It starts and changes nothing there.

## API

See [`GET /api/library/sounds-like`](../api-reference.md#get-apilibrarysounds-like) in the API Reference.
