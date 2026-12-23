---
icon: lucide/settings
---

# Umgebungsvariablen

Alle Umgebungsvariablen sind optional. Downtify funktioniert ohne sie sofort.

## Grundlegendes

| Variable | Standard | Beschreibung |
|----------|---------|-------------|
| `DOWNTIFY_PORT` | _(nicht gesetzt)_ | Port, auf dem der Server lauscht (im Container). Nicht gesetzt: der unter **Einstellungen → Server → Port** gewählte Port, sonst `8000`. Gesetzt, hat sie Vorrang und das Feld in den Einstellungen ist gesperrt. Ändere die linke Seite der Port-Zuordnung, um einen anderen Host-Port bereitzustellen. Siehe [Port ändern](../features/server.md#changing-the-port). |
| `DOWNLOAD_DIR` | `/downloads` | Verzeichnis, in dem Audiodateien gespeichert werden. Überschreiben, wenn du deine Bibliothek an einem eigenen Pfad einbindest. |
| `HOST` | `0.0.0.0` | Bind-Adresse des Webservers. |
| `DOWNTIFY_LOG_LEVEL` | `info` | Log-Level der Anwendung (`debug`, `info`, `warning`, …). |
| `TZ` | `UTC` | Lokale Zeitzone (IANA-Name, z. B. `America/Sao_Paulo`), nötig zur Auswertung von `DOWNTIFY_MONITOR_SYNC_TIME` weiter unten. |

## Datenbank

Standardmäßig speichert Downtify seine Daten in SQLite-Dateien unter `DATABASE_DIR`. Setze `DATABASE_URL`, um stattdessen PostgreSQL zu verwenden; die Seite [Datenbank](../database.md) beschreibt Einrichtung, Migrationen und wo was gespeichert wird.

| Variable | Standard | Beschreibung |
|----------|---------|-------------|
| `DATABASE_URL` | _(nicht gesetzt)_ | PostgreSQL-Verbindungs-URL, `postgresql://benutzer:passwort@host:5432/datenbankname` (`postgres://` funktioniert auch). Nicht gesetzt: SQLite. Gesetzt: die Speicher, die sonst SQLite-Dateien wären (Bibliothek, Monitor, Konten, Aktivität, Doctor), verwenden PostgreSQL. Ein Wert mit einem anderen Schema wird abgelehnt. Die URL erscheint nie in Fehlermeldungen. |
| `DB_POOL_MIN` | `2` | Verbindungen, die der PostgreSQL-Pool offen hält. Muss `0` oder mehr sein. |
| `DB_POOL_MAX` | `20` | Höchstens so viele Verbindungen, wie der PostgreSQL-Pool öffnet. Muss mindestens `1` und mindestens `DB_POOL_MIN` sein. |
| `DB_POOL_TIMEOUT` | `10` | Sekunden, die eine Anfrage auf eine freie Verbindung wartet, bevor sie fehlschlägt. |
| `DB_SEARCH_PATH` | _(nicht gesetzt)_ | Zu verwendendes PostgreSQL-Schema, für eine Datenbank, die mit anderen Anwendungen geteilt wird. Nur ein einfacher Bezeichner: Buchstaben, Ziffern und Unterstriche, nicht mit einer Ziffer beginnend. Nicht gesetzt: der Standard des Servers (`public`). |
| `DATABASE_DIR` | `/data` | Verzeichnis für Einstellungen, Caches und die SQLite-Dateien. Es wird auch mit PostgreSQL verwendet, für alles, was keine Datenbanktabelle ist. |
| `YTDLP_DIR` | `DATABASE_DIR/ytdlp` | Wo yt-dlp Songs von YouTube und SoundCloud herunterlädt, umwandelt und taggt, außerhalb des Musikordners. `in-progress/` enthält unfertige Downloads (beim Fehlschlag und beim Start entfernt); ein fertiger Song wandert über `completed/` in die Bibliothek. Navidrome sieht nie eine halbe Datei. Auf derselben Platte wie `DOWNLOAD_DIR` ist das Verschieben sofort erledigt; auf einer anderen wird der Song kopiert und dann an seinen Platz umbenannt. |
| `POSTGRES_PASSWORD` | `downtify` | Nur Docker Compose (von der `docker-compose.yml` des Repositorys gelesen, nicht vom Server): das Passwort des Benutzers `downtify` im mitgelieferten Dienst `postgres`, das auch `DATABASE_URL` verwendet. Lege es vor dem ersten Start in einer `.env`-Datei neben der Compose-Datei ab. PostgreSQL übernimmt es nur beim Anlegen seines Datenvolumes, daher ändert ein späteres Ändern nicht das Passwort einer bestehenden Datenbank. |

```yaml
environment:
  - DATABASE_URL=postgresql://downtify:change-me@postgres:5432/downtify
```

## Playlist-Überwachung

| Variable | Standard | Beschreibung |
|----------|---------|-------------|
| `DOWNTIFY_MONITOR_SYNC_TIME` | _(nicht gesetzt)_ | Uhrzeit (24 h `HH:MM`, in der Zeitzone von `TZ` oben), zu der Synchronisierungen der [Playlist-Überwachung](../features/playlist-monitor.md#choosing-a-daily-sync-time) mit einem Intervall ab einem Tag (täglich, wöchentlich, alle 2 Wochen, monatlich) laufen sollen. Nicht gesetzt: Es wird genau ein Intervall nach der vorherigen Prüfung synchronisiert, egal zu welcher Uhrzeit das fällt. |

```yaml
environment:
  - TZ=America/Sao_Paulo
  - DOWNTIFY_MONITOR_SYNC_TIME=03:00
```

## Mobile Apps und Anmeldung

Siehe [Mobile Apps](../features/mobile-apps.md) und [Benutzer und Anmeldung](../features/users.md). Die Anmeldung ist Pflicht, es sei denn `DOWNTIFY_DISABLE_AUTH` ist `true`; `DOWNTIFY_REQUIRE_SIGN_IN` aus früheren Versionen wird nicht mehr verwendet (solange sie gesetzt ist, wird eine Warnung protokolliert).

| Variable | Standard | Beschreibung |
|----------|---------|-------------|
| `DOWNTIFY_DISABLE_AUTH` | `false` | `true` schaltet Konten ab: Niemand meldet sich an, und wer den Server erreicht, nutzt ihn als Admin. Die Anmeldeseite, die Abmelde-Schaltflächen, **Einstellungen → Benutzer** und der Konto-Teil von **Einstellungen → Allgemein** verschwinden. Gekoppelte Apps funktionieren weiter. Setze sie zurück auf `false` (oder entferne sie), und die Anmeldung ist wieder Pflicht, mit den Konten wie zuvor. Siehe [Benutzer und Anmeldung](../features/users.md#turning-accounts-off). |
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
| `DOWNTIFY_TRUSTED_PROXIES` | _(nicht gesetzt)_ | Kommagetrennte Adressen oder Netzwerke deines Reverse-Proxys (z. B. `172.18.0.0/16,10.0.0.5`). Nur bei Anfragen von diesen werden die Header `X-Forwarded-For`, `X-Forwarded-Proto` und `X-Forwarded-Host` geglaubt — für die Client-Adresse, nach der Anmelde- und Kopplungsversuche begrenzt werden, das Secure-Flag des Anmelde-Cookies und die Same-Site-Prüfung. Nicht gesetzt: Diese Header werden ignoriert. |
| `DOWNTIFY_DISCOVERY` | `true` | `false` beendet das Ankündigen des Servers im lokalen Netzwerk (mDNS, `_downtify._tcp`), womit die Apps ihn unter *In diesem Netzwerk gefunden* auflisten. Im Bridge-Netzwerk von Docker erreicht die Ankündigung das LAN ohnehin nicht — siehe [Docker Compose](docker-compose.md#finding-the-server-from-the-apps). |
| `DOWNTIFY_TRANSCODE_CACHE_MB` | `2048` | Maximale Größe in MB, unter der der Cache transkodierter Kopien (`/data/transcode_cache`) gehalten wird; die am längsten nicht gespielten Kopien fliegen zuerst raus. |
| `DOWNTIFY_TRANSCODE_CONCURRENCY` | `2` | Wie viele Songs gleichzeitig für die kleineren Streaming-Qualitäten der Apps transkodiert werden. |
| `DOWNTIFY_STREAM_CACHE_MB` | `1024` | Maximale Größe in MB, unter der der Cache gestreamten Audios (`/data/stream_cache`) gehalten wird; die am längsten nicht gespielten Kopien fliegen zuerst raus. Das Streaming über den Server spielt nicht heruntergeladene Titel dort ab, wo der Browser selbst YouTube nicht erreicht. |
| `DOWNTIFY_STREAM_CONCURRENCY` | `2` | Wie viele Stream-Downloads gleichzeitig laufen dürfen. |

OIDC is optional. Configure the issuer, client ID and secret together; partial configuration prevents startup. The provider must allow the callback URL `https://<your-public-host>/api/auth/oidc/callback`. See [OpenID Connect](../features/users.md#openid-connect) for account linking, group mapping and a full explanation of local login options.

## Musik-Papierkorb

Siehe [Musik-Papierkorb](../features/music-trash.md). Aus, solange keine dieser Variablen gesetzt ist.

| Variable | Standard | Beschreibung |
|----------|---------|-------------|
| `DOWNTIFY_TRASH` | `false` | `true` schaltet den Musik-Papierkorb für den Download-Ordner ein: Entfernte Titel kommen 30 Tage lang in einen Papierkorb, und Downtify verschiebt die Dateien selbst. Solange er an ist, entfernen nur Admins Titel. |
| `DOWNTIFY_TRASH_CONFIG` | _(nicht gesetzt)_ | Pfad (im Container) einer JSON-Datei mit den Ordnern, die der Papierkorb abdeckt, und wo sein Worker läuft (`embedded` oder `external`). Hat Vorrang vor `DOWNTIFY_TRASH`. Eine unlesbare Datei verhindert den Serverstart. Siehe [Die Konfigurationsdatei](../features/music-trash.md#the-configuration-file). |

## Metriken

Siehe [Metriken](../features/metrics.md). Aus, solange `DOWNTIFY_METRICS` nicht gesetzt ist.

| Variable | Standard | Beschreibung |
|----------|---------|-------------|
| `DOWNTIFY_METRICS` | `false` | `true` stellt unter `/metrics` Zahlen zu Downloads, Warteschlange, Bibliothek und Webserver bereit, im Prometheus-Textformat, für Prometheus und Grafana. |
| `DOWNTIFY_METRICS_TOKEN` | _(nicht gesetzt)_ | Wenn gesetzt, antwortet `/metrics` nur auf Anfragen, die ihn als `Authorization: Bearer <token>` mitschicken. Ohne ihn kann jeder die Seite lesen, der den Port von Downtify erreicht. |

## Health-Check

Das Image hat einen eingebauten [Docker-`HEALTHCHECK`](https://docs.docker.com/reference/dockerfile/#healthcheck) — ein eigenes `--health-cmd` ist nicht nötig. Er fragt alle 30 Sekunden `GET /api/health` auf dem Port des Containers selbst ab (5 Sekunden Timeout, 20 Sekunden Gnadenfrist beim Start, 3 Wiederholungen, bevor der Container als „unhealthy“ gilt). `docker ps` und `docker inspect` zeigen das Ergebnis, und Werkzeuge wie `condition: service_healthy` in Compose oder Watchtower können darauf reagieren. Mit PostgreSQL schlägt die Prüfung auch fehl, solange die Datenbank nicht erreichbar ist (`503`, siehe [`GET /api/health`](../api-reference.md#get-apihealth)).

| Variable | Standard | Beschreibung |
|----------|---------|-------------|
| `DOWNTIFY_HEALTHCHECK` | `1` | Auf `0` setzen, um die eingebaute Prüfung auszuschalten — sie meldet dann immer „healthy“, ohne den Server zu kontaktieren. Nutze das, wenn eine externe Prüfung bzw. eine auf Orchestrator-Ebene (z. B. eine Kubernetes-Liveness-Probe) allein über die Gesundheit des Containers entscheiden soll. |

```yaml
environment:
  - DOWNTIFY_HEALTHCHECK=0
```

## Anti-Bot / YouTube

YouTube stellt automatisierte Downloader regelmäßig auf die Probe. Diese Variablen geben dir Notausgänge, wenn die Standardwerte nicht mehr funktionieren.

| Variable | Standard | Beschreibung |
|----------|---------|-------------|
| `DOWNTIFY_FORCE_IPV4` | _(nicht gesetzt)_ | Auf `1` setzen, damit yt-dlp nur IPv4 nutzt. Nützlich, wenn dein Host eine defekte oder ratenbegrenzte IPv6-Adresse hat. |
| `DOWNTIFY_YT_PLAYER_CLIENTS` | `tv_samsung,visionos,ios,android,web_embedded,mweb,web,tv` | Kommagetrennte Liste der zu probierenden yt-dlp-Player-Clients, der Reihe nach. Die Standardliste von Downtify bevorzugt bereits Clients, die ohne JavaScript-Runtime funktionieren. Nur ändern, wenn du weißt, dass ein bestimmter Client blockiert wird. |
| `DOWNTIFY_YT_PO_TOKEN` | _(nicht gesetzt)_ | Kommagetrennte Proof-of-Origin-Tokens für yt-dlp, jedes in der Form `<client>.<context>+<token>` (z. B. `mweb.gvs+ABC123`). Nur nötig, wenn YouTube für die genutzten Clients PO-Tokens verlangt. |
| `DOWNTIFY_COOKIES_FILE` | _(nicht gesetzt)_ | Pfad zu einer `cookies.txt` im Netscape-Format **im Container**. Lässt yt-dlp sich wie eine echte Browsersitzung authentifizieren — nötig für explizite/altersbeschränkte Titel und immer dann, wenn YouTube eine Anmeldeschranke erzwingt. Hat Vorrang vor einer in der Weboberfläche hochgeladenen Datei und macht diesen Bereich der Oberfläche schreibgeschützt. Siehe [YouTube-Cookies](../features/youtube-cookies.md). |
| `DOWNTIFY_COOKIES_REFRESH_MINUTES` | `15` | Wie oft (in Minuten, `5`–`1440`) die Cookie-Erneuerung die YouTube-Sitzungscookies rotiert und speichert. `0` schaltet sie ab. Erneuert die hochgeladene Datei oder die aus `DOWNTIFY_COOKIES_FILE` (wenn sie beschreibbar ist). Siehe [Funktionsfähig halten](../features/youtube-cookies.md#keeping-them-working). |
| `DOWNTIFY_COOKIES_FROM_BROWSER` | _(nicht gesetzt)_ | Name des Browsers, aus dem Cookies gelesen werden (z. B. `chrome`, `firefox`). Setzt voraus, dass der Cookie-Speicher des Browsers im Container erreichbar ist, daher in Docker selten nutzbar. |

::: tip Du brauchst sie wahrscheinlich nicht
Du kannst eine `cookies.txt` direkt unter **Einstellungen → YouTube-Cookies** in der Weboberfläche hochladen. Sie wird in `/data` gespeichert (übersteht also Container-Updates), braucht weder Bind-Mount noch Container-Pfad und funktioniert unter Windows, macOS und Linux gleich. Die obigen Variablen bleiben für Bereitstellungen unterstützt, die die Datei lieber selbst verwalten.
:::

## Beispiel: Docker Compose mit Anti-Bot-Einstellungen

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

## Eine cookies.txt besorgen

Nutze eine Browsererweiterung wie [Get cookies.txt LOCALLY](https://chrome.google.com/webstore/detail/get-cookiestxt-locally/cclelndahbckbenkjhflpdbgdldlbecc) (Chrome) oder [cookies.txt](https://addons.mozilla.org/en-US/firefox/addon/cookies-txt/) (Firefox). Exportiere von `youtube.com`, angemeldet in einem echten Google-Konto, und lade die Datei dann unter **Einstellungen → YouTube-Cookies** hoch oder binde sie wie oben gezeigt in den Container ein.

Den vollständigen Ablauf findest du unter [YouTube-Cookies](../features/youtube-cookies.md), und [Fehlerbehebung](../troubleshooting.md), wenn Downloads weiterhin fehlschlagen.

::: warning
Halte deine `cookies.txt` privat — sie enthält Sitzungstokens, die Zugriff auf dein Google-Konto gewähren.
:::
