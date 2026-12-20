# 아파트 레이더 2주 검증 이벤트 기록

검증 기간 2026-12-20 ~ 2027-01-02 동안 방문·입력·저장·재방문을 익명으로 집계한다.

## 방식

- 외부 분석 서비스 가입 없이 Cloudflare Pages Functions(`/api/event`) + KV에 자체 집계한다.
- 현금·연소득 정확한 금액은 전송·저장하지 않는다. 구간만 기록한다.
  - 현금 구간: `lt1eok`(1억 미만) / `1to3eok` / `3to5eok` / `gte5eok`
  - 연소득 구간(만원): `lt5000` / `5000to10000` / `10000to15000` / `gte15000`
  - 결과 수 구간: `0` / `1to10` / `11plus`
- 익명 ID는 브라우저 localStorage에만 두고, 서버에는 해시값만 저장해 일별 고유 사용자 수를 센다.
- 내 조건(현금·연소득 등)은 지금처럼 브라우저에만 저장된다.

## 이벤트 11개

| 이벤트 | 발생 지점 |
|---|---|
| `visit` | 앱 진입 (utm_source·기기 구분) |
| `input_start` | 조건 패널 첫 조작 |
| `input_complete` | "조건 적용하고 단지 목록 보기" 클릭 (금액 구간 포함) |
| `result_view` | 같은 클릭 시 결과 수 구간 |
| `empty_result` | 결과가 0개일 때 |
| `card_click` | 단지 카드 클릭 |
| `save_condition` | 내 조건 저장 성공 |
| `save_card` | 리서치 카드 저장 클릭 |
| `share_link` | 링크 복사·공유 클릭 |
| `return_visit` | 저장 조건이 있는 브라우저가 다른 날 재방문 (경과일 구간 포함) |
| `new_homes_view` | 재방문 시 새로 열린 집 배너 확인 |

- 내 조건 레이더의 '요약 + 링크 복사' 버튼은 기존 `shareOrCopyLink`를 거쳐 `share_link`로 집계된다(새 이벤트 없음).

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
`ucnt:2026-12-20:input_complete`(그날 고유 입력 완료자).

## 한계

- KV는 최종 일관성이라 동시 접속이 몰리면 카운트가 조금 누락될 수 있다. 2주 검증 규모에서는 허용한다.
- Cloudflare KV 무료 한도는 하루 쓰기 1,000회다. 이벤트 1건이 여러 카운터 키를 갱신하므로 방문이 많아지면 쓰기 한도에 먼저 닿을 수 있다. 한도에 닿으면 그 뒤 이벤트는 저장되지 않는다(앱 동작에는 영향 없음).
- 브라우저를 바꾸거나 저장 공간을 지우면 새 사용자로 센다. 재방문율은 실제보다 낮게 나올 수 있다.
