# 내집컷(구 apt-radar) 2주 검증 이벤트 기록

검증 기간 2026-12-20 ~ 2027-01-02 동안 방문·입력·저장·재방문을 익명으로 집계한다.

## 방식

- 외부 분석 서비스 가입 없이 Cloudflare Pages Functions(`/api/event`) + KV에 자체 집계한다.
- 현금·연소득 정확한 금액은 전송·저장하지 않는다. 구간만 기록한다.
  - 현금 구간: `lt1eok`(1억 미만) / `1to3eok` / `3to5eok` / `gte5eok`
  - 연소득 구간(만원): `lt5000` / `5000to10000` / `10000to15000` / `gte15000`
  - 결과 수 구간: `0` / `1to10` / `11plus`
- 익명 ID는 브라우저 localStorage에만 두고, 서버에는 해시값만 저장해 일별 고유 사용자 수를 센다.
- 내 조건(현금·연소득 등)은 지금처럼 브라우저에만 저장된다.

## 이벤트 31개

| 이벤트 | 발생 지점 |
|---|---|
| `visit` | 앱 진입 (utm_source·기기 구분, utm_campaign이 있으면 `campaign` 함께 기록) |
| `input_start` | 조건 패널 첫 조작 또는 첫 화면 원클릭 프리셋 클릭 |
| `preset_click` | 첫 화면 원클릭 프리셋 클릭 (`preset`: `cash1_inc5_first` / `cash2_inc6` / `cash3_inc8` / `cash5_inc10` / 6억~20억 가로 칩 `cash6` / `cash8` / `cash10` / `cash12` / `cash14` / `cash16` / `cash18` / `cash20`) |
| `input_complete` | "조건 적용하고 단지 목록 보기" 클릭 · 원클릭 프리셋 클릭 (금액 구간 포함) |
| `result_view` | 같은 클릭 시 결과 수 구간 |
| `empty_result` | 결과가 0개일 때 |
| `card_click` | 단지 카드 클릭 |
| `save_condition` | 내 조건 저장 성공 |
| `save_card` | 리서치 카드 저장 클릭 |
| `share_link` | 링크 복사·공유 클릭 |
| `share_click` | 공유·저장 버튼 클릭 (`slot`: `condition` 조건 링크 / `sheet` 상세 시트 공유 / `summary` 요약 링크 / `flex_report` 성적표 / `flex_compare` 조건 비교 / `rank_card` 내집 순위 카드 / `home_verdict` 홈 생존 판정 / `survive_verdict` 버틸 수 있는 집 결과 / `myhome_rank` 내집 분석 등수, `kind`: `copy_link` / `copy_text` / `save_image` / `share_image` / `share_link` / `native`). 단지명·금액·등급은 보내지 않는다 |
| `return_visit` | 저장 조건이 있는 브라우저가 다른 날 재방문 (경과일 구간 포함) |
| `new_homes_view` | 재방문 시 새로 열린 집 배너 확인 |
| `flex_save` | 내 조건 등급표 `성적표 이미지 저장` 클릭 (`grade`, `amounts`: `on`/`off`) |
| `flex_share` | 내 조건 등급표 `성적표 이미지 공유` 클릭 (`grade`, `mode`: `native` 공유 시트 / `download` 폴백 저장) |
| `flex_copy` | 내 조건 등급표 공유 문구 복사 (`grade`, `mode`: `text` 문구만 / `link` 링크 포함 / `compare` 배우자·친구와 조건 비교 링크) |
| `imjang_open` | 단지 상세 페이지 임장 준비팩 시트 열기 (`from`: `cta` CTA 버튼 / `hash` `#imjang` 진입) |
| `imjang_check` | 같은 단지에서 현장 체크 항목을 처음 하나 이상 표시했을 때 (브라우저당 단지별 1회, 클릭마다 반복 전송하지 않음) |
| `imjang_copy_msg` | 임장 준비팩의 `문자 복사` 성공 |
| `imjang_save` | 임장 대상으로 담기/빼기 (`action`: `add`/`remove`, `from`: `detail` 상세 임장 준비팩 / `main` 메인 상세 시트·메인 비교표) |
| `imjang_compare_open` | `③ 비교·판단` 탭 또는 메인 앱 `임장 비교·판단` 비교표 열기 (`count`: 담긴 단지 수) |
| `imjang_judge_copy` | `③ 비교·판단`의 `비교 요약 복사` 성공 (`count`: 담긴 단지 수) |
| `cpa_click` | 결과 화면(단지 상세 시트) 맨 아래 컴팩트 제휴 배너(`계약 전 이사 견적 미리 확인 →`, `07. 임장 준비팩` 아래 버튼·안내문 다음), `내집 분석` 갈아타기 계산기 아래, `버틸 수 있는 집` 결과 요약 아래, `청약 캘린더` 상세 아래 같은 배너 클릭 (`partner`: `modooisa`, `slot`: 결과 시트 하단 `imjang_below` / 내집 분석 `myhome_tradeup_below` / 버틸 수 있는 집 `survive_below` / 청약 상세 `apply_below`, `campaign`: `naejipcut_cpa_2wk`). 연봉·현금·지역·단지명은 보내지 않는다 |
| `signal_bar_click` | 홈 1줄 신호등 바(`오늘의 신호등 · 유리 6 · 관망 9 · 주의 1(서울)  지도 보기 ›`) 클릭 → 전국 시·도 신호등 지도 전용 화면 열기 (props 없음) |
| `signal_province_select` | 전국 시·도 신호등 지도 화면에서 시·도 선택 — 지도 핀·수도권 확대 칩·16개 시·도 요약 리스트 (`region`: `seoul`·`busan`·`jeonnam_gwangju` 등 영문 키, `from`: `map` 지도 핀 / `metro` 수도권 확대 / `list` 요약 리스트). 내 조건·금액은 보내지 않는다 |
| `rank_view` | `[내집 순위]` 카드 화면에서 단지의 순위 리포트를 열었을 때 (`cid`, `region`: 시·도 영문 키 `seoul`·`busan`·`metro` 등, `sgg`, `from`: `home` 홈 '내집 순위 확인' / `sheet` 단지 상세 시트 '내집 순위 카드' / `share` 공유 직행 `?rank=<cid>`). 한 단지·한 진입에서 1회만 보낸다. 연봉·현금은 보내지 않는다 |
| `rank_card_save` | `[내집 순위]` 카드 `이미지 저장` 클릭 — 1080×1350 PNG 다운로드 (`cid`, `region`, `from`) |
| `rank_share_link` | `[내집 순위]` 카드 `링크 공유` 클릭 (`cid`, `region`, `from`, `mode`: `native` 공유 시트 / `copy` 링크 복사) — 공유 링크는 `?rank=<cid>` 하나만 담고 현금·연봉은 넣지 않는다 |
| `myhome_save` | 내집 저장 — `[내집 순위]` 카드 아래 `내집으로 저장` 또는 단지 상세 시트 `내집으로 저장` 클릭 (`from`: `rank` 카드 / `sheet` 상세 시트, `count`: 저장 후 내 집 수, `type`: 고른 평형의 전용면적 반올림 ㎡만 숫자). 매수가·주담대·예상 매도가 금액과 단지명은 보내지 않는다 |
| `myhome_analysis_view` | `내집 분석` 전용 화면(`body[data-v2a-view="myhomes"]`)을 열었을 때 1회 (`count`: 저장한 내 집 수, `from`: `home` 홈 내 집 카드 / `rank` 순위 화면 `저장됨 · 내집 관리` / `sheet` 상세 시트). 금액은 보내지 않는다 |
| `myhome_tradeup_click` | 내집 분석 `갈아타기 실가용 현금`의 `이 돈으로 갈아탈 수 있는 윗급지 보기` 클릭 (`count`: 내 집 수, `bucket`: 계산된 현금 구간 `lt1eok`/`1to3eok`/`3to5eok`/`gte5eok`, `from`) — 정확한 금액은 보내지 않는다 |

- **홈 1줄 신호등 바 · 전국 시·도 신호등 지도(2026-12-30)** — 홈 첫 화면 헤더 아래 36px 1줄 바(`오늘의 신호등 · 유리 6 · 관망 9 · 주의 1(서울)  지도 보기 ›`)는 19호기 공개 `housing_signal.json`(전국 16개 시·도 · 17개 시·도 전체, 전남광주 합산)의 집계만 보여 주고, 누르면 `body[data-v2a-view="signal"]` 전용 지도 화면(인라인 SVG 16개 시·도 핀 + 수도권 확대 박스 서울·인천·경기 + 선택 시·도 상세 + 16개 시·도 전체 요약 + 3신호 판정 규칙·출처·면책)을 연다. 데이터는 `https://raw.githubusercontent.com/kwangil7lee-cloud/threads-cards/main/data/housing_signal.json`을 브라우저가 직접 `fetch(cache: no-store)`로 받고, 빌드 시점 스냅샷(`#v2aSigSnap`)은 첫 페인트·오프라인 폴백으로만 쓴다(45일 지난 스냅샷은 싣지 않음). 불러오지 못하면 숫자를 지어내지 않고 `최신 신호등을 불러오지 못했어요` 오류와 `다시 불러오기`만 보여 준다. 클릭은 `signal_bar_click`(props 없음) · `signal_province_select`(`region` 영문 키, `from`: `map`/`metro`/`list`)로 익명 집계한다.
- **[내집 순위] 전용 화면·카드 발급기(2026-12-31)** — 기존 '내 조건'과 완전히 구분되는 별도 진입 3곳: ① 홈 메인 `내집` 골드 배지 `[내집 순위 확인]` 카드 1칸(집 가진 사람 전용, 연봉·현금 입력 없이 3초) ② 단지 상세 시트 하단 골드 `내집 순위 카드` 버튼(기존 `리서치 카드 저장`과 다른 버튼, 시트 상단 중복 없음) ③ 공유 직행 `/?rank=<cid>`. 순위 화면(`body[data-v2a-view="rank"]`)은 다크+샴페인 골드 전용 뷰로 기존 `내 조건` 필터·요약 바를 띄우지 않고, 숫자는 전부 실데이터(`data.js` `FULL_ROWS`·`ROWS`)에서만 계산한다 — 매매 시세 높은순 앞 순위(동점은 앞 순위), 전국·시·도·시군구 3단, 같은 평형대(전용 ±5㎡) 시군구 대장 대비 %(분양권 `(분)`·다른 면적 제외), 최근 같은 평형대 실거래·전세가율. 카드는 Canvas 2D 1080×1350 한 장으로 그려 미리보기와 `이미지 저장` PNG가 같은 그림이고, `링크 공유`는 `?rank=<cid>` 링크를 공유/복사한다. 카드 안 티켓 바(`이 집 팔고 갈아탄다면? 내 조건으로 위 단계 보기 →`)를 누르면 기존 내 조건 화면(`input`)으로 간다. 집계는 `rank_view`(`cid`, `region`, `sgg`, `from`: `home`/`sheet`/`share`) · `rank_card_save` · `rank_share_link`(`mode`: `native`/`copy`) 3개를 기존 `/api/event` 헬퍼로 보내고 실패해도 화면을 막지 않는다. `/api/event` props 정리 규칙(영소문자·숫자·`_`·`-`, 4자리 이상 숫자 금지) 때문에 `cid`·`sgg` 값은 서버에서 버려질 수 있고 `region`·`from`·`mode`만 집계된다.
- **[내집 등록·분석] 1~2단계(2026-12-31)** — `[내집 순위]` 카드 아래 `내 평형` 선택 + `[내집으로 저장]`(여러 채 저장 · 같은 단지의 다른 평형은 별도 한 채)과 단지 상세 시트 `[내집으로 저장]`(대표 평형으로 바로 저장, 평형은 내집 분석에서 변경)을 열었다. 저장은 이 기기 `localStorage`(`naejipcut_my_homes_v1`: 단지 cid · 전용면적 · 매수가/취득연도/남은 주담대/예상 매도가 · 부대비용 요율(기본 1.5%))에만 두고, 로그인 상태면 기존 백업(`/api/me/sync`)의 `myHomes` 배열로 함께 실어 다른 기기와 합친다(금액·단지명은 백업 외 어디에도 보내지 않음). 첫 화면은 저장된 내 집이 1채 이상이면 `[내집 순위]` 미니 티켓 자리를 같은 높이의 `내 집` 요약 미니 티켓(총 KB 매매 시세 합 · 대표 단지 시군구 상위 % · `탭해서 분석 →`)으로 바꾸고, 없으면 기존 `우리 집, 상위 몇 %?` 티켓 그대로다. `내집 분석` 전용 화면(`body[data-v2a-view="myhomes"]`, 다크+샴페인 골드)은 ① 우리 집 자산 합계(총 KB 매매 시세 · 총 최근 실거래 · 총 남은 주담대 · 순자산) ② 단지별 타입 평균 전용 평당가 순위(전국·시·도·시군구, `분양권 제외` 토글은 `[내집 순위]` 화면과 같은 상태 `?ex_pre` 를 공유)와 선택한 평형의 KB 매매 시세 vs 최근 실거래 괴리율(`+N%`/`-N%`) ③ 같은 구 1위 격차(전용 평당가 차이·비율)와 전세가율(80% 기준선) ④ 갈아타기 실가용 현금 계산기(예상 매도가·남은 주담대·부대비용 요율 → 실제 손에 쥐는 현금, `이 돈으로 갈아탈 수 있는 윗급지 보기` 버튼으로 기존 내 조건 화면(`input`)의 현금 칸에 프리필 이동 · 하단에는 상세 시트의 `모두이사` 배너를 ids 없이 복제해 재사용) ⑤ 보유 성적표(매수가·취득 연도 → 세전 차익·상승률·연평균 수익률 CAGR)를 계산한다. 숫자는 전부 실데이터(`data.js` `FULL_ROWS`·`ROWS`)에서만 계산하며 없는 값은 `-`로 둔다. 새 이벤트는 `myhome_save` · `myhome_analysis_view` · `myhome_tradeup_click` 3개다.

- 원클릭 프리셋은 고정된 4개 조합(현금 1억·연봉 5천·생애최초 무주택 `cash1_inc5_first` / 현금 2억·연봉 6천 / 3억·8천 / 5억·1억)과 그 아래 6억~20억 가로 스크롤 칩(`cash6`·`cash8`·`cash10`·`cash12`·`cash14`·`cash16`·`cash18`·`cash20`, 현금만 바꾸고 현재 연소득·주택 수·필터는 유지, 연소득이 0이면 1억으로 보정)의 이름만 보내고, 사용자가 직접 입력한 금액은 보내지 않는다.
- 조건 쿼리(`cash`·`inc`·`mode`·`reg` 등)로 들어오는 결과 직행 링크(`apt_detail` 단지 상세 CTA·`seo_list` 예산×지역 랜딩·조건 링크 복사)는 `localStorage`에 저장된 조건이 있어도 URL 쿼리를 우선 적용하고, `data-lite.js` 로드 직후 필터 패널을 접은 채 결과 목록과 등급 성적표 카드를 자동으로 펼친다. **이 자동 표시는 `input_start`·`input_complete`·`result_view`로 집계하지 않는다** — 사용자가 원클릭 프리셋을 탭하거나 조건 패널을 조작·적용했을 때만 기존 규칙대로 집계된다. 첫 화면은 조건 요약 바(지금 조건 + `조건 변경` 버튼)부터 시작해 요약·등급 카드가 한 화면에 함께 보인다.
- `cash`·`inc`가 없는 `compare_link`·`max_card`·단순 `utm_source=share`·`tax` 유입은 예전 랜딩(대표 프리셋·등급표) 대신 **최신 V2-A 홈**(`#v2aHome`)으로 열고, 헤더 바로 아래 1줄 안내 띠(`#v2aLandingBand`, `방금 본 단지·성적표와 내 조건 3초 비교하기 →`)를 보여 준다. 띠를 누르면 조건이 채워진 `내 정보 입력` 화면(`body[data-v2a-view="input"]`)이 열린다. 이 안내 표시는 집계 이벤트를 늘리지 않는다. 예전 `내 조건 10초 비교하기` 안내·기본 조건 예시·대표 프리셋 칸은 V2-A 홈이 뜨지 않을 때만(예: `?q=` 검색과 겹친 경우) 남는다.
- **유튜브 쇼츠 프리셋 딥링크(2027-01-01)** — `?utm_source=youtube&utm_campaign=yt_daily_YYYYMMDD&preset=<키>`로 들어오면 `preset` 값을 URL `cash`·`inc`처럼 우선 적용하고 최신 V2-A 홈으로 연다. 헤더 아래 1줄 안내 띠에 `영상에서 본 조건 미리 채움 (현금 3억·연봉 9천만) · 내 숫자로 바꿔보기 →`를 띄우고, 첫 화면 판정 카드는 저장 전이어도 예시 대신 **영상에서 본 조건 그대로**(`영상 조건` 배지·`미리 채움` 태그) 계산해 보여 준다. 띠를 누르면 `내 숫자로 바꿔보기` → 조건이 채워진 `내 정보 입력` 화면(`현금 3억 · 연봉 9천만 적용됨` 안내). `preset` 키는 기존 대표 프리셋 4개(`cash1_inc5_first`·`cash2_inc6`·`cash3_inc8`·`cash5_inc10`), 6억~20억 현금 칩(`cash6`~`cash20`), 영상 대표 조합 2개(`cash3_inc9` = 현금 3억·연봉 9천, `cash3_inc10` = 현금 3억·연봉 1억)을 지원하며 없는 키는 무시한다. `cash`·`inc`를 직접 붙인 유튜브 링크도 같은 띠를 띄운다. 사용자가 숫자를 바꾸거나 조건을 저장하면 띠와 미리 채운 판정은 걷히고 평소 첫 방문 홈·재방문 대시보드로 돌아간다. 이 자동 채움·안내 표시는 `input_start`·`input_complete`로 집계하지 않는다.
- 무입력 `share`·`tax` 랜딩은 사용자가 프리셋을 탭하거나 `내 현금·연봉 넣기`·`조건 변경`으로 패널을 열기 전까지 **주소창과 저장 조건(`jikno_filter_state`)에 기본 조건(`cash`·`inc`)을 써 넣지 않는다** — 주소창이 기본 조건으로 덮이면 새로고침·북마크·주소 복사 때 자동 결과 랜딩으로 바뀌어 안내가 사라지기 때문이다. 저장 조건이 없는 첫 방문에 예전 등급표가 뜨는 경우(폴백)에는 아래 등급표가 입력한 적 없는 **기본 조건 예시**(현금 3억·연봉 1억)임을 안내 문구에 함께 밝힌다. 이 안내도 집계 이벤트를 늘리지 않는다.
- **첫 화면 V2A A안(2026-12-26)** — 기본 진입은 물론 유튜브 프리셋·공유·세금/월급 성적표 유입(`v2aSoftLanding`)에서도 V2A 홈(`#v2aHome`)이 먼저 뜬다(2027-01-01). 조건 쿼리로 결과 목록을 바로 펼치는 링크(`apt_detail`·`seo_list`·조건 링크)와 `q` 검색만 기존 결과 화면 흐름을 쓴다. 처음 방문의 테라코타 CTA `내 조건 10초 판정하기`는 `input_start`를 1회(`once`)만 보내고 전용 `내 정보 입력` 화면(`body[data-v2a-view="input"]`)을 연다(새 이벤트 없음). 저장 조건(`jikno_saved_condition`)이 있으면 재방문 대시보드로 바뀐다. V2A 홈이 떠 있는 동안에는 주소창과 `jikno_filter_state`를 기본 조건으로 덮어쓰지 않는다(새로고침해도 같은 홈 유지). 재방문 대시보드의 가능 단지·급매 수·월 부담 판정은 저장 조건으로 다시 계산한 값이며 거리·델타를 지어내지 않는다(저장 시점 대비 새로 열린 집은 실제 차이만 표시).
- **V2A 전용 화면 4개(42행)** — 4아이콘 도크와 재방문 CTA는 `body[data-v2a-view]`(`buy` 살 수 있는 집 · `survive` 버틸 수 있는 집 · `input` 내 정보 입력 · `card` 성적표 카드)로 전용 화면만 열고, 모든 서브 화면 위에 `← 홈` 상단 바(`#v2aSubBar`)를 고정한다. 화면 이동은 `history.pushState`(서브→서브는 `replaceState`) + `popstate` 연동이라 폰 물리 뒤로가기도 홈(`#v2aHome`)으로 돌아온다. `buy`는 요약(개수·최고 도달가·급매·지역별) → 지역/전체 클릭 시 세부 목록, `survive`는 진짜 남는 돈·부담률·안정/주의/위험 3단(단지별 월 원리금 ÷ 세후 월급, ≤25 / ≤42 / >42) 필터 목록을 보여 준다. 이 자동 표시 경로(`v2aDock`·`v2aOpenResults`·`v2aOpenView`)는 `input_start`·`input_complete`·`result_view`를 남기지 않는다. **단, `input` 화면의 `저장하고 결과 보기`(`v2aSaveInput`)는 사용자가 직접 조건을 넣고 끝낸 길이라 기존 `saveMyCondition`(`save_condition`)과 `collapseFilterPanel` 래퍼(`input_complete` · `result_view`)를 그대로 실행한다** — 새 이벤트는 없다.
- **V2A 검색·관심·건의 전용 화면 + 경기·인천 분리(43행)** — 홈 헤더 2027 정미년 배지 옆 돋보기(`#v2aTopSearch`)는 `body[data-v2a-view="search"]`(단지 검색), 하단 `관심 단지`·`건의하기`는 `watch`·`feedback` 전용 화면을 연다. `살 수 있는 집`·`버틸 수 있는 집` 상단 우측 돋보기(`#v2aSubSearch`)도 `search` 로 연결되고, 모든 새 화면도 `#v2aSubBar`(← 홈) + `history.pushState/popstate` 로 물리 뒤로가기 시 홈 복귀한다. 검색 응답(`POST /api/feedback` 은 `feedback` 화면의 전용 폼에서도 같은 형식으로 전송) 외 새 트래킹 이벤트는 없다. 지역 선택은 경기(`GYEONGGI`)·인천(`INCHEON`)을 분리하고 시·군·구 다중 선택(`sggs`)을 조건(`jikno_saved_condition.sggs`)·URL(`?sggs=a,b`)·`jikno_filter_state` 에 함께 저장한다. 구 저장값·기존 링크의 `?reg=METRO` 는 경기+인천 둘 다 선택으로 해석하고, 경기+인천이 함께 선택되면 다시 `reg=METRO` 로 정규화한다.
- 내 조건 레이더의 '요약 + 링크 복사' 버튼은 기존 `shareOrCopyLink`를 거쳐 `share_link`로 집계된다. 2027-01-01 추가한 `share_click`은 공유·저장 버튼마다 `slot`·`kind`만 보내 어느 자리의 공유가 먹히는지 본다(`shareFlexReport`·`saveFlexReportImage`·`copyFlexReportText`·`copyFlexCompareLink`·`copyConditionLink`·`shareSheetLink`·`copyConditionSummary`·내집 순위 카드 저장/공유). 단지명·금액·등급은 보내지 않는다. 2027-01-02부터 결과가 나오는 순간의 공유 CTA를 추가했다 — 입력 완료 직후 홈 대시보드 `내 생존 등급 공유`(`slot`: `home_verdict`), `버틸 수 있는 집` 요약의 같은 버튼(`slot`: `survive_verdict`), `내집 분석`의 `우리집 등수 카드 공유`(`slot`: `myhome_rank`). 문구는 화면에 보이는 실계산값(진짜 남는 돈·부담률·가능 단지 수)과 브랜드 한 줄 `대출이 되는 집보다, 매달 마음이 편한 집.`, 그리고 `utm_source=share&utm_campaign=verdict`(등수 카드는 `rank_card`, 조건 링크는 `condition_link`) 링크만 담고 현금·연봉 금액은 넣지 않는다. 성적표 공유 문구(`buildFlexShareText`)와 내집 순위 공유 문구에도 같은 브랜드 한 줄을 붙이고, 성적표 이미지 네이티브 공유에는 링크까지 함께 보낸다. 내집 순위 공유 링크(`?rank=<cid>&utm_source=share&utm_campaign=rank_card`)에도 `utm_source=share`를 넣어 공유 유입이 `share`로 집계되게 했다.
- `flex_*` 이벤트 props는 `grade`(등급 한 글자 `s`/`a`/`b`/`c`/`d`)와 선택 항목만 보낸다. 현금·연소득·실부담 금액과 단지명은 이미지·문구·이벤트 어디에도 넣지 않는다(서버가 소문자화).
- 등급표 공유 문구의 링크(`https://apt-radar-5gh.pages.dev/?utm_source=share&utm_campaign=max_card`)로 들어온 방문은 기존 `visit` 이벤트의 `source` 값(`share`)으로 그대로 집계된다 — `cnt:YYYY-MM-DD:visit:src:share`, `ucnt:YYYY-MM-DD:visit`에 포함. 별도 출처 목록 없이 `utm_source` 값을 그대로 쓰므로 추가 설정은 없다.
- `utm_campaign`이 붙은 방문은 `visit` 이벤트의 `campaign` prop으로도 함께 집계된다 — `cnt:YYYY-MM-DD:visit:campaign:max_card` / `compare_link` / `detail_to_tier`.
- **임장 준비팩**(`/apt/{cid}.html`의 `이 집, 임장 준비하기` CTA → 시트)은 로그인·외부 API·서버 업로드 없이 동작한다. 체크 결과는 그 브라우저의 `localStorage`(`naejipcut_imjang_v1`)에만 저장하고, 이벤트 props에는 `from`(cta/hash)만 보낸다. 단지명·금액·체크 내용은 보내지 않는다. 같은 브라우저는 메인 앱과 같은 익명 ID(`jikno_radar_anon`)를 쓰고 `?radar_self=1` 제외를 그대로 따른다.
- **임장 2단계(저장·비교·판단)**는 같은 `naejipcut_imjang_v1`에 단지별 `saved`(임장 대상), `memo`(한 줄 메모), 표시용 메타 스냅샷(단지명·지역·면적·추정 실부담·월 원리금·전세가율·급매 점수)만 브라우저에 저장한다. 판단은 체크리스트·입력 조건 기준의 규칙 기반 참고 분류이며 투자·매수 자문이 아니다. `imjang_save`·`imjang_compare_open`·`imjang_judge_copy` props에는 `action`·`from`·`count`만 보내고 **메모 문구·현금·금액·단지명은 보내지 않는다**. 메인 앱의 `임장 비교·판단` 진입 바는 저장·체크한 임장 단지가 1곳 이상일 때만 보인다.
- **생활 제휴(2026-12-29 · 모두이사 무료 견적 · 2주 테스트)**는 결과 화면 단지 상세 시트의 `07. 임장 준비팩` 바로 아래 카드 1칸이었다(`slot`: `imjang_below`). 2026-12-30 하이브리드 개편으로 `01. 실부담금 내역` 바로 아래로 올라갔다가, **2026-12-31 상단 [리서치 카드 저장·공유] 버튼 바와 함께 걷어내고 결과 시트 맨 아래(`07. 임장 준비팩` 아래 원래 버튼 4개·안내문 다음)로 되돌렸다** — 웜 크림 컴팩트 배너 1칸 그대로이며 `slot`: `imjang_below`로 집계한다(같은 `cpa_click` 이벤트 · `partner`: `modooisa` · `campaign`: `naejipcut_cpa_2wk`, PR #63 2주 테스트 기준과 같은 자리). 링크는 고정 주소(`https://dbdbdeep.com/ma/link.php?lncd=S00280362TC06187025T`, `target=_blank` · `rel=noopener noreferrer sponsored`)만 쓰며, 내집컷에 입력한 연봉·현금·지역·단지명은 URL 파라미터·요청 본문 어디로도 제휴사에 넘기지 않는다. 클릭은 `cpa_click`으로 `partner`·`slot`·`campaign` 태그만 익명 집계한다. 배너 안에 `광고 · 제휴 링크` 라벨을 첫머리에 두고, 공정위 경제적 이해관계 문구를 `이 링크로 상담을 신청하면 내집컷이 수수료를 받아요. (마케팅이즈 이벤트 참여)`로 12px 이상 크기로 표시하며, 배너 아래 한 줄로 `연봉·현금·지역·단지명 전달 없음 · 이름·연락처는 모두이사에서 직접 입력`을 안내한다(2026-12-30 직노님 결정으로 '광고 · 제휴 링크'를 첫머리에 명시). 팝업·깜빡임·움직이는 표기는 쓰지 않는다. 상단 2버튼 바·상단 배너는 중복이라 제거하고, 하단 원래 버튼 4개(`관심 단지 저장`·`리서치 카드 저장`·`이 단지 비교 담기`·`이 단지·내 조건 공유하기`)와 안내문은 그대로 유지한다. 2027-01-01 제목을 `계약 전 이사 견적 미리 확인 →`로 다듬고, `내집 분석` 갈아타기 계산기 아래에도 같은 배너를 ids 없이 복제해 두었다(`slot`: `myhome_tradeup_below`, 같은 `cpa_click`·`partner`·`campaign`, 공정위 문구·개인정보 미전달 한 줄 그대로). 2027-01-02에는 결과가 보이는 자리 하단으로 맥락형 배치를 넓혔다 — `버틸 수 있는 집` 요약 카드 바로 아래(`slot`: `survive_below`, 제목 `후보 집 골랐다면, 계약 전 이사 견적 미리 확인 →`), `청약 캘린더` 상세의 공고 안내 아래(`slot`: `apply_below`, 제목 `청약 당첨 후 입주 준비, 이사 견적 미리 확인 →`), `내집 분석` 갈아타기 아래 복제 배너(`slot`: `myhome_tradeup_below`, 제목 `갈아탈 집 정했다면, 계약 전 이사 견적 미리 확인 →`). 제목만 자리 맥락에 맞추고 고정 제휴 링크·`광고 · 제휴 링크` 라벨·공정위 문구·개인정보 미전달 한 줄은 원본 배너를 ids 없이 그대로 복제해 쓴다.
- **배우자·친구와 조건 비교하기**는 `flex_copy`(`mode: compare`)로 집계한다. 복사되는 링크는 `mode`·`reg`·`goal`·`hh300` 맥락과 `utm_source=share&utm_campaign=compare_link`만 담고, **현금·연소득·실부담 금액과 단지명은 링크·문구 어디에도 넣지 않는다**(금액 비공개 기본).
- 상세 페이지(`/apt/{cid}.html`)의 **등급 체크 CTA**는 `?mode=LIVE&reg={지역}&cash={이 단지 필요 실부담}&goal=MAX&hh300={0|1}&utm_source=apt_detail&utm_campaign=detail_to_tier`로 메인 화면을 연다. `cash`는 사용자의 입력 금액이 아니라 그 단지의 공개된 필요 실부담을 미리 채우는 값이며, 유입은 `visit`의 `source=apt_detail`·`campaign=detail_to_tier`로 집계된다.
- **예산×지역 SEO 랜딩 페이지**(`/list/{slug}`, 예: `/list/seoul-3eok`)의 `내 정확한 등급·성적표 계산하기` CTA는 `?mode=LIVE&reg={지역}&cash={예산}&goal=MAX&houses=1&hh300=1&inc=0&first={0|1}&utm_source=seo_list&utm_campaign=budget_region_landing`로 메인 화면을 연다. 유입은 `visit`의 `source=seo_list`·`campaign=budget_region_landing`으로 자동 집계된다(새 이벤트 없음).
- **배우자·친구와 조건 비교하기** 링크는 조건·등급별 정적 공유 페이지(`/compare/{reg}-{mode}[-{grade}]`)를 가리킨다. 링크 미리보기(OG)는 그 페이지의 `og:title`/`og:description`/`og:image`(`/og/compare-{grade|default}.png`)가 담당하고, 브라우저에서 열면 같은 쿼리(`utm_source=share&utm_campaign=compare_link`)를 그대로 들고 메인 앱으로 이동한다. 공유 페이지는 `noindex`이며 사이트맵에는 넣지 않는다.

## 한 번만 필요한 Cloudflare 설정

Pages 프로젝트(apt-radar) 설정에서:

1. KV 네임스페이스를 만들고 바인딩 이름 `RADAR_EVENTS`로 연결한다. Production과 Preview 모두.
2. 환경 변수 `RADAR_ADMIN_TOKEN`에 임의의 긴 문자열을 넣는다. Production과 Preview 모두.

설정 전에는 이벤트가 저장되지 않고, 앱 동작에는 영향이 없다.

## 자기 방문 제외

본인 브라우저에서 `https://apt-radar-5gh.pages.dev/?radar_self=1`을 한 번 열면 그 브라우저는 집계에서 빠진다. 해제는 `?radar_self=0`.

## 집계 조회

```bash
curl -H "x-radar-admin: <RADAR_ADMIN_TOKEN>" \
  "https://apt-radar-5gh.pages.dev/api/event?from=2026-12-20&to=2027-01-02"
```

응답 키 예: `ucnt:2026-12-20:visit`(그날 고유 방문자), `cnt:2026-12-20:visit:src:threads`(출처별 방문),
`ucnt:2026-12-20:input_complete`(그날 고유 입력 완료자), `cnt:2026-12-20:preset_click:preset:cash2_inc6`(프리셋별 클릭 수).

## 한계

- KV는 최종 일관성이라 동시 접속이 몰리면 카운트가 조금 누락될 수 있다. 2주 검증 규모에서는 허용한다.
- Cloudflare KV 무료 한도는 하루 쓰기 1,000회다. 이벤트 1건이 여러 카운터 키를 갱신하므로 방문이 많아지면 쓰기 한도에 먼저 닿을 수 있다. 한도에 닿으면 그 뒤 이벤트는 저장되지 않는다(앱 동작에는 영향 없음).
- 브라우저를 바꾸거나 저장 공간을 지우면 새 사용자로 센다. 재방문율은 실제보다 낮게 나올 수 있다.

## 건의사항 접수 (`/api/feedback`)

앱 하단 탭의 **건의하기**로 남긴 기능 건의·데이터 오류·기타 의견을 로그인 없이 받는다.
이벤트 집계와 같은 KV(`RADAR_EVENTS`)와 환경 변수(`RADAR_ADMIN_TOKEN`)를 그대로 쓴다.

### POST /api/feedback

요청 본문(JSON, 8KB 이하):

```json
{
  "category": "feature",
  "content": "단지 카드에서 실거래가가 오래됐을 때 표시가 있으면 좋겠어요",
  "context": "조건: 실거주 · 전국 · 3억 이하 | 단지: 해운대구 중동 해운대힐스테이트위브 | 화면: 맞춤 찾기",
  "anon": "브라우저 익명 ID (선택)"
}
```

- `category`: `feature`(기능 건의) / `data`(데이터 오류) / `other`(기타)만 허용
- `content`: 정리 후 2~500자. 제어문자·제로폭 문자·HTML 태그는 서버에서 제거한다.
- `context`: 현재 조건 요약·열어 둔 단지·화면 이름(선택, 300자까지)
- 같은 출처(`origin`)에서 온 요청만 받는다.

| 응답 | 의미 |
|---|---|
| `202 {stored:true, notified:true\|false, id}` | 저장 완료(텔레그램 설정 시 `notified:true`) |
| `202 {stored:false, reason:"kv_not_bound", notified}` | KV 바인딩 없음. 텔레그램만 설정돼 있으면 알림은 나간다 |
| `400 {stored:false, reason:"bad_json\|bad_category\|bad_content"}` | 형식·유형·글자 수 오류 |
| `403 {stored:false, reason:"bad_origin"}` | 다른 출처 |
| `413 {stored:false, reason:"bad_size"}` | 본문 8KB 초과 |
| `429 {stored:false, reason:"rate_limited"}` | 같은 IP·익명 ID로 60초 안에 다시 보냄, 또는 하루 10건 초과 |

저장 키:

- `fb:{KST YYYY-MM-DD}:{epoch_ms}_{rand}` — 건의 1건(JSON), 보관 `180일`
- `fb_rl:{sha256(IP 또는 익명ID)}` — 60초 쿨다운 표시
- `fb_cnt:{KST 날짜}:{해시}` — 하루 접수 수(2일 보관, 10건 제한)

원문 IP·익명 ID는 저장하지 않고, 레코드에는 익명 ID 해시 앞 12자만 남긴다.

### 텔레그램 즉시 알림 (선택)

Cloudflare Pages 프로젝트(apt-radar) 설정 → 환경 변수에 아래 둘을 추가하면 새 건의가 들어올 때마다 텔레그램으로 알림이 온다. Production과 Preview 모두.

1. `TELEGRAM_BOT_TOKEN`: 텔레그램 `@BotFather`에서 `/newbot`으로 봇을 만들고 받은 토큰
2. `TELEGRAM_CHAT_ID`: 알림을 받을 개인 DM 또는 채널의 chat id (봇을 채널 관리자로 추가한 뒤 `https://api.telegram.org/bot<토큰>/getUpdates`에서 확인)

- 알림 문구: 구분(카테고리), 내용, 참고(조건·단지·화면), 접수 시각(KST)
- 텔레그램 호출이 실패해도 건의 접수 결과에는 영향을 주지 않는다.

### 관리자 조회

```bash
curl -H "x-radar-admin: <RADAR_ADMIN_TOKEN>" \
  "https://apt-radar-5gh.pages.dev/api/feedback?days=14&limit=100"
```

- `days`: 최근 N일(기본 14, 1~90), `limit`: 최대 건수(기본 100, 1~500)
- 헤더가 `RADAR_ADMIN_TOKEN`과 일치하지 않으면 `401 {error:"unauthorized"}`
- 응답: `{days, from, to, count, items:[{id, date, ts, category, categoryLabel, content, context, anon}]}` (최신순)
- `dist/`의 새 번들 크기에는 영향이 없다(정적 파일 추가 없음).
