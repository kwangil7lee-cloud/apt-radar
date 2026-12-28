#!/usr/bin/env python3
"""내집컷 '오늘의 변동' 웹 푸시 발송 스크립트 (0원 · Cloudflare Pages Function 호출)

매일 08:30 변화 알람(radar_daily_alert.py)과 같은 기준으로
'어제 스냅샷(prev_radar_snapshot.json)' 대비 '오늘 dist/data.js' 의 변동 단지 수를 세고,
변동이 1곳 이상일 때만 POST {SITE_URL}/api/push/send (x-radar-admin: RADAR_ADMIN_TOKEN) 를 호출한다.

중요
  - 이 스크립트는 스냅샷을 갱신하지 않는다.
    radar_daily_alert.py 가 prev_radar_snapshot.json 을 덮어쓰기 *전에* 실행해야
    '어제 대비 오늘 변동'이 계산된다(제안 워크플로: drafts/webpush_workflow_snippet.yml).
  - VAPID 비밀키는 이 스크립트에도 저장소에도 없다. Cloudflare Pages 환경변수에만 둔다.
  - 변동 0곳이면 발송 호출 자체를 하지 않는다.

변동 판정(radar_daily_alert.py 와 같은 규칙)
  - KB 일반가(sale) 변동: 하락 → drops · 상승 → surges
  - 일반가가 그대로일 때 신규 실거래(rt_amt 변화): sig DROP → drops · sig SURGE → surges
  - 신규 편입 단지: sig SURGE & 실거래 > 0 → surges · score >= 88 → drops
  - 전세가율(j_ratio) 80% 이상 신규 돌파 → warns
  건수(count) = 위 셋 중 하나라도 해당하는 '서로 다른 단지 수'(중복 제거)

실행
  python3 scripts/send_daily_push.py --dry-run
  RADAR_ADMIN_TOKEN=... python3 scripts/send_daily_push.py
  python3 scripts/send_daily_push.py --count 12 --dry-run      # 건수 직접 지정
  python3 scripts/send_daily_push.py --data-js dist/data.js --snapshot prev_radar_snapshot.json
"""
import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
DEFAULT_SITE_URL = "https://apt-radar-5gh.pages.dev"
SEND_PATH = "/api/push/send"
DATA_PREFIX = "window.FULL_ROWS="
DATA_SUFFIX = ";if(window.onFullRowsLoaded)"
MAX_LOOPS = 20


def kst_today():
    return datetime.now(KST).strftime("%Y-%m-%d")


def load_rows(path):
    """dist/data.js 에서 window.FULL_ROWS 배열을 읽는다(radar_daily_alert.py 와 같은 파서)."""
    if not os.path.exists(path):
        raise FileNotFoundError("데이터 파일 없음: %s" % path)
    raw = open(path, encoding="utf-8").read()
    if DATA_PREFIX not in raw:
        raise ValueError("FULL_ROWS 형식이 아닙니다: %s" % path)
    json_str = raw.split(DATA_PREFIX, 1)[1].split(DATA_SUFFIX, 1)[0]
    return json.loads(json_str)


def load_snapshot(path):
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def build_cur_map(rows):
    cur_map = {}
    for d in rows:
        cur_map[d[0]] = {
            "cid": d[0],
            "grp": d[1],
            "sgg": d[2],
            "emd": d[3],
            "nm": d[4],
            "sale": d[6],
            "j_ratio": d[8],
            "score": d[13],
            "sig": d[17],
            "rt_date": d[23],
            "rt_amt": d[24],
        }
    return cur_map


def compute_changes(rows, prev_map):
    """어제 스냅샷 대비 오늘 바뀐 단지 수를 센다(부작용 없음 · 스냅샷을 쓰지 않는다)."""
    prev_map = prev_map or {}
    cur_map = build_cur_map(rows)
    changed = {}
    drops = 0
    surges = 0
    warns = 0

    for cid, c in cur_map.items():
        p = prev_map.get(cid)
        if not p:
            # 신규 편입 단지 중 급매 88점 이상 또는 상한돌파 실거래만 포착(radar_daily_alert.py 와 동일)
            if c["sig"] == "SURGE" and (c["rt_amt"] or 0) > 0:
                surges += 1
                changed[cid] = 1
            elif (c["score"] or 0) >= 88:
                drops += 1
                changed[cid] = 1
            continue

        hit = False
        prev_sale = p.get("sale") or 0
        # 1) KB 일반가 변동
        if prev_sale > 0 and c["sale"] != prev_sale:
            if c["sale"] < prev_sale:
                drops += 1
            else:
                surges += 1
            hit = True
        # 2) 신규 실거래 포착 감지(일반가가 그대로일 때)
        elif (c["rt_amt"] or 0) > 0 and c["rt_amt"] != (p.get("rt_amt") or 0):
            if c["sig"] == "DROP":
                drops += 1
                hit = True
            elif c["sig"] == "SURGE":
                surges += 1
                hit = True
        # 3) 전세가율 80% 위험선 신규 돌파
        if (p.get("j_ratio") or 0) < 80.0 and (c["j_ratio"] or 0) >= 80.0:
            warns += 1
            hit = True
        if hit:
            changed[cid] = 1

    return {
        "count": len(changed),
        "drops": drops,
        "surges": surges,
        "warns": warns,
        "cids": sorted(changed.keys()),
    }


def fmt_count(n):
    return "{:,}".format(int(n))


def build_payload(count, date, site_url):
    """서버(functions/api/push/send.js buildDailyPushPayload)와 같은 문구 미리보기."""
    ymd = date.replace("-", "")
    base = (site_url or DEFAULT_SITE_URL).rstrip("/")
    return {
        "title": "내집컷 · 오늘의 변동",
        "body": "새로 %s곳이 갱신됐어요. 내 조건 기준으로 확인해 보세요." % fmt_count(count),
        "url": base + "/?utm_source=webpush&utm_campaign=daily_change&utm_content=" + ymd,
        "tag": "naejipcut-daily-change-" + date,
    }


def post_send(site_url, token, body, timeout=20):
    import requests  # 발송할 때만 필요(드라이런은 requests 없이도 동작)

    url = (site_url or DEFAULT_SITE_URL).rstrip("/") + SEND_PATH
    headers = {"x-radar-admin": token, "content-type": "application/json", "accept": "application/json"}
    return requests.post(url, json=body, headers=headers, timeout=timeout)


def main(argv=None):
    ap = argparse.ArgumentParser(description="내집컷 '오늘의 변동' 웹 푸시 발송 (변동 > 0곳일 때만)")
    ap.add_argument("--dry-run", action="store_true", help="계산 결과와 문구만 출력하고 발송 호출은 하지 않는다")
    ap.add_argument("--count", type=int, default=None, help="오늘의 변동 건수를 직접 지정(계산 생략)")
    ap.add_argument("--data-js", default=os.path.join("dist", "data.js"), help="오늘 데이터 (기본 dist/data.js)")
    ap.add_argument("--snapshot", default="prev_radar_snapshot.json", help="어제 기준 스냅샷 (기본 prev_radar_snapshot.json)")
    ap.add_argument("--site-url", default=os.environ.get("SITE_URL", DEFAULT_SITE_URL), help="사이트 주소")
    ap.add_argument("--date", default="", help="YYYY-MM-DD (기본 KST 오늘)")
    ap.add_argument("--timeout", type=float, default=20, help="HTTP 타임아웃 초")
    args = ap.parse_args(argv)

    date = args.date if (args.date and len(args.date) == 10) else kst_today()

    # 1) 오늘의 변동 건수
    detail = None
    if args.count is not None:
        count = max(0, int(args.count))
    else:
        try:
            rows = load_rows(args.data_js)
        except Exception as e:  # noqa: BLE001
            print("데이터를 읽지 못했습니다: %s" % e, file=sys.stderr)
            return 1
        prev_map = load_snapshot(args.snapshot)
        if prev_map is None:
            print("기준 스냅샷이 없습니다(%s). 첫 실행은 발송을 건너뜁니다." % args.snapshot)
            return 0
        detail = compute_changes(rows, prev_map)
        count = detail["count"]

    if count <= 0:
        print("[%s] 오늘의 변동 0곳 → 웹 푸시 발송 생략" % date)
        return 0

    payload = build_payload(count, date, args.site_url)
    if detail is not None:
        print("[%s] 오늘의 변동 %s곳 (하락·급매 %d · 상승·돌파 %d · 전세가율 80%% %d)" % (
            date, fmt_count(count), detail["drops"], detail["surges"], detail["warns"]))
    else:
        print("[%s] 오늘의 변동 %s곳 (직접 지정)" % (date, fmt_count(count)))
    print("  문구: %s — %s" % (payload["title"], payload["body"]))
    print("  링크: %s" % payload["url"])

    if args.dry_run:
        print("dry-run: 발송 호출을 하지 않았습니다.")
        return 0

    token = (os.environ.get("RADAR_ADMIN_TOKEN") or "").strip()
    if not token:
        print("RADAR_ADMIN_TOKEN 환경변수가 없습니다. Cloudflare Pages 의 RADAR_ADMIN_TOKEN 과 같은 값을 넣어 주세요.", file=sys.stderr)
        return 2

    # 2) 발송 호출 — 무료 요금제 subrequest 한도(45명/회)에 걸리면 nextSkip 으로 이어 보낸다
    skip = 0
    total_sent = 0
    total_removed = 0
    total_failed = 0
    for _ in range(MAX_LOOPS):
        body = {"count": count, "date": date, "skip": skip}
        try:
            resp = post_send(args.site_url, token, body, timeout=args.timeout)
        except Exception as e:  # noqa: BLE001
            print("발송 호출 실패: %s" % e, file=sys.stderr)
            return 1
        try:
            data = resp.json()
        except Exception:  # noqa: BLE001
            data = {}

        if resp.status_code == 503 and data.get("error") == "vapid_not_configured":
            print("VAPID 환경변수가 아직 설정되지 않아 발송을 건너뜁니다(Cloudflare Pages 환경변수 확인).")
            return 0
        if resp.status_code != 200 or not data.get("ok"):
            print("발송 API 오류 HTTP %s: %s" % (resp.status_code, json.dumps(data, ensure_ascii=False)[:300]), file=sys.stderr)
            return 1
        if data.get("skipped") == "no_changes":
            print("서버가 변동 0곳으로 판단해 발송을 건너뛰었습니다.")
            return 0

        total_sent += int(data.get("sent") or 0)
        total_removed += int(data.get("removed") or 0)
        total_failed += int(data.get("failed") or 0)
        deferred = int(data.get("deferred") or 0)
        print("발송 회차 %d: 구독자 %s명 · 처리 %s · 발송 %s · 만료 정리 %s · 실패 %s · 남음 %s" % (
            _ + 1, fmt_count(data.get("subscribers") or 0), fmt_count(data.get("processed") or 0),
            fmt_count(data.get("sent") or 0), fmt_count(data.get("removed") or 0),
            fmt_count(data.get("failed") or 0), fmt_count(deferred)))
        if data.get("done") or deferred <= 0:
            break
        nxt = int(data.get("nextSkip") or skip)
        if nxt <= skip:
            break
        skip = nxt

    print("완료: 발송 %s명 · 만료 정리 %s · 실패 %s" % (fmt_count(total_sent), fmt_count(total_removed), fmt_count(total_failed)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
