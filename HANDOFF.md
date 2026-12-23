# HANDOFF.md — 내집컷 (apt-radar)

> 에이전트 간 인수인계·맥락 공유용 문서입니다.
> 작업을 시작하기 전에 이 파일을 먼저 읽고, 작업을 마치면 최신 상태로 갱신해 주세요.
> 최종 갱신: 2026-12-23 (까칠이)

## 1. 에이전트 작업 규칙

- **모든 수정은 PR 단위**로 올립니다. (`main` 직접 커밋은 자동화 봇의 데이터 커밋만 예외)
- **동일 파일 동시 수정 방지**: 착수 시 이 파일의 '현재 상태'와 열린 PR 목록을 확인하고, 겹치는 파일이 있으면 먼저 조율합니다.
- **작업 완료·머지 전후로 이 파일 갱신**: 아래 '현재 상태'와 '최근 작업 로그'를 최신 내용으로 고칩니다.
- **UI·문구·SEO 변경은 `build_site.py`에 넣습니다.** `dist/`는 빌드 산출물이라 다음 `auto_update.yml` 실행에서 덮어씌워집니다.
- **배포 파일 수 주의**: Cloudflare Pages 파일 수 20,000개 제한 때문에 SEO 상세 페이지는 상위 15,000개만 생성합니다(`SEO_PAGE_LIMIT`). `dist/`에 파일을 늘리는 변경은 금방 한도에 닿습니다.
- **테스트**: 저장소 루트에서 `python3 -m unittest discover -s tests -v`

## 2. 현재 상태 (2026-12-21 기준)

- **현재 단계: 2주 검증 기간 (2026-12-20 ~ 2027-01-02)**
  - 집중: **유입 및 조건 입력 시작률 개선**
  - 보류: **신규 대형 기능 개발** (2주 검증 판정 전까지)
- 서비스명: **내집컷** (구 apt-radar) · https://apt-radar-5gh.pages.dev
- **2주 검증 지표**: `docs/analytics-events.md` — 익명 이벤트 21개(`visit`, `input_start`, `input_complete`, `preset_click`, `flex_save`, `flex_share`, `flex_copy`, `imjang_save`, `imjang_compare_open`, `imjang_judge_copy` 등)를 Cloudflare Pages Functions `/api/event` + KV `RADAR_EVENTS`에 집계합니다. 현금·연소득은 구간만 저장하고, 본인 브라우저는 `?radar_self=1`로 집계에서 뺍니다.
- **임장 준비팩 Stage 2 — 저장·비교·판단**(2026-12-23, 이번 PR): 같은 `naejipcut_imjang_v1`에 단지별 `saved`/`savedAt`·`memo`(한 줄 메모)·표시용 메타 스냅샷(`name`·`region`·`area`·`kbSale`·`needCash`·`monthly`·`jeonseRate`·`gapScore`·`url`·`updatedAt`)을 저장해 로그인·서버 없이 비교표를 즉시 그립니다. ① 상세 임장 시트·메인 `07. 임장 준비팩` 카드에 `임장 대상으로 담기` ↔ `임장 목록에 담김 ✓` 토글. ② 시트에 `③ 비교·판단 (N)` 탭(저장 또는 현장 체크 1개 이상 단지 자동 포함) — 규칙 기반 `judgeImjang()`이 체크 점수(좋음 2·보통 1·나쁨 0), 필수 3개(`05 곰팡이·결로`, `06 누수 흔적`, `09 저녁 주차`) 중 `나쁨` 오버라이드, 저장 조건 현금 대비 `여유/맞춤/부족`을 판정해 `우선 검토 후보`/`재확인·협상 필요`/`보류 권장`/`임장 입력 중 (X/10)`으로 분류(투자·매수 자문 아님 고지, `매수 추천` 표현 금지). ③ 단지별 옆 비교표(판정 배지·필수 주의·현장 점수·체크·추정 실부담·월 원리금·전세가율·필수 3개 칩·현금 맞춤·메모·목록에서 빼기) + `비교 요약 복사`(카톡 공유용, `복사됨!`). ④ 메인 앱에는 저장·체크 단지가 1곳 이상일 때만 `임장 비교·판단` 진입 바(`#imjangQuickBar`, 첫 방문 퍼널 무변경)와 비교 시트. ⑤ 이벤트 `imjang_save`(`action`·`from`)·`imjang_compare_open`(`count`)·`imjang_judge_copy`(`count`) — 메모·금액·단지명 미전송. `dist/imjang.js`(899줄 추가)·`dist/imjang.css`·`dist/index.html`·`dist/app.js`·상세 15,000페이지 메타(`saleMan`·`liveMan`·`monthlyMan`·`jRatio`) 재빌드, `tests/test_imjang_stage2.py` 24개 + 기존 이벤트 수 테스트 21개로 갱신. 미리보기 `downloads/naejipcut-imjang-stage2-save.png` · `downloads/naejipcut-imjang-stage2-compare.png`.
- **임장 준비팩 Stage 1 MVP**(2026-12-23, 이번 PR): ① 상세 15,000개 페이지(`/apt/{cid}.html`) 하단 고정 CTA `이 집, 임장 준비하기` → 인페이지 바텀시트(로그인·외부 API·서버 업로드 없음). `build_imjang_payload`가 기존 데이터로 단지명·지역·전용면적·세대수·연식·KB 매매/전세·최근 실거래(차이)·추정 실부담·취득세·중개보수·월 원리금(4.0%·30년)·전세가율(80%↑ 역전세 주의)·급매 점수를 자동 채우고, 규칙으로 `이 집에서 꼭 확인할 것 3개`를 계산한다(전세가율 80%↑→전세 시세 직접 확인, 연식 15년↑→누수·배관·창호, 실거래 없음/180일↑→거래 공백 이유, 토허제→실거주 의무·자금조달계획 등). ② `② 현장 체크 10개` 탭 — 10항목 `좋음/보통/나쁨` 한 손 탭, 진행률 `N/10 체크`, `localStorage` 키 `naejipcut_imjang_v1`에 단지별 저장(`이 기기 브라우저에만 저장돼요`), 05 곰팡이·결로 · 06 누수 흔적 · 09 저녁 주차에만 `필수` 배지/강조 행, 사진 찍을 자리 5곳, `추가 확인·협상 신호`(비예측). ③ 중개사에게 보낼 문자 템플릿(단지명·면적·KB/최근 실거래가 + 고정 질문 7개) + `문자 복사` → `복사됨!` 피드백. ④ 메인 앱 바텀시트에 가벼운 링크 `#shImjangLink`(`/apt/{cid}.html#imjang` → 해시로 시트 자동 열기). ⑤ 이벤트 `imjang_open`(`from`: cta/hash)·`imjang_check`(단지별 1회)·`imjang_copy_msg` — 금액·입력값 미전송. 자산은 공용 `/imjang.css`·`/imjang.js`(내용 해시 `?v=`)로 15,000페이지에 링크. `tests/test_imjang_mvp.py` 24개(페이로드·3개 자동 체크·SMS·`필수` 3배지·quickjs Core·이벤트 API·Playwright DOM 전체 흐름·15,000페이지 전수). 미리보기 `downloads/naejipcut-imjang-mvp-cta.png` · `downloads/naejipcut-imjang-mvp-prep.png` · `downloads/naejipcut-imjang-mvp-check.png` · 참고: `tests/test_rt_type_clusters.py` 3건은 `main`에서도 실패하는 기존 데이터 드리프트(변경 전 242개 중 3실패 → 변경 후 266개 중 동일 3실패)
- **1억·생애최초 프리셋 + share·tax 랜딩 퍼널 보강**(2026-12-22, PR #32): ① 대표 조건 프리셋을 4종 2×2 그리드로 확장 — 첫 칸 `생애최초 · 무주택` 현금 1억·연봉 5천(`cash1_inc5_first`, `cash=10000`, `inc=5000`, `first=1` → 무주택 기준 `curHouses=1`), 이어서 2억·6천 / 3억·8천 / 5억·1억. 클릭 시 `input_start` → `preset_click(preset: cash1_inc5_first)` → `collapseFilterPanel` 래퍼의 `input_complete`·`result_view`가 기존 규칙대로 기록되고, 펼쳐진 패널이 접힌 뒤(380ms) 결과 등급 카드로 착지한다(`scroll-margin-top:56px`). ② **share·tax 유입**: 조건 쿼리(`cash`·`inc`·`mode`/`reg` 등)로 들어오면 `localStorage`보다 URL 값을 우선(`cash=0` 포함)하고 패널을 애니메이션 없이 접은 채 `data-lite.js` 로딩 후 첫 렌더에서 결과 목록·등급 성적표를 자동으로 펼치고 한 번만 스크롤(`#listSection`)·포커스(`#flexCard`)한다. `cash`·`inc` 없는 `compare_link`·`max_card`·단순 `share`·`tax` 유입에는 `#landingGuide`(`내 조건 10초 비교하기` + `내 현금·연봉 넣기` CTA)를 첫 화면 프리셋 위에 띄우고 패널을 접어 등급 카드가 첫 화면 하단부터 보이게 한다(스크롤 이탈 없이 `#landingGuide`로 포커스). **자동 랜딩 표시는 `input_start`/`input_complete`/`result_view`로 집계하지 않는다** — 실제 프리셋 탭·패널 조작 때만 기록. ③ `tests/test_landing_funnel.py` 19개 + `tests/test_quick_preset.py` 확장. 미리보기 `downloads/naejipcut-preset-4grid-mobile.png` · `downloads/naejipcut-tax-share-landing-mobile.png` · `naejipcut-compare-landing-mobile.png` · `naejipcut-share-maxcard-landing-mobile.png` · `naejipcut-preset-cash1-result-mobile.png` · `naejipcut-preset-4grid-desktop.png`
- **유입·이탈 3종 최적화**(2026-12-22, PR #31): ① **예산×지역 SEO 랜딩 29개**(`/list/{slug}`, 예 `seoul-3eok`, `gyeonggi-3eok`, `seoul-3eok-first`). 메인 앱과 같은 LTV·취득세·중개보수 공식(무주택 1주택·300세대+·연소득 제한 없음)으로 매칭 단지 수를 계산하고 대표 TOP 20 단지 상세 링크·기준 안내·`내 정확한 등급·성적표 계산하기` CTA(`utm_source=seo_list&utm_campaign=budget_region_landing`)·교차 링크를 자동 생성, `sitemap.xml` 15,030 URL 반영, 메인 하단 푸터에 대표 8개 링크 추가. ② **`data-lite.js`**(3,124,348 bytes, 열+사전 인코딩)를 먼저 로드해 등급표·건수·목록 카드를 바로 그리고, `data.js`(11,673,855 bytes, 100% 호환 유지)는 경량 렌더 뒤 비동기로 받아 교체(`expandLiteRows`/`onLiteRowsLoaded`, `fullDataLazy` + `loadFullDataScript()` 폴백, `?v=` 해시·`sw.js` 규칙 유지). ③ 상세 15,000개에 **`같은 예산 주변 TOP 3`**(같은 구 우선·±20% 근접·자신 제외) 내부 링크 45,000건 + **compare_link 정적 공유 미리보기**: `/compare/{reg}-{mode}[-{grade}]` 132개 페이지(고유 `og:title`·`og:description`·`og:image`)와 등급별 정적 OG 카드 6장(`/og/compare-{s|a|b|c|d|default}.png`) + `/og/list-cover.png`(Cloudflare Pages 정적 호스팅에서 쿼리로 OG를 못 바꾸므로 정적 페이지→브라우저 `location.replace`로 `/` 이동). `brand_logo.png` 3,985,644→318,410 bytes(1200×610 최적화 PNG) + `brand_logo.webp` 28,288 bytes 추가. `inc=0`·`first=0/1` CTA로 저장 조건에 따른 숫자 불일치 방지, 메인 `matchRegion`에 `GYEONGGI`/`INCHEON` URL 필터 지원 추가. `tests/test_seo_perf_links.py` 23개(랜딩 수식 일치·data-lite↔data.js 등급표 결과 동일·주변 TOP 3·공유 OG). 미리보기 `downloads/naejipcut-seo-landing-seoul3.png` · `-desktop.png` · `downloads/naejipcut-detail-nearby-top3.png` · `downloads/naejipcut-compare-share-page.png` · `downloads/naejipcut-index-footer-links.png`.
- **인앱 브라우저 PWA 설치 안내 + 카톡 자동 외부 전환**(2026-12-22, PR #30): 카톡·스레드·인스타·네이버·페이스북·라인·다음 등 인앱 브라우저 UA를 `detectInAppBrowser()`로 감지해 앱 이름(`카카오톡`·`스레드`·`인스타그램`·`네이버` 등)을 표시한다. 인앱 배너(`#pwaInAppBox`)는 `지금 {앱} 안에서 열려 있어요` + `외부 브라우저(크롬·삼성 인터넷·사파리)로 열어야 앱으로 설치돼요.` 안내와 `크롬으로 열기`(안드로이드 `intent://{host+path+search}#Intent;scheme=https;package=com.android.chrome;end`) / `외부 브라우저로 열기`(카톡 `kakaotalk://web/openExternal?url={encodeURIComponent(location.href)}`) / `링크 복사` 버튼, `×` 닫기(`apt_pwa_install_dismissed_v1` 유지). **카카오톡만** 최초 진입 시 `sessionStorage`(`apt_pwa_kakao_auto_ext_v1`)로 1회 자동 전환을 시도하고(`?no_ext=1`이면 건너뜀), 실패·차단 시에도 배너가 남는다. 그 밖의 인앱은 자동 리다이렉트 없이 버튼 클릭으로만 연다(iOS는 Safari 자동 전환 불가라 `링크 복사` + `우측 하단/상단 메뉴(···) → Safari로 열기 → 공유 → 홈 화면에 추가`). 설치 모달에 `android-inapp` 모드와 액션 버튼(`#pwaGuideActions`)을 추가하고 일반 브라우저 안내에 삼성 인터넷 메뉴(≡) → 현재 페이지 추가 → 홈 화면 / 앱 설치 팁과 `크롬 · 삼성 인터넷 · 사파리` 문구를 보강. `tests/test_pwa_inapp.py` 31개(UA 감지, 카톡 1회 자동 전환·`encodeURIComponent` URL 유지·`no_ext` 스킵, 기타 인앱 자동 미실행, intent URL, iOS/Android 배너·모달, dismiss, 마크업·캐시버스팅). 미리보기 `downloads/naejipcut-inapp-install-banner.png` · `-kakaotalk.png` · `-ios.png` · `-guide.png` · `-ios-guide.png` · `naejipcut-install-normal-mobile.png` · `-guide.png`.
- **상세 SEO·등급 체크 CTA + 비교 공유**(2026-12-22, PR #28·#29): 15,000개 단지 상세 페이지(`/apt/{cid}.html`) `render_detail_html`의 title·description·OG에 단지명·지역·전용면적·필요 현금·실부담·대출·월 원리금·내집컷을 반영하고, 상단(매매가 카드 바로 아래)에 골드/다크글래스 CTA `내 현금·연봉으로 이 집 등급 체크 (10초)` 추가. 링크는 `/?mode=LIVE&reg={지역}&cash={이 단지 필요 실부담}&goal=MAX&hh300={0|1}&utm_source=apt_detail&utm_campaign=detail_to_tier`로 지역·필요 실부담을 프리필한다(현금·연봉 입력값은 프리필하지 않음). `#flexShareBar`에는 기존 4개 버튼을 유지하고 `배우자·친구와 조건 비교하기`(`#flexCompareBtn`)를 추가 — 복사 문구는 `나 내집컷에서 {등급}등급({칭호}, 전국 상위 {N}%) 나왔어!\n{지역} 기준 네 조건(현금·연봉)도 넣어 보고 몇 등급 나오는지 비교해 보자.\n{링크}`, 링크는 `mode·reg·goal·hh300` 맥락과 `utm_source=share&utm_campaign=compare_link`만 담고 금액·단지명은 절대 넣지 않는다. `flex_copy`(`mode: compare`)로 집계하고 `visit`에 `utm_campaign`→`campaign` prop을 추가했다. 미리보기 `downloads/naejipcut-detail-seo-cta.png` · `downloads/naejipcut-flex-compare-bar.png`.
- **2·3단계 `내 조건 등급표` 성적표 이미지 저장·공유 + 측정**(PR #27, 2026-12-21): `#flexCard` 바로 아래 `#flexShareBar` 공유 액션 영역. ① 골드 주 버튼 `성적표 이미지 공유` — 클라이언트 Canvas API만으로 1080×1350 등급별 메탈릭 카드(등급·칭호·상위 % 게이지·선택 가능 %·긍정 타이틀·지역명·구석 `내집컷 apt-radar-5gh.pages.dev · 매일 08:30 업데이트`, 금액은 `금액 보여주기` 토글 ON일 때만, 구체 단지명 미포함)를 그려 `File`로 만들어 `navigator.share({files:[file]})` 우선 호출 → 미지원/실패 시 즉시 PNG 다운로드 폴백(취소 `AbortError`는 다운로드 안 함). ② `성적표 이미지 저장` — PNG 바로 다운로드. ③ `공유 문구 복사` / `링크 포함해 복사 (Threads · 카톡용)` — D·C는 `지금 내 컷은 {지역 범위} 단지 중 {선택권}% 선택 가능. 다음 목표는 상위 {다음 등급 기준}% 가격대.`(D→60%, C→35%), S·A·B는 담백하게 `내집컷 등급 {등급} · {칭호}` + 도달·선택권 문장. 링크는 `https://apt-radar-5gh.pages.dev/?utm_source=share&utm_campaign=max_card`. ④ 측정: `flex_save`(`grade`, `amounts`), `flex_share`(`grade`, `mode`: `native`/`download`), `flex_copy`(`grade`, `mode`: `text`/`link`). `utm_source=share` 유입은 기존 `visit`의 `source`(`src:share`)로 자동 집계(별도 `REF_SOURCES` 없음). 미리보기 `downloads/naejipcut-flex-share-preview.png`(B) · `-s` · `-c` · `-d` · `-amounts`(토글 ON) · 360px 화면 `downloads/naejipcut-flex-share-mobile.png` · 320px `naejipcut-flex-share-320.png`.
- **첫 화면 대표 조건 바로 보기(프리셋 3종)**(PR #25, 2026-12-21): `사회초년 · 1인` 현금 2억·연봉 6천 / `맞벌이 · 30대` 3억·8천 / `상급지 갈아타기` 5억·1억. 헤더 문구 `대표 조건 바로 보기`·보조 `탭하면 바로 계산`, 칩은 다크 글래스 + 샴페인 골드 헤어라인(`rgba(212,175,55,0.28)`) 카드이며 활성 시 샴페인 골드 그라디언트 + 짙은 네이비 텍스트. 누르면 값 세팅·필터 접기·결과 표시까지 한 번에 되고 `preset_click`(`preset`: `cash2_inc6` / `cash3_inc8` / `cash5_inc10`)로 집계됩니다.
- **1단계 `내 조건 등급표` 카드**(PR #26, 2026-12-21, 프리미엄 메탈릭 업그레이드): 결과 영역 맨 위(`#listSection` 첫 자식 `#flexCard`)에 독립 등급표 카드 1장. 계산은 실제 데이터 기반(`computeFlexReport`)으로 — ① 현재 조건으로 실부담이 닿는 최고가 단지의 `sale`이 전국(실거주 전체 / 갭은 갭 가능 단지) 가격 분포에서 상위 몇 %인지 백분위 ② 전국 35,079단지 중 선택 가능 %(+ 지역 선택 시 그 지역 단지 중 선택권 %). 등급 `S`(≤5%) `최상위 컷` / `A`(5~15%) `상위 티어` / `B`(15~35%) `탄탄한 선택권` / `C`(35~60%) `지역 공략형` / `D`(>60%) `지금부터 쌓는 구간`, 근거 한 줄 `내 현금·월급 컷 기준, 실부담 닿는 최고가 단지 가격 위치`. 하위권에도 긍정 타이틀 최소 1개 보장 — 지역 내 선택권 %(최소 보장) → 월 상환 여유(`월급으로 버티는 집`) → 전세가율 안전(`전세가율 N% · 하방 지지`) → 급매 발견 순으로 최대 3개, 주의·압박·위험 표현은 넣지 않음. **프라이버시 기본 보호**: 현금·연소득·실부담·월 원리금·구체 단지명은 기본 비노출(대표 위치는 `경기 부천시`·`서울 구로구`처럼 지역까지만), `금액 보여주기` 토글(기본 OFF, 화면 새로고침 시 다시 OFF)을 켤 때만 요약 금액 6칸 표시. **디자인(일반 결과 카드와 차별화)**: 상단 라벨 `NAEJIPCUT · MY TIER REPORT`(접근성 라벨 `내 조건 등급표`), `#flexCard[data-tier="S|A|B|C|D"]` 등급별 메탈릭 테마 — S 옵시디언 블랙+24K 골드 / A 딥 네이비·에메랄드+샴페인 골드 / B 로열 사파이어+플래티넘 실버 / C 딥 차콜+웜 로즈 브론즈 / D 미드나잇 티타늄+쿨 실버. 대각선 메탈릭 sheen(`::after`)·이중 헤어라인 프레임(inset 5px)·대형 워터마크 티어 문자(`::before { content: attr(data-tier) }`), 각진 육각 메탈릭 `TIER` 인장(`.fc-seal`), 전국 가격 스펙트럼 위 내 도달 위치 마커(`.fc-gauge-track`·`.fc-gauge-fill`·`.fc-gauge-pin`, `TOP N%`) 게이지 바. 모바일 360px 픽스처 `downloads/naejipcut-flex-card-s.png`(S) · `downloads/naejipcut-flex-card-mobile.png`(A) · `downloads/naejipcut-flex-card-b.png`(B) · `downloads/naejipcut-flex-card-d.png`(D) · `naejipcut-flex-card-toggle-on.png` · `naejipcut-flex-card-320.png` · 2단계(이미지 저장/공유 버튼)는 다음 PR에서 `#flexCard` DOM을 그대로 캡처할 수 있게 한 덩어리 구조.
- **건의사항**: 앱 하단 **건의하기** → `/api/feedback` (KV 저장 + 텔레그램 즉시 알림 + `RADAR_ADMIN_TOKEN` 기반 `GET /api/feedback`). `직노20 통합 관제` 미니앱이 이 API로 건의사항을 자동 조회합니다.
- **자동화**
  - `auto_update.yml` (`workflow_dispatch`, 평일은 외부 cron-job.org가 트리거): threads-briefing 실거래 캐시 동기화(`THREADS_REPO_TOKEN`) → `build_site.py` 빌드 → `dist/`·`kb_prices_cache.json`·`realtrade_weekly_cache.json`·`complex_meta_cache.json` 커밋. `mode=weekly`이면 전체 KB시세까지 새로고침.
  - `radar_alert.yml` (08:30 변화 알람): `radar_daily_alert.py` 실행 후 `prev_radar_snapshot.json` 갱신 커밋. 외부 cron-job.org의 '13호기 아파트 레이더 08:30'이 트리거.

## 3. 최근 완료 사항

- **1억·생애최초 프리셋 + share·tax 랜딩 퍼널 보강 (2026-12-22, 이번 PR)**
  - `build_site.py`: `QUICK_PRESETS.cash1_inc5_first`(현금 1억·연봉 5천·생애최초 무주택, `first=1` → `curFirstHome=1`, `curHouses=1`), `syncQuickPresets`·`applyQuickPreset` 생애최초·주택 수 버튼 동기화, `.preset-chips` 2×2(`repeat(2, minmax(0, 1fr))`), `#landingGuide`·`.landing-guide`·`.lg-*` CSS, `showLandingGuide`·`openConditionFromGuide`·`focusLandingResult`, 부트 랜딩 분류(`hasBudgetQuery`·`isShareLanding`·`isTaxLanding`·`needsOwnConditionLanding`·`autoResultLanding`·`landingFocusPending`), `collapseFilterPanel` 접힘(0.35s) 후 스크롤, `restoreFilterState` URL 우선(`cash=0`·`houses` 파싱)
  - `docs/analytics-events.md`: 프리셋 4종·자동 랜딩은 입력 이벤트로 집계하지 않음·안내 표시 명시
  - `dist/app.js`·`dist/index.html` 재빌드 반영(`data.js`·`data-lite.js`·`dist/apt/*` 변경 없음), `kb_pool.json` 원복
  - `tests/test_landing_funnel.py` 19개(안내 마크업·2×2/스크롤 CSS·부트 분류 7경로·가짜 `input_complete` 금지·스크롤/포커스 동작·URL↔localStorage 우선순위·`cash=0`·`first=1&houses=0` 무주택 정리), `tests/test_quick_preset.py` 4종 확장
  - Playwright 390×844: 프리셋 4개 2×2(166×66, 가로 넘침 0) / `cash1_inc5_first` 탭 → 등급 C 카드로 착지(flexTop 67) / tax CTA 자동 결과(flexTop 70, 프리셋 활성) / `compare_link`·`max_card`·단순 `share` → 안내·프리셋 유지+등급 카드 첫 화면 노출(flexTop 603). sendBeacon 실측: 로드 시 `visit` 1건뿐이고 프리셋 탭 시에만 `input_start`→`preset_click(cash1_inc5_first)`→`input_complete`→`result_view` 4건. 스크린샷 `downloads/naejipcut-preset-4grid-mobile.png` · `naejipcut-tax-share-landing-mobile.png` · `naejipcut-compare-landing-mobile.png` · `naejipcut-share-maxcard-landing-mobile.png` · `naejipcut-preset-cash1-result-mobile.png` · `naejipcut-preset-4grid-desktop.png`
  - 참고: `tests/test_rt_type_clusters.py` 3건은 `main`에서도 실패하는 기존 데이터 드리프트(변경 전 222개 중 3실패 → 변경 후 242개 중 동일 3실패)
- **인앱 브라우저 PWA 설치 안내 + 카톡 자동 외부 전환 (2026-12-22, PR #30)**
  - `build_site.py`: `PWA_INAPP_APPS`·`detectInAppBrowser(ua)`·`isInAppBrowser()`(KAKAOTALK·Barcelona/Threads·Instagram·NAVER·FBAN/FBAV·Line/·DaumApps 등), `maybeAutoOpenKakaoExternal()`(카톡만 최초 1회 `sessionStorage` `apt_pwa_kakao_auto_ext_v1`, `?no_ext=1` 스킵, `kakaotalk://web/openExternal?url=<encodeURIComponent(location.href)>`), `buildAndroidChromeIntentUrl(href)`(`intent://{host+path+search}#Intent;scheme=https;package=com.android.chrome;end`), `openInAppExternal()`·`copyInAppLink(btn)`·`showInAppBanner()`
  - 배너 `#pwaInAppBox`(제목 `지금 {앱} 안에서 열려 있어요`, 플랫폼별 부제·`크롬으로 열기`/`외부 브라우저로 열기`/`링크 복사`/`×` 닫기) + 모달 `PWA_GUIDE_CONTENT['android-inapp']`·`#pwaGuideActions` 액션 버튼. 일반 브라우저 안내에 `크롬 · 삼성 인터넷 · 사파리` 문구와 삼성 인터넷 `메뉴(≡) → 현재 페이지 추가 → 홈 화면 / 앱 설치` 팁 추가. `body.is-standalone`·`#pwaInstallBanner` 숨김 유지
  - `dist/app.js`·`dist/index.html` 재빌드 반영(`app.js?v` 내용 해시 자동 갱신, `sw.js`는 app.js를 캐시하지 않고 HTML Network-First라 변경 없음), `kb_pool.json` 원복, 상세 페이지 15,000개 변경 없음
  - `tests/test_pwa_inapp.py` 31개: UA별 감지/앱 이름, 카톡 자동 전환 1회 제한·`encodeURIComponent` URL 유지·`no_ext` 스킵, 기타 인앱 자동 미실행, intent URL·열기/복사 버튼, iOS 링크 복사 안내, dismiss/localStorage, 배너·모달 마크업·캐시 버스팅
  - Playwright 360×760: 스레드(Android/iOS)·카톡(Android) 인앱 배너·모달, 일반 Chrome(조건 저장 후) 배너·모달 렌더 — 가로 넘침 0건. 카톡 자동 전환 요청(`kakaotalk://web/openExternal?url=...`)·세션 플래그 `1` 확인. 스크린샷 `downloads/naejipcut-inapp-install-banner.png` · `-kakaotalk.png` · `-ios.png` · `-guide.png` · `-ios-guide.png` · `naejipcut-install-normal-mobile.png` · `-guide.png`
  - 참고: `tests/test_rt_type_clusters.py` 3건은 `main`에서도 실패하는 기존 데이터 드리프트이며 이번 변경과 무관(변경 전 168개 중 3실패 → 변경 후 199개 중 동일 3실패)
- **상세 페이지 SEO·등급 체크 CTA + 성적표 '배우자·친구와 비교' 공유 링크 (2026-12-22, PR #28·#29)**
  - `build_site.py`: `render_detail_html` — title `{단지명} ({지역}) {전용면적} 매매 {매매가} · 필요 현금 {실부담} · 실부담·대출·월 원리금 | 내집컷`, description·OG·twitter에 전용면적·LTV 대출·실부담(필요 현금)·월 원리금(4.0%·30년)·전세가율·급매 점수·내집컷. 금액 카드에 `월 원리금 (4.0%·30년)` 행 추가, 상단 골드/다크글래스 CTA `내 현금·연봉으로 이 집 등급 체크 (10초)` + `build_detail_tier_cta_url`(reg·cash·goal·hh300·UTM 프리필). `.row strong` 줄바꿈 방지로 모바일 가독성 보정
  - `build_site.py`: `FLEX_COMPARE_URL_BASE`·`buildFlexCompareLink`·`buildFlexCompareText`·`copyFlexCompareLink`, `#flexCompareBtn`·`.fc-share-compare`·힌트 추가(기존 주 버튼·저장·문구 복사·링크 포함 복사 흐름 유지). `flex_copy` `mode: compare`
  - `visit` 이벤트: 주소에 `utm_campaign`이 있으면 `campaign` prop으로 전송(`detail_to_tier`·`compare_link`·`max_card`)
  - `docs/analytics-events.md`: `flex_copy` mode `compare`·`visit` campaign·상세 CTA 유입 설명 추가
  - `tests/test_detail_seo_compare_share.py` 14개: 상세 SEO 키워드·월 원리금 공식·CTA 프리필/UTM/지역코드/hh300·중복 title 고유성, 비교 공유 버튼 위치·CSS·링크 빌더 금액 필드 금지, quickjs로 비교 문구·개인정보 미포함·`flex_copy(mode=compare)`·GAP 모드·빈 결과 처리 검증
  - Playwright 360×760: 상세(헬리오시티 32148) 가로 넘침 0건·CTA 클릭 시 `reg=SEOUL&cash=276400` 프리필·등급표 S 표시 확인. 메인 공유 바(216px) 전부 보이고 가로 넘침 0건, 비교하기 클릭 시 문구·링크 클립보드 복사 + 토스트 확인. 스크린샷 `downloads/naejipcut-detail-seo-cta.png` · `downloads/naejipcut-flex-compare-bar.png`
  - 참고: `tests/test_rt_type_clusters.py` 3건은 `main`에서도 실패하는 기존 데이터 드리프트이며 이번 변경과 무관(변경 전 135개 중 3실패 → 변경 후 149개 중 동일 3실패)
- **2·3단계 `내 조건 등급표` 성적표 이미지 저장·공유 + 공유 이벤트 측정 (2026-12-21)**
  - `build_site.py`: `#flexShareBar`(주 버튼 골드 `성적표 이미지 공유` · 보조 `성적표 이미지 저장`·`공유 문구 복사` · 작은 링크 `링크 포함해 복사 (Threads · 카톡용)`) + `FLEX_SHARE_URL`·`FLEX_NEXT_TARGET`·`FLEX_THEMES` + `buildFlexShareText`/`buildFlexSharePayload`/`drawFlexReportCanvas`(순수 Canvas 1080×1350, `flexDrawMainMetric`·`flexDrawGauge`·`flexDrawSelectionLine`·`flexDrawAmountsGrid` 블록 레이아웃으로 간격 균등 배분) + `shareFlexReport`/`saveFlexReportImage`/`copyFlexReportText` + `renderFlexCard`에서 `flexSyncShareBar`로 카드와 함께 표시/숨김. `computeFlexReport`에 `scopePct`(전국이면 nationalPct, 지역 선택 시 regionPct) 추가. 공유 함수 전체 `try/catch` 폴백으로 실패해도 카드·결과는 유지
  - `functions/api/event.js`: `EVENTS`에 `flex_save`, `flex_share`, `flex_copy` 추가(기존 props 정제 그대로 — 소문자 `[a-z0-9_-]`, 4자리 이상 숫자 금액은 버림)
  - `docs/analytics-events.md`: 이벤트 15개 표에 `flex_save`/`flex_share`/`flex_copy` 추가, `utm_source=share` 유입이 `visit`의 `src:share`로 잡히는 점 명시
  - `tests/test_flex_share.py` 18개: 공유 바 DOM 위치·CSS·버튼·앱JS 일치·외부 CDN 금지, D/C·지역 범위·S/A/B 문구, 금액·단지명 프라이버시, Canvas 1080×1350 내용·토글 ON/OFF, 저장 다운로드+`flex_save`, 네이티브 `navigator.share({files})`+`flex_share` mode=native, 미지원/canShare 거부/타 API 오류 시 다운로드 폴백·취소 시 다운로드 없음, 복사 2종+`flex_copy`, Canvas 실패 시 카드 무너짐 없음, `/api/event` 202 저장·금액 props 제거·400/403 검증
  - `dist/app.js`·`dist/index.html` 재빌드 반영, `kb_pool.json` 원복
  - Playwright 360px: 카드(478px) 바로 아래 공유 바(147px)가 스크롤 없이 전부 보이고 가로 넘침·겹침 0건(320px 포함). 실제 Canvas PNG `downloads/naejipcut-flex-share-preview.png` 등 5장 저장해 글자 잘림·겹침 없음 확인. 클릭 시 `/api/event`로 `flex_save`/`flex_copy`×2/`flex_share` 전송 확인
  - 참고: `tests/test_rt_type_clusters.py` 3건은 `main`에서도 실패하는 기존 데이터 드리프트(실거래 건수 29→30 등)이며 이번 변경과 무관
- **1단계 `내 조건 등급표` 카드 (PR #26, 2026-12-21)**
  - `build_site.py`: `#flexCard` 독립 카드 + `flexGradeForPct`·`computeFlexReport`·`buildFlexCardHtml`·`renderFlexCard`·`toggleFlexAmounts`·`flexRegionLabel` 추가, `renderAll()`에서 `renderThresholdCard()` 다음에 호출. `dist/app.js`·`dist/index.html` 재빌드 반영
  - **프리미엄 메탈릭 업그레이드(직노님 피드백 반영)**: 내부 기획 용어 `합법적 플렉스 성적표` 제거 → 상단 라벨 `NAEJIPCUT · MY TIER REPORT`, 섹션 `aria-label="내 조건 등급표"`. `data-tier="S|A|B|C|D"` 등급별 메탈릭 테마(S 옵시디언·24K 골드, A 네이비·에메랄드·샴페인 골드, B 사파이어·플래티넘 실버, C 차콜·로즈 브론즈, D 미드나잇 티타늄·쿨 실버) + 대각선 sheen·이중 프레임·워터마크 티어 문자 + 육각 메탈릭 `TIER` 인장 + 전국 가격 스펙트럼 도달 위치 게이지(`TOP N%` 마커). 로직·프라이버시 원칙은 그대로 유지
  - `tests/test_flex_report_card.py` 16개: 등급 경계(S/A/B/C/D), 백분위·전국/지역 선택률 계산, 하위권 긍정 타이틀 보장, 기본 금액·단지명 미노출 + `금액 보여주기` 토글, `data-tier` 속성·티어 CSS 팔레트·게이지 마커·인장·워터마크·새 카피 검증
  - Playwright 360px: S/A/B/D 실사용 화면(+토글 ON/OFF·320px) — 글자 잘림·겹침·가로 넘침 0건
  - 남은 일: 2단계 이미지 저장/공유 버튼은 다음 PR
- **`내집컷` 리브랜딩 및 PWA 아이콘·iOS 설치 가이드 반영**
  - PR #23 (2026-12-21 머지): 서비스명 내집컷, 새 앱 아이콘 4종·OG 커버·헤더 로고·공유 문구·서비스워커 `apt-radar-static-v2`
  - PR #17·#18 (2026-12-20 머지): PWA 매니페스트·아이콘·서비스워커·설치 배너, iOS Safari·인앱 브라우저 3단계 설치 가이드 모달
- **텔레그램 건의사항 실시간 알림 및 관제 연동**
  - PR #16 (2026-12-20 머지): 건의하기 모달 + `/api/feedback` (KV `RADAR_EVENTS` 저장, 60초 쿨다운·하루 10건 제한, 새 건의 시 텔레그램 즉시 알림 `notified: true` 확인)
  - `직노20 통합 관제` 미니앱이 `GET /api/feedback?days=14`로 건의사항 자동 조회
- **08:30 변화 알람(`radar_alert.yml`) 정상화**
  - cron-job.org '13호기 아파트 레이더 08:30'의 디스패치 URL이 잘못된 저장소 이름(`apt-seo`)을 가리켜 404가 나던 것을 `apt-radar`로 수정
  - 2026-12-21 11:46 KST 수동 트리거(런 `50716579315`) 성공 확인

## 4. 2단계 예약 안건 (2027-01-03 검증 판정 후 결정)

### 내집컷 상대 순위 모델

"이 집 오른다/내린다" 예측이 아니라, 내 현금·연소득으로 살 수 있는 단지 안에서 지금 조건이 상대적으로 유리한 **TOP 3**를 뽑는 모델입니다. 2주 검증 판정 전까지는 개발하지 않습니다.

- **대상**: 예산 내 조건 비교 TOP 3
- **점수 구성 초안 (100점)**
  - 전고점 대비 낙폭 **30**
  - 최근 거래량 반등 **25**
  - 전세가율 하방 지지 **25** (80% 이상은 감점 + 역전세 배지)
  - 주변 동급 대비 키맞추기 갭 **20**
  - 가중치는 초안이며 백테스트 없이 확정하지 않습니다.
- **백테스트**: 학습·검증 구간을 나눠 **상위 20% vs 하위 20% 스프레드**로 검증합니다. 검증 구간에서도 스프레드가 유지될 때만 화면에 공개합니다.
- **스냅샷**: 매일 `auto_update.yml`의 Git 커밋으로 `kb_prices_cache.json`·`realtrade_weekly_cache.json`·`complex_meta_cache.json`이 쌓이는 중이라 날짜별 스냅샷이 Git 히스토리에 남습니다.
- **시작 조건**: 2027-01-03 검증 판정에서 표본(방문 300명 이상·입력 완료 100명 이상)과 핵심 지표를 보고 결정합니다. 그 전에는 홍보 문구로 미리 알리지 않습니다.

## 5. 다음 에이전트 인수인계 체크리스트

작업 시작 전:

- [ ] `git pull origin main`으로 최신화하고 이 파일의 '현재 상태' 확인
- [ ] 열린 PR과 겹치는 파일이 없는지 확인
- [ ] 새 브랜치에서 작업 → PR 생성
- [ ] 테스트 통과: `python3 -m unittest discover -s tests -v`
- [ ] 머지 전후로 이 파일의 '현재 상태'·'최근 작업 로그' 갱신

인수인계 기록은 아래 형식으로 '최근 작업 로그'에 추가합니다.

```
### [YYYY-MM-DD] 작업 제목
- 작성자:
- 작업 내용:
- 남은 일:
- PR / 런 / 참고 링크:
```

## 6. 최근 작업 로그

| 날짜 | 작성자 | 작업 내용 | 남은 일 |
|---|---|---|---|
| 2026-12-23 | 까칠이 | 임장 준비팩 Stage 2 — 임장 대상 저장 토글(상세·메인 07 카드) + `③ 비교·판단 (N)` 규칙 기반 판정·비교표·한 줄 메모·`비교 요약 복사` + 메인 앱 조건부 `임장 비교·판단` 진입 바 + 이벤트 3종(`imjang_save`/`imjang_compare_open`/`imjang_judge_copy`) | 사용자 머지, 2주 검증 운영(~2027-01-02) |
| 2026-12-23 | 까칠이 | 임장 준비팩 디자인 통일 — 메인 상세 시트 `07. 임장 준비팩` 골드 카드(`이 집, 임장 준비하기 ↗`·`현장 체크 10개 · 중개사 문자 복사`) + 하단 여백 104px로 플로팅 `^` 버튼 겹침 해소 + `/apt` 임장 시트 딥 네이비·골드 넘버 카드(01~07)·골드 탭/CTA 통일 + 최근 실거래 다른 평형일 때 `전용 110.7㎡ · 해당 면적 KB 33억 대비 -0.6%`로 라벨 정정 | 사용자 머지, 2주 검증 운영(~2027-01-02) |
| 2026-12-23 | 까칠이 | 임장 준비팩 Stage 1 MVP — 상세 페이지 `이 집, 임장 준비하기` CTA + 임장 전 준비 시트(자동 채움·확인 3개·중개사 문자) + 현장 체크 10개(localStorage, 05·06·09 `필수` 배지) + 메인 바텀시트 링크 + `imjang_open`/`imjang_check`/`imjang_copy_msg`(이번 PR) | 사용자 머지, 2주 검증 운영(~2027-01-02) |
| 2026-12-22 | 까칠이 | 상세 15,000페이지 SEO·등급 체크 CTA(reg·cash·UTM 프리필) + 성적표 '배우자·친구와 조건 비교하기' 공유 링크(`flex_copy` mode=compare, 금액 비공개) + `visit` campaign prop(PR #32) | 2주 검증 운영(~2027-01-02), 2027-01-03 판정 |
| 2026-12-21 | 까칠이 | 2·3단계 성적표 이미지 공유·저장 + 공유 문구 + `flex_save`/`flex_share`/`flex_copy` 측정(PR #27) | 2주 검증 운영(~2027-01-02), 2027-01-03 판정 |
| 2026-12-21 | 까칠이 | 1단계 `내 조건 등급표` 카드 프리미엄 메탈릭 업그레이드 — 카피 정제(`NAEJIPCUT · MY TIER REPORT`), `data-tier` 5색 메탈릭 테마, sheen·이중 프레임·워터마크·육각 `TIER` 인장·`TOP N%` 게이지(PR #26) | 2단계 이미지 저장/공유 버튼(다음 PR), 2주 검증 운영(~2027-01-02) |
| 2026-12-21 | 까칠이 | 1단계 합법적 플렉스 성적표 카드 — 등급·상위 %·선택권 계산, 긍정 타이틀, 프라이버시 기본 보호 + 금액 보여주기 토글(PR #26) | 2단계 이미지 저장/공유 버튼(다음 PR), 2주 검증 운영(~2027-01-02) |
| 2026-12-21 | 까칠이 | 첫 화면 대표 조건 프리셋 3종 디자인 고급화(다크 글래스·샴페인 골드 헤어라인·상단 태그, PR #25) + `preset_click` 이벤트 | 2주 검증 운영(~2027-01-02), 2027-01-03 판정 |
| 2026-12-21 | 까칠이 | 첫 화면 원클릭 프리셋 3종 + `preset_click` 이벤트(PR #25) | 2주 검증 운영(~2027-01-02), 2027-01-03 판정 |
| 2026-12-21 | 까칠이 | 내집컷 리브랜딩·아이콘(PR #23), 08:30 변화 알람 cron URL 수정(`apt-seo`→`apt-radar`) | 2주 검증 운영(~2027-01-02), 2027-01-03 판정 |
| 2026-12-20 | 까칠이 | 건의사항·텔레그램 알림·관제 연동(PR #16), PWA·iOS 설치 가이드(PR #17·#18), 라벨·배지 정리(PR #19), 크리스마스 테마(PR #20·#21), 갭투자 카드 지역 분류(PR #22), 데이터 보강(PR #13~#15) | 2주 검증 시작 |
| 2026-12-19 | 까칠이 | Cloudflare 파일 한도 대응(PR #6), 단지명 정규화·KB 병합(PR #7), 세대수·연식 보강(PR #8), 평형 표기 '약 34평형'(PR #9), 내 조건 저장·새로 열린 집(PR #10·#11), 2주 검증 이벤트(PR #12) | 검증 이벤트 반영 |
