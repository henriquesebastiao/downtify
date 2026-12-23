---
icon: lucide/life-buoy
---

# 문제 해결

흔한 문제와 해결 방법입니다. 다운로드 실패의 대부분은 처음 두 항목 중 하나로 귀결됩니다.

## 선정적인 콘텐츠가 있는 트랙이 다운로드되지 않음

**증상** — 다운로드가 실패하고 대기열에 트랙이 연령 제한이라는 메시지가 표시되거나, (이전 버전에서는) 다음과 같은 원시 오류가 표시됩니다.

```
Error: ERROR: [youtube] <id>: Sign in to confirm your age.
This video may be inappropriate for some users.
```

**원인** — YouTube는 연령 제한(선정적) 트랙을 로그인한 성인 계정에만 제공합니다. Downtify는 기본적으로 익명으로 내려받으므로 YouTube가 거부합니다.

**해결** — YouTube 쿠키를 제공하세요: **설정**(⚙️) → **YouTube 쿠키** → **cookies.txt 업로드**. 파일을 내보내는 방법은 [YouTube 쿠키](features/youtube-cookies.md)를 참고하세요.

쿠키를 설정했는데도 실패한다면 쿠키가 오래되었거나 계정 자체가 Google의 연령 확인을 마치지 않은 것입니다. 인증된 계정으로 로그인한 브라우저에서 새 파일을 내보내 다시 업로드하세요.

## 다운로드가 실패하거나, 시간 초과되거나, 시작되지 않음

**증상** — 평범해 보이는 트랙에서도 다운로드가 실패하며, 가끔 "봇이 아님을 확인하려면 로그인하세요" 또는 형식/추출 오류가 나타납니다.

**원인** — YouTube는 자동화로 보이는 요청을 제한하고 확인을 요구합니다. VPS나 VPN 뒤에서는 가정용 연결보다 훨씬 흔합니다.

**해결** — 효과가 큰 순서대로:

1. **`cookies.txt`를 업로드하세요**([YouTube 쿠키](features/youtube-cookies.md)). 인증된 세션은 확인을 요구받는 일이 훨씬 적습니다. 가장 효과적인 방법 하나입니다.
2. **다운로드 사이에 간격을 두세요** — **설정** → *다운로드 간격*(5~15초를 시도)과 *동시 다운로드 수*를 낮추세요. 재생목록 전체로 YouTube를 한꺼번에 두드리면 요청 제한이 걸립니다.
3. **IPv4를 강제하세요** — 호스트가 IPv6를 알리지만 실제로 라우팅하지 못한다면 `DOWNTIFY_FORCE_IPV4=1`을 설정하세요(DNS/`EAI_AGAIN` 오류로 나타납니다).
4. **이미지를 업데이트하세요** — `docker compose pull && docker compose up -d`. YouTube는 방어 방식을 자주 바꾸며, 릴리스마다 더 새로운 `yt-dlp`가 포함됩니다.

## Windows / Docker Desktop의 cookies.txt가 인식되지 않음

**증상** — `DOWNTIFY_COOKIES_FILE`을 설정했는데 Downtify가 쿠키가 없는 것처럼 동작합니다.

**원인** — 경로가 *컨테이너* 경로입니다. `C:\Users\me\cookies.txt` 같은 Windows 경로는 컨테이너 안에서 아무 의미가 없으며, 변수가 가리키려면 먼저 파일을 바인드 마운트해야 합니다.

**해결** — 변수를 아예 쓰지 말고 **설정** → **YouTube 쿠키**에서 파일을 업로드하세요. 이 방법은 마운트가 필요 없고 모든 플랫폼에서 똑같이 동작합니다.

변수를 계속 쓰고 싶다면 파일을 마운트하고, 호스트 경로가 아니라 마운트 대상을 가리키세요.

```yaml
volumes:
  - ./cookies.txt:/cookies.txt:ro
environment:
  - DOWNTIFY_COOKIES_FILE=/cookies.txt
```

## 쿠키 업로드 버튼이 회색으로 비활성화됨

`DOWNTIFY_COOKIES_FILE`이 설정되어 있어 해당 배포가 자체 쿠키 파일을 관리하며, 웹 UI는 일부러 읽기 전용으로 유지됩니다. UI에서 쿠키를 관리하려면 변수를 제거하고 컨테이너를 다시 만드세요.

## 컨테이너를 업데이트한 뒤 업로드한 쿠키가 사라짐

업로드한 파일은 Downtify의 데이터 디렉터리(`/data`)에 있습니다. 이 디렉터리가 이름 있는 볼륨이나 바인드 마운트가 아니면, 컨테이너를 다시 만들 때 그 안의 모든 것(설정과 재생목록 모니터 데이터베이스 포함)이 사라집니다.

```yaml
volumes:
  - ./downloads:/downloads
  - downtify_data:/data   # ← 이것을 유지하세요
```

## 업로드할 때 "cookies.txt is invalid"

Downtify는 업로드할 때 파일을 검증합니다. **Netscape** 쿠키 저장소 형식이어야 합니다. 한 줄에 쿠키 하나, 필드는 탭으로 구분하고, 필요하면 `#` 주석을 둘 수 있습니다. JSON 내보내기, 스프레드시트, 복사한 `Cookie:` 헤더는 거부됩니다.

Netscape 형식으로 내보내는 브라우저 확장 프로그램을 사용하고([YouTube 쿠키](features/youtube-cookies.md) 참고), 탭이 `youtube.com`에 있을 때 내보내세요.

## 재생목록이 이미 있는 트랙을 다시 내려받음

Downtify는 자동으로 내려받은 모든 트랙을 데이터베이스에 기록하므로, 파일을 디스크의 다른 곳으로 옮겨도 다시 내려받지 않습니다. 트랙은 매시간 점검에서 파일이 다운로드 디렉터리에서 실제로 사라진 것을 확인한 뒤에만 다시 내려받습니다. [재생목록 모니터](features/playlist-monitor.md#how-it-works)를 참고하세요.

재시작할 때마다 파일이 사라진다면 `/downloads` 볼륨이 영구 저장되지 않는 것입니다. 위와 같은 해결책을 적용하세요.

## Spotify 믹스가 내 믹스에 없는 곡을 다운로드함

데일리 믹스, 위클리 디스커버리, 릴리즈 레이더 등 Spotify의 '회원님을 위한' 플레이리스트는 로그인한 본인에게만 그 곡들을 보여 줍니다. Downtify는 계정 없이 Spotify를 읽기 때문에 로그인하지 않은 사람에게 보이는 버전을 받으며, 곡이 완전히 다를 수 있습니다. 믹스의 곡들을 Spotify에서 내 플레이리스트로 복사한 뒤 그 플레이리스트를 모니터링하세요. [나를 위해 만든 Spotify 믹스](features/playlist-monitor.md#spotify-mixes-made-for-you)를 참고하세요.

## Spotify 재생목록이 더 이상 불러와지지 않을 때

Downtify는 Spotify 자체 웹 플레이어처럼 로그인하지 않은 상태로 Spotify를 읽습니다. 요청마다 그 플레이어에서 가져온 코드로 쿼리를 지정하며, Spotify는 이 코드를 가끔 바꿉니다. Spotify가 어떤 코드를 더 이상 받지 않으면(`PersistedQueryNotFound`로 응답) Downtify는 다음을 합니다.

1. `open.spotify.com`을 열어 플레이어 스크립트(아티스트의 전체 디스코그래피라면 이를 불러오는 플레이어 부분)를 읽고 현재 코드를 찾습니다.
2. 그 코드로 요청을 다시 보내고, 코드를 `<data>/spotify_hashes.json`에 보관해 이후로는, 다시 시작한 뒤에도 그 코드를 씁니다.

로그에는 `Spotify changed the fetchPlaylist query; using its new code …`가 남고, **Spotify** [알림](features/notifications.md)은 "Fixed by itself"라고 알립니다. 코드 찾기는 쿼리마다 최대 10분에 한 번만 합니다.

플레이어에 그 쿼리가 아예 없으면 로그에 `Spotify refuses the … query and no new code was found`가 남고 알림은 "Reading Spotify is broken"이라고 알립니다. 그러면 Downtify 업데이트가 Spotify의 변경을 따라잡을 때까지 Spotify 재생목록, 감시 항목, 아티스트 페이지가 실패합니다. 새로 알아낸 코드는 그것이 대신한 내장 코드보다 우선할 때만 쓰므로, 더 새로운 코드가 들어 있는 업데이트는 그 코드를 씁니다.

## Deezer 기능이 작동하지 않을 때

Deezer는 2027년 1월에 계정 없는 앱의 공개 API(`api.deezer.com`) 접근을 끝낸다고 발표했습니다. Downtify는 계정 없이 이 API를 읽습니다. 그날부터 다른 무료 서비스가 자동으로 그 자리를 대신합니다.

- 앨범의 트랙 목록(**앨범 완성하기**와 닥터의 불완전한 앨범)은 Apple Music에서 가져오고, Apple Music에 앨범이 없으면 YouTube Music에서 가져옵니다.
- **아티스트 모니터링에 Deezer도 사용** 설정이 켜진 아티스트 감시는 아티스트의 발매작을 Apple Music에서 읽습니다. 이미 있던 감시는 그때까지 나온 발매작을 받지 않으며, 컴필레이션·라이브 앨범·리믹스는 감시의 발매 종류 설정을 따릅니다.
- ISRC는 Spotify의 곡이면 Spotify에서, 그 밖에는 Apple Music에서 가져옵니다. 규칙은 이전과 같아서, 확실하지 않으면 기록하지 않습니다.
- 자체 미리듣기가 없는 곡의 30초 미리듣기는 Apple Music에서 가져옵니다.
- Deemix는 본인의 Deemix 서버 검색으로 Deezer 곡을 찾습니다.

Deezer 링크가 무엇을 가리키는지, 곡이 Deezer에서 얼마나 인기 있는지는 다른 서비스가 알 수 없으므로 다음 기능은 중단됩니다.

- 붙여넣은 Deezer 링크와 감시 중인 Deezer 재생목록(이미 가진 곡은 그대로 남습니다)
- 별점

Downtify는 Apple Music에 최대 1초에 한 번만 요청하므로, 큰 라이브러리에서는 닥터의 첫 검사가 Deezer를 쓸 때보다 오래 걸립니다. 앨범당 1초 남짓입니다.

[둘러보기](features/discover.md), [Finder](features/finder.md), [차트](features/charts.md)는 계속 작동합니다. 자동으로 전환되어 검색, 아티스트 페이지, 비슷한 아티스트, 앨범은 YouTube Music에서 가져오고, 차트는 브라우저 언어의 국가에서 Apple Music이 가장 많이 재생한 음악과 YouTube Music의 인기 아티스트 및 플레이리스트를 보여 줍니다. YouTube Music에는 레이블, 장르, 정확한 발매일이 없으므로 앨범에서 해당 줄이 표시되지 않습니다.

Deezer가 두 번 연속으로 로그인이 필요하다고 답하면 Downtify는 그 API가 닫힌 것으로 봅니다. 모든 페이지 위쪽에 안내가 표시되고, **Deezer** [알림](features/notifications.md)이 한 번 전송되며, Deezer 링크는 더 이상 열리지 않는 이유를 알려 주고, 아티스트 감시는 대신 Apple Music을 읽으며, 예약된 별점 실행은 기다립니다. 그 뒤 Downtify는 한 시간에 한 번 Deezer에 요청합니다. 응답이 오면 모든 기능이 저절로 다시 시작되고 알림에 "answers again"이 표시됩니다.

## "Could not find a YouTube match for '…'"

YouTube Music도 일반 YouTube도 매처의 검사를 통과하는 결과를 돌려주지 못했습니다. 원본과 비슷한 제목, 하나 이상의 공통 아티스트, 노래방/커버/라이브/다른 언어 버전이 아닐 것, Spotify 길이와 30초 이내인 길이가 조건입니다. [작동 방식](how-it-works.md#fallback-to-standard-youtube)을 참고하세요.

보통 곡이 정말 YouTube에 없거나, 매우 다른 제목이나 아티스트 표기로만 올라와 있다는 뜻입니다. 올바른 영상을 직접 찾을 수 있다면 그 YouTube URL을 검색창에 붙여넣어 정확히 그 영상을 내려받으세요.

## 내려받은 오디오의 메타데이터나 커버가 잘못됨

Downtify는 Spotify에서 메타데이터를 가져오고 YouTube Music에서 오디오를 매칭합니다. 어긋남은 보통 매칭이 커버, 리믹스, 라이브 버전에 걸렸다는 뜻입니다. 검색 결과 대신 Spotify **앨범** 링크로 내려받으면 매처가 활용할 정보(트랙 번호, 앨범, 발매 유형)가 훨씬 많아집니다.

## 아직도 해결되지 않나요?

[github.com/henriquesebastiao/downtify/issues](https://github.com/henriquesebastiao/downtify/issues)에 다음을 담아 이슈를 열어 주세요.

- Downtify 버전(사이드바 하단과 **설정 → 정보**에 표시됨),
- 실패 시점 전후의 컨테이너 로그(`docker compose logs downtify`),
- 쿠키 설정 여부.

이 모든 것을 한 번에 전달하는 가장 빠른 방법: **설정 → 정보 → 진단 정보 내보내기**를 누르면 버전, 설정, 최근 로그가 비밀 값 없이 담긴 파일 하나를 받습니다([진단 정보 내보내기](features/diagnostics.md) 참고). 이슈에 첨부하세요.
