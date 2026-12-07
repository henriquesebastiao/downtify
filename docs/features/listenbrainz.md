---
icon: lucide/audio-lines
---

# ListenBrainz

Downtify can send the songs you play to your [ListenBrainz](https://listenbrainz.org/) profile, so your listening history, stats and ListenBrainz's recommendations include what you play in Downtify. It sends the plays made in:

- Downtify's own player, in the browser;
- the Downtify apps;
- [Subsonic apps](subsonic.md) connected to Downtify, like Symfonium or Feishin.

Every account sets this up for itself, with its own ListenBrainz token: your plays only ever go to your profile, and nobody else, admins included, sees your token.

## Turning it on

1. Sign in to [listenbrainz.org](https://listenbrainz.org/) and copy your **user token** from [your settings page](https://listenbrainz.org/settings/).
2. In Downtify, open **Settings → Apps → ListenBrainz**, paste it into **User token** and press **Check and save**. Downtify asks ListenBrainz whether the token works first, then shows **Connected as** your ListenBrainz name.
3. **Send my plays to ListenBrainz** turns on by itself. Switch it off at any time to stop sending without removing the token.

The token is kept on the server for your account only and is never shown again, only its last four characters. **Remove** forgets it.

## If Navidrome sends your plays already

Navidrome can send plays to ListenBrainz too (its own ListenBrainz scrobbling). If you turned that on, switch on **Is Navidrome already sending your plays to ListenBrainz?**: Downtify then sends nothing and leaves it to Navidrome.

::: warning Plays made in Downtify don't go through Navidrome
Navidrome only sends what you play in apps connected to **Navidrome**. Songs played in Downtify, the Downtify apps or Subsonic apps connected to **Downtify** never go through Navidrome, so with this switch on they don't reach ListenBrainz at all. Leave it off to have Downtify send those: the two never send the same play, so nothing is counted twice.
:::

## What gets sent

A song counts once **half of it** (or **four minutes**, for long songs) has played, exactly like on your [Stats](stats.md#what-counts-as-a-play) page. Each play is sent with:

| Field | What Downtify sends |
| ----- | ------------------- |
| Artist and title | As the library has them, or as the player knows them for a song that isn't downloaded yet |
| Album | When it's known |
| Length | When it's known |
| When | When it was played; plays an app sends later (made offline) keep their own time |
| Player | `Downtify` and its version |

A play an app reports twice (a retry) is sent once. Songs without a title, and podcast episodes, aren't sent.

## When ListenBrainz can't be reached

Plays are sent in the background, a moment after they count. When ListenBrainz (or the internet) is away, they wait and go later, oldest first; the card says how many are waiting. Up to 5,000 plays are kept waiting per account, the oldest dropped first past that.

If ListenBrainz refuses your token (you made a new one, say), Downtify stops sending and says so in the card until you save your current token again. Plays waiting when you switch sending off, or switch on the Navidrome question, are not sent later.

## A self-hosted server

**Server address** is empty for listenbrainz.org. Fill it in only for a server of your own that speaks the ListenBrainz API, like a self-hosted ListenBrainz or a scrobble server that accepts ListenBrainz submissions. Downtify adds `/1/submit-listens` and `/1/validate-token` itself.

## For developers

`GET /api/me/listenbrainz`, `PATCH /api/me/listenbrainz` and `PUT /api/me/listenbrainz/token`, each the signed-in account's own. See the [API reference](../api-reference.md#listenbrainz).
