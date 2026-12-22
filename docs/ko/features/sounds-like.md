---
icon: lucide/audio-waveform
---

# 비슷한 소리의 곡

[AudioMuse-AI](https://github.com/NeptuneHub/AudioMuse-AI)는 직접 운영하는 무료 서버입니다. Navidrome, Jellyfin 등 미디어 서버의 모든 곡을 듣고, 장르 태그와 상관없이 어떤 곡이 비슷하게 들리는지 알아냅니다. Downtify에 연결하면 모든 곡의 메뉴에 **비슷한 소리의 곡**이 생깁니다. 라이브러리에서 그 곡과 가장 가까운 곡들로 만든 믹스를 재생하거나 재생목록으로 저장할 수 있습니다.

이미 가지고 있는 음악에서만 고릅니다. 아직 없는 곡을 찾으려면 [유사 음악](similar.md)을 사용하세요.

## AudioMuse-AI 연결하기

AudioMuse-AI가 이미 실행 중이고 라이브러리의 첫 분석을 마친 상태여야 합니다.

1. 관리자로 Downtify에서 **설정 → 앱 연동 → AudioMuse-AI**를 열고 **AudioMuse-AI 사용**을 켭니다.
2. **AudioMuse-AI URL**에 Downtify 서버가 접근할 수 있는 주소를 입력합니다. 예: `http://audiomuse:8000`
3. **API 토큰**에 AudioMuse-AI 설정에 있는 토큰을 입력합니다. 그쪽에서 로그인을 껐다면 비워 두세요.
4. **연결 테스트**를 누른 다음 저장합니다.

## 믹스 만들기

곡의 메뉴를 열고 **비슷한 소리의 곡**을 선택합니다. 믹스는 그 곡으로 시작하고, 가장 가까운 곡부터 나머지가 이어집니다. **25**, **50** 또는 **100**곡을 고른 다음 재생하거나 **재생목록으로 저장**을 누르세요. 저장한 믹스는 일반 재생목록입니다. 원하는 대로 편집할 수 있고 저절로 바뀌지 않습니다.

## 알아 두면 좋은 점

- 로그인한 사람은 누구나 자기 계정에서 볼 수 있는 곡으로 믹스를 만들 수 있습니다.
- AudioMuse-AI는 다음 분석이 끝나야 새 곡을 알게 됩니다. 그전까지 Downtify는 곡이 아직 분석되지 않았다고 알려 줍니다.
- Downtify는 AudioMuse-AI가 알려 준 곡을 아티스트와 제목으로 찾습니다. Downtify 라이브러리에 없는 곡은 빠지므로 믹스가 요청한 것보다 짧을 수 있습니다.
- Downtify는 곡의 제목과 아티스트를 내 AudioMuse-AI에만 보내고 다른 곳에는 보내지 않습니다. 그쪽에서 아무것도 시작하거나 바꾸지 않습니다.

## API

API 레퍼런스의 [`GET /api/library/sounds-like`](../api-reference.md#get-apilibrarysounds-like)를 참고하세요.
