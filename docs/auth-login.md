# 선택형 로그인·백업 (카카오 · 구글) + 인증 이메일 기반 계정 통합 — 설정 메모

내집컷은 **로그인 없이도 모든 기능을 그대로** 쓸 수 있다. 로그인은 **선택형**이며, 카카오 또는 구글로 연결하면
`내 조건 · 저장 시점 스냅샷 · 관심 단지 · 임장 기록`만 계정에 백업해 다른 기기에서 이어 볼 수 있다.

**계정 통합(2026-12-28, 2단계)**: 카카오·구글이 **인증된 이메일**을 알려 준 경우에만, 같은 인증 이메일을 가진 두 로그인을
하나의 계정으로 자동 연결한다. 이메일은 정규화(`trim().toLowerCase()`)한 뒤 **SHA-256 해시로만 저장**하며 원문 이메일은
KV·세션·응답·로그 어디에도 저장하지 않는다. 전화번호는 요청하지도 저장하지도 않는다. **미인증·누락 이메일은 절대 다른 계정과 합치지 않는다.**

## Cloudflare Pages 환경 변수 (프로젝트 `apt-radar` → 설정 → 환경 변수 · 바인딩)

| 이름 | 필수 | 설명 |
| --- | --- | --- |
| `AUTH_SESSION_SECRET` | 필수 | 세션·state 서명용 임의의 긴 문자열(16자 이상, **32자 이상 권장**). 없으면 로그인 기능 전체가 숨겨진다(`configured:false`). |
| `KAKAO_CLIENT_ID` | 카카오 쓸 때 | 카카오 개발자 앱의 REST API 키 |
| `KAKAO_CLIENT_SECRET` | 카카오 쓸 때 **선택(신규 앱은 권장)** | 카카오 개발자 앱의 클라이언트 시크릿. **카카오디벨로퍼스 신규 앱은 클라이언트 시크릿이 기본 '활성화 ON' 상태로 발급**되므로 대부분은 설정해야 토큰 교환이 된다. 설정돼 있으면 `/api/auth/kakao/callback` 토큰 교환에 `client_secret`을 함께 보내고, 없으면 생략한다. |
| `GOOGLE_CLIENT_ID` | 구글 쓸 때 | Google Cloud OAuth 2.0 **웹 애플리케이션** 클라이언트 ID |
| `GOOGLE_CLIENT_SECRET` | 구글 쓸 때 | 같은 웹 클라이언트의 클라이언트 시크릿. 토큰 교환에 필요하며, 없으면 `google:false` 로 내려간다. |
| `AUTH_ALLOWED_ORIGINS` | 선택 | 쉼표로 구분한 추가 허용 오리진(예: `http://localhost:8788`). 기본 허용은 `https://naejipcut.kr`, 전환 기간 옛 주소 `https://apt-radar-5gh.pages.dev`, 그리고 `*.apt-radar-5gh.pages.dev` 프리뷰 서브도메인이다. |

KV 바인딩은 기존 **`RADAR_EVENTS`** 를 그대로 재사용한다(새 바인딩 없음).

## 제공자 콘솔에 등록할 Redirect URI · 동의 항목

- 카카오: `https://naejipcut.kr/api/auth/kakao/callback`
  - 카카오 로그인 → 활성화, **동의 항목은 `닉네임(profile_nickname)`과 `카카오계정(이메일)(account_email)` 둘 다 켠다.** (전화번호 동의 항목은 켜지 않는다.)
  - `account_email` 을 꺼 둔 앱은 `scope=profile_nickname,account_email` 인가 요청이 거부된다. 이메일을 못 받으면 계정 통합만 건너뛰고 로그인 자체는 기존처럼 `kakao:<id>` 독립 계정으로 동작하지만, 인가 단계에서 막히지 않도록 반드시 켜 둔다.
  - 통합에 쓰는 값은 `kakao_account.email` + `kakao_account.is_email_valid === true && kakao_account.is_email_verified === true` 가 모두 참일 때뿐이다.
- 구글: `https://naejipcut.kr/api/auth/google/callback`
  - 승인된 리디렉션 URI에 위 주소만 등록. 요청 scope는 `openid email` (`email` 은 비민감 scope라 별도 검증 없이 id_token·userinfo에 `email`·`email_verified`가 온다).
  - 통합에 쓰는 값은 `email` 존재 + `email_verified === true` 일 때뿐이다.

## API

| 메서드 · 경로 | 하는 일 |
| --- | --- |
| `GET /api/auth/providers` | `{ kakao, google, configured }` — 시크릿·클라이언트 ID 값은 내보내지 않는다. |
| `GET /api/auth/kakao/start` · `/callback` | OAuth 2.0 인가 코드(`scope=profile_nickname,account_email`) + `state` CSRF(HttpOnly 쿠키) 검증 → 서명 세션 쿠키 → `/` 로 이동. 인증된 이메일이면 계정 인덱스 등록·연결(우선) |
| `GET /api/auth/google/start` · `/callback` | 같음 (`scope=openid email`, `id_token`의 `aud`·`iss`·`exp`·`sub`·`email_verified` 확인) |
| `GET /api/auth/me` | 로그인 시 `{ loggedIn:true, provider, userKey, nickname, customNickname, linkedProviders }`, 아니면 `{ loggedIn:false }`. `provider`는 이 기기에서 로그인한 제공자, `userKey`는 canonical 계정(`provider:hashId`). `nickname`은 직접 설정한 닉네임이 있으면 그것, 없으면 제공자 닉네임 |
| `POST /api/auth/nickname` | 로그인 사용자가 표시용 `{ nickname }`(공백 trim 후 최대 7자, `Array.from` 글자 수 기준)을 직접 설정 — 401(미로그인) · 403(교차 출처) · 400(8자 이상 `too_long`·형식 오류) · HTML 태그·제어문자 제거 · 빈 문자열은 초기화(제공자 닉네임 fallback). canonical 레코드에 저장 |
| `POST /api/auth/logout` | 세션 쿠키 삭제(백업 데이터는 유지) |
| `DELETE /api/auth/account` | 회원 탈퇴 — canonical `user:{provider}:{hashId}` + 연결된 다른 제공자 레코드·별칭(`auth:link:*`) + 이메일 인덱스(`auth:email:*`) 삭제 + 세션 쿠키 삭제 |
| `GET /api/me/sync` | 로그인 사용자의 백업 데이터 조회(canonical 레코드) |
| `POST /api/me/sync` | `condition · savedSnapshot · watchlist · imjang` 저장(본문 64KB 이하). canonical 레코드에 저장하고 `customNickname`·`emailHash`·`emailVerified`·`createdAt`은 유지 |
| `GET /api/auth/stats` | 관리자 전용 — 등록·연결 수 집계(`x-radar-admin: RADAR_ADMIN_TOKEN`). 아래 참고 |

### 관리자 집계 `GET /api/auth/stats`

```bash
curl -H "x-radar-admin: <RADAR_ADMIN_TOKEN>" \
  "https://naejipcut.kr/api/auth/stats"
```

- 응답: `{ total, kakao, google, other, linked, linkedKakao, linkedGoogle, accounts: { kakao, google, other }, emailIndexed, truncated, pages, generatedAt }` — KV `RADAR_EVENTS` 의 키를 `list()` 로만 센다(기본 호출은 값 `get` 없음)
  - `total`: 전체 `user:*` 키 수(canonical 레코드 수 = 사람 수) · `kakao`: `user:kakao:*` · `google`: `user:google:*` · `other`: 그 외 `user:*`
  - `linked` / `linkedKakao` / `linkedGoogle`: 다른 계정에 통합된 추가 제공자 계정 수(`auth:link:<provider>:*`)
  - `accounts`: 제공자별 로그인 계정 수 = `user:*` + `auth:link:*` (예: 카카오 1명 + 구글 1명이 통합되면 `total:1, kakao:1, google:0, linked:1, accounts:{kakao:1, google:1}`)
  - `emailIndexed`: 인증된 이메일 해시 인덱스 수(`auth:email:*`)
  - `truncated`: KV `list` 페이지 상한(10페이지 × 1,000건)에 걸려 일부만 셌는지 · `pages`: 실제 `kv.list` 호출 횟수
- **개인정보 0개 원칙**: `userId`·`hashId`·`nickname` 값·조건 값·이메일 해시 등 개별 사용자 식별 정보는 어떤 형태로도 반환하지 않는다. 돌려주는 것은 집계 숫자뿐이다.
- `?include=details` 를 붙이면 `user:*` 레코드를 최대 200건까지 읽어 `details: { limit, capped, scanned, nicknameSet, customNicknameSet, hasSavedCondition, hasSavedSnapshot, watchlistCount, watchlistUsers, hasImjang }` 를 숫자/불리언으로만 합산한다.
- 상태 코드: 헤더 없음·불일치 `401 {error:"unauthorized"}` · `RADAR_ADMIN_TOKEN` 미설정 `503 {error:"admin_not_configured"}` · KV 바인딩 없음 `503 {error:"kv_not_bound"}` · KV 오류 `503 {error:"kv_error"}`. 응답은 항상 `cache-control: no-store`.

## 저장 구조

KV `RADAR_EVENTS` 키:

| 키 | 값(JSON) | 설명 |
| --- | --- | --- |
| `user:{provider}:{hashId}` | `{ v:1, provider, nickname, customNickname, createdAt, updatedAt, emailHash?, emailVerified?, condition, savedSnapshot, watchlist, imjang }` | canonical 계정 레코드. `hashId`는 제공자 고유 ID 원문의 `AUTH_SESSION_SECRET` 키 HMAC-SHA256 해시 앞 32자(원본 ID는 저장하지 않음). `emailHash`는 인증된 이메일의 SHA-256 해시(원문 이메일 없음) |
| `auth:email:<sha256hex>` | `{ v:1, userId:"<canonical provider:hashId>", linkedProviders:["kakao","google"], accounts:{ kakao:"<hashId>", google:"<hashId>" }, updatedAt }` | 정규화 이메일의 SHA-256 해시 → canonical 계정 인덱스 |
| `auth:link:<provider>:<hashId>` | `{ v:1, userId:"<canonical provider:hashId>", linkedAt }` | canonical이 아닌 연결 계정의 별칭. 기존 세션 쿠키(`p:u`)도 이 별칭으로 canonical을 찾는다 |

- 세션 토큰(서명된 `naejipcut_session` 쿠키): `{ v:1, p, u, n, e?, iat, exp }` — `p`/`u`는 로그인한 제공자와 hashId, `n`은 제공자 닉네임, `e`는 인증된 이메일의 SHA-256 해시(선택). `p:u`가 로그인 제공자 그대로라 **기존에 발급된 세션 쿠키도 끊기지 않는다**. `e`가 없는 기존 토큰도 유효하다.
- 쿠키: `naejipcut_session`(90일, HttpOnly·Secure·SameSite=Lax), `naejipcut_oauth_state`(10분, Path=/api/auth, HttpOnly·Secure·SameSite=Lax)
- `functions/_lib/auth.js` 가 공용 모듈, `functions/api/auth/*`, `functions/api/me/sync.js` 는 얇은 라우트 핸들러다.

### 인증 이메일 기반 계정 통합 규칙

1. **인증된 이메일만** — Google `email_verified === true`, Kakao `is_email_valid === true && is_email_verified === true`. 아니면(미인증·누락) 인덱스에 쓰지 않고 기존처럼 `provider:id` 독립 계정으로 동작한다.
2. 정규화는 `email.trim().toLowerCase()` 뿐이고, SHA-256 해시만 저장한다(원문 이메일은 KV·토큰·응답·로그에 남기지 않음). 세션 토큰에도 해시만 담는다.
3. 로그인 콜백에서 인증된 이메일 해시가 있으면 `linkVerifiedAccount()`가:
   - `auth:email:<hash>` 인덱스가 없으면 이 계정을 canonical로 등록하고 인덱스를 만든다.
   - 인덱스가 이미 다른 계정을 가리키면 새 계정을 그 canonical에 연결한다(`auth:link:<provider>:<hashId>` 별칭 생성, 인덱스 `linkedProviders`·`accounts` 갱신).
   - **데이터 손실 0**: 두 계정 레코드를 합칠 때 관심 단지·임장 기록은 합집합, 비어 있는 필드(`condition`·`savedSnapshot`·`customNickname`·`nickname`)는 상대 값으로 채운다. 충돌하는 단일 값은 더 풍부한(우선순위가 높은) 레코드 값을 쓴다.
   - **풍부한 계정 우선**: 기록이 더 풍부한 쪽(닉네임·커스텀 닉네임·조건·스냅샷·관심 단지 수·임장 수 가중 합)을 canonical로 유지한다. 동률이면 기존 canonical 유지. canonical이 바뀌면 별칭을 모두 새 canonical로 다시 쓰고 옛 레코드를 합친 뒤 삭제한다.
   - 구 canonical·옛 제공자 레코드는 합친 뒤 삭제하고, 옛 제공자 세션 쿠키는 `auth:link:*` 별칭으로 계속 canonical을 본다.
4. **기존 유저 마이그레이션**: `auth:email:*` 인덱스가 아직 없어도, 다음에 인증된 이메일로 로그인할 때 그 계정 레코드에 `emailHash`·`emailVerified`를 스탬프하고 인덱스를 만든다. 예전 형식으로 레코드에 `email` + `emailVerified: true`가 있으면 해시로 바꿔 인덱스에 등록하고 원문 `email` 필드는 지운다.
5. **회원 탈퇴**는 canonical 레코드 + 연결된 모든 제공자 레코드·별칭 + 이메일 인덱스를 함께 지운다.
6. KV 오류가 나도 로그인 자체는 기존처럼 `provider:id` 세션으로 계속 진행한다(통합은 다음 로그인에 재시도).

## 화면

- 로그인 진입 UI는 `/api/auth/providers` 가 `configured:true` 일 때만 보인다(미설정 시 HTML은 `hidden` 그대로 → 라이브 영향 0).
- 첫 화면(`#v2aHome`)은 상단 헤더 우측(돋보기 옆)의 작은 **계정** 아이콘 버튼(`#v2aAuthTop`)으로 로그인·백업을 연다 — 헤더 44px 높이를 늘리지 않고, 비로그인은 사람 아이콘 + `계정` 라벨, 로그인 상태는 카카오 노란 점(`#FEE500`)·구글 파랑 점(`#4285F4`) 배지가 붙는다. 누르면 같은 `#v2aAuthModal` 바텀시트가 열린다.
- 로그인 상태에서 닉네임(직접 설정값 또는 제공자 닉네임)이 있으면 상단 알약 라벨이 `계정` 대신 닉네임으로 바뀌고(390px 이하에서는 `max-width` + ellipsis로 배지와 겹치지 않게), 저장 후 재방문 홈의 히어로 아이브로우는 `내 조건 기준 · 12/27 08:30 갱신` → `{닉네임}님 기준 · 12/27 08:30 갱신` 으로 표시된다. 연결됨 패널의 `닉네임 (최대 7자)` 입력칸 + `저장` 버튼으로 직접 정할 수 있고, 빈 값으로 저장하면 기본값으로 되돌아간다. 닉네임은 항상 `textContent`/`value`로만 그린다(XSS 방지).
- 로그인 안내 문구: `같은 이메일이면 카카오·구글을 하나로 연결해요 · 이메일 원문은 저장하지 않고 조건·관심 단지만 백업` (계정 통합 반영).
- 그 밖에는 **내 정보 입력(input) 화면 하단**의 로그인 카드와 **오늘의 변동(changes) · 관심 단지(watch) 화면 상단 얇은 바**의 `다른 기기에서도 이어보기 · 백업` 버튼이 있다.
- 개인정보처리방침: `/privacy.html` (`build_site.py` 의 `build_privacy_html()` 이 매일 빌드에서 `dist/privacy.html` 로 생성).
