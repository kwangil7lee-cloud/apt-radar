#!/usr/bin/env python3
"""내집컷 청약 캘린더 — 청약홈 분양정보 수집 → dist/applyhome.json (서버비 0원 · 표준 라이브러리만).

공공데이터포털 「한국부동산원_청약홈 분양정보 조회 서비스」(data.go.kr 15098547) 연동
  https://api.odcloud.kr/api/ApplyhomeInfoDetailSvc/v1

수집 흐름
  1) APT 분양 공고(getAPTLttotPblancDetail) — 모집공고일 최근 45일 ~ 오늘
  2) 공고별 주택형 상세(getAPTLttotPblancMdl) — 분양가(LTTOT_TOP_AMOUNT)·전용면적·공급세대수
     → 공고별 최소/최대 분양가 · 84㎡ 대표가 · 계약금 20% 추정 계산
  3) APT 무순위/잔여세대(줍줍) 공고(getRemndrLttotPblancDetail) — 모집공고일 최근 30일
  4) 진행 중/접수 임박 순 → 최근 공고 순으로 정렬해 dist/applyhome.json 저장

인증키
  APPLYHOME_API_KEY 가 있으면 우선 사용하고, 없으면 MOLIT_API_KEY 로 대체합니다.
  인증키 값은 로그·출력·예외 메시지에 절대 찍지 않습니다(마스킹).

실행
  python3 scripts/fetch_applyhome.py                    # dist/applyhome.json 갱신
  python3 scripts/fetch_applyhome.py --out dist/applyhome.json --timeout 20

실패 처리
  키 미설정 · 네트워크 오류 · API 오류로 수집하지 못하면 기존 파일을 덮어쓰지 않고
  로그만 남긴 채 정상 종료(exit 0)합니다. 파일이 아예 없으면 빈 스키마만 만들어 둡니다.
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))

API_BASE = "https://api.odcloud.kr/api/ApplyhomeInfoDetailSvc/v1"
OP_APT_DETAIL = "getAPTLttotPblancDetail"
OP_APT_MDL = "getAPTLttotPblancMdl"
OP_REMNDR_DETAIL = "getRemndrLttotPblancDetail"

APT_LOOKBACK_DAYS = 45
REMNDR_LOOKBACK_DAYS = 30
PER_PAGE = 100
MAX_PAGES = 10
MAX_MODEL_PAGES = 2
MAX_MODEL_FETCH = 80
DEFAULT_TIMEOUT = 20.0
RETRIES = 2
USER_AGENT = "naejipcut-applyhome/1.0 (+https://apt-radar-5gh.pages.dev)"

KEY_ENV_NAMES = ("APPLYHOME_API_KEY", "MOLIT_API_KEY")
MODELS_LIMIT = 8
TYPE84_MIN = 80.0
TYPE84_MAX = 90.0
DEPOSIT_RATE = 0.2

# 빈 스키마 — 수집 전·키 미설정·수집 실패 시 이 구조만 유지한다 (가짜 데이터 금지)
EMPTY_PAYLOAD = {"updated_at": None, "items": []}


class ApplyhomeError(RuntimeError):
    """청약홈 API 호출·응답 오류 (인증키 값은 넣지 않는다)."""


class MissingKeyError(ApplyhomeError):
    """APPLYHOME_API_KEY · MOLIT_API_KEY 둘 다 없음."""


# ════════════════════════════════════════════════════════════════════════
# 인증키 · 마스킹
# ════════════════════════════════════════════════════════════════════════
def mask_key(text, key=""):
    """로그·예외 메시지에서 인증키 값을 가린다(원문·URL 인코딩형 모두)."""
    s = "" if text is None else str(text)
    k = str(key or "").strip()
    if k:
        for cand in (k, urllib.parse.quote(k, safe=""), urllib.parse.quote_plus(k)):
            if cand and cand in s:
                s = s.replace(cand, "***")
    # serviceKey=... 형태가 남아 있으면 값 부분을 통째로 가린다
    s = re.sub(r"(serviceKey=)[^&\s\"']+", r"\1***", s)
    return s


def get_api_key(env=None):
    """(key, 환경변수이름). APPLYHOME_API_KEY 우선, 없으면 MOLIT_API_KEY."""
    env = os.environ if env is None else env
    for name in KEY_ENV_NAMES:
        v = str(env.get(name) or "").strip()
        if v:
            return v, name
    return "", ""


def encoded_key(key):
    """이미 URL 인코딩된 키(% 포함)는 그대로, 아니면 인코딩해서 serviceKey 에 붙인다."""
    k = str(key or "").strip()
    return k if "%" in k else urllib.parse.quote(k, safe="")


# ════════════════════════════════════════════════════════════════════════
# HTTP · 페이징
# ════════════════════════════════════════════════════════════════════════
def build_url(op, params, key):
    """odcloud v1 GET URL. cond[...] 키는 대괄호·콜론을 그대로 둔다."""
    parts = []
    for k, v in (params or {}).items():
        if v is None or v == "":
            continue
        parts.append(urllib.parse.quote(str(k), safe="[]:") + "=" + urllib.parse.quote(str(v), safe=""))
    parts.append("serviceKey=" + encoded_key(key))
    return API_BASE.rstrip("/") + "/" + str(op) + "?" + "&".join(parts)


def _http_get_json(url, timeout=DEFAULT_TIMEOUT):
    """odcloud OpenAPI GET -> JSON. 테스트에서 monkeypatch 하는 단일 지점."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read().decode("utf-8", errors="replace")
    return json.loads(raw)


def _rows_from_response(data, op):
    """odcloud 응답(dict) → data 배열. 오류 응답이면 ApplyhomeError."""
    if isinstance(data, list):
        return data
    if not isinstance(data, dict):
        raise ApplyhomeError("응답 형식이 올바르지 않습니다 (%s)" % op)
    if data.get("success") is False or ("error" in data and "data" not in data):
        msg = data.get("error") or data.get("message") or data.get("msg") or "API 오류"
        raise ApplyhomeError("%s 요청 실패: %s" % (op, str(msg)[:200]))
    if "OpenAPI_ServiceResponse" in data:  # 공공데이터포털 게이트웨이 오류 형식
        hdr = (data.get("OpenAPI_ServiceResponse") or {}).get("cmmMsgHeader") or {}
        raise ApplyhomeError("%s 요청 실패: %s %s" % (op, hdr.get("errMsg") or "", hdr.get("returnReasonCode") or ""))
    rows = data.get("data")
    if rows is None:
        return []
    if not isinstance(rows, list):
        raise ApplyhomeError("응답 data 가 배열이 아닙니다 (%s)" % op)
    return rows


def fetch_rows(op, conds, key, timeout=DEFAULT_TIMEOUT, page_size=PER_PAGE, max_pages=MAX_PAGES,
               http_get=None, retries=RETRIES, sleep=time.sleep, log=None):
    """한 오퍼레이션의 모든 페이지를 모아 행 배열로 돌려준다."""
    getter = http_get or _http_get_json
    rows = []
    page = 1
    while page <= max_pages:
        params = {"page": page, "perPage": page_size, "returnType": "JSON"}
        params.update(conds or {})
        url = build_url(op, params, key)
        data = None
        last_err = None
        for attempt in range(retries + 1):
            try:
                data = getter(url, timeout)
                last_err = None
                break
            except Exception as e:  # noqa: BLE001 — 네트워크·HTTP·JSON 오류 모두 재시도
                last_err = e
                if attempt < retries and sleep:
                    try:
                        sleep(0.8 * (attempt + 1))
                    except Exception:  # noqa: BLE001
                        pass
        if last_err is not None:
            raise ApplyhomeError("%s 호출 실패: %s" % (op, mask_key(str(last_err), key)))
        batch = _rows_from_response(data, op)
        if not batch:
            break
        rows.extend(batch)
        match = to_int(data.get("matchCount")) if isinstance(data, dict) else None
        if match is not None and len(rows) >= match:
            break
        if len(batch) < page_size:
            break
        page += 1
    return rows


# ════════════════════════════════════════════════════════════════════════
# 파싱 도우미
# ════════════════════════════════════════════════════════════════════════
def s_text(v):
    if v is None:
        return ""
    return re.sub(r"\s+", " ", str(v)).strip()


def to_int(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return int(v)
    s = str(v).strip().replace(",", "")
    if not s or s in ("-", "–", "−"):
        return None
    try:
        return int(float(s))
    except ValueError:
        return None


def to_float(v):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(",", "")
    if not s or s in ("-", "–", "−"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def parse_date(v):
    """'2026-11-20' · '20261120' · '2026.11.20 10:00' → 'YYYY-MM-DD' (없으면 None)."""
    s = s_text(v)
    if not s:
        return None
    m = re.match(r"^(\d{4})[-./]?(\d{1,2})[-./]?(\d{1,2})", s)
    if not m:
        return None
    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if not (1 <= mo <= 12 and 1 <= d <= 31):
        return None
    return "%04d-%02d-%02d" % (y, mo, d)


def to_ym(v):
    """'202703' · '2027-03' → '2027-03' (입주 예정 월)."""
    s = s_text(v)
    if not s:
        return None
    m = re.match(r"^(\d{4})[-./]?(\d{1,2})", s)
    if not m:
        return None
    y, mo = int(m.group(1)), int(m.group(2))
    if not (1 <= mo <= 12):
        return None
    return "%04d-%02d" % (y, mo)


def area_from_house_ty(house_ty):
    """주택형 '084.9772A' → 전용면적 84.9772(㎡)."""
    s = s_text(house_ty)
    m = re.match(r"^(\d+(?:\.\d+)?)", s)
    if not m:
        return None
    try:
        return round(float(m.group(1)), 4)
    except ValueError:
        return None


_REGION_PREFIXES = [
    ("서울", "서울"), ("부산", "부산"), ("대구", "대구"), ("인천", "인천"), ("광주", "광주"),
    ("대전", "대전"), ("울산", "울산"), ("세종", "세종"), ("경기", "경기"), ("강원", "강원"),
    ("충청북도", "충북"), ("충북", "충북"), ("충청남도", "충남"), ("충남", "충남"),
    ("전라북도", "전북"), ("전북", "전북"), ("전라남도", "전남"), ("전남", "전남"),
    ("경상북도", "경북"), ("경북", "경북"), ("경상남도", "경남"), ("경남", "경남"),
    ("제주", "제주"),
]


def normalize_region(name, address=""):
    """'서울특별시' → '서울' · '경기도' → '경기' 처럼 짧은 시·도 이름. 없으면 주소 앞머리에서 읽는다."""
    s = s_text(name)
    if s:
        short = re.sub(r"(특별자치시|특별자치도|특별시|광역시|도)$", "", s).strip()
        if short:
            return short
    a = s_text(address)
    for prefix, short in _REGION_PREFIXES:
        if a.startswith(prefix):
            return short
    return ""


def safe_url(v):
    u = s_text(v)
    return u if re.match(r"^https?://", u, re.I) else ""


def _earliest(*vals):
    xs = [v for v in vals if v]
    return min(xs) if xs else None


def _latest(*vals):
    xs = [v for v in vals if v]
    return max(xs) if xs else None


# ════════════════════════════════════════════════════════════════════════
# 주택형(models) · 가격
# ════════════════════════════════════════════════════════════════════════
def build_models(mdl_rows):
    """getAPTLttotPblancMdl 행 → 간략 주택형 배열(전용면적 오름차순, 최대 8개)."""
    out = []
    seen = set()
    for r in mdl_rows or []:
        if not isinstance(r, dict):
            continue
        ty = s_text(r.get("HOUSE_TY"))
        area = area_from_house_ty(ty)
        price = to_int(r.get("LTTOT_TOP_AMOUNT"))
        if price is None:
            price = to_int(r.get("SUPLY_AMOUNT"))
        general = to_int(r.get("SUPLY_HSHLDCO")) or 0
        special = to_int(r.get("SPSPLY_HSHLDCO")) or 0
        households = general + special
        key = (ty, area, price)
        if key in seen:
            continue
        seen.add(key)
        supply_area = to_float(r.get("SUPLY_AR"))
        out.append({
            "type": ty,
            "area": area,
            "supply_area": round(supply_area, 2) if supply_area is not None else None,
            "households": households if households > 0 else None,
            "price_man": price,
            "deposit20_man": int(round(price * DEPOSIT_RATE)) if price else None,
        })
    out.sort(key=lambda m: (m.get("area") if m.get("area") is not None else 9999.0, m.get("type") or ""))
    if len(out) > MODELS_LIMIT:
        out = _pick_models(out, MODELS_LIMIT)
    return out


def _pick_models(models, limit=MODELS_LIMIT):
    """8개를 넘으면 전체 범위를 고르게 덮도록 고르고, 84㎡ 대표가는 빠뜨리지 않는다."""
    n = len(models)
    if n <= limit:
        return models
    idx = set()
    for i in range(limit):
        idx.add(int(round(i * (n - 1) / float(limit - 1))))
    near = min(range(n), key=lambda i: abs((models[i].get("area") or 0) - 84.0))
    if near not in idx:
        middle = [i for i in sorted(idx) if 0 < i < n - 1]
        if middle:
            idx.remove(min(middle, key=lambda i: abs(i - near)))
        idx.add(near)
    return [models[i] for i in sorted(idx)][:limit]


def compute_prices(models):
    """모델 배열 → 최소/최대 분양가(만원) · 84㎡ 대표가 · 계약금 20% 추정."""
    prices = [m.get("price_man") for m in models or [] if m.get("price_man")]
    if not prices:
        return {"min_price_man": None, "max_price_man": None, "price84_man": None, "deposit20_man": None}
    p84 = [m.get("price_man") for m in models
           if m.get("price_man") and m.get("area") is not None and TYPE84_MIN <= m["area"] < TYPE84_MAX]
    price84 = max(p84) if p84 else None
    base = price84 if price84 else max(prices)
    return {
        "min_price_man": min(prices),
        "max_price_man": max(prices),
        "price84_man": price84,
        "deposit20_man": int(round(base * DEPOSIT_RATE)),
    }


# ════════════════════════════════════════════════════════════════════════
# 공고 → 아이템
# ════════════════════════════════════════════════════════════════════════
def _item_id(kind, hm, pn):
    return "%s-%s-%s" % (kind, hm or "x", pn or "0")


def build_apt_item(d, mdl_rows=None):
    """getAPTLttotPblancDetail 한 행(+ 주택형 행들) → 청약 캘린더 아이템."""
    if not isinstance(d, dict):
        return None
    hm = s_text(d.get("HOUSE_MANAGE_NO"))
    pn = s_text(d.get("PBLANC_NO"))
    name = s_text(d.get("HOUSE_NM"))
    if not (name or hm):
        return None
    models_all = build_models(mdl_rows or [])
    prices = compute_prices(models_all)
    rank1 = _earliest(
        parse_date(d.get("GNRL_RNK1_CRSPAREA_RCPTDE")),
        parse_date(d.get("GNRL_RNK1_ETC_GG_RCPTDE")),
        parse_date(d.get("GNRL_RNK1_ETC_AREA_RCPTDE")),
    ) or parse_date(d.get("RCEPT_BGNDE"))
    rank2 = _earliest(
        parse_date(d.get("GNRL_RNK2_CRSPAREA_RCPTDE")),
        parse_date(d.get("GNRL_RNK2_ETC_GG_RCPTDE")),
        parse_date(d.get("GNRL_RNK2_ETC_AREA_RCPTDE")),
    )
    return {
        "id": _item_id("apt", hm, pn),
        "kind": "apt",
        "name": name,
        "region": normalize_region(d.get("SUBSCRPT_AREA_CODE_NM"), d.get("HSSPLY_ADRES")),
        "address": s_text(d.get("HSSPLY_ADRES")),
        "total_supply": to_int(d.get("TOT_SUPLY_HSHLDCO")),
        "notice_date": parse_date(d.get("RCRIT_PBLANC_DE")),
        "special_date": parse_date(d.get("SPSPLY_RCEPT_BGNDE")),
        "rank1_date": rank1,
        "rank2_date": rank2,
        "end_date": parse_date(d.get("RCEPT_ENDDE")),
        "winner_date": parse_date(d.get("PRZWNER_PRESNATN_DE")),
        "contract_start": parse_date(d.get("CNTRCT_CNCLS_BGNDE")),
        "move_in": to_ym(d.get("MVN_PREARNGE_YM")),
        "min_price_man": prices["min_price_man"],
        "max_price_man": prices["max_price_man"],
        "price84_man": prices["price84_man"],
        "deposit20_man": prices["deposit20_man"],
        "url": safe_url(d.get("PBLANC_URL")),
        "models": models_all[:MODELS_LIMIT],
    }


def build_remndr_item(r):
    """getRemndrLttotPblancDetail 한 행 → 무순위/잔여세대(줍줍) 아이템."""
    if not isinstance(r, dict):
        return None
    hm = s_text(r.get("HOUSE_MANAGE_NO"))
    pn = s_text(r.get("PBLANC_NO"))
    name = s_text(r.get("HOUSE_NM"))
    if not (name or hm):
        return None
    start = _earliest(
        parse_date(r.get("GNRL_RCEPT_BGNDE")),
        parse_date(r.get("SUBSCRPT_RCEPT_BGNDE")),
    )
    end = _latest(
        parse_date(r.get("GNRL_RCEPT_ENDDE")),
        parse_date(r.get("SUBSCRPT_RCEPT_ENDDE")),
    )
    return {
        "id": _item_id("remndr", hm, pn),
        "kind": "remndr",
        "name": name,
        "region": normalize_region(r.get("SUBSCRPT_AREA_CODE_NM"), r.get("HSSPLY_ADRES")),
        "address": s_text(r.get("HSSPLY_ADRES")),
        "total_supply": to_int(r.get("TOT_SUPLY_HSHLDCO")),
        "notice_date": parse_date(r.get("RCRIT_PBLANC_DE")),
        "special_date": parse_date(r.get("SPSPLY_RCEPT_BGNDE")),
        "rank1_date": start,
        "rank2_date": None,
        "end_date": end,
        "winner_date": parse_date(r.get("PRZWNER_PRESNATN_DE")),
        "contract_start": parse_date(r.get("CNTRCT_CNCLS_BGNDE")),
        "move_in": to_ym(r.get("MVN_PREARNGE_YM")),
        "min_price_man": None,
        "max_price_man": None,
        "price84_man": None,
        "deposit20_man": None,
        "url": safe_url(r.get("PBLANC_URL")),
        "models": [],
    }


# ════════════════════════════════════════════════════════════════════════
# 상태 · 정렬
# ════════════════════════════════════════════════════════════════════════
STATUS_ORDER = {"receiving": 0, "upcoming": 1, "awaiting": 2, "closed": 3, "unknown": 4}


def item_start_date(it):
    """접수 시작일 = 특공·1순위·2순위 중 가장 이른 날(무순위는 접수 시작일)."""
    if it.get("kind") == "remndr":
        return it.get("rank1_date") or it.get("special_date") or it.get("end_date")
    return _earliest(it.get("special_date"), it.get("rank1_date"), it.get("rank2_date")) or it.get("end_date")


def item_status(it, today):
    """today(YYYY-MM-DD) 기준: receiving(접수중) | upcoming(접수 전) | awaiting(발표대기) | closed(마감) | unknown."""
    start = item_start_date(it)
    end = it.get("end_date") or start
    if not start and not end:
        return "unknown"
    if today < start:
        return "upcoming"
    if today <= end:
        return "receiving"
    w = it.get("winner_date")
    if w and today <= w:
        return "awaiting"
    return "closed"


def item_sort_key(it, today):
    """진행 중(마감 임박) → 접수 임박(D-N) → 발표 대기 → 최근 공고 순."""
    st = item_status(it, today)
    g = STATUS_ORDER.get(st, 4)
    name = it.get("name") or ""
    if st == "receiving":
        return (g, it.get("end_date") or "9999-12-31", name)
    if st == "upcoming":
        return (g, item_start_date(it) or "9999-12-31", name)
    if st == "awaiting":
        return (g, it.get("winner_date") or "9999-12-31", name)
    nd = str(it.get("notice_date") or "00000000").replace("-", "")
    try:
        ndn = -int(nd)
    except ValueError:
        ndn = 0
    return (g, ndn, name)


def sort_items(items, today):
    return sorted(items or [], key=lambda it: item_sort_key(it, today))


# ════════════════════════════════════════════════════════════════════════
# 수집 · 저장
# ════════════════════════════════════════════════════════════════════════
def _now_kst(now=None):
    if now is None:
        return datetime.now(KST)
    if now.tzinfo is None:
        return now.replace(tzinfo=KST)
    return now.astimezone(KST)


def build_payload(apt_items, remndr_items, now=None):
    now = _now_kst(now).replace(microsecond=0)
    today = now.strftime("%Y-%m-%d")
    items = sort_items(list(apt_items or []) + list(remndr_items or []), today)
    return {
        "version": 1,
        "updated_at": now.isoformat(),
        "updated_at_label": now.strftime("%Y-%m-%d %H:%M KST"),
        "source": "ApplyhomeInfoDetailSvc",
        "items": items,
    }


def collect(env=None, now=None, timeout=DEFAULT_TIMEOUT, http_get=None, log=print,
            max_model_fetch=MAX_MODEL_FETCH, sleep=time.sleep):
    """실제 수집 → (payload, warnings). 키 없음/수집 실패는 ApplyhomeError."""
    env = os.environ if env is None else env
    key, _key_name = get_api_key(env)
    if not key:
        raise MissingKeyError("APPLYHOME_API_KEY · MOLIT_API_KEY 가 설정되지 않았습니다")
    now = _now_kst(now)
    today_d = now.date()
    warnings = []
    getter = http_get or _http_get_json

    apt_cond = {
        "cond[RCRIT_PBLANC_DE::GTE]": (today_d - timedelta(days=APT_LOOKBACK_DAYS)).isoformat(),
        "cond[RCRIT_PBLANC_DE::LTE]": today_d.isoformat(),
    }
    apt_rows = fetch_rows(OP_APT_DETAIL, apt_cond, key, timeout=timeout, http_get=getter, log=log, sleep=sleep)

    remndr_cond = {
        "cond[RCRIT_PBLANC_DE::GTE]": (today_d - timedelta(days=REMNDR_LOOKBACK_DAYS)).isoformat(),
        "cond[RCRIT_PBLANC_DE::LTE]": today_d.isoformat(),
    }
    remndr_rows = fetch_rows(OP_REMNDR_DETAIL, remndr_cond, key, timeout=timeout, http_get=getter, log=log, sleep=sleep)

    apt_items = []
    model_fetched = 0
    for d in apt_rows:
        if not isinstance(d, dict):
            continue
        hm = s_text(d.get("HOUSE_MANAGE_NO"))
        pn = s_text(d.get("PBLANC_NO"))
        mdl_rows = []
        if model_fetched < max_model_fetch and (hm or pn):
            model_fetched += 1
            conds = {"cond[HOUSE_MANAGE_NO::EQ]": hm, "cond[PBLANC_NO::EQ]": pn}
            try:
                mdl_rows = fetch_rows(OP_APT_MDL, conds, key, timeout=timeout, max_pages=MAX_MODEL_PAGES,
                                      http_get=getter, log=log, sleep=sleep)
            except Exception as e:  # noqa: BLE001 — 주택형 상세는 실패해도 공고는 남긴다(가격만 비움)
                warnings.append("주택형 상세 실패(%s): %s" % (hm, mask_key(str(e), key)[:120]))
        it = build_apt_item(d, mdl_rows)
        if it:
            apt_items.append(it)

    remndr_items = []
    for r in remndr_rows:
        it = build_remndr_item(r)
        if it:
            remndr_items.append(it)

    if not apt_items and not remndr_items:
        raise ApplyhomeError("청약 공고를 한 건도 수집하지 못했습니다")
    payload = build_payload(apt_items, remndr_items, now=now)
    for w in warnings:
        log("⚠️ " + mask_key(w, key))
    return payload, warnings


def write_payload(payload, out_path):
    d = os.path.dirname(os.path.abspath(out_path))
    if d and not os.path.isdir(d):
        os.makedirs(d, exist_ok=True)
    tmp = out_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, out_path)


def ensure_empty_file(out_path):
    """파일이 아예 없을 때만 빈 스키마({"updated_at": null, "items": []})를 만든다 — 기존 파일은 절대 덮지 않는다."""
    if os.path.exists(out_path):
        return False
    try:
        write_payload(EMPTY_PAYLOAD, out_path)
        return True
    except OSError:
        return False


def main(argv=None):
    ap = argparse.ArgumentParser(description="내집컷 청약 캘린더 수집 → dist/applyhome.json")
    ap.add_argument("--out", default=os.path.join("dist", "applyhome.json"), help="출력 경로 (기본 dist/applyhome.json)")
    ap.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, help="HTTP 타임아웃 초")
    ap.add_argument("--max-model-fetch", type=int, default=MAX_MODEL_FETCH, help="주택형 상세 조회 최대 공고 수")
    args = ap.parse_args(argv)

    key, _key_name = get_api_key()
    if not key:
        print("⚠️ APPLYHOME_API_KEY · MOLIT_API_KEY 가 없어 청약 캘린더를 갱신하지 않습니다. 기존 파일을 유지합니다.")
        ensure_empty_file(args.out)
        return 0

    try:
        payload, _warnings = collect(timeout=args.timeout, max_model_fetch=args.max_model_fetch)
    except Exception as e:  # noqa: BLE001
        print("❌ 청약 캘린더 수집 실패 — 기존 파일을 유지합니다: %s" % mask_key(str(e), key), file=sys.stderr)
        ensure_empty_file(args.out)
        return 0

    write_payload(payload, args.out)
    n_apt = sum(1 for it in payload["items"] if it.get("kind") == "apt")
    n_rem = sum(1 for it in payload["items"] if it.get("kind") == "remndr")
    print("✅ %s · %s · APT %d건 · 무순위 %d건" % (args.out, payload.get("updated_at_label") or "", n_apt, n_rem))
    for it in payload["items"][:3]:
        print("  · [%s] %s (%s)" % ("무순위" if it.get("kind") == "remndr" else "APT", it.get("name") or "", it.get("region") or "-"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
