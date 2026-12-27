# 선택형 로그인·백업 1단계 (카카오 · 구글) — 설정 메모

내집컷은 **로그인 없이도 모든 기능을 그대로** 쓸 수 있다. 로그인은 **선택형**이며, 카카오 또는 구글로 연결하면
`내 조건 · 저장 시점 스냅샷 · 관심 단지 · 임장 기록`만 계정에 백업해 다른 기기에서 이어 볼 수 있다.
**이메일·전화번호는 요청하지도 저장하지도 않는다.**

## Cloudflare Pages 환경 변수 (프로젝트 `apt-radar` → 설정 → 환경 변수 · 바인딩)

| 이름 | 필수 | 설명 |
| --- | --- | --- |
| `AUTH_SESSION_SECRET` | 필수 | 세션·state 서명용 임의의 긴 문자열(16자 이상, **32자 이상 권장**). 없으면 로그인 기능 전체가 숨겨진다(`configured:false`). |
| `KAKAO_CLIENT_ID` | 카카오 쓸 때 | 카카오 개발자 앱의 REST API 키 |
| `KAKAO_CLIENT_SECRET` | 카카오 쓸 때 **선택(신규 앱은 권장)** | 카카오 개발자 앱의 클라이언트 시크릿. **카카오디벨로퍼스 신규 앱은 클라이언트 시크릿이 기본 '활성화 ON' 상태로 발급**되므로 대부분은 설정해야 토큰 교환이 된다. 설정돼 있으면 `/api/auth/kakao/callback` 토큰 교환에 `client_secret`을 함께 보내고, 없으면 생략한다. |
| `GOOGLE_CLIENT_ID` | 구글 쓸 때 | Google Cloud OAuth 2.0 **웹 애플리케이션** 클라이언트 ID |
| `GOOGLE_CLIENT_SECRET` | 구글 쓸 때 | 같은 웹 클라이언트의 클라이언트 시크릿. 토큰 교환에 필요하며, 없으면 `google:false` 로 내려간다. |
| `AUTH_ALLOWED_ORIGINS` | 선택 | 쉼표로 구분한 추가 허용 오리진(예: `http://localhost:8788`). 기본 허용은 `https://apt-radar-5gh.pages.dev` 와 `*.apt-radar-5gh.pages.dev` 프리뷰 서브도메인뿐이다. |

KV 바인딩은 기존 **`RADAR_EVENTS`** 를 그대로 재사용한다(새 바인딩 없음).

## 제공자 콘솔에 등록할 Redirect URI

- 카카오: `https://apt-radar-5gh.pages.dev/api/auth/kakao/callback`
  - 카카오 로그인 → 활성화, **동의 항목은 `닉네임(profile_nickname)`만** 켠다. 이메일·전화번호 동의 항목은 켜지 않는다.
- 구글: `https://apt-radar-5gh.pages.dev/api/auth/google/callback`
  - 승인된 리디렉션 URI에 위 주소만 등록. 요청 scope는 `openid` 하나뿐(이메일 미수집).

## API

| 메서드 · 경로 | 하는 일 |
| --- | --- |
| `GET /api/auth/providers` | `{ kakao, google, configured }` — 시크릿·클라이언트 ID 값은 내보내지 않는다. |
| `GET /api/auth/kakao/start` · `/callback` | OAuth 2.0 인가 코드 + `state` CSRF(HttpOnly 쿠키) 검증 → 서명 세션 쿠키 → `/` 로 이동 |
| `GET /api/auth/google/start` · `/callback` | 같음 (`scope=openid`, `id_token`의 `aud`·`iss`·`exp`·`sub` 확인) |
| `GET /api/auth/me` | 로그인 시 `{ loggedIn:true, provider, userKey, nickname, customNickname }`, 아니면 `{ loggedIn:false }`. `nickname`은 직접 설정한 닉네임이 있으면 그것, 없으면 카카오 닉네임(둘 다 없으면 빈 문자열) |
| `POST /api/auth/nickname` | 로그인 사용자가 표시용 `{ nickname }`(공백 trim 후 최대 7자, `Array.from` 글자 수 기준)을 직접 설정 — 401(미로그인) · 403(교차 출처) · 400(8자 이상 `too_long`·형식 오류) · HTML 태그·제어문자 제거 · 빈 문자열은 초기화(카카오 닉네임 fallback) |
| `POST /api/auth/logout` | 세션 쿠키 삭제(백업 데이터는 유지) |
| `DELETE /api/auth/account` | 회원 탈퇴 — KV `user:{provider}:{hashId}` 삭제 + 세션 쿠키 삭제 |
| `GET /api/me/sync` | 로그인 사용자의 백업 데이터 조회 |
| `POST /api/me/sync` | `condition · savedSnapshot · watchlist · imjang` 저장(본문 64KB 이하) |
| `GET /api/auth/stats` | 관리자 전용 — 카카오·구글 등록 수 집계(`x-radar-admin: RADAR_ADMIN_TOKEN`). 아래 참고 |

### 관리자 집계 `GET /api/auth/stats`

```bash
curl -H "x-radar-admin: <RADAR_ADMIN_TOKEN>" \
  "https://apt-radar-5gh.pages.dev/api/auth/stats"
```

- 응답: `{ total, kakao, google, other, truncated, pages, generatedAt }` — KV `RADAR_EVENTS` 의 `user:*` 키를 `list()` 로만 센다(기본 호출은 값 `get` 없음)
  - `total`: 전체 `user:*` 키 수 · `kakao`: `user:kakao:*` · `google`: `user:google:*` · `other`: 그 외 `user:*`
  - `truncated`: KV `list` 페이지 상한(10페이지 × 1,000건)에 걸려 일부만 셌는지
- **개인정보 0개 원칙**: `userId`·`hashId`·`nickname` 값·조건 값 등 개별 사용자 식별 정보는 어떤 형태로도 반환하지 않는다. 돌려주는 것은 집계 숫자뿐이다.
- `?include=details` 를 붙이면 최대 200건까지 레코드를 읽어 `details: { limit, capped, scanned, nicknameSet, customNicknameSet, hasSavedCondition, hasSavedSnapshot, watchlistCount, watchlistUsers, hasImjang }` 를 숫자/불리언으로만 합산한다.
- 상태 코드: 헤더 없음·불일치 `401 {error:"unauthorized"}` · `RADAR_ADMIN_TOKEN` 미설정 `503 {error:"admin_not_configured"}` · KV 바인딩 없음 `503 {error:"kv_not_bound"}` · KV 오류 `503 {error:"kv_error"}`. 응답은 항상 `cache-control: no-store`.

## 저장 구조

- KV 키: `user:{provider}:{hashId}` — `hashId`는 제공자 고유 ID 원문의 `AUTH_SESSION_SECRET` 키 HMAC-SHA256 해시 앞 32자다(원본 ID는 저장하지 않음).
- 값(JSON): `{ v:1, provider, nickname, customNickname, updatedAt, condition, savedSnapshot, watchlist, imjang }` — `customNickname`은 사용자가 직접 정한 닉네임(최대 7자). `/api/me/sync` POST는 기존 `customNickname`을 덮어쓰지 않고 그대로 유지한다.
- 쿠키: `naejipcut_session`(90일, HttpOnly·Secure·SameSite=Lax), `naejipcut_oauth_state`(10분, Path=/api/auth, HttpOnly·Secure·SameSite=Lax)
- `functions/_lib/auth.js` 가 공용 모듈, `functions/api/auth/*`, `functions/api/me/sync.js` 는 얇은 라우트 핸들러다.

## 화면

- 로그인 진입 UI는 `/api/auth/providers` 가 `configured:true` 일 때만 보인다(미설정 시 HTML은 `hidden` 그대로 → 라이브 영향 0).
- 첫 화면(`#v2aHome`)은 상단 헤더 우측(돋보기 옆)의 작은 **계정** 아이콘 버튼(`#v2aAuthTop`)으로 로그인·백업을 연다 — 헤더 44px 높이를 늘리지 않고, 비로그인은 사람 아이콘 + `계정` 라벨, 로그인 상태는 카카오 노란 점(`#FEE500`)·구글 파랑 점(`#4285F4`) 배지가 붙는다. 누르면 같은 `#v2aAuthModal` 바텀시트가 열린다.
- 로그인 상태에서 닉네임(직접 설정값 또는 카카오 닉네임)이 있으면 상단 알약 라벨이 `계정` 대신 닉네임으로 바뀌고(390px 이하에서는 `max-width` + ellipsis로 배지와 겹치지 않게), 저장 후 재방문 홈의 히어로 아이브로우는 `내 조건 기준 · 12/27 08:30 갱신` → `{닉네임}님 기준 · 12/27 08:30 갱신` 으로 표시된다. 연결됨 패널의 `닉네임 (최대 7자)` 입력칸 + `저장` 버튼으로 직접 정할 수 있고, 빈 값으로 저장하면 기본값으로 되돌아간다. 닉네임은 항상 `textContent`/`value`로만 그린다(XSS 방지).
- 그 밖에는 **내 정보 입력(input) 화면 하단**의 로그인 카드와 **오늘의 변동(changes) · 관심 단지(watch) 화면 상단 얇은 바**의 `다른 기기에서도 이어보기 · 백업` 버튼이 있다.
- 개인정보처리방침: `/privacy.html` (`build_site.py` 의 `build_privacy_html()` 이 매일 빌드에서 `dist/privacy.html` 로 생성).
