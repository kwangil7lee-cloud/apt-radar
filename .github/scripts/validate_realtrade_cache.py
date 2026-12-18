#!/usr/bin/env python3
"""realtrade_weekly_cache.json 구조 검증.

threads-briefing 의 실제 캐시는 실거래 레코드(dict)로 이루어진 비어 있지 않은
JSON 배열이다. HTTP 오류 본문("404: Not Found" 등)이나 빈 응답이 캐시를
덮어쓰지 못하도록, 동기화 워크플로는 이 검증을 통과한 경우에만 캐시를 교체한다.

종료 코드: 0 = 유효, 1 = 유효하지 않음, 2 = 사용법 오류
"""
import json
import sys

REQUIRED_FIELDS = ("trade_key", "region_name", "apt_nm", "deal_ymd", "deal_amt")


def validate(path):
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
    except Exception as e:  # JSONDecodeError, UnicodeDecodeError, OSError
        return False, f"JSON 파싱 실패: {e}"

    if not isinstance(data, list):
        return False, f"최상위가 JSON 배열이 아닙니다 (type={type(data).__name__})"
    if len(data) == 0:
        return False, "JSON 배열이 비어 있습니다"

    valid = 0
    bad = 0
    for row in data:
        if not isinstance(row, dict) or not all(row.get(k) for k in REQUIRED_FIELDS):
            bad += 1
            continue
        ymd = str(row.get("deal_ymd")).strip()
        if len(ymd) != 8 or not ymd.isdigit():
            bad += 1
            continue
        try:
            if int(row.get("deal_amt")) <= 0:
                bad += 1
                continue
        except (TypeError, ValueError):
            bad += 1
            continue
        valid += 1

    if valid == 0:
        return False, "유효한 실거래 레코드가 하나도 없습니다"
    if bad > max(10, int(valid * 0.05)):
        return False, f"형식이 잘못된 레코드가 너무 많습니다 (valid={valid}, bad={bad})"
    return True, f"유효 레코드 {valid}건, 형식 불일치 {bad}건"


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("usage: validate_realtrade_cache.py <path>", file=sys.stderr)
        sys.exit(2)
    ok, msg = validate(sys.argv[1])
    if ok:
        print(f"✅ realtrade cache valid: {msg}")
        sys.exit(0)
    print(f"❌ realtrade cache invalid: {msg}", file=sys.stderr)
    sys.exit(1)
