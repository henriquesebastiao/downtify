---
icon: lucide/settings
---

# Μεταβλητές περιβάλλοντος

Όλες οι μεταβλητές περιβάλλοντος είναι προαιρετικές. Το Downtify λειτουργεί αμέσως χωρίς καμία από αυτές.

## Βασικές

| Μεταβλητή | Προεπιλογή | Περιγραφή |
|----------|---------|-------------|
| `DOWNTIFY_PORT` | _(μη ορισμένη)_ | Θύρα στην οποία ακούει ο διακομιστής (μέσα στο κοντέινερ). Μη ορισμένη: η θύρα που επιλέχθηκε στο **Ρυθμίσεις → Διακομιστής → Θύρα**, αλλιώς `8000`. Αν οριστεί, υπερισχύει και το πεδίο των Ρυθμίσεων κλειδώνει. Άλλαξε την αριστερή πλευρά της αντιστοίχισης θυρών για να εκθέσεις άλλη θύρα του υπολογιστή. Δες [Αλλαγή θύρας](../features/server.md#changing-the-port). |
| `DOWNLOAD_DIR` | `/downloads` | Κατάλογος όπου αποθηκεύονται τα αρχεία ήχου. Άλλαξέ το αν προσαρτάς τη βιβλιοθήκη σου σε προσαρμοσμένη διαδρομή. |
| `HOST` | `0.0.0.0` | Διεύθυνση δέσμευσης του web διακομιστή. |
| `DOWNTIFY_LOG_LEVEL` | `info` | Επίπεδο καταγραφής της εφαρμογής (`debug`, `info`, `warning`, …). |
| `TZ` | `UTC` | Τοπική ζώνη ώρας (όνομα IANA, π.χ. `America/Sao_Paulo`), που χρησιμοποιείται για την ερμηνεία του `DOWNTIFY_MONITOR_SYNC_TIME` παρακάτω. |

## Βάση δεδομένων

Από προεπιλογή το Downtify κρατά τα δεδομένα του σε αρχεία SQLite μέσα στον `DATABASE_DIR`. Όρισε το `DATABASE_URL` για να χρησιμοποιήσεις PostgreSQL· η σελίδα [Βάση δεδομένων](../database.md) καλύπτει τη ρύθμιση, τις μεταναστεύσεις και το τι αποθηκεύεται πού.

| Μεταβλητή | Προεπιλογή | Περιγραφή |
|----------|---------|-------------|
| `DATABASE_URL` | _(μη ορισμένη)_ | URL σύνδεσης PostgreSQL, `postgresql://χρήστης:κωδικός@host:5432/όνομα_βάσης` (λειτουργεί και το `postgres://`). Μη ορισμένη: SQLite. Ορισμένη: οι αποθήκες που αλλιώς θα ήταν αρχεία SQLite (βιβλιοθήκη, monitor, λογαριασμοί, δραστηριότητα, doctor) χρησιμοποιούν PostgreSQL. Τιμή με άλλο σχήμα απορρίπτεται. Το URL δεν εμφανίζεται ποτέ σε μηνύματα σφάλματος. |
| `DB_POOL_MIN` | `2` | Συνδέσεις που κρατά ανοιχτές το pool του PostgreSQL. Πρέπει να είναι `0` ή περισσότερες. |
| `DB_POOL_MAX` | `20` | Οι περισσότερες συνδέσεις που ανοίγει το pool του PostgreSQL. Πρέπει να είναι τουλάχιστον `1` και τουλάχιστον `DB_POOL_MIN`. |
| `DB_POOL_TIMEOUT` | `10` | Δευτερόλεπτα που περιμένει ένα αίτημα για ελεύθερη σύνδεση πριν αποτύχει. |
| `DB_SEARCH_PATH` | _(μη ορισμένη)_ | Σχήμα (schema) PostgreSQL για χρήση, για βάση που μοιράζονται και άλλες εφαρμογές. Μόνο απλό αναγνωριστικό: γράμματα, ψηφία και κάτω παύλες, χωρίς αρχή με ψηφίο. Μη ορισμένη: το προεπιλεγμένο του διακομιστή (`public`). |
| `DATABASE_DIR` | `/data` | Κατάλογος για ρυθμίσεις, cache και τα αρχεία SQLite. Χρησιμοποιείται και με PostgreSQL, για ό,τι δεν είναι πίνακας βάσης. |
| `YTDLP_DIR` | `DATABASE_DIR/ytdlp` | Πού το yt-dlp κατεβάζει, μετατρέπει και βάζει ετικέτες σε τραγούδια από YouTube και SoundCloud, έξω από τον φάκελο μουσικής. Το `in-progress/` κρατά τις ημιτελείς λήψεις (σβήνονται όταν αποτύχουν και στην εκκίνηση)· ένα έτοιμο τραγούδι περνά από το `completed/` στη βιβλιοθήκη. Το Navidrome δεν βλέπει ποτέ μισό αρχείο. Στον ίδιο δίσκο με το `DOWNLOAD_DIR` η μετακίνηση είναι άμεση· σε άλλο δίσκο το τραγούδι αντιγράφεται και μετά μετονομάζεται στη θέση του. |
| `POSTGRES_PASSWORD` | `downtify` | Μόνο Docker Compose (το διαβάζει το `docker-compose.yml` του αποθετηρίου, όχι ο διακομιστής): ο κωδικός του χρήστη `downtify` στη συνοδευτική υπηρεσία `postgres`, τον οποίο χρησιμοποιεί και το `DATABASE_URL`. Όρισέ τον σε ένα αρχείο `.env` δίπλα στο αρχείο Compose πριν την πρώτη εκκίνηση. Το PostgreSQL τον εφαρμόζει μόνο όταν δημιουργεί τον τόμο δεδομένων του, οπότε αλλάζοντάς τον αργότερα δεν αλλάζει ο κωδικός μιας υπάρχουσας βάσης. |

```yaml
environment:
  - DATABASE_URL=postgresql://downtify:change-me@postgres:5432/downtify
```

## Παρακολούθηση λιστών

| Μεταβλητή | Προεπιλογή | Περιγραφή |
|----------|---------|-------------|
| `DOWNTIFY_MONITOR_SYNC_TIME` | _(μη ορισμένη)_ | Ώρα της ημέρας (24ωρη `HH:MM`, τοπική στο `TZ` παραπάνω) στην οποία πρέπει να τρέχουν οι συγχρονισμοί της [Παρακολούθησης λιστών](../features/playlist-monitor.md#choosing-a-daily-sync-time) με διάστημα μίας ημέρας ή μεγαλύτερο (κάθε μέρα, εβδομάδα, 2 εβδομάδες, μήνα). Άφησέ την μη ορισμένη για να συγχρονίζει ακριβώς ένα διάστημα μετά τον προηγούμενο έλεγχο, όποια ώρα κι αν πέφτει. |

```yaml
environment:
  - TZ=America/Sao_Paulo
  - DOWNTIFY_MONITOR_SYNC_TIME=03:00
```

## Εφαρμογές κινητού και σύνδεση

Δες [Εφαρμογές κινητού](../features/mobile-apps.md) και [Χρήστες και σύνδεση](../features/users.md). Η σύνδεση είναι υποχρεωτική εκτός αν το `DOWNTIFY_DISABLE_AUTH` είναι `true`· το `DOWNTIFY_REQUIRE_SIGN_IN` από προηγούμενες εκδόσεις δεν χρησιμοποιείται πια (καταγράφεται προειδοποίηση όσο είναι ορισμένο).

| Μεταβλητή | Προεπιλογή | Περιγραφή |
|----------|---------|-------------|
| `DOWNTIFY_DISABLE_AUTH` | `false` | Το `true` απενεργοποιεί τους λογαριασμούς: κανείς δεν συνδέεται και όποιος φτάνει στον διακομιστή τον χρησιμοποιεί ως διαχειριστής. Η σελίδα σύνδεσης, τα κουμπιά αποσύνδεσης, το **Ρυθμίσεις → Χρήστες** και το τμήμα λογαριασμού του **Ρυθμίσεις → Γενικά** εξαφανίζονται. Οι συνδεδεμένες εφαρμογές συνεχίζουν να λειτουργούν. Ξαναβάλε `false` (ή αφαίρεσέ το) και η σύνδεση απαιτείται πάλι, με τους λογαριασμούς όπως ήταν. Δες [Χρήστες και σύνδεση](../features/users.md#turning-accounts-off). |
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
| `DOWNTIFY_TRUSTED_PROXIES` | _(μη ορισμένη)_ | Διευθύνσεις ή δίκτυα του reverse proxy σου, χωρισμένα με κόμμα (π.χ. `172.18.0.0/16,10.0.0.5`). Μόνο για αιτήματα από αυτά γίνονται πιστευτές οι κεφαλίδες `X-Forwarded-For`, `X-Forwarded-Proto` και `X-Forwarded-Host` — για τη διεύθυνση πελάτη βάσει της οποίας περιορίζονται οι προσπάθειες σύνδεσης και σύζευξης, τη σημαία secure του cookie σύνδεσης και τον έλεγχο ίδιου ιστότοπου. Μη ορισμένη: αυτές οι κεφαλίδες αγνοούνται. |
| `DOWNTIFY_DISCOVERY` | `true` | Το `false` σταματά την αναγγελία του διακομιστή στο τοπικό δίκτυο (mDNS, `_downtify._tcp`), που οι εφαρμογές χρησιμοποιούν για να τον απαριθμούν στο *Βρέθηκαν σε αυτό το δίκτυο*. Στο δίκτυο bridge του Docker η αναγγελία δεν φτάνει έτσι κι αλλιώς στο LAN — δες [Docker Compose](docker-compose.md#finding-the-server-from-the-apps). |
| `DOWNTIFY_TRANSCODE_CACHE_MB` | `2048` | Μέγιστο μέγεθος, σε MB, κάτω από το οποίο διατηρείται η κρυφή μνήμη μετατρεμμένων αντιγράφων (`/data/transcode_cache`)· τα αντίγραφα που έπαιξαν πιο παλιά φεύγουν πρώτα. |
| `DOWNTIFY_TRANSCODE_CONCURRENCY` | `2` | Πόσα τραγούδια μετατρέπονται ταυτόχρονα για τις μικρότερες ποιότητες streaming των εφαρμογών. |
| `DOWNTIFY_STREAM_CACHE_MB` | `1024` | Μέγιστο μέγεθος, σε MB, κάτω από το οποίο διατηρείται η κρυφή μνήμη του μεταδιδόμενου ήχου (`/data/stream_cache`)· τα αντίγραφα που έπαιξαν πιο παλιά φεύγουν πρώτα. Η μετάδοση μέσω του διακομιστή είναι αυτή που παίζει κομμάτια που δεν έχουν κατέβει εκεί όπου ο ίδιος ο browser δεν φτάνει στο YouTube. |
| `DOWNTIFY_STREAM_CONCURRENCY` | `2` | Πόσες λήψεις streaming μπορούν να τρέχουν ταυτόχρονα. |

OIDC is optional. Configure the issuer, client ID and secret together; partial configuration prevents startup. The provider must allow the callback URL `https://<your-public-host>/api/auth/oidc/callback`. See [OpenID Connect](../features/users.md#openid-connect) for account linking, group mapping and a full explanation of local login options.

## Κάδος μουσικής

Δες [Κάδος μουσικής](../features/music-trash.md). Απενεργοποιημένος, εκτός αν οριστεί μία από αυτές.

| Μεταβλητή | Προεπιλογή | Περιγραφή |
|----------|---------|-------------|
| `DOWNTIFY_TRASH` | `false` | Το `true` ενεργοποιεί τον κάδο μουσικής για τον φάκελο λήψεων: τα κομμάτια που αφαιρούνται πηγαίνουν σε κάδο που φυλάσσεται 30 ημέρες, και το ίδιο το Downtify μετακινεί τα αρχεία. Όσο είναι ενεργός, μόνο οι διαχειριστές αφαιρούν κομμάτια. |
| `DOWNTIFY_TRASH_CONFIG` | _(μη ορισμένη)_ | Διαδρομή, μέσα στο container, ενός αρχείου JSON με τους φακέλους που καλύπτει ο κάδος και πού τρέχει ο worker του (`embedded` ή `external`). Υπερισχύει του `DOWNTIFY_TRASH`. Ένα αρχείο που δεν διαβάζεται σταματά την εκκίνηση του διακομιστή. Δες [Το αρχείο ρυθμίσεων](../features/music-trash.md#the-configuration-file). |

## Μετρικές

Δες [Μετρικές](../features/metrics.md). Απενεργοποιημένες, εκτός αν οριστεί το `DOWNTIFY_METRICS`.

| Μεταβλητή | Προεπιλογή | Περιγραφή |
|----------|---------|-------------|
| `DOWNTIFY_METRICS` | `false` | Το `true` δημοσιεύει στο `/metrics` αριθμούς για τις λήψεις, την ουρά, τη βιβλιοθήκη και τον web server, στη μορφή κειμένου του Prometheus, για το Prometheus και το Grafana. |
| `DOWNTIFY_METRICS_TOKEN` | _(μη ορισμένη)_ | Όταν οριστεί, το `/metrics` απαντά μόνο σε αιτήματα που το στέλνουν ως `Authorization: Bearer <token>`. Χωρίς αυτό, όποιος φτάνει στη θύρα του Downtify μπορεί να διαβάσει τη σελίδα. |

## Έλεγχος υγείας

Η εικόνα έχει ενσωματωμένο [`HEALTHCHECK` του Docker](https://docs.docker.com/reference/dockerfile/#healthcheck) — δεν χρειάζεται δικό σου `--health-cmd`. Ρωτά το `GET /api/health` στη θύρα του ίδιου του κοντέινερ κάθε 30 δευτερόλεπτα (timeout 5 δευτερολέπτων, περίοδος χάριτος 20 δευτερολέπτων κατά την εκκίνηση, 3 επαναλήψεις πριν το κοντέινερ σημανθεί ως μη υγιές). Το `docker ps` και το `docker inspect` δείχνουν το αποτέλεσμα, και εργαλεία όπως το `condition: service_healthy` του Compose ή το Watchtower μπορούν να ενεργήσουν βάσει αυτού. Με PostgreSQL, ο έλεγχος αποτυγχάνει επίσης όσο η βάση δεδομένων δεν είναι προσβάσιμη (`503`, δες [`GET /api/health`](../api-reference.md#get-apihealth)).

| Μεταβλητή | Προεπιλογή | Περιγραφή |
|----------|---------|-------------|
| `DOWNTIFY_HEALTHCHECK` | `1` | Όρισέ το `0` για να απενεργοποιήσεις τον ενσωματωμένο έλεγχο — τότε αναφέρει πάντα «υγιές» χωρίς να επικοινωνεί με τον διακομιστή. Χρησιμοποίησέ το αν ένας εξωτερικός έλεγχος ή έλεγχος σε επίπεδο orchestrator (π.χ. ένα liveness probe του Kubernetes) πρέπει να είναι ο μόνος που αποφασίζει για την υγεία του κοντέινερ. |

```yaml
environment:
  - DOWNTIFY_HEALTHCHECK=0
```

## Anti-bot / YouTube

Το YouTube προκαλεί κατά διαστήματα τα αυτοματοποιημένα προγράμματα λήψης. Αυτές οι μεταβλητές σου δίνουν διεξόδους όταν οι προεπιλογές σταματούν να λειτουργούν.

| Μεταβλητή | Προεπιλογή | Περιγραφή |
|----------|---------|-------------|
| `DOWNTIFY_FORCE_IPV4` | _(μη ορισμένη)_ | Όρισέ το `1` για να αναγκάσεις το yt-dlp να χρησιμοποιεί μόνο IPv4. Χρήσιμο όταν ο υπολογιστής σου έχει χαλασμένη ή περιορισμένη διεύθυνση IPv6. |
| `DOWNTIFY_YT_PLAYER_CLIENTS` | `tv_samsung,visionos,ios,android,web_embedded,mweb,web,tv` | Λίστα, χωρισμένη με κόμμα, των πελατών player του yt-dlp που θα δοκιμαστούν, με τη σειρά. Η προεπιλεγμένη λίστα του Downtify ευνοεί ήδη πελάτες που δουλεύουν χωρίς runtime JavaScript. Άλλαξέ την μόνο αν ξέρεις ότι ένας συγκεκριμένος πελάτης μπλοκάρεται. |
| `DOWNTIFY_YT_PO_TOKEN` | _(μη ορισμένη)_ | Διακριτικά Proof-of-Origin για το yt-dlp, χωρισμένα με κόμμα, καθένα στη μορφή `<client>.<context>+<token>` (π.χ. `mweb.gvs+ABC123`). Χρειάζονται μόνο αν το YouTube αρχίσει να απαιτεί PO Tokens για τους πελάτες που χρησιμοποιείς. |
| `DOWNTIFY_COOKIES_FILE` | _(μη ορισμένη)_ | Διαδρομή ενός `cookies.txt` σε μορφή Netscape **μέσα στο κοντέινερ**. Επιτρέπει στο yt-dlp να πιστοποιείται ως πραγματική συνεδρία browser — απαραίτητο για ακατάλληλα/περιορισμένης ηλικίας κομμάτια και όποτε το YouTube επιβάλλει τείχος σύνδεσης. Υπερισχύει ενός αρχείου που ανέβηκε στη web διεπαφή και κάνει εκείνο το τμήμα της διεπαφής μόνο για ανάγνωση. Δες [Cookies του YouTube](../features/youtube-cookies.md). |
| `DOWNTIFY_COOKIES_REFRESH_MINUTES` | `15` | Κάθε πόσα λεπτά (`5`–`1440`) η συντήρηση των cookies ανανεώνει και αποθηκεύει τα cookies συνεδρίας του YouTube. Το `0` την απενεργοποιεί. Ανανεώνει το αρχείο που ανέβηκε ή αυτό του `DOWNTIFY_COOKIES_FILE` (όταν είναι εγγράψιμο). Δες [Διατήρηση της λειτουργίας τους](../features/youtube-cookies.md#keeping-them-working). |
| `DOWNTIFY_COOKIES_FROM_BROWSER` | _(μη ορισμένη)_ | Όνομα browser από τον οποίο θα εξαχθούν cookies (π.χ. `chrome`, `firefox`). Απαιτεί το αποθηκευτικό cookies του browser να είναι προσβάσιμο μέσα στο κοντέινερ, οπότε σπάνια χρησιμοποιείται στο Docker. |

::: tip Μάλλον δεν τις χρειάζεσαι
Μπορείς να ανεβάσεις ένα `cookies.txt` απευθείας από το **Ρυθμίσεις → Cookies YouTube** στη web διεπαφή. Αποθηκεύεται στο `/data` (άρα επιβιώνει από τις ενημερώσεις του κοντέινερ), δεν χρειάζεται bind mount ή διαδρομή κοντέινερ και δουλεύει το ίδιο σε Windows, macOS και Linux. Οι παραπάνω μεταβλητές εξακολουθούν να υποστηρίζονται για εγκαταστάσεις που προτιμούν να διαχειρίζονται οι ίδιες το αρχείο.
:::

## Παράδειγμα: Docker Compose με ρυθμίσεις anti-bot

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

## Απόκτηση ενός cookies.txt

Χρησιμοποίησε μια επέκταση browser όπως το [Get cookies.txt LOCALLY](https://chrome.google.com/webstore/detail/get-cookiestxt-locally/cclelndahbckbenkjhflpdbgdldlbecc) (Chrome) ή το [cookies.txt](https://addons.mozilla.org/en-US/firefox/addon/cookies-txt/) (Firefox). Εξήγαγε από το `youtube.com` συνδεδεμένος σε πραγματικό λογαριασμό Google και μετά ανέβασε το αρχείο στο **Ρυθμίσεις → Cookies YouTube** ή προσάρτησέ το στο κοντέινερ όπως φαίνεται παραπάνω.

Δες [Cookies του YouTube](../features/youtube-cookies.md) για την πλήρη διαδικασία, και [Αντιμετώπιση προβλημάτων](../troubleshooting.md) όταν οι λήψεις αποτυγχάνουν ακόμη.

::: warning
Κράτα το `cookies.txt` σου ιδιωτικό — περιέχει διακριτικά συνεδρίας που δίνουν πρόσβαση στον λογαριασμό σου Google.
:::
