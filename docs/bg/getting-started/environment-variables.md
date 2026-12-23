---
icon: lucide/settings
---

# Променливи на средата

Всички променливи на средата са незадължителни. Downtify работи наготово без нито една от тях.

## Основни

| Променлива | По подразбиране | Описание |
|----------|---------|-------------|
| `DOWNTIFY_PORT` | _(не е зададена)_ | Портът, на който слуша сървърът (вътре в контейнера). Незададена: портът, избран в **Настройки → Сървър → Порт**, иначе `8000`. Зададена, тя има предимство и полето в Настройките е заключено. Променете лявата страна на съпоставянето на портове, за да изложите друг порт на хоста. Вижте [Смяна на порта](../features/server.md#changing-the-port). |
| `DOWNLOAD_DIR` | `/downloads` | Директорията, в която се записват аудио файловете. Сменете я, ако монтирате библиотеката си на друг път. |
| `HOST` | `0.0.0.0` | Адрес за свързване на уеб сървъра. |
| `DOWNTIFY_LOG_LEVEL` | `info` | Ниво на лога на приложението (`debug`, `info`, `warning`, …). |
| `TZ` | `UTC` | Локална часова зона (IANA име, напр. `America/Sao_Paulo`), ползвана за тълкуване на `DOWNTIFY_MONITOR_SYNC_TIME` по-долу. |

## База данни

По подразбиране Downtify пази данните си в SQLite файлове в `DATABASE_DIR`. Задайте `DATABASE_URL`, за да използвате PostgreSQL; страницата [База данни](../database.md) описва настройката, миграциите и какво къде се съхранява.

| Променлива | По подразбиране | Описание |
|----------|---------|-------------|
| `DATABASE_URL` | _(незададена)_ | PostgreSQL връзка, `postgresql://потребител:парола@хост:5432/име_на_бд` (работи и `postgres://`). Незададена: SQLite. Зададена: хранилищата, които иначе биха били SQLite файлове (библиотека, монитор, акаунти, активност, doctor), използват PostgreSQL. Стойност с друга схема се отхвърля. URL адресът никога не се показва в съобщения за грешка. |
| `DB_POOL_MIN` | `2` | Връзки, които пулът на PostgreSQL държи отворени. Трябва да е `0` или повече. |
| `DB_POOL_MAX` | `20` | Най-много връзки, които пулът на PostgreSQL отваря. Трябва да е поне `1` и поне `DB_POOL_MIN`. |
| `DB_POOL_TIMEOUT` | `10` | Секунди, през които заявка чака свободна връзка, преди да се провали. |
| `DB_SEARCH_PATH` | _(незададена)_ | PostgreSQL схема за използване, при база, споделена с други приложения. Само прост идентификатор: букви, цифри и долни черти, без начало с цифра. Незададена: схемата по подразбиране на сървъра (`public`). |
| `DATABASE_DIR` | `/data` | Директория за настройки, кешове и SQLite файловете. Използва се и с PostgreSQL, за всичко, което не е таблица в базата данни. |
| `YTDLP_DIR` | `DATABASE_DIR/ytdlp` | Къде yt-dlp изтегля, конвертира и тагва песни от YouTube и SoundCloud, извън папката с музика. `in-progress/` съдържа незавършените изтегляния (премахват се при неуспех и при стартиране); готовата песен минава през `completed/` към библиотеката. Navidrome никога не вижда недовършен файл. На същия диск като `DOWNLOAD_DIR` преместването е мигновено; на друг диск песента се копира и после се преименува на мястото си. |
| `POSTGRES_PASSWORD` | `downtify` | Само за Docker Compose (чете го `docker-compose.yml` на хранилището, не сървърът): паролата на потребителя `downtify` във вградената услуга `postgres`, която използва и `DATABASE_URL`. Задайте я във файл `.env` до файла Compose преди първото стартиране. PostgreSQL я прилага само при създаване на тома с данните, затова промяната ѝ по-късно не сменя паролата на съществуваща база данни. |

```yaml
environment:
  - DATABASE_URL=postgresql://downtify:change-me@postgres:5432/downtify
```

## Следене на плейлисти

| Променлива | По подразбиране | Описание |
|----------|---------|-------------|
| `DOWNTIFY_MONITOR_SYNC_TIME` | _(не е зададена)_ | Часът от денонощието (24-часов `HH:MM`, по `TZ` по-горе), в който трябва да се изпълняват синхронизациите на [Следене на плейлисти](../features/playlist-monitor.md#choosing-a-daily-sync-time) с интервал от един ден или повече (всеки ден, седмица, 2 седмици, месец). Оставете я незададена, за да синхронизира точно един интервал след предишната проверка, в който и да е час да пада. |

```yaml
environment:
  - TZ=America/Sao_Paulo
  - DOWNTIFY_MONITOR_SYNC_TIME=03:00
```

## Мобилни приложения и вход

Вижте [Мобилни приложения](../features/mobile-apps.md) и [Потребители и вход](../features/users.md). Входът е задължителен, освен ако `DOWNTIFY_DISABLE_AUTH` не е `true`; `DOWNTIFY_REQUIRE_SIGN_IN` от по-ранни версии вече не се ползва (докато е зададена, в лога се записва предупреждение).

| Променлива | По подразбиране | Описание |
|----------|---------|-------------|
| `DOWNTIFY_DISABLE_AUTH` | `false` | `true` изключва акаунтите: никой не влиза и който достигне сървъра, го ползва като администратор. Страницата за вход, бутоните за изход, **Настройки → Потребители** и частта за акаунт от **Настройки → Общи** изчезват. Сдвоените приложения продължават да работят. Върнете `false` (или я махнете) и входът пак е задължителен, с акаунтите както са били. Вижте [Потребители и вход](../features/users.md#turning-accounts-off). |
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
| `DOWNTIFY_TRUSTED_PROXIES` | _(не е зададена)_ | Адреси или мрежи на вашия обратен прокси, разделени със запетая (напр. `172.18.0.0/16,10.0.0.5`). Само на заявките от тях се вярва за хедърите `X-Forwarded-For`, `X-Forwarded-Proto` и `X-Forwarded-Host` — за адреса на клиента, по който се ограничават опитите за вход и сдвояване, за secure флага на бисквитката за вход и за проверката за същия сайт. Незададена: тези хедъри се игнорират. |
| `DOWNTIFY_DISCOVERY` | `true` | `false` спира обявяването на сървъра в локалната мрежа (mDNS, `_downtify._tcp`), което приложенията ползват, за да го изброят под *Намерени в тази мрежа*. В bridge мрежата на Docker обявяването така или иначе не стига до LAN — вижте [Docker Compose](docker-compose.md#finding-the-server-from-the-apps). |
| `DOWNTIFY_TRANSCODE_CACHE_MB` | `2048` | Най-големият размер, в MB, под който се държи кешът на прекодираните копия (`/data/transcode_cache`); най-отдавна пускани копия излизат първи. |
| `DOWNTIFY_TRANSCODE_CONCURRENCY` | `2` | Колко песни се прекодират едновременно за по-малките качества на стриймване на приложенията. |
| `DOWNTIFY_STREAM_CACHE_MB` | `1024` | Най-големият размер, в MB, под който се държи кешът на стримваното аудио (`/data/stream_cache`); най-отдавна пускани копия излизат първи. Стриймването през сървъра е това, което пуска неизтеглени песни там, където самият браузър не достига YouTube. |
| `DOWNTIFY_STREAM_CONCURRENCY` | `2` | Колко изтегляния за стриймване могат да вървят едновременно. |

OIDC is optional. Configure the issuer, client ID and secret together; partial configuration prevents startup. The provider must allow the callback URL `https://<your-public-host>/api/auth/oidc/callback`. See [OpenID Connect](../features/users.md#openid-connect) for account linking, group mapping and a full explanation of local login options.

## Кошче за музика

Виж [Кошче за музика](../features/music-trash.md). Изключено е, освен ако не е зададена някоя от тези.

| Променлива | По подразбиране | Описание |
|----------|---------|-------------|
| `DOWNTIFY_TRASH` | `false` | `true` включва кошчето за музика за папката за изтегляния: премахнатите песни отиват в кошче, което се пази 30 дни, а Downtify сам мести файловете. Докато е включено, само администратори премахват песни. |
| `DOWNTIFY_TRASH_CONFIG` | _(не е зададена)_ | Път (в контейнера) до JSON файл с папките, които кошчето покрива, и къде работи неговият worker (`embedded` или `external`). Има предимство пред `DOWNTIFY_TRASH`. Файл, който не може да се прочете, спира сървъра при старт. Виж [Конфигурационният файл](../features/music-trash.md#the-configuration-file). |

## Метрики

Виж [Метрики](../features/metrics.md). Изключени са, освен ако не е зададена `DOWNTIFY_METRICS`.

| Променлива | По подразбиране | Описание |
|----------|---------|-------------|
| `DOWNTIFY_METRICS` | `false` | `true` показва на `/metrics` числа за изтеглянията, опашката, библиотеката и уеб сървъра, в текстовия формат на Prometheus, за Prometheus и Grafana. |
| `DOWNTIFY_METRICS_TOKEN` | _(не е зададена)_ | Когато е зададена, `/metrics` отговаря само на заявки, които я изпращат като `Authorization: Bearer <token>`. Без нея всеки, който достига порта на Downtify, може да чете страницата. |

## Проверка на състоянието

Образът има вграден [`HEALTHCHECK` на Docker](https://docs.docker.com/reference/dockerfile/#healthcheck) — не е нужен собствен `--health-cmd`. Той пита `GET /api/health` на порта на самия контейнер на всеки 30 секунди (5 секунди таймаут, 20 секунди толеранс при стартиране, 3 опита, преди контейнерът да се отбележи като нездрав). `docker ps` и `docker inspect` показват резултата, а инструменти като `condition: service_healthy` на Compose или Watchtower могат да реагират на него. С PostgreSQL проверката също се проваля, докато базата данни е недостъпна (`503`, вижте [`GET /api/health`](../api-reference.md#get-apihealth)).

| Променлива | По подразбиране | Описание |
|----------|---------|-------------|
| `DOWNTIFY_HEALTHCHECK` | `1` | Задайте `0`, за да изключите вградената проверка — тогава тя винаги съобщава „здрав“, без да се свързва със сървъра. Ползвайте го, ако външна проверка или такава на ниво оркестратор (напр. liveness probe на Kubernetes) трябва да е единствената, която решава за здравето на контейнера. |

```yaml
environment:
  - DOWNTIFY_HEALTHCHECK=0
```

## Anti-bot / YouTube

YouTube периодично предизвиква автоматизираните инструменти за сваляне. Тези променливи ви дават аварийни изходи, когато стойностите по подразбиране спрат да работят.

| Променлива | По подразбиране | Описание |
|----------|---------|-------------|
| `DOWNTIFY_FORCE_IPV4` | _(не е зададена)_ | Задайте `1`, за да принудите yt-dlp да ползва само IPv4. Полезно, когато хостът ви има счупен или ограничен по честота IPv6 адрес. |
| `DOWNTIFY_YT_PLAYER_CLIENTS` | `tv_samsung,visionos,ios,android,web_embedded,mweb,web,tv` | Списък, разделен със запетая, на клиентите на плейъра на yt-dlp, които да се пробват, по ред. Списъкът по подразбиране на Downtify вече предпочита клиенти, които работят без JavaScript среда. Сменяйте го само ако знаете, че конкретен клиент е блокиран. |
| `DOWNTIFY_YT_PO_TOKEN` | _(не е зададена)_ | Токени Proof-of-Origin за yt-dlp, разделени със запетая, всеки във формата `<client>.<context>+<token>` (напр. `mweb.gvs+ABC123`). Нужни са само ако YouTube започне да изисква PO Tokens за клиентите, които ползвате. |
| `DOWNTIFY_COOKIES_FILE` | _(не е зададена)_ | Път до `cookies.txt` във формат Netscape **вътре в контейнера**. Позволява на yt-dlp да се удостоверява като истинска сесия на браузър — нужно за експлицитни/с възрастово ограничение песни и винаги когато YouTube налага стена за вход. Има предимство пред файл, качен в уеб интерфейса, и прави тази секция на интерфейса само за четене. Вижте [Бисквитки за YouTube](../features/youtube-cookies.md). |
| `DOWNTIFY_COOKIES_REFRESH_MINUTES` | `15` | През колко минути (`5`–`1440`) поддръжката на бисквитките сменя и записва сесийните бисквитки на YouTube. `0` я изключва. Обновява качения файл или този от `DOWNTIFY_COOKIES_FILE` (когато може да се записва в него). Вижте [Поддържане във валидно състояние](../features/youtube-cookies.md#keeping-them-working). |
| `DOWNTIFY_COOKIES_FROM_BROWSER` | _(не е зададена)_ | Име на браузъра, от който да се извадят бисквитките (напр. `chrome`, `firefox`). Изисква хранилището на бисквитки на браузъра да е достъпно вътре в контейнера, така че рядко е използваемо в Docker. |

::: tip Вероятно не ви трябват
Можете да качите `cookies.txt` направо от **Настройки → Бисквитки за YouTube** в уеб интерфейса. Съхранява се в `/data` (така че оцелява при обновяване на контейнера), не изисква bind mount или път в контейнера и работи еднакво на Windows, macOS и Linux. Променливите по-горе остават поддържани за инсталации, които предпочитат сами да управляват файла.
:::

## Пример: Docker Compose с anti-bot настройки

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

## Как да получите cookies.txt

Използвайте разширение за браузър като [Get cookies.txt LOCALLY](https://chrome.google.com/webstore/detail/get-cookiestxt-locally/cclelndahbckbenkjhflpdbgdldlbecc) (Chrome) или [cookies.txt](https://addons.mozilla.org/en-US/firefox/addon/cookies-txt/) (Firefox). Експортирайте от `youtube.com`, влезли в истински Google акаунт, и после качете файла в **Настройки → Бисквитки за YouTube** или го монтирайте в контейнера, както е показано по-горе.

Вижте [Бисквитки за YouTube](../features/youtube-cookies.md) за пълното ръководство и [Отстраняване на проблеми](../troubleshooting.md), когато изтеглянията още се провалят.

::: warning
Пазете `cookies.txt` в тайна — съдържа сесийни токени, които дават достъп до вашия Google акаунт.
:::
