---
icon: lucide/settings
---

# 환경 변수

모든 환경 변수는 선택 사항입니다. Downtify는 아무것도 설정하지 않아도 바로 동작합니다.

## 핵심

| 변수 | 기본값 | 설명 |
|----------|---------|-------------|
| `DOWNTIFY_PORT` | _(설정 안 됨)_ | 서버가 (컨테이너 안에서) 수신하는 포트. 설정하지 않으면 **설정 → 서버 → 포트**에서 고른 포트, 그것도 없으면 `8000`입니다. 설정하면 이 값이 우선하며 설정의 해당 필드는 잠깁니다. 다른 호스트 포트를 노출하려면 포트 매핑의 왼쪽을 바꾸세요. [포트 변경](../features/server.md#changing-the-port)을 참고하세요. |
| `DOWNLOAD_DIR` | `/downloads` | 오디오 파일을 저장하는 디렉터리. 라이브러리를 다른 경로에 마운트한다면 바꾸세요. |
| `HOST` | `0.0.0.0` | 웹 서버의 바인드 주소. |
| `DOWNTIFY_LOG_LEVEL` | `info` | 애플리케이션 로그 수준(`debug`, `info`, `warning`, …). |
| `TZ` | `UTC` | 로컬 시간대(IANA 이름, 예: `America/Sao_Paulo`). 아래 `DOWNTIFY_MONITOR_SYNC_TIME`을 해석하는 데 쓰입니다. |

## 데이터베이스

기본적으로 Downtify는 `DATABASE_DIR` 아래의 SQLite 파일에 데이터를 저장합니다. PostgreSQL을 쓰려면 `DATABASE_URL`을 설정하세요. 설정 방법, 마이그레이션, 각 데이터가 어디에 저장되는지는 [데이터베이스](../database.md) 페이지에서 다룹니다.

| 변수 | 기본값 | 설명 |
|----------|---------|-------------|
| `DATABASE_URL` | _(설정 안 됨)_ | PostgreSQL 연결 URL, `postgresql://사용자:비밀번호@호스트:5432/데이터베이스`(`postgres://`도 가능). 설정하지 않으면 SQLite. 설정하면 원래 SQLite 파일이었을 저장소(라이브러리, 모니터, 계정, 활동, Doctor)가 PostgreSQL을 사용합니다. 다른 스킴의 값은 거부됩니다. URL은 오류 메시지에 절대 표시되지 않습니다. |
| `DB_POOL_MIN` | `2` | PostgreSQL 풀이 열어 둘 연결 수. `0` 이상이어야 합니다. |
| `DB_POOL_MAX` | `20` | PostgreSQL 풀이 열 수 있는 최대 연결 수. `1` 이상이며 `DB_POOL_MIN` 이상이어야 합니다. |
| `DB_POOL_TIMEOUT` | `10` | 요청이 빈 연결을 기다리다 실패하기까지의 초. |
| `DB_SEARCH_PATH` | _(설정 안 됨)_ | 사용할 PostgreSQL 스키마. 다른 애플리케이션과 공유하는 데이터베이스일 때 씁니다. 일반 식별자만 가능: 문자, 숫자, 밑줄, 숫자로 시작하지 않아야 합니다. 설정하지 않으면 서버 기본값(`public`). |
| `DATABASE_DIR` | `/data` | 설정, 캐시, SQLite 파일의 디렉터리. PostgreSQL과 함께 쓸 때도 데이터베이스 테이블이 아닌 나머지에 계속 사용됩니다. |
| `YTDLP_DIR` | `DATABASE_DIR/ytdlp` | yt-dlp가 YouTube와 SoundCloud 곡을 음악 폴더 밖에서 다운로드·변환·태그하는 위치. `in-progress/`에는 끝나지 않은 다운로드가 있으며(실패하거나 시작할 때 삭제), 완료된 곡은 `completed/`를 거쳐 라이브러리로 옮겨집니다. Navidrome은 절반만 된 파일을 보지 않습니다. `DOWNLOAD_DIR`와 같은 디스크면 즉시 옮겨지고, 다른 디스크면 복사한 뒤 제자리로 이름을 바꿉니다. |
| `POSTGRES_PASSWORD` | `downtify` | Docker Compose 전용(서버가 아니라 저장소의 `docker-compose.yml`이 읽음): 포함된 `postgres` 서비스의 `downtify` 사용자 비밀번호이며, `DATABASE_URL`도 이를 사용합니다. 처음 실행하기 전에 Compose 파일 옆 `.env` 파일에 넣으세요. PostgreSQL은 데이터 볼륨을 만들 때만 이 값을 적용하므로, 나중에 바꿔도 기존 데이터베이스의 비밀번호는 바뀌지 않습니다. |

```yaml
environment:
  - DATABASE_URL=postgresql://downtify:change-me@postgres:5432/downtify
```

## 재생목록 모니터

| 변수 | 기본값 | 설명 |
|----------|---------|-------------|
| `DOWNTIFY_MONITOR_SYNC_TIME` | _(설정 안 됨)_ | 간격이 하루 이상(매일, 매주, 2주, 매월)인 [재생목록 모니터](../features/playlist-monitor.md#choosing-a-daily-sync-time) 동기화가 실행될 시각(24시간 `HH:MM`, 위 `TZ` 기준 현지 시각). 설정하지 않으면 이전 점검으로부터 정확히 한 간격 뒤에, 어떤 시각이든 그대로 동기화합니다. |

```yaml
environment:
  - TZ=America/Sao_Paulo
  - DOWNTIFY_MONITOR_SYNC_TIME=03:00
```

## 모바일 앱과 로그인

[모바일 앱](../features/mobile-apps.md)과 [사용자와 로그인](../features/users.md)을 참고하세요. `DOWNTIFY_DISABLE_AUTH`가 `true`가 아니면 로그인이 필요합니다. 이전 버전의 `DOWNTIFY_REQUIRE_SIGN_IN`은 더 이상 쓰이지 않습니다(설정되어 있는 동안 경고가 로그에 남습니다).

| 변수 | 기본값 | 설명 |
|----------|---------|-------------|
| `DOWNTIFY_DISABLE_AUTH` | `false` | `true`로 하면 계정이 꺼집니다. 아무도 로그인하지 않으며, 서버에 접속한 사람은 누구나 관리자로 사용합니다. 로그인 페이지, 로그아웃 버튼, **설정 → 사용자 관리**, **설정 → 일반**의 계정 부분이 사라집니다. 페어링된 앱은 계속 동작합니다. `false`로 되돌리거나 제거하면 로그인이 다시 필요해지며 계정은 그대로입니다. [사용자와 로그인](../features/users.md#turning-accounts-off)을 참고하세요. |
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
| `DOWNTIFY_TRUSTED_PROXIES` | _(설정 안 됨)_ | 리버스 프록시의 주소 또는 네트워크를 쉼표로 구분(예: `172.18.0.0/16,10.0.0.5`). 이들에게서 온 요청의 `X-Forwarded-For`, `X-Forwarded-Proto`, `X-Forwarded-Host` 헤더만 신뢰합니다. 로그인과 페어링 시도를 제한하는 기준이 되는 클라이언트 주소, 로그인 쿠키의 secure 플래그, same-site 검사에 쓰입니다. 설정하지 않으면 이 헤더들은 무시됩니다. |
| `DOWNTIFY_DISCOVERY` | `true` | `false`로 하면 앱이 *이 네트워크에서 찾음*에 서버를 나열하는 데 쓰는 로컬 네트워크 알림(mDNS, `_downtify._tcp`)을 중단합니다. Docker 브리지 네트워크에서는 알림이 어차피 LAN에 닿지 않습니다. [Docker Compose](docker-compose.md#finding-the-server-from-the-apps)를 참고하세요. |
| `DOWNTIFY_TRANSCODE_CACHE_MB` | `2048` | 트랜스코딩된 사본의 캐시(`/data/transcode_cache`)를 유지하는 최대 크기(MB). 가장 오래 재생되지 않은 사본부터 삭제됩니다. |
| `DOWNTIFY_TRANSCODE_CONCURRENCY` | `2` | 앱의 낮은 스트리밍 음질을 위해 동시에 트랜스코딩하는 곡 수. |
| `DOWNTIFY_STREAM_CACHE_MB` | `1024` | 스트리밍된 오디오의 캐시(`/data/stream_cache`)를 유지하는 최대 크기(MB). 가장 오래 재생되지 않은 사본부터 삭제됩니다. 서버를 통한 스트리밍은 브라우저가 직접 YouTube에 접근할 수 없는 곳에서 내려받지 않은 트랙을 재생해 줍니다. |
| `DOWNTIFY_STREAM_CONCURRENCY` | `2` | 동시에 실행할 수 있는 스트림 다운로드 수. |

OIDC is optional. Configure the issuer, client ID and secret together; partial configuration prevents startup. The provider must allow the callback URL `https://<your-public-host>/api/auth/oidc/callback`. See [OpenID Connect](../features/users.md#openid-connect) for account linking, group mapping and a full explanation of local login options.

## 음악 휴지통

[음악 휴지통](../features/music-trash.md)을 참고하세요. 아래 변수 중 하나를 설정하지 않으면 꺼져 있습니다.

| 변수 | 기본값 | 설명 |
|----------|---------|-------------|
| `DOWNTIFY_TRASH` | `false` | `true`로 설정하면 다운로드 폴더에 음악 휴지통이 켜집니다. 곡을 삭제하면 30일 동안 보관되는 휴지통으로 옮겨지며, Downtify가 직접 파일을 옮깁니다. 켜져 있는 동안에는 관리자만 곡을 삭제할 수 있습니다. |
| `DOWNTIFY_TRASH_CONFIG` | _(설정 안 됨)_ | 컨테이너 안에 있는 JSON 파일의 경로로, 휴지통이 다루는 폴더와 워커가 실행되는 위치(`embedded` 또는 `external`)를 지정합니다. `DOWNTIFY_TRASH`보다 우선합니다. 파일을 읽을 수 없으면 서버가 시작되지 않습니다. [설정 파일](../features/music-trash.md#the-configuration-file)을 참고하세요. |

## 메트릭

[메트릭](../features/metrics.md)을 참고하세요. `DOWNTIFY_METRICS`를 설정하지 않으면 꺼져 있습니다.

| 변수 | 기본값 | 설명 |
|----------|---------|-------------|
| `DOWNTIFY_METRICS` | `false` | `true`로 설정하면 `/metrics`에서 다운로드, 대기열, 라이브러리, 웹 서버에 관한 수치를 Prometheus 텍스트 형식으로 제공합니다. Prometheus와 Grafana용입니다. |
| `DOWNTIFY_METRICS_TOKEN` | _(설정 안 됨)_ | 설정하면 `/metrics`는 이 값을 `Authorization: Bearer <token>`으로 보내는 요청에만 응답합니다. 설정하지 않으면 Downtify 포트에 접근할 수 있는 누구나 페이지를 읽을 수 있습니다. |

## 상태 확인

이미지에는 [Docker `HEALTHCHECK`](https://docs.docker.com/reference/dockerfile/#healthcheck)가 내장되어 있어 별도의 `--health-cmd`가 필요 없습니다. 30초마다 컨테이너 자체 포트의 `GET /api/health`를 확인합니다(타임아웃 5초, 시작 유예 20초, 컨테이너를 비정상으로 표시하기 전 3회 재시도). `docker ps`와 `docker inspect`에서 결과를 볼 수 있고, Compose의 `condition: service_healthy`나 Watchtower 같은 도구가 이를 활용할 수 있습니다. PostgreSQL을 쓰면 데이터베이스에 연결할 수 없는 동안 상태 확인도 실패합니다(`503`, [`GET /api/health`](../api-reference.md#get-apihealth) 참고).

| 변수 | 기본값 | 설명 |
|----------|---------|-------------|
| `DOWNTIFY_HEALTHCHECK` | `1` | `0`으로 하면 내장 확인을 끕니다. 그러면 서버에 연결하지 않고 항상 정상으로 보고합니다. 외부/오케스트레이터 수준의 확인(예: Kubernetes liveness probe)만이 컨테이너 상태를 판단하게 하려면 사용하세요. |

```yaml
environment:
  - DOWNTIFY_HEALTHCHECK=0
```

## 안티봇 / YouTube

YouTube는 주기적으로 자동 다운로더를 확인합니다. 기본값이 더 이상 통하지 않을 때를 위한 탈출구가 이 변수들입니다.

| 변수 | 기본값 | 설명 |
|----------|---------|-------------|
| `DOWNTIFY_FORCE_IPV4` | _(설정 안 됨)_ | `1`로 하면 yt-dlp가 IPv4만 쓰도록 강제합니다. 호스트의 IPv6 주소가 고장났거나 요청 제한에 걸릴 때 유용합니다. |
| `DOWNTIFY_YT_PLAYER_CLIENTS` | `tv_samsung,visionos,ios,android,web_embedded,mweb,web,tv` | 순서대로 시도할 yt-dlp 플레이어 클라이언트의 쉼표 구분 목록. Downtify의 기본 목록은 이미 JavaScript 런타임 없이 동작하는 클라이언트를 우선합니다. 특정 클라이언트가 차단된다는 것을 알 때만 바꾸세요. |
| `DOWNTIFY_YT_PO_TOKEN` | _(설정 안 됨)_ | yt-dlp용 Proof-of-Origin 토큰을 쉼표로 구분하며, 각각 `<client>.<context>+<token>` 형식입니다(예: `mweb.gvs+ABC123`). YouTube가 사용 중인 클라이언트에 PO Token을 요구하기 시작할 때만 필요합니다. |
| `DOWNTIFY_COOKIES_FILE` | _(설정 안 됨)_ | **컨테이너 안의** Netscape 형식 `cookies.txt` 경로. yt-dlp가 실제 브라우저 세션처럼 인증할 수 있게 하며, 선정적/연령 제한 트랙과 YouTube가 로그인 장벽을 둘 때 필요합니다. 웹 UI에서 업로드한 파일보다 우선하고 UI의 해당 섹션을 읽기 전용으로 만듭니다. [YouTube 쿠키](../features/youtube-cookies.md)를 참고하세요. |
| `DOWNTIFY_COOKIES_REFRESH_MINUTES` | `15` | 쿠키 유지 기능이 YouTube 세션 쿠키를 교체하고 저장하는 간격(분, `5`–`1440`). `0`이면 끕니다. 업로드한 파일이나 `DOWNTIFY_COOKIES_FILE` 파일(쓰기 가능할 때)을 갱신합니다. [계속 동작하게 유지하기](../features/youtube-cookies.md#keeping-them-working)를 참고하세요. |
| `DOWNTIFY_COOKIES_FROM_BROWSER` | _(설정 안 됨)_ | 쿠키를 추출할 브라우저 이름(예: `chrome`, `firefox`). 브라우저의 쿠키 저장소가 컨테이너 안에서 접근 가능해야 하므로 Docker에서는 거의 쓸 수 없습니다. |

::: tip 아마 필요 없을 것입니다
웹 UI의 **설정 → YouTube 쿠키**에서 `cookies.txt`를 바로 업로드할 수 있습니다. `/data`에 저장되므로 컨테이너를 업데이트해도 남아 있고, 바인드 마운트나 컨테이너 경로가 필요 없으며, Windows, macOS, Linux에서 똑같이 동작합니다. 위의 변수들은 파일을 직접 관리하고 싶은 배포 환경을 위해 계속 지원됩니다.
:::

## 예시: 안티봇 설정이 있는 Docker Compose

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

## cookies.txt 구하기

[Get cookies.txt LOCALLY](https://chrome.google.com/webstore/detail/get-cookiestxt-locally/cclelndahbckbenkjhflpdbgdldlbecc)(Chrome)나 [cookies.txt](https://addons.mozilla.org/en-US/firefox/addon/cookies-txt/)(Firefox) 같은 브라우저 확장 프로그램을 사용하세요. 실제 Google 계정에 로그인한 상태로 `youtube.com`에서 내보낸 뒤, **설정 → YouTube 쿠키**에서 업로드하거나 위와 같이 컨테이너에 마운트하세요.

전체 과정은 [YouTube 쿠키](../features/youtube-cookies.md)를, 그래도 다운로드가 실패하면 [문제 해결](../troubleshooting.md)을 참고하세요.

::: warning
`cookies.txt`는 비공개로 보관하세요. Google 계정에 접근할 수 있는 세션 토큰이 들어 있습니다.
:::
