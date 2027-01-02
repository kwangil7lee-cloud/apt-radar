# 정식 도메인 `naejipcut.kr` 이전 체크리스트

2027-01-02 호스팅케이알에서 `naejipcut.kr` 결제를 마쳤고, 같은 날 실서비스에서 아래를 확인했다.
옛 주소는 `https://apt-radar-5gh.pages.dev`(Cloudflare Pages 프로젝트 `apt-radar`의 기본 주소),
2주 검증은 2027-01-03까지다.

이 문서는 ① DNS·Cloudflare 연결, ② 로그인(OAuth) 허용, ③ 검색엔진 소유확인·등록,
④ 이사 안내 팝업 ON, ⑤ 옛 주소 301, ⑥ 남은 코드 전환 순서로 정리했다.

---

## 현재 상태 (2027-01-02)

| 단계 | 상태 | 메모 |
| --- | --- | --- |
| 1. Cloudflare 도메인 추가 · 호스팅케이알 네임서버 변경 | ✅ 완료 (2027-01-02) | `naejipcut.kr` Cloudflare 연결됨 |
| 2. Pages Custom domains (`naejipcut.kr`, `www.naejipcut.kr`) | ✅ 연결 완료 (2027-01-02) | 둘 다 HTTP/2 **200 OK**. `www`는 아직 301이 아니라 직접 서빙 중 → 2-1 |
| 3. 로그인(OAuth): Google Cloud Console | ✅ 완료 (2027-01-02) | 승인된 JavaScript 원본 `https://naejipcut.kr` + 리디렉션 URI `https://naejipcut.kr/api/auth/google/callback` 추가, 새 주소 로그인 정상 |
| 3. 로그인(OAuth): 카카오 디벨로퍼스 | ✅ 완료 (2027-01-02) | Redirect URI `https://naejipcut.kr/api/auth/kakao/callback` 추가 + 개인 개발자 비즈 앱 전환 + 카카오계정(이메일) 선택 동의 반영, 새 주소 로그인 정상 |
| 3. Cloudflare 환경 변수 `AUTH_ALLOWED_ORIGINS` | ✅ 동작 확인 (2027-01-02) | 새 주소 로그인이 정상 동작하므로 `https://naejipcut.kr`가 허용 목록에 반영돼 있다. 이후 배포·환경 변수 정리 때 이 값이 빠지지 않게 확인 |
| 4. 기본 도메인 전환 (`SITE_ORIGIN` → `https://naejipcut.kr`) | ✅ 이 PR (2027-01-02) | canonical·`og:url`·`og:image`·sitemap·robots·privacy·랜딩·상세 15,000·compare·공유 URL·카드 푸터가 모두 새 주소. 머지·배포부터 라이브 sitemap이 새 주소로 나온다 |
| 5. 검색엔진: Google Search Console 도메인 속성 소유확인 | ✅ 완료 (2027-01-02) | `naejipcut.kr` 도메인 속성 인증 완료. 라이브 sitemap이 옛 주소라 Sitemaps 제출은 보류 상태 → 배포 후 제출 |
| 5. 검색엔진: 네이버 서치어드바이저 소유확인 메타태그 | ✅ 이 PR 반영 | `<meta name="naver-site-verification" content="b34ae56d2e15fbbc9c80da5f226b9d79a1f1480f" />`를 `index.html` `<head>`에 추가. 기존 확인 파일 `naver88d08aa267b4ce5fe3521adc264171ae.html`은 그대로 유지 |
| 6. 이사 안내 팝업 (`MIGRATION_ENABLED = True`) | ⏳ 머지 대기 | 코드·검증 이 PR에 있음. **사용자 최종 확인 후 머지**(머지되는 다음 배포부터 팝업 ON). 2주 검증 종료(2027-01-03) 뒤가 자연스럽다 |
| 2-1. `www.naejipcut.kr` → `https://naejipcut.kr` 301 | ⏳ 남음 | 현재 `www`도 200으로 직접 열린다(팝업은 www에서 뜨지 않게 코드에 막아 둠) |
| 5. GSC Sitemap 제출 · 주소 변경 · 네이버 사이트 등록 | ⏳ 이 PR 배포 직후 | 6번 절 |
| 7. 옛 주소 → 새 주소 301 (Bulk Redirects) | ⏳ 팝업 기간(1~2주) 뒤 | 7번 절 |
| 8. OAuth·푸시·스크립트의 남은 옛 주소 상수 | ⏳ 후속 PR | 8번 절 |

---

## 0. 이번 PR에서 해 둔 것

- **기본 도메인 전환**: `build_site.py` 상단 `SITE_ORIGIN = "https://naejipcut.kr"` 하나로 canonical·`og:url`·`og:image`·
  sitemap·robots·privacy.html·상세 15,000페이지·`/list/*` 랜딩 29개·`/compare/*` 132개·compare OG·공유 URL
  (`FLEX_SHARE_URL`·`FLEX_COMPARE_URL_BASE`·`V2A_VERDICT_SHARE_URL`·`V2A_RANK_BASE`·조건/내집 순위 링크)·
  성적표·리서치 카드 푸터(`FLEX_CARD_FOOTER`·`fc-foot`·canvas 문구·`l2Right`)·기본 base URL을 한 번에 바꿨다.
  (`SITE_ORIGIN_HOST`·`SITE_BASE_URL`은 이 상수에서 파생, 템플릿은 `__SITE_ORIGIN__`/`__SITE_ORIGIN_HOST__` 플레이스홀더를 빌드 때 치환)
- **이사 안내 팝업**: `index.html`의 `#migModal`(기본 `hidden`) + `app.js`의 `MIGRATION_*`/`v2aMig*` 블록 + CSS.
- **스위치**: `build_site.py`의 `MIGRATION_ENABLED`(이 PR 기본값 `True`). `False`면 호스트가 맞아도 팝업이 뜨지 않는다.
- **노출 조건(코드에 고정)**:
  - 옛 운영 호스트 `apt-radar-5gh.pages.dev`(`MIGRATION_FROM_HOST`)에서만, 그리고 **하루 한 번**.
  - `naejipcut.kr`·`www.naejipcut.kr`에서는 **절대** 뜨지 않는다(`?preview_migration=1`으로도 안 뜬다).
  - `localhost`·`127.0.0.1`·Cloudflare 브랜치 프리뷰(`<hash>.apt-radar-5gh.pages.dev`)는 `?preview_migration=1`이 있을 때만 뜬다(테스트용).
  - "오늘 하루 닫기" → `localStorage["naejipcut_migration_dismissed"] = "YYYY-MM-DD"`(KST, `MIGRATION_DISMISS_KEY`). 다시 보려면 이 키를 지우고 새로고침.
- **팝업 문구·버튼(확정)**: 제목 `내집컷이 정식 주소로 이사했어요`, 본문
  `이제 naejipcut.kr에서 더 빠르게 만나보세요. 로그인한 계정의 저장 조건과 관심 단지는 새 주소에서 같은 계정으로 로그인하면 그대로 복구됩니다.`,
  주 버튼 `naejipcut.kr로 이동`(현재 경로·쿼리·해시 유지, `preview_migration`만 제거), 보조 `오늘 하루 닫기`,
  비로그인 사용자에게만 `먼저 로그인해서 조건 저장하기` 한 줄(누르면 팝업 닫고 로그인 바텀시트 `v2aAuthOpen()`).
- **네이버 소유확인 메타태그**: `<meta name="naver-site-verification" content="b34ae56d2e15fbbc9c80da5f226b9d79a1f1480f" />`
  (`build_site.py` `NAVER_SITE_VERIFICATION` → `index.html` `<head>`). 기존 파일 확인(`dist/naver88d08aa267b4ce5fe3521adc264171ae.html`)도 그대로 생성된다.
- 검증: `tests/test_domain_migration.py` (정적 + quickjs 런타임 + Playwright 390×844).

---

## 1. Cloudflare에 도메인 추가 · 네임서버 변경 (호스팅케이알) — ✅ 완료 (2027-01-02)

- [x] Cloudflare 대시보드 → **Add a domain** → `naejipcut.kr` → Free 플랜.
- [x] Cloudflare가 배정한 **네임서버 2개**로 호스팅케이알 → 도메인 관리 → `naejipcut.kr` → **네임서버 변경**.
- [x] 전파 확인: `dig +short NS naejipcut.kr`

## 2. Cloudflare Pages Custom domains — ✅ 연결 완료 (2027-01-02)

- [x] Cloudflare → Workers & Pages → 프로젝트 `apt-radar` → **Custom domains** → `naejipcut.kr`.
  - Cloudflare DNS(naejipcut.kr 존)에 apex 레코드(CNAME flattening) 자동 생성, Universal SSL 발급.
- [x] `www.naejipcut.kr`도 붙어 **200 OK**로 열린다.
- [x] 확인:

      curl -sI https://naejipcut.kr/ | head -5        # HTTP/2 200, server: cloudflare
      curl -sI https://www.naejipcut.kr/ | head -5    # HTTP/2 200 (아직 301 아님)
      curl -s  https://naejipcut.kr/api/auth/providers # {"configured":true,...} (Functions 동작)

### 2-1. `www.naejipcut.kr` → `https://naejipcut.kr` 301 — ⏳ 남음

지금은 `www`도 200으로 같은 사이트를 직접 서빙한다. 팝업은 `www`에서 뜨지 않게 코드에 막혀 있지만,
canonical·`og:url`은 이제 apex(`https://naejipcut.kr`)를 가리키므로 검색엔진 중복을 막고
**로그인 세션 쿠키(host-only)가 www와 apex로 갈리지 않도록** 아래 중 하나를 건다.

- **권장(A안)**: 도메인 `naejipcut.kr` 존 → Rules → Redirect Rules → 템플릿 "Redirect from WWW to root"(301).
  대상 `https://naejipcut.kr`, **Preserve query string ON**. (`www`가 이미 Custom domains에 붙어 있으니 규칙만 걸면 된다.)
- B안(공식 Pages 문서 방식): Account → Bulk Redirects에 소스 `www.naejipcut.kr` → 대상 `https://naejipcut.kr`, 301,
  Preserve query string · Subpath matching · Preserve path suffix ON, Include subdomains OFF. (`www` DNS는 proxied 유지)
- 확인: `curl -sI https://www.naejipcut.kr/ | head -5` → `HTTP/2 301`, `location: https://naejipcut.kr/`

## 3. 로그인(OAuth) 허용 — ✅ 완료·검증 (2027-01-02)

`functions/_lib/auth.js`는 요청 오리진이 허용 목록(기본: `https://apt-radar-5gh.pages.dev` + `*.apt-radar-5gh.pages.dev` 프리뷰)에
없으면 OAuth `redirect_uri`와 로그인 후 복귀 주소를 `PRIMARY_ORIGIN`(옛 주소)으로 고정한다.
새 주소에서 시작한 로그인이 옛 주소 콜백으로 떨어지지 않도록 아래를 반영했고, 새 주소 로그인이 정상 동작하는 것을 확인했다.

- [x] Cloudflare → 프로젝트 `apt-radar` → 설정 → 환경 변수: `AUTH_ALLOWED_ORIGINS`에 `https://naejipcut.kr` 허용.
  - 이후 배포·환경 변수 정리 때 이 값이 빠지지 않게 확인한다. (기존 값이 있으면 쉼표로 이어 붙인 형태 — 예 `http://localhost:8788,https://naejipcut.kr`)
- [x] 카카오 디벨로퍼스 → 내 애플리케이션 → 카카오 로그인 → **Redirect URI**: `https://naejipcut.kr/api/auth/kakao/callback` 추가
  (기존 옛 주소 항목 유지).
  - 함께 반영: 개인 개발자 **비즈 앱 전환**, **카카오계정(이메일) 선택 동의** — `account_email` 동의항목과 이메일 계정 통합(`email_verified`)에 필요.
- [x] Google Cloud Console → APIs & Services → Credentials → OAuth 2.0 클라이언트(웹):
  **승인된 리디렉션 URI** `https://naejipcut.kr/api/auth/google/callback` 추가,
  **승인된 JavaScript 원본** `https://naejipcut.kr` 추가 (기존 옛 주소 항목 유지).
- [x] 동작 확인(2027-01-02): 새 주소에서 카카오·구글 로그인 정상 → `/api/auth/me` `{"loggedIn":true,...}` → 조건·관심 단지·임장 기록 복구.

참고(팝업 문구와 같은 동작):
- 세션 쿠키 `naejipcut_session`은 `Domain` 없는 host-only 쿠키라 옛 주소의 로그인은 새 주소로 자동 이어지지 않는다.
  새 주소에서 **같은 카카오/구글 계정으로 한 번 더 로그인**하면 KV `user:{provider}:{hash}`의 저장 조건·관심 단지·임장 기록이 그대로 내려온다.
- `www`로 로그인을 시작하면 세션이 `www`에만 남는다 → 2-1의 `www → apex` 301을 걸어 두는 것이 좋다.

## 4. 기본 도메인 전환 (`SITE_ORIGIN`) — ✅ 이 PR (2027-01-02)

- [x] `build_site.py` `SITE_ORIGIN = "https://naejipcut.kr"` 로 전환 → `dist/` 재생성.
  - canonical·`og:url`·`og:image`, `privacy.html`, 상세 15,000페이지, `/list/*` 29개, `/compare/*` 132개, compare OG,
    `sitemap.xml`(15,030 URL), `robots.txt`, 공유 URL·카드 푸터가 모두 새 주소.
  - 옛 호스트는 이 PR에서 301 하지 않는다(팝업 기간 동안 계속 열림). 옛 호스트 페이지도 canonical 은 새 주소를 가리킨다.
- [ ] 머지·배포 후 확인:

      curl -s https://naejipcut.kr/robots.txt                      # Sitemap: https://naejipcut.kr/sitemap.xml
      curl -s https://naejipcut.kr/ | grep -o '<link rel="canonical"[^>]*>'
      curl -s https://naejipcut.kr/sitemap.xml | head -3          # <loc>https://naejipcut.kr/...
      curl -s https://apt-radar-5gh.pages.dev/robots.txt          # 같은 배포가 옛 호스트에도 새 Sitemap 주소를 낸다

## 5. 검색엔진 소유확인·등록

- [x] **Google Search Console**: `naejipcut.kr` 도메인 속성 소유권 인증 완료(2027-01-02).
  - 라이브 `sitemap.xml`이 옛 주소(`https://apt-radar-5gh.pages.dev/...`)라 Sitemaps 제출이 보류돼 있었다 → 4번 배포 후 제출한다.
- [x] **네이버 서치어드바이저 소유확인 메타태그** 반영(이 PR): `<meta name="naver-site-verification" content="b34ae56d2e15fbbc9c80da5f226b9d79a1f1480f" />`
  - 기존 확인 파일 `dist/naver88d08aa267b4ce5fe3521adc264171ae.html`(`naver-site-verification: naver88d08aa267b4ce5fe3521adc264171ae.html`)은 지우지 않고 그대로 둔다.
  - Google 소유확인 파일 `dist/google894f2b1e5c838284.html`도 빌드가 그대로 생성한다.
- [ ] 머지·배포 직후 (4번 확인 뒤):
  - GSC → Sitemaps → `https://naejipcut.kr/sitemap.xml` 제출(라이브 sitemap이 새 주소로 바뀐 뒤).
  - GSC 옛 속성(`apt-radar-5gh.pages.dev`)에서 **주소 변경(Change of address)** 신고(두 속성 모두 소유확인 상태여야 함).
  - 네이버 서치어드바이저: `naejipcut.kr` 사이트 소유확인(HEAD의 메타태그 또는 HTML 파일) → `sitemap.xml` 제출.
- 링크 미리보기(카카오·스레드 OG)는 canonical/og:url 전환 뒤 캐시가 갱신되며 반영된다.

## 6. 이사 안내 팝업 ON — ⏳ 머지 대기 (사용자 최종 확인 후)

- [x] 팝업 코드·검증 준비(이 PR): `MIGRATION_ENABLED = True`.
- [ ] **사용자 최종 확인 후 머지** → 머지되는 다음 자동 배포부터 옛 주소 방문자에게 하루 한 번 팝업이 뜬다.
  - 2주 검증 종료(2027-01-03) 뒤 머지가 자연스럽다. 끄고 싶으면 `MIGRATION_ENABLED = False` 한 줄.
- [ ] 머지·배포 후 팝업 검증:
  - 운영: `https://apt-radar-5gh.pages.dev/` 첫 방문 → 팝업 1회. 같은 날 새로고침 → 안 뜸. `localStorage["naejipcut_migration_dismissed"]` 삭제 후 → 다시 뜸.
  - 운영 호스트에서 쿼리·경로 유지 확인: `https://apt-radar-5gh.pages.dev/?utm_source=threads` → 버튼 링크가 `https://naejipcut.kr/?utm_source=threads`(앱이 주소를 정리한 뒤의 현재 쿼리 유지).
  - 미리보기: `https://<branch>.apt-radar-5gh.pages.dev/?preview_migration=1` → 뜸 / 쿼리 없이 → 안 뜸.
  - 새 주소: `https://naejipcut.kr/`, `https://www.naejipcut.kr/`, `https://naejipcut.kr/?preview_migration=1` → **안 뜸**.
- [ ] 노출 기간은 **1~2주**를 권장(예: 머지일 ~ +14일). 끝나면 7번(301)을 켜고 팝업 스위치를 끈다.

## 7. 옛 주소 → 새 주소 301 (팝업 기간이 끝난 뒤) — ⏳ 남음

Cloudflare **Bulk Redirects**(계정 단위)로 건다. `apt-radar-5gh.pages.dev`는 사용자 존이 아니라 존 Redirect Rules가 닿지 않고,
Pages `_redirects` 파일은 경로만 다루며(도메인 단위 리다이렉트 미지원) Functions 경로에는 적용되지 않는다.

- [ ] Account → Bulk Redirects → 새 목록:

  | 항목 | 값 |
  | --- | --- |
  | Source URL | `apt-radar-5gh.pages.dev` |
  | Target URL | `https://naejipcut.kr` |
  | Status | `301` |
  | Parameters | Preserve query string ON · Subpath matching ON · Preserve path suffix ON · **Include subdomains OFF** |

- [ ] 이 목록을 쓰는 Bulk Redirect Rule 활성화. **Include subdomains는 끈다**(`<hash>.apt-radar-5gh.pages.dev` 브랜치 프리뷰와 개발용 `?preview_migration=1` 확인이 계속 되게).
- [ ] 같은 시점에 `MIGRATION_ENABLED = False` 커밋(팝업 OFF) — 301이 걸리면 옛 주소에 팝업을 띄울 화면 자체가 없다.
- [ ] 확인(딥링크·쿼리 포함으로):
  - `curl -sI "https://apt-radar-5gh.pages.dev/?utm_source=threads" | grep -iE "^(HTTP|location)"` → `301` + `location: https://naejipcut.kr/?utm_source=threads`
  - `curl -sI https://abc123.apt-radar-5gh.pages.dev/ | head -1` → 프리뷰는 그대로 200
  - `curl -sI https://naejipcut.kr/ | head -1` → 200
- 주의: Bulk Redirects는 Pages 프로젝트 앞에서 실행되므로 옛 주소의 `/api/*`(OAuth 콜백 포함)도 함께 301 된다.
  옛 주소로 로그인을 시작하는 사용자가 없어진 뒤에 켠다.

## 8. 남은 코드 전환 (후속 PR) — ⏳ 남음

아래는 빌드 산출물(canonical·sitemap·공유 URL)과 무관한 런타임·서버·스크립트 쪽이라 이 PR에서는 옛 주소를 그대로 둔다.

- `functions/_lib/auth.js`: `PRIMARY_ORIGIN`(운영 오리진) · `PREVIEW_ORIGIN_RE`. 새 주소로 옮긴 뒤에는 옛 주소를 `AUTH_ALLOWED_ORIGINS` 또는 허용 목록으로만 남긴다.
- `functions/api/push/send.js`: `SITE_ORIGIN`(웹 푸시 클릭 기본 주소).
- `scripts/send_daily_push.py`: `DEFAULT_SITE_URL` / `radar_daily_alert.py`: `SITE_URL` (텔레그램·푸시 문구의 링크).
- `scripts/fetch_applyhome.py`·`scripts/fetch_news.py`: `USER_AGENT` 안의 안내 URL(문자열, 동작 영향 없음).
- `scripts/generate_vapid_keys.py` 주석, `docs/*.md` 예시 명령(`docs/auth-login.md` Redirect URI 예시 포함), `HANDOFF.md`.
- Cloudflare 환경 변수 `VAPID_SUBJECT`가 `https://apt-radar-5gh.pages.dev`로 되어 있으면 새 주소나 `mailto:`로 바꾼다.
- 테스트의 남은 옛 주소 리터럴: 함수 API 오리진 목(`/api/event` origin, OAuth 테스트), PWA 인앱 테스트의 location href 등 —
  기능 오리진이 아니라 테스트 입력값인 것만 남는다.
- `MIGRATION_*` 상수와 `#migModal`·`DOMAIN_MIGRATION_*`·`v2aMig*` 코드는 301 전환이 안정된 뒤 정리 PR에서 삭제한다.

## 9. 롤백

- 팝업만 끄기: `MIGRATION_ENABLED = False` 커밋 → 배포(또는 급하면 해당 커밋 revert).
- 배포 롤백: Cloudflare → Pages 프로젝트 `apt-radar` → Deployments → 이전 배포 Rollback.
- 도메인 되돌리기: 옛 주소 `apt-radar-5gh.pages.dev`는 그대로 살아 있으므로, `SITE_ORIGIN`을 되돌리거나 DNS 연결만 끊어도 서비스 공백은 없다.
- Bulk Redirects(301)를 켠 뒤 문제가 생기면 해당 규칙을 OFF(Enable 토글) — 옛 주소가 다시 200으로 열린다.

---

### 부록: 빠른 점검 명령

    dig +short NS naejipcut.kr
    curl -sI https://naejipcut.kr/ | head -5
    curl -sI https://www.naejipcut.kr/ | head -5
    curl -s  https://naejipcut.kr/api/auth/providers
    curl -s  https://naejipcut.kr/robots.txt
    curl -s  https://naejipcut.kr/ | grep -o '<link rel="canonical"[^>]*>'
    curl -s  https://naejipcut.kr/ | grep -o '<meta name="naver-site-verification"[^>]*>'
    curl -s  https://naejipcut.kr/sitemap.xml | head -3
    curl -sI "https://apt-radar-5gh.pages.dev/?utm_source=threads" | grep -iE "^(HTTP|location)"
