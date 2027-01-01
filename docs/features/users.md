---
icon: lucide/users
---

# Users & Sign-in

Everyone who uses Downtify signs in with a **username and password**, and each person can have an account of their own. An admin manages the accounts in **Settings → Users** and sees what everyone does in **Settings → Activity**.

## Signing in for the first time

A new server has one account:

| Username | Password |
|----------|----------|
| `admin` | `downtify` |

Sign in with it and **change the password** in **Settings → General → Account**: anyone who knows Downtify knows the default one. Until you do, Downtify reminds you after signing in and shows a warning in Settings.

::: warning Change the default password before exposing the server
The default password protects nothing. Change it before you make Downtify reachable from outside your home network — and use HTTPS there (see [Behind a reverse proxy](mobile-apps.md#behind-a-reverse-proxy)).
:::

### Upgrading from an older version

A server that ran a version without accounts gets the same `admin` account, and the sign-in page says so once — until an admin signs in — with the username and password to use:

- If you had set a password under the old **Require sign-in** option, that password keeps working for `admin`.
- Otherwise it's `downtify`.

Browsers signed in before the upgrade sign in again. Phones paired before it stay paired, and now belong to `admin`.

## Admins and users

| | Admin | User |
|---|---|---|
| Listen, search, download, like, Discover, Charts, Finder, podcasts | ✓ | ✓ |
| Pair phone apps (to their own account) | ✓ | ✓ |
| Settings → General (their own account and preferences), Apps, About | ✓ | ✓ |
| Every other setting (sources, files, tags, Navidrome, library, server), renaming the server | ✓ | |
| [Share their own playlists](#sharing-playlists) (view-only), follow public ones, save copies | ✓ | ✓ (when the admin allows it) |
| Delete files and playlists (a user only [what they downloaded](#deleting-songs) and their own playlists), manage their own playlist watches and podcast subscriptions, replace a track's audio, edit artist photos | ✓ | ✓ (own only) |
| [Hide songs, albums and artists from users](#hiding-from-users) | ✓ | |
| Manage users, see the activity log | ✓ | |

A user who tries something that needs an admin gets a message saying so.

## Your library

The library is shared (unless an admin gives each user a library of their own, see below): every account sees every song anyone downloaded — in the Library, in search results marked as downloaded, and on a paired phone. Files are never stored twice: when two people download the same song it lands on disk once, with one owner each.

Likes, playlists (downloaded and Library-created) and the download queue stay yours, unless you are an admin — or you [share a playlist](#sharing-playlists) so others can see it. Listening is shared — anyone can play, preview or stream any track, and add anything to their own playlists. Asking for a track someone else is already downloading joins their job instead of fetching it twice: one queue row, one download, and an ownership each — each waiter sees their place in the queue.

Podcasts, playlist watches and Discover history work the same way: each account subscribes to its own shows, follows its own playlists and artists, and trains its own suggestions. An admin sees every account’s rows. Listening itself stays shared — anyone can play, preview or stream any track.

### Sharing playlists

A playlist is private to its owner (and admins) until its owner shares it, from **Share…** on the playlist page or in its **⋯** menu. Playback is already shared between accounts; this is only about who can *see* a list. Every playlist can be shared except *Liked songs*, imported ones included.

| Visibility | Who sees it |
|------------|-------------|
| **Private** | Only the owner and admins — the default |
| **Specific people** | The usernames the owner picked |
| **Public** | Everyone on the server |

Other people's playlists never mix into your own. The Library's **Playlists** tab lists them in two sections under your own, each entry labelled with its owner:

- **Shared with me** — playlists aimed at you by name, always shown. A newly shared one carries a **New** marker until you open it.
- **Public playlists** — everyone's public ones, sorted by owner and name, searchable with the tab's filter, showing the owner, the number of songs and whether you follow it. The section starts folded, and you can hide it altogether with **Settings › General › Show public playlists** (on by default; it is yours, like the theme).

The sidebar also shows a few of what is shared with you and of the public playlists you follow.

**What a viewer can do:** play, shuffle, add to the queue, download as a ZIP (or to a phone or desktop app), **Follow** a public playlist so it stays in their lists — even with *Show public playlists* off — and follows its owner's changes, and **Save a copy**: a private, editable playlist of their own, with the songs they can see. A viewer can't edit, rename, delete, share or detach someone else's playlist. The owner of a Library playlist can also make some of the people it is shared with its editors, who add and remove its songs — see [Collaborative playlists](collaborative-playlists.md).

**Unsharing:** when the owner makes a playlist private again, or removes someone from the list, it leaves that person's lists at once (followed or not); a playlist that stops being public is no longer followed. Copies people already saved stay with them. Renaming a shared playlist keeps it shared; deleting it takes the sharing with it. Songs an admin [hides from users](#hiding-from-users) are left out of a shared playlist's tracks for them, as everywhere.

An admin can turn the whole thing off with **Settings › Library › Allow users to share playlists** (on by default). While it is off, every share is hidden and nobody can share or follow — the shares return when it is switched back on.

Paired apps get the same lists: [`GET /api/v1/playlists`](../api-reference.md#get-apiv1playlists) says who owns each and whether it is view-only, and `playlists_changed` on the WebSocket tells them to refresh.

### Hiding from users

Admins decide what the other accounts see. Everything is visible to everyone until an admin hides something: a **song**, a whole **album** or a whole **artist**. Hidden items leave the Library, search's "in library" marks, playlists' track lists and what a paired phone syncs — for users, not for admins.

- **In the Library**, open the `…` menu of a song, album or artist and choose **Hide from users** (or **Show to users** to undo it). In the Tracks tab, select several songs and use **Hide from users** in the selection bar.
- Admins keep seeing everything. What is hidden carries a small crossed-out eye, and its tooltip says why: hidden on its own, with its album, or with its artist.
- **Settings › Users › Hidden from users** lists every hidden artist, album and song, with **Show to users** next to each.
- A hidden song stays hidden when it is moved to another folder, and when [Upgrade library](library-upgrade.md) or [Replace audio](replace-audio.md) rewrite its file. Deleting the file forgets the rule.
- An album rule matches the album's artist and title, and an artist rule the artist the Library groups the song under — the same names the Library's Albums and Artists tabs use.

::: info Hiding is about what is listed
It controls what accounts see in the app, not who can fetch a file whose address they already know. Don't use it to protect sensitive files.
:::

Hiding and showing are recorded in the [activity log](#activity).

### A library for each user

By default the library is shared. To give each account a library of its own instead, an admin turns on **Settings › Library › Each user has their own library**. Then a user sees:

- the songs they downloaded, including what their own playlist watches and artist watches brought in;
- the songs of the playlists they can open: their own, those [shared with them](#sharing-playlists) and the public ones they follow, so a shared playlist still has its songs.

Everything else leaves their Library, search's "in library" marks and what a paired phone syncs. When two people download the same song it is still stored once, and each of them sees it. Admins keep seeing everything, and songs nobody downloaded through an account (added to the folder by hand, or from before accounts existed) are only shown to admins. Like [hiding](#hiding-from-users), it controls what is listed, not who can fetch a file whose address they already know.

### Deleting songs

Deleting a song takes it off the disk for everyone, so it follows who downloaded it. An admin can delete anything. A user can delete a song they downloaded themselves; when someone else downloaded the same song too, deleting only gives up their own claim and the song stays in the shared library. A song nobody downloaded through an account (a playlist-monitor sweep, a pre-accounts download, an [extra folder](external-library.md)) can only be deleted by an admin. Deleting an imported playlist keeps audio still listed in another playlist or recorded by an artist watch, even when the audio sits inside the deleted playlist’s folder. The playlist’s own, unshared downloads can still be removed when the music trash is off.

### Per-account usage

**Settings › Users** lists, under every account, what it holds: tracks and their size, likes, playlists, downloads ordered and traffic both ways (fetched from upstream vs. served to clients), with the totals across everyone underneath. "Tracks" counts the songs an account downloaded, not what it can see.

## Your account and preferences

**Settings → General** starts with your **Account**: change your username or password, or sign out. You can also sign out from the sidebar (or **More** on a phone).

The rest of **General** — theme, language, showing lyrics in the player, albums in search results — is **yours**: it follows your account to every browser you sign in to, and changes nothing for anyone else.

**Settings → Apps** lists the phones paired to your account (an admin sees everyone's, with their owner). **Sign out everywhere** unpairs your apps and signs you out of every browser. You can choose to keep this browser and some of your apps.

The same page lists the **browsers you're signed in to**, with when and from which address each was last used, and signs them out one by one. A browser is signed out after 30 days without use. To stay signed in until you sign out yourself, turn on **Keep me signed in** when you sign in, or **Keep signed in** next to the browser. Use it only on devices that are yours. A paired app, or one signed in with your password, always stays signed in until you unpair it.

## Managing users

In **Settings → Users** an admin can:

- **Add a user** — username (3 to 32 letters, digits, `.`, `-` or `_`), password (at least 8 characters) and role.
- **Edit** a user — rename them, make them an admin or a user, or give them a new password (which signs them out of their browsers; their apps stay paired).
- **Delete** a user — their apps are unpaired and their browsers signed out. Their files stay on disk (admins can still see them); their likes, playlists, podcast subscriptions, watches, suggestions history and traffic counters go with them.
- **Sign out everyone** — every app of every user is unpaired and every browser signed out, yours too.

There's always at least one admin: the last one can't be deleted or made a user, and you can't delete your own account.

## OpenID Connect

Downtify can add an optional **Continue with identity provider** button to the sign-in page and authenticate through an OpenID Connect provider such as Authelia, Authentik, Keycloak or Pocket ID. Local username/password sign-in stays available unless you disable it. The browser flow uses Authorization Code with PKCE; Downtify verifies the provider's signed ID token before creating its own session cookie.

Set these variables on the server and register the callback URL shown below as an allowed redirect URI in your provider:

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `DOWNTIFY_OIDC_ISSUER` | Yes | | The exact issuer URL from the provider's discovery document. |
| `DOWNTIFY_OIDC_CLIENT_ID` | Yes | | The registered client ID. |
| `DOWNTIFY_OIDC_CLIENT_SECRET` | Yes | | The confidential client's secret. |
| `DOWNTIFY_OIDC_REDIRECT_URI` | No | Derived from the request | Public callback URL, normally `https://music.example.com/api/auth/oidc/callback`. Set it explicitly when Downtify is behind a reverse proxy. |
| `DOWNTIFY_OIDC_SCOPES` | No | `openid profile email` | Space-separated OIDC scopes. |
| `DOWNTIFY_OIDC_USERNAME_CLAIM` | No | `preferred_username` | Claim used as the new Downtify username; falls back to `email`, then `sub`. |
| `DOWNTIFY_OIDC_GROUPS_CLAIM` | No | `groups` | Claim containing a string or list of group names. Dotted paths such as `realm_access.roles` are supported. |
| `DOWNTIFY_OIDC_ALLOWED_GROUPS` | No | _(empty)_ | Comma-separated groups allowed to sign in. Empty means any authenticated identity. |
| `DOWNTIFY_OIDC_ADMIN_GROUPS` | No | _(empty)_ | Comma-separated groups whose members receive the Downtify admin role. Everyone else is a user. |

For example, the provider's client needs the callback `https://music.example.com/api/auth/oidc/callback` and the scopes `openid profile email`. For a reverse proxy, also configure [`DOWNTIFY_TRUSTED_PROXIES`](../getting-started/environment-variables.md#mobile-apps-and-sign-in) or set the redirect URI explicitly.

The first successful sign-in creates a Downtify account. Identity is keyed by the exact `issuer` and OIDC `sub`, not by a mutable username or email. An existing local account is **never** linked automatically by matching username or email; if a claimed username is already taken, Downtify adds a stable suffix. Admins can still manage local roles in **Settings → Users**, while a configured admin-group mapping is synchronized on every OIDC sign-in. If the mapped group change would remove the server's last admin, Downtify rejects that sign-in until another admin exists.

To turn off username/password login for both the web page and the app's password-token endpoint, set `DOWNTIFY_DISABLE_LOCAL_LOGIN=true`. OIDC and code-based app pairing remain available. This does not revoke existing browser sessions or device tokens. It requires a complete OIDC configuration and is separate from `DOWNTIFY_DISABLE_AUTH`, which removes authentication entirely.

## Activity

**Settings → Activity** (admins) shows, like Jellyfin's dashboard:

- **Playing now** — what each browser and app is playing, by whom, where it is in the song, and whether it's paused. It refreshes every few seconds.
- **History** — sign-ins (and failed ones, with the address they came from), sign-outs, songs played, downloads, likes, deleted files, lyrics timing adjusted, songs hidden from or shown to users, apps paired and unpaired, accounts added, changed or deleted, passwords and settings changed. Filter by user or by kind. Saved settings are listed by name only, never their values. Entries are kept for 90 days.

Apps report what they play too — see the [mobile client contract](../mobile-client-contract.md#8-report-plays).

## Turning accounts off

A server only you can reach — on your own computer, or behind something that already asks for a password — may not need accounts at all. Set `DOWNTIFY_DISABLE_AUTH=true` (see [Environment Variables](../getting-started/environment-variables.md#mobile-apps-and-sign-in)):

```yaml
environment:
  - DOWNTIFY_DISABLE_AUTH=true
```

Then:

- There's no sign-in page: whoever opens Downtify uses it as the first admin (`admin` on a new server).
- The sign-out buttons, **Settings → Users**, the **Account** part of **Settings → General** and **Sign out everywhere** in **Settings → Apps** are gone.
- Phones can still be paired (to that admin), and **Settings → Activity** still shows what plays where.
- Theme, language and the other **General** preferences are kept as that admin's.

::: warning Anyone who can reach the server can do everything
With accounts off, nothing asks who you are: everyone on your network — or on the internet, if the port is exposed — can change settings, delete music and pair a phone. Don't turn accounts off on a server others can reach.
:::

Set it to `false` (or remove it) and sign-in is required again, with the accounts, passwords and apps as they were.

## Forgot the password?

Run this on the server — `admin` gets the password `downtify` back (and is recreated as an admin if it was renamed or deleted); other accounts and paired apps are left alone:

```bash
docker exec downtify python main.py auth-reset
```

Outside Docker, run `python main.py auth-reset` (or `uv run python main.py auth-reset`) in Downtify's folder. Then sign in and change the password.

## Scripts and the API

Every API call needs credentials now (see the [API reference](../api-reference.md#server-and-sign-in)). A script can sign in with `POST /api/auth/login` and keep the `downtify_session` cookie, or use a paired device's token.
