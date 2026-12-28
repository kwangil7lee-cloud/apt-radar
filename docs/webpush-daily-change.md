# '오늘의 변동' 웹 푸시 알림 (0원 · VAPID + Cloudflare KV) — 설정 메모

내집컷(apt-radar)의 **'오늘의 변동'** 화면과 첫 화면에 조용한 알림 토글을 두고,
매일 아침 변동이 있던 날에만 **웹 푸시**로 "새로 N곳이 갱신됐어요"를 보낸다.

- 비용 0원: 브라우저 내장 Web Push(VAPID) + 기존 Cloudflare Pages Functions + 기존 KV `RADAR_EVENTS` + GitHub Actions.
- 외부 SaaS·유료 구독·서드파티 라이브러리 없음. VAPID 서명(ES256)·페이로드 암호화(aes128gcm)는 Workers Web Crypto(`functions/_lib/webpush.js`)로 직접 구현.
- **첫 화면에서 알림 권한 팝업을 강요하지 않는다.** 첫 화면 `'오늘의 변동'` 줄 오른쪽 끝의 작은 `[알림]` 알약(`#v2aPushPill`)과 `오늘의 변동` 화면 안의 `[변동 알림 받기]` 버튼(`#v2aPushBtn`)이 있고, 권한 요청은 이 둘을 누를 때만 뜬다.
- **조용히 실패하지 않는다.** 대기 `[알림]` → 처리 중 `설정 중...`(비활성 + 스피너) → 켜짐 `알림 켜짐`(테라코타 채움 + 흰 글자) + 토스트 `오늘의 변동 알림을 켰어요`. 실패·권한 거부·미지원은 1줄 안내(빨강/주황) 또는 홈 토스트로 정확한 원인을 보여 준다(`알림 권한이 차단돼 있어요`, `서버 저장에 실패했어요 (503)`, `알림 구독에 실패했어요 (AbortError)`, `홈 화면에 앱 추가 후 알림을 켤 수 있어요`, `알림 서비스를 불러오지 못했어요` 등). 서버에 VAPID 키가 아직 없으면 `알림 준비 중이에요` 1줄.

## Cloudflare Pages 환경 변수 (프로젝트 `apt-radar` → 설정 → 환경 변수 · 바인딩)

| 이름 | 필수 | 설명 |
| --- | --- | --- |
| `VAPID_PUBLIC_KEY` | 필수 | 65바이트 비압축 P-256 공개키(base64url, `0x04` 시작). 공개 정보라 일반 변수여도 된다. |
| `VAPID_PRIVATE_KEY` | 필수 (**Secret**) | 32바이트 P-256 비밀 스칼라(base64url). **반드시 Secret(암호화)으로만 저장.** 코드·Git·로그·응답 어디에도 나오지 않는다. |
| `VAPID_SUBJECT` | 필수 | `mailto:본인메일` 또는 `https://apt-radar-5gh.pages.dev` (푸시 서비스가 발송자 연락처로 쓴다). |
| `RADAR_ADMIN_TOKEN` | 이미 있음 | 기존 `/api/event`·`/api/feedback`·`/api/auth/stats` 관리자 조회와 같은 값. 발송·통계 API 인증에 쓴다. |

KV 바인딩은 기존 **`RADAR_EVENTS`** 를 그대로 재사용한다(새 바인딩 없음).

### VAPID 키 만들기

```bash
python3 scripts/generate_vapid_keys.py
# 또는 본인 메일 지정
python3 scripts/generate_vapid_keys.py --subject mailto:you@example.com
```

출력 3줄을 Cloudflare Pages 환경 변수에 넣는다. `VAPID_PRIVATE_KEY` 는 Secret 으로만 저장하고 화면·메신저·Git 에 남기지 않는다.

## API

| 메서드 · 경로 | 인증 | 하는 일 |
| --- | --- | --- |
| `GET /api/push/config` | 공개 | `{ enabled, publicKey }` — VAPID 세 변수가 올바르게 설정됐을 때만 `enabled:true` 와 공개키. 비밀키·subject 는 내보내지 않는다. |
| `POST /api/push/subscribe` | 공개(같은 출처) | `{ endpoint, keys:{ p256dh, auth } }` → KV `push:sub:{sha256(endpoint)}` 저장. 201 `{ ok:true, subscribed:true, id }` |
| `DELETE /api/push/subscribe` | 공개(같은 출처) | 본문 `{ endpoint }` 또는 `?endpoint=` → KV 키 삭제. 200 `{ ok:true, removed }` |
| `GET /api/push/stats` | 관리자 | `x-radar-admin: RADAR_ADMIN_TOKEN` 필수. `{ subscribers, listed, counter, truncated, pages, lastSend, generatedAt }` — **집계 숫자만** (endpoint·키 값 등 개별 구독 정보 0개). `subscribers = max(listed, counter)` — KV `list()` 전파가 늦어(실측 6~11초, 문서상 최대 60초) 구독 직후 0으로 보이지 않도록 즉시 카운터 `push:count` 와 비교한다 |
| `POST /api/push/send` | 관리자 | `x-radar-admin: RADAR_ADMIN_TOKEN` 필수. `{ count, date?, skip?, max?, dryRun? }` → VAPID 서명 + aes128gcm 암호화 발송, 404/410 만료 구독 자동 삭제 |

### `POST /api/push/send` 자세히

- 요청 본문(JSON, 2KB 이하): `{ "count": 12, "date": "2026-12-28", "skip": 0, "max": 45, "dryRun": false }`
  - `count`: 오늘의 변동 단지 수(필수, 정수 0~99999). **0이면 아무것도 보내지 않고** `{ ok:true, skipped:"no_changes" }`.
  - `date`: `YYYY-MM-DD`(선택, 기본 KST 오늘). 문구의 `utm_content`·알림 `tag` 에 들어간다.
  - `skip`·`max`: 이어 보내기 시작 위치·한 번에 보낼 인원(1~45, 기본 45).
  - `dryRun:true`: 발송·삭제 없이 대상 수와 문구만 반환.
- 문구(서버 고정 — 관리자여도 임의 문구는 보낼 수 없다):
  - 제목 `내집컷 · 오늘의 변동`
  - 본문 `새로 N곳이 갱신됐어요. 내 조건 기준으로 확인해 보세요.`
  - 클릭 `https://apt-radar-5gh.pages.dev/?utm_source=webpush&utm_campaign=daily_change&utm_content=YYYYMMDD`
- 동작: KV `push:sub:*` 목록(최대 10페이지 = 1만 구독) → 배치(동시 10)로 암호화·발송 → `200/201/202` 발송, `404/410` 만료 구독 삭제(`removed`), 그 외 `failed` → 마지막 요약을 KV `push:last` 에 90일 보관.
- 응답: `{ ok, date, count, subscribers, processed, sent, removed, failed, invalid, deferred, done, nextSkip, truncated, pages, statuses }`
- 무료 요금제 한도: Workers 무료는 **요청당 외부 fetch(subrequest) 50회** 한도라 한 번에 45명까지 보낸다. 남은 인원(`deferred`)이 있으면 응답의 `nextSkip` 을 넘겨 다시 호출하면 이어서 보낸다(`scripts/send_daily_push.py` 가 자동 반복, 최대 20회).
- 오류: 헤더 없음·불일치 `401 unauthorized` · `RADAR_ADMIN_TOKEN` 미설정 `503 admin_not_configured` · KV 없음 `503 kv_not_bound` · VAPID 미설정 `503 vapid_not_configured` · 건수 오류 `400 bad_count`. 응답은 항상 `cache-control: no-store`.

### `POST /api/push/subscribe` 검증 규칙

- 같은 출처(Origin) 요청만 허용(Origin 없으면 허용). 본문 4KB 이하.
- `endpoint`: `https://` · 최대 1024자 · 자격증명 없음 · 포트 없음(443만) · 호스트에 점 포함. (FCM·Mozilla·Apple·WNS 등 모든 표준 푸시 서비스 주소를 받는다.)
- `keys.p256dh`: base64url, 디코드 65바이트·첫 바이트 `0x04`(비압축 P-256). `keys.auth`: base64url, 디코드 16바이트.
- 도배 방지: IP 해시 기준 하루 30건(`push_cnt:{KST날짜}:{해시}`, 2일 보관).

## 저장 구조 (KV `RADAR_EVENTS`)

| 키 | 값 | 보관 |
| --- | --- | --- |
| `push:sub:{sha256(endpoint)}` | `{ v:1, endpoint, p256dh, auth, createdAt, updatedAt }` | 해지·만료(404/410) 전까지 |
| `push:count` | 구독자 수 즉시 카운터(정수 문자열) — 새 구독 +1 · 해지/만료 -1 | 계속 |
| `push_cnt:{KST날짜}:{IP해시}` | 하루 저장 건수 | 2일 |
| `push:last` | 마지막 발송 요약 `{ date, ts, count, subscribers, sent, removed, failed, deferred }` | 90일 |

- 엔드포인트 원문은 KV 키에 쓰지 않는다. IP·UA·계정·이메일은 저장하지 않는다.
- 구독 해지(`DELETE /api/push/subscribe`)나 브라우저에서 구독이 사라지면(404/410) 레코드가 삭제된다.
- **KV `list()` 전파 지연**: Cloudflare KV 는 같은 colo 의 `get` 은 즉시지만 `list()` 는 늦게 반영된다(실측 6~11초, 문서상 최대 60초). 그래서 `POST /api/push/subscribe` 는 저장과 함께 `push:count` 를 +1 하고, `GET /api/push/stats` 는 `list()` 개수와 카운터 중 큰 쪽을 `subscribers` 로 보고한다. 동시 요청이 겹치면 카운터가 조금 어긋날 수 있어 `list()` 개수(`listed`)를 정본으로 함께 내려준다.

## 발송 스크립트 `scripts/send_daily_push.py`

매일 08:30 변화 알람(`radar_daily_alert.py`)과 **같은 규칙·같은 스냅샷**으로 오늘의 변동 단지 수를 세고(중복 단지 제거), **변동이 1곳 이상일 때만** `POST /api/push/send` 를 호출한다. 이 스크립트는 스냅샷을 갱신하지 않는다.

```bash
python3 scripts/send_daily_push.py --dry-run          # 계산 결과·문구만 출력 (네트워크 호출 없음)
RADAR_ADMIN_TOKEN=... python3 scripts/send_daily_push.py   # 실제 발송 호출
python3 scripts/send_daily_push.py --count 12 --dry-run     # 건수 직접 지정
```

- `RADAR_ADMIN_TOKEN`: Cloudflare 의 같은 값. GitHub Actions 에서는 Secrets `RADAR_ADMIN_TOKEN` 으로 넣는다.
- `VAPID_PRIVATE_KEY` 는 이 스크립트·GitHub Secrets 에 두지 않는다(Cloudflare Pages 환경 변수에만).
- `--data-js`(기본 `dist/data.js`) · `--snapshot`(기본 `prev_radar_snapshot.json`) · `--site-url` · `--date` · `--timeout` 옵션.
- 변동 0곳이면 호출 자체를 하지 않고 `오늘의 변동 0곳 → 웹 푸시 발송 생략` 으로 끝난다. 구독자 0명이어도 조용히 끝난다.
- 서버가 `503 vapid_not_configured` 를 돌려주면 "VAPID 환경변수가 아직 설정되지 않아 발송을 건너뜁니다" 로 정상 종료(exit 0).

### 워크플로 제안 — `drafts/webpush_workflow_snippet.yml`

`radar_alert.yml` 의 **`Run 08:30 Change Alert Bot` 스텝 바로 앞**에 넣는 스텝 하나다.
(`radar_daily_alert.py` 가 `prev_radar_snapshot.json` 을 덮어쓰기 전에 실행해야 어제 대비 오늘 변동이 계산된다.)
`workflows` 쓰기 권한 문제로 이 PR 에서는 `.github/workflows/` 를 건드리지 않았고, 스니펫 파일로만 남겨 두었다.

## 프런트 동작 (`build_site.py` → `dist/index.html` · `dist/app.js` · `dist/sw.js`)

- **첫 화면(첫 방문·재방문 모두)**: `'오늘의 변동'` chip 줄(`#v2aTdayRow`, 높이 32px 그대로)의 **오른쪽 끝**에 작은 알약 `#v2aPushPill` (`[알림]` ↔ 켜지면 테라코타 채움 + 흰 글자 `알림 켜짐`). 360·390px 한 줄 유지·줄바꿈 0·높이 증가 0px.
  - 미지원·권한 차단 상태에서도 알약은 남아 있고, 누르면 정확한 이유를 토스트(`#appToast`, 빨강/주황 테두리 `is-err`)로 보여 준다.
- **`#v2aViewChanges`(오늘의 변동) 안 맨 위** `#v2aPushBox` — 버튼 1개 `#v2aPushBtn` + 1줄 안내(`#v2aPushNote`).
- 상태: `checking` → `supported`(버튼 표시) / `unsupported`(1줄 안내) / `unconfigured`(알림 준비 중이에요) / `denied`(권한 차단 안내) / `sw_error`(서비스워커 준비 실패 — 알약을 다시 누르면 재시도, 12초까지 `serviceWorker.ready` 대기 + `/sw.js` 재등록 1회).
- 처리 중: 버튼·알약 모두 비활성 + `설정 중...` + 회전 스피너(`is-busy`).
- 켜기: 클릭 → `Notification.requestPermission()` → `reg.pushManager.subscribe({ userVisibleOnly:true, applicationServerKey })` → `POST /api/push/subscribe`. 실패하면 방금 만든 구독을 되돌리고 원인 코드를 1줄로 보여 준다(`서버 저장에 실패했어요 (503)` · `알림 구독에 실패했어요 (오류명)`).
- 끄기: `sub.unsubscribe()` → `DELETE /api/push/subscribe`. 버튼 문구는 `알림 켜짐 · 끄기`, 켜짐 상태 색은 테라코타 채움 + 흰 글자.
- 성공 토스트: `오늘의 변동 알림을 켰어요` (실패 토스트는 같은 이유 문구 + `is-err`).
- 토글 상태(구독자 수)는 `GET /api/push/stats` 의 `subscribers` 로 본다. 기존 `/api/event` 허용 목록은 건드리지 않았다.
- `sw.js`: `push` → `showNotification(title, { body, icon:"/icon-192.png", tag, data:{ url } })` · `notificationclick` → 열려 있는 같은 출처 탭을 focus 후 딥링크로 이동, 없으면 새 창.
- 캐시: 새 오리진/캐시 이름을 만들지 않았다(기존 `apt-radar-static-v3`·`apt-radar-html-v2` 그대로). `/api/push/*` 도 기존 `/api/*` 규칙대로 캐시하지 않는다.

## iOS / 환경별 동작

| 환경 | 동작 |
| --- | --- |
| Android Chrome · 데스크톱 Chrome/Edge/Firefox/Safari(macOS) | 첫 화면 `[알림]` 알약 · `오늘의 변동` 화면 `변동 알림 받기` 버튼 → 클릭 때 권한 요청 |
| iOS 16.4+ **홈 화면에 추가한** 내집컷(standalone) | 알약·버튼 표시 → 클릭 때 권한 요청 |
| iOS Safari (홈 화면 추가 전) | 알약은 안내용, 누르면 `홈 화면에 앱 추가 후 알림을 켤 수 있어요` 토스트 · 화면 안 버튼 대신 같은 1줄 |
| 카카오톡 등 인앱 브라우저 | 알약은 안내용, 누르면 `홈 화면에 앱을 추가한 브라우저에서 알림을 켤 수 있어요` 토스트 · 화면 안 버튼 대신 같은 1줄 |
| VAPID 미설정 | `알림 준비 중이에요` 1줄 |

## 직노님 1회 설정 체크리스트 (머지 후)

1. `python3 scripts/generate_vapid_keys.py` → Cloudflare Pages(apt-radar) 환경 변수에 `VAPID_PUBLIC_KEY`·`VAPID_PRIVATE_KEY`(Secret)·`VAPID_SUBJECT` 3개 등록 후 배포.
2. GitHub 저장소 Secrets 에 `RADAR_ADMIN_TOKEN`(Cloudflare 와 같은 값) 추가.
3. `drafts/webpush_workflow_snippet.yml` 의 스텝을 `.github/workflows/radar_alert.yml` 의 `Run 08:30 Change Alert Bot` 앞에 붙여넣기 → 다음 날 08:30 첫 발송(변동 있는 날만).

확인: `curl -H "x-radar-admin: <RADAR_ADMIN_TOKEN>" https://apt-radar-5gh.pages.dev/api/push/stats` → `subscribers` 숫자와 `lastSend` 확인.
