---
icon: lucide/settings
---

# Környezeti változók

Minden környezeti változó opcionális. A Downtify egyik nélkül is azonnal működik.

## Alapvető

| Változó | Alapértelmezés | Leírás |
|----------|---------|-------------|
| `DOWNTIFY_PORT` | _(nincs beállítva)_ | A port, amelyen a szerver figyel (a konténeren belül). Ha nincs beállítva: a **Beállítások → Szerver → Port** alatt választott port, különben `8000`. Beállítva elsőbbséget élvez, és a Beállítások mezője zárolt. Másik gazdagépport elérhetővé tételéhez módosítsd a portleképezés bal oldalát. Lásd: [A port módosítása](../features/server.md#changing-the-port). |
| `DOWNLOAD_DIR` | `/downloads` | A könyvtár, ahová a hangfájlok mentődnek. Írd felül, ha a könyvtáradat egyéni útvonalra csatolod. |
| `HOST` | `0.0.0.0` | A webszerver kötési címe. |
| `DOWNTIFY_LOG_LEVEL` | `info` | Az alkalmazás naplószintje (`debug`, `info`, `warning`, …). |
| `TZ` | `UTC` | Helyi időzóna (IANA-név, pl. `America/Sao_Paulo`), amely alapján a lenti `DOWNTIFY_MONITOR_SYNC_TIME` értelmeződik. |

## Adatbázis

Alapértelmezés szerint a Downtify az adatait a `DATABASE_DIR` alatti SQLite-fájlokban tárolja. A `DATABASE_URL` beállításával PostgreSQL-t használhatsz helyette; az [Adatbázis](../database.md) oldal leírja a beállítást, a migrációkat és azt, hogy mi hol tárolódik.

| Változó | Alapértelmezés | Leírás |
|----------|---------|-------------|
| `DATABASE_URL` | _(nincs beállítva)_ | PostgreSQL-kapcsolati URL, `postgresql://felhasználó:jelszó@gazdagép:5432/adatbázisnév` (a `postgres://` is működik). Ha nincs beállítva: SQLite. Ha be van állítva: azok a tárolók, amelyek egyébként SQLite-fájlok lennének (könyvtár, figyelő, fiókok, aktivitás, doctor), PostgreSQL-t használnak. Más sémájú érték elutasításra kerül. Az URL soha nem jelenik meg hibaüzenetekben. |
| `DB_POOL_MIN` | `2` | A PostgreSQL-készlet által nyitva tartott kapcsolatok száma. `0` vagy több legyen. |
| `DB_POOL_MAX` | `20` | A PostgreSQL-készlet által nyitható legtöbb kapcsolat. Legalább `1` legyen, és legalább `DB_POOL_MIN`. |
| `DB_POOL_TIMEOUT` | `10` | Másodpercek, amennyit egy kérés szabad kapcsolatra vár, mielőtt meghiúsul. |
| `DB_SEARCH_PATH` | _(nincs beállítva)_ | A használandó PostgreSQL-séma, más alkalmazásokkal megosztott adatbázishoz. Csak egyszerű azonosító: betűk, számjegyek és aláhúzásjelek, számjeggyel nem kezdődhet. Ha nincs beállítva: a szerver alapértelmezett sémája (`public`). |
| `DATABASE_DIR` | `/data` | A beállítások, gyorsítótárak és SQLite-fájlok könyvtára. PostgreSQL mellett is használatban marad mindenre, ami nem adatbázistábla. |
| `YTDLP_DIR` | `DATABASE_DIR/ytdlp` | Ahol a yt-dlp letölti, átalakítja és felcímkézi a YouTube- és SoundCloud-dalokat, a zenemappán kívül. Az `in-progress/` a befejezetlen letöltéseket tartja (hiba esetén és induláskor törlődnek); a kész dal a `completed/` mappán át kerül a könyvtárba. A Navidrome sosem lát félkész fájlt. A `DOWNLOAD_DIR`-rel azonos lemezen az áthelyezés azonnali; másik lemezen a dal átmásolódik, majd a helyére nevezik át. |
| `POSTGRES_PASSWORD` | `downtify` | Csak Docker Compose esetén (a tárolóban lévő `docker-compose.yml` olvassa, nem a szerver): a mellékelt `postgres` szolgáltatásban lévő `downtify` felhasználó jelszava, amelyet a `DATABASE_URL` is használ. Az első indítás előtt tedd egy `.env` fájlba a Compose-fájl mellé. A PostgreSQL csak az adatkötet létrehozásakor alkalmazza, így a későbbi módosítás nem változtatja meg egy meglévő adatbázis jelszavát. |

```yaml
environment:
  - DATABASE_URL=postgresql://downtify:change-me@postgres:5432/downtify
```

## Lejátszási lista figyelő

| Változó | Alapértelmezés | Leírás |
|----------|---------|-------------|
| `DOWNTIFY_MONITOR_SYNC_TIME` | _(nincs beállítva)_ | A napszak (24 órás `HH:MM`, a fenti `TZ` szerint helyi), amikor a napi vagy hosszabb (naponta, hetente, 2 hetente, havonta) intervallumú [Lejátszási lista figyelő](../features/playlist-monitor.md#choosing-a-daily-sync-time) szinkronizálásoknak le kell futniuk. Hagyd beállítatlanul, hogy pontosan egy intervallummal az előző ellenőrzés után szinkronizáljon, bármilyen időpontra essen is. |

```yaml
environment:
  - TZ=America/Sao_Paulo
  - DOWNTIFY_MONITOR_SYNC_TIME=03:00
```

## Mobilalkalmazások és bejelentkezés

Lásd: [Mobilalkalmazások](../features/mobile-apps.md) és [Felhasználók és bejelentkezés](../features/users.md). A bejelentkezés kötelező, kivéve ha a `DOWNTIFY_DISABLE_AUTH` értéke `true`; a korábbi verziók `DOWNTIFY_REQUIRE_SIGN_IN` változóját már nem használja (amíg be van állítva, figyelmeztetést naplóz).

| Változó | Alapértelmezés | Leírás |
|----------|---------|-------------|
| `DOWNTIFY_DISABLE_AUTH` | `false` | A `true` kikapcsolja a fiókokat: senki nem jelentkezik be, és aki eléri a szervert, adminisztrátorként használja. A bejelentkezési oldal, a kijelentkezés gombok, a **Beállítások → Felhasználók** és a **Beállítások → Általános** fiókrésze eltűnik. A párosított alkalmazások tovább működnek. Állítsd vissza `false`-ra (vagy töröld), és a bejelentkezés újra kötelező, a fiókok pedig úgy maradtak, ahogy voltak. Lásd: [Felhasználók és bejelentkezés](../features/users.md#turning-accounts-off). |
| `DOWNTIFY_DISABLE_LOCAL_LOGIN` | `false` | `true` disables username/password login in the web UI and `POST /api/auth/token`. OIDC and app pairing remain available; current sessions and device tokens are not revoked. Requires all three OIDC credentials below. |
| `DOWNTIFY_OIDC_ISSUER` | _(unset)_ | The exact OIDC issuer URL. Enables OIDC when used with client ID and secret. |
| `DOWNTIFY_OIDC_CLIENT_ID` | _(unset)_ | OIDC confidential client ID. |
| `DOWNTIFY_OIDC_CLIENT_SECRET` | _(unset)_ | OIDC confidential client secret. |
| `DOWNTIFY_OIDC_REDIRECT_URI` | _(derived)_ | Public callback URL registered with the identity provider, normally `https://music.example.com/api/auth/oidc/callback`. Set explicitly behind a reverse proxy if needed. |
| `DOWNTIFY_OIDC_SCOPES` | `openid profile email` | Space-separated OIDC scopes. |
| `DOWNTIFY_OIDC_USERNAME_CLAIM` | `preferred_username` | Claim used for new account names, falling back to `email` and then `sub`. |
| `DOWNTIFY_OIDC_GROUPS_CLAIM` | `groups` | Claim containing group names; dotted paths are supported. |
| `DOWNTIFY_OIDC_ALLOWED_GROUPS` | _(empty)_ | Comma-separated group allowlist; unset means any authenticated provider identity may sign in. |
| `DOWNTIFY_OIDC_ADMIN_GROUPS` | _(empty)_ | Comma-separated groups mapped to Downtify admins. Other OIDC users are normal users. |
| `DOWNTIFY_TRUSTED_PROXIES` | _(nincs beállítva)_ | A fordított proxyd vesszővel elválasztott címei vagy hálózatai (pl. `172.18.0.0/16,10.0.0.5`). Csak az ezektől érkező kéréseknél hisz az `X-Forwarded-For`, `X-Forwarded-Proto` és `X-Forwarded-Host` fejléceknek — a kliens címénél, amely alapján a bejelentkezési és párosítási kísérleteket korlátozza, a bejelentkezési süti secure jelzőjénél és az azonos webhelyre vonatkozó ellenőrzésnél. Ha nincs beállítva: ezeket a fejléceket figyelmen kívül hagyja. |
| `DOWNTIFY_DISCOVERY` | `true` | A `false` leállítja a szerver hirdetését a helyi hálózaton (mDNS, `_downtify._tcp`), amelyet az alkalmazások arra használnak, hogy a *Ezen a hálózaton található* alatt felsorolják. A Docker bridge hálózatában a hirdetés amúgy sem jut el a LAN-ra — lásd: [Docker Compose](docker-compose.md#finding-the-server-from-the-apps). |
| `DOWNTIFY_TRANSCODE_CACHE_MB` | `2048` | A legnagyobb méret MB-ban, amely alatt az átkódolt másolatok gyorsítótárát (`/data/transcode_cache`) tartja; a legrégebben lejátszott másolatok mennek előbb. |
| `DOWNTIFY_TRANSCODE_CONCURRENCY` | `2` | Hány dalt kódol át egyszerre az alkalmazások kisebb streaming-minőségeihez. |
| `DOWNTIFY_STREAM_CACHE_MB` | `1024` | A legnagyobb méret MB-ban, amely alatt a streamelt hang gyorsítótárát (`/data/stream_cache`) tartja; a legrégebben lejátszott másolatok mennek előbb. A szerveren át történő streamelés játssza le a le nem töltött számokat ott, ahol maga a böngésző nem éri el a YouTube-ot. |
| `DOWNTIFY_STREAM_CONCURRENCY` | `2` | Hány streamletöltés futhat egyszerre. |

OIDC is optional. Configure the issuer, client ID and secret together; partial configuration prevents startup. The provider must allow the callback URL `https://<your-public-host>/api/auth/oidc/callback`. See [OpenID Connect](../features/users.md#openid-connect) for account linking, group mapping and a full explanation of local login options.

## Zenekuka

Lásd: [Zenekuka](../features/music-trash.md). Ki van kapcsolva, hacsak valamelyik nincs beállítva.

| Változó | Alapértelmezés | Leírás |
|----------|---------|-------------|
| `DOWNTIFY_TRASH` | `false` | A `true` bekapcsolja a zenekukát a letöltési mappára: az eltávolított számok 30 napig megőrzött kukába kerülnek, és a Downtify maga helyezi át a fájlokat. Amíg be van kapcsolva, csak adminisztrátorok távolíthatnak el számokat. |
| `DOWNTIFY_TRASH_CONFIG` | _(nincs beállítva)_ | Egy JSON-fájl útvonala a konténeren belül, amely felsorolja a kuka által lefedett mappákat és hogy hol fut a workere (`embedded` vagy `external`). Elsőbbséget élvez a `DOWNTIFY_TRASH`-sel szemben. Ha a fájl nem olvasható, a szerver nem indul el. Lásd: [A konfigurációs fájl](../features/music-trash.md#the-configuration-file). |

## Metrikák

Lásd: [Metrikák](../features/metrics.md). Ki van kapcsolva, hacsak a `DOWNTIFY_METRICS` nincs beállítva.

| Változó | Alapértelmezés | Leírás |
|----------|---------|-------------|
| `DOWNTIFY_METRICS` | `false` | A `true` a `/metrics` címen számokat tesz közzé a letöltésekről, a sorról, a könyvtárról és a webszerverről, a Prometheus szöveges formátumában, a Prometheus és a Grafana számára. |
| `DOWNTIFY_METRICS_TOKEN` | _(nincs beállítva)_ | Ha be van állítva, a `/metrics` csak azokra a kérésekre válaszol, amelyek `Authorization: Bearer <token>` formában elküldik. Nélküle bárki olvashatja az oldalt, aki eléri a Downtify portját. |

## Állapotellenőrzés

A képfájl beépített [Docker `HEALTHCHECK`](https://docs.docker.com/reference/dockerfile/#healthcheck) ellenőrzést tartalmaz — egyéni `--health-cmd` nem szükséges. Ez 30 másodpercenként lekérdezi a `GET /api/health` végpontot a konténer saját portján (5 másodperces időtúllépés, 20 másodperces indulási türelmi idő, 3 újrapróbálkozás, mielőtt a konténert nem egészségesnek jelöli). A `docker ps` és a `docker inspect` mutatja az eredményt, és az olyan eszközök, mint a Compose `condition: service_healthy` feltétele vagy a Watchtower, reagálhatnak rá. PostgreSQL mellett az ellenőrzés akkor is hibát jelez, ha az adatbázis nem érhető el (`503`, lásd: [`GET /api/health`](../api-reference.md#get-apihealth)).

| Változó | Alapértelmezés | Leírás |
|----------|---------|-------------|
| `DOWNTIFY_HEALTHCHECK` | `1` | Állítsd `0`-ra a beépített ellenőrzés kikapcsolásához — ekkor mindig „egészséges”-t jelent, a szerverrel való kapcsolatfelvétel nélkül. Akkor használd, ha egy külső/orkesztrátorszintű ellenőrzésnek (pl. egy Kubernetes liveness probe) kell egyedül dönteni a konténer állapotáról. |

```yaml
environment:
  - DOWNTIFY_HEALTHCHECK=0
```

## Bot-ellenes védelem / YouTube

A YouTube időnként kihívás elé állítja az automatizált letöltőket. Ezek a változók menekülőutakat adnak, ha az alapértelmezések már nem működnek.

| Változó | Alapértelmezés | Leírás |
|----------|---------|-------------|
| `DOWNTIFY_FORCE_IPV4` | _(nincs beállítva)_ | Állítsd `1`-re, hogy a yt-dlp csak IPv4-et használjon. Hasznos, ha a gazdagépednek hibás vagy sebességkorlátozott IPv6-címe van. |
| `DOWNTIFY_YT_PLAYER_CLIENTS` | `tv_samsung,visionos,ios,android,web_embedded,mweb,web,tv` | A kipróbálandó yt-dlp lejátszókliensek vesszővel elválasztott, sorrendezett listája. A Downtify alapértelmezett listája már előnyben részesíti a JavaScript-futtatókörnyezet nélkül működő klienseket. Csak akkor módosítsd, ha tudod, hogy egy adott klienst blokkolnak. |
| `DOWNTIFY_YT_PO_TOKEN` | _(nincs beállítva)_ | A yt-dlp-hez vesszővel elválasztott Proof-of-Origin tokenek, mindegyik `<client>.<context>+<token>` alakban (pl. `mweb.gvs+ABC123`). Csak akkor kellenek, ha a YouTube PO Tokeneket kezd követelni a használt kliensekhez. |
| `DOWNTIFY_COOKIES_FILE` | _(nincs beállítva)_ | Egy Netscape formátumú `cookies.txt` útvonala **a konténeren belül**. Lehetővé teszi, hogy a yt-dlp valódi böngészőmunkamenetként hitelesítsen — explicit/korhatáros számokhoz és mindig szükséges, amikor a YouTube bejelentkezési falat kényszerít. Elsőbbséget élvez a webes felületen feltöltött fájllal szemben, és a felület ezen részét csak olvashatóvá teszi. Lásd: [YouTube sütik](../features/youtube-cookies.md). |
| `DOWNTIFY_COOKIES_REFRESH_MINUTES` | `15` | Milyen gyakran (percben, `5`–`1440`) cseréli és menti a sütik életben tartása a YouTube munkamenet-sütiket. `0` kikapcsolja. A feltöltött fájlt vagy a `DOWNTIFY_COOKIES_FILE` fájlját frissíti (ha írható). Lásd: [Működőképesen tartásuk](../features/youtube-cookies.md#keeping-them-working). |
| `DOWNTIFY_COOKIES_FROM_BROWSER` | _(nincs beállítva)_ | A böngésző neve, amelyből a sütiket kinyeri (pl. `chrome`, `firefox`). Megköveteli, hogy a böngésző sütitára a konténeren belülről elérhető legyen, ezért Dockerben ritkán használható. |

::: tip Valószínűleg nincs rájuk szükséged
Feltölthetsz egy `cookies.txt` fájlt közvetlenül a **Beállítások → YouTube sütik** oldalon a webes felületen. A `/data` könyvtárban tárolódik (így túléli a konténerfrissítéseket), nem kell hozzá bind mount vagy konténerútvonal, és Windowson, macOS-en és Linuxon ugyanúgy működik. A fenti változók továbbra is támogatottak azoknak a telepítéseknek, amelyek inkább maguk kezelik a fájlt.
:::

## Példa: Docker Compose bot-ellenes beállításokkal

```yaml
services:
  downtify:
    image: ghcr.io/henriquesebastiao/downtify:latest
    ports:
      - '8000:8000'
    volumes:
      - ./downloads:/downloads
      - downtify_data:/data
      - ./cookies.txt:/cookies.txt
    environment:
      - DOWNTIFY_FORCE_IPV4=1
      - DOWNTIFY_COOKIES_FILE=/cookies.txt
    restart: unless-stopped
```

## cookies.txt beszerzése

Használj böngészőbővítményt, például a [Get cookies.txt LOCALLY](https://chrome.google.com/webstore/detail/get-cookiestxt-locally/cclelndahbckbenkjhflpdbgdldlbecc) (Chrome) vagy a [cookies.txt](https://addons.mozilla.org/en-US/firefox/addon/cookies-txt/) (Firefox) bővítményt. Exportálj a `youtube.com` oldalról egy valódi Google-fiókba bejelentkezve, majd töltsd fel a fájlt a **Beállítások → YouTube sütik** alatt, vagy csatold a konténerbe a fent látható módon.

A teljes útmutatót lásd: [YouTube sütik](../features/youtube-cookies.md), és [Hibaelhárítás](../troubleshooting.md), ha a letöltések továbbra is meghiúsulnak.

::: warning
Tartsd privátan a `cookies.txt` fájlodat — olyan munkamenet-tokeneket tartalmaz, amelyek hozzáférést adnak a Google-fiókodhoz.
:::
