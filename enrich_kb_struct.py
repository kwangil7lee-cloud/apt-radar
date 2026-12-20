#!/usr/bin/env python3
"""KB 구조 정보(세대수·준공연월·타입별 전용면적/세대수) 증분 수집 스크립트.

KB부동산은 시세(매매·전세 일반거래가)가 없는 단지(시세여부 "N")에도
단지 구조(brif: 총세대수·준공년월 / mpriByType: 타입별 전용면적·세대수)는 제공한다.
expand_all_apts.py / fill_missing_prices.py 는 시세가 없으면 통째로 버리기 때문에
그런 단지가 실거래 기반 RT_ 행(세대수 0 · "신축·실거래" · 최근 거래 1개 타입)으로만 남는다.

이 스크립트는 RT_ 단지들이 속한 법정동의 KB 단지 목록(hscmList)을 한 번씩 조회한 뒤
  - RT_ 단지와 이름이 매칭되는 단지
  - kb_pool 에 없는(시세 N) 단지 (선택: --include-extra, 기본 상한 있음)
에 대해서만 brif + mpriByType 를 호출해 kb_struct_cache.json 에 증분 저장한다.

효율/안전 설계
  - 전수 스캔(1~50,739) 대신 RT_ 단지가 있는 법정동(약 240개)만 hscmList 1회씩 호출
  - 같은 전용면적의 세부 평면(VG/VF/VE/VI/VH 등)은 전용면적 소수 1자리 반올림 기준으로 병합
  - 처리 중 30건마다 원자적으로 저장하고, 이미 수집한 단지번호는 다시 호출하지 않는다
  - 요청 사이 지연 + 실패 시 지수 백오프 재시도, 결과코드 33210(No Data)는 정상 처리

사용 예
  python3 enrich_kb_struct.py --plan            # 호출 대상/예상 건수만 확인 (네트워크 목록 조회는 함)
  python3 enrich_kb_struct.py                   # 증분 수집 (RT_ 매칭 + 부족분 한도까지)
  python3 enrich_kb_struct.py --matched-only    # RT_ 이름 매칭 단지만 수집
  python3 enrich_kb_struct.py --refresh         # 이미 있는 단지도 다시 조회
"""
import argparse
import datetime
import json
import os
import re
import sys
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal, ROUND_HALF_UP

import requests

POOL_FILE = "kb_pool.json"
STRUCT_FILE = "kb_struct_cache.json"
KAPT_LIST_CACHE_FILE = "kapt_list_cache.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Referer": "https://kbland.kr/",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "ko-KR,ko;q=0.9",
}
KB_API = "https://api.kbland.kr"

# KB 지도 검색 시도명 표기 (kbland.kr 프론트엔드 값)
SIDO_VALUES = [
    "서울시", "부산시", "대구시", "인천시", "광주시", "대전시", "울산시", "세종시",
    "경기도", "강원도", "충청북도", "충청남도", "전북특별자치도", "전북도",
    "전라남도", "경상북도", "경상남도", "제주도",
]

REQUEST_MIN_INTERVAL = 0.12  # 스레드별 요청 간 최소 간격(초) — 4스레드 기준 초당 ~25건 이하
SAVE_EVERY = 30              # 이 건수마다 증분 저장
DEFAULT_EXTRA_LIMIT = 0      # 기본은 RT_ 매칭 단지만. --include-extra 로 확장


def _log(msg):
    print(msg, flush=True)


def _round1(v):
    """전용면적 소수 1자리 반올림(사사오입: 98.55→98.6)."""
    try:
        d = Decimal(str(v))
    except Exception:
        return 0.0
    return float(d.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def _to_int(v, default=0):
    try:
        return int(float(v))
    except Exception:
        return default


def _norm(s):
    return re.sub(r"\s+", "", str(s or ""))


_req_state = threading.local()


def _kb_get(path, params, timeout=8.0, retries=3):
    """KB 비공식 API GET (스레드별 최소 간격 유지 + 실패 시 백오프 재시도)."""
    url = KB_API + path
    for attempt in range(retries):
        last = getattr(_req_state, "last_ts", 0.0)
        wait = REQUEST_MIN_INTERVAL - (time.time() - last)
        if wait > 0:
            time.sleep(wait)
        _req_state.last_ts = time.time()
        try:
            r = requests.get(url, params=params, headers=HEADERS, timeout=timeout)
            if r.status_code == 200:
                j = r.json()
                body = j.get("dataBody") or {}
                if body.get("resultCode") == 33210:
                    return None
                return body.get("data")
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(0.4 * (attempt + 1) + 0.2 * attempt)
                continue
            return None
        except Exception:
            time.sleep(0.4 * (attempt + 1))
    return None


def load_json(path, default):
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            return json.load(f)
    except Exception as e:
        _log(f"⚠️ {path} 읽기 실패({e}) → 빈 값으로 시작")
        return default


def save_json_atomic(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)


# ---------------------------------------------------------------------------
# 1) RT_ 단지 → 법정동코드 해석
# ---------------------------------------------------------------------------
class BjdResolver:
    """(시군구명, 읍면동명) → 10자리 법정동코드.

    1순위: kapt_list_cache.json (이미 받아둔 KAPT 단지 목록)의 (as2, as3/as4) → bjdCode
    2순위: KB 지도 API (시도별 시군구 목록 → 시군구별 법정동 목록)
    """

    def __init__(self, kapt_list=None):
        self._kapt_index = defaultdict(set)   # (as2 norm, emd) -> {bjd}
        self._kapt_by_emd = defaultdict(set)  # emd -> {(as2 norm, bjd)}
        for r in (kapt_list or []):
            if not isinstance(r, dict):
                continue
            as2 = _norm(r.get("as2"))
            as3 = str(r.get("as3") or "").strip()
            as4 = str(r.get("as4") or "").strip()
            bjd = str(r.get("bjdCode") or "").strip()
            if not (as2 and as3 and bjd):
                continue
            emd = f"{as3} {as4}" if as4 else as3
            self._kapt_index[(as2, emd)].add(bjd)
            self._kapt_by_emd[emd].add((as2, bjd))
        self._sido_loaded = False
        self._sgg_candidates = defaultdict(list)  # sgg token -> [(sido, 시군구명)]
        self._dong_cache = {}                     # (sido, 시군구명) -> {법정동명: 코드}
        self._resolved = {}                       # (sgg, emd) -> bjd or None

    def _lookup_kapt(self, sgg, emd):
        sg = _norm(sgg)
        cands = self._kapt_index.get((sg, emd))
        if cands:
            return next(iter(cands)) if len(cands) == 1 else None
        # as2 가 "성남분당구" 처럼 붙여 쓴 경우까지 허용
        hits = {b for as2, b in self._kapt_by_emd.get(emd, set()) if as2.endswith(sg)}
        return next(iter(hits)) if len(hits) == 1 else None

    def _load_sgg_all(self):
        if self._sido_loaded:
            return
        for sido in SIDO_VALUES:
            data = _kb_get("/land-complex/map/siGunGuAreaNameList", {"시도명": sido})
            if not isinstance(data, list):
                continue
            for row in data:
                nm = str(row.get("시군구명") or "").strip()
                if not nm:
                    continue
                token = nm.split()[-1]
                self._sgg_candidates[token].append((sido, nm))
        self._sido_loaded = True

    def _dong_list(self, sido, sgg_name):
        key = (sido, sgg_name)
        if key in self._dong_cache:
            return self._dong_cache[key]
        data = _kb_get("/land-complex/map/stutDongAreaNameList",
                       {"시도명": sido, "시군구명": sgg_name})
        m = {}
        if isinstance(data, list):
            for row in data:
                nm = str(row.get("법정동명") or "").strip()
                code = str(row.get("법정동코드") or "").strip()
                if nm and code:
                    m[nm] = code
        self._dong_cache[key] = m
        return m

    def _lookup_kb(self, sgg, emd):
        self._load_sgg_all()
        tokens = [sgg.strip()]
        last = sgg.strip().split()[-1] if sgg.strip() else ""
        if last and last not in tokens:
            tokens.append(last)
        cands = []
        for tok in tokens:
            for c in self._sgg_candidates.get(tok, []):
                if c not in cands:
                    cands.append(c)
        if not cands:
            return None
        emd_s = emd.strip()
        emd_variants = [emd_s]
        first_tok = emd_s.split()[0]
        if first_tok and first_tok not in emd_variants:
            emd_variants.append(first_tok)
        for sido, sgg_name in cands:
            dmap = self._dong_list(sido, sgg_name)
            for v in emd_variants:
                if v in dmap:
                    return dmap[v]
            # 리 단위 표기('정관읍 달산리') → 읍면동('정관읍') 코드로 커버
            for k, code in dmap.items():
                if emd_s.startswith(k + " "):
                    return code
        return None

    def resolve(self, sgg, emd):
        key = (str(sgg or "").strip(), str(emd or "").strip())
        if key in self._resolved:
            return self._resolved[key]
        bjd = self._lookup_kapt(*key)
        if not bjd:
            bjd = self._lookup_kb(*key)
        if not bjd:
            # 마지막 폴백: 전국에서 읍면동명이 유일하게 하나의 법정동코드로만 매핑될 때
            # (예: RT_동래구_아시아드코오롱하늘채 — 실제는 연제구 거제동)
            emd = key[1]
            hits = {b for _as2, b in self._kapt_by_emd.get(emd, set())}
            if len(hits) == 1:
                bjd = next(iter(hits))
        self._resolved[key] = bjd
        return bjd


def build_targets(pool):
    """kb_pool meta 의 RT_ 단지 목록을 만든다."""
    meta = pool.get("meta") or {}
    targets = []
    for cid, info in meta.items():
        scid = str(cid)
        if not scid.startswith("RT_") or not isinstance(info, dict):
            continue
        sgg = str(info.get("sgg") or "").strip()
        emd = str(info.get("emd") or "").strip()
        nm = str(info.get("nm") or "").strip()
        if not (sgg and emd and nm):
            continue
        targets.append({"cid": scid, "sgg": sgg, "emd": emd, "nm": nm,
                        "hh": _to_int(info.get("hh")), "ym": str(info.get("ym") or "")})
    return targets


def _target_name_keys(bs, nm, sgg, emd):
    p = bs.normalize_apt_name(nm, sgg, emd)
    s = bs.normalize_apt_name_secondary(nm, sgg, emd)
    keys = []
    if p:
        keys.append(("p", p))
    if s and s != p:
        keys.append(("s", s))
    return p, s, keys


# ---------------------------------------------------------------------------
# 2) brif / mpriByType → 구조 엔트리
# ---------------------------------------------------------------------------
def build_struct_entry(brif, mpri_list, fallback=None):
    """brif + mpriByType 응답을 kb_struct_cache 엔트리로 변환.

    같은 전용면적의 세부 평면(VG/VF/VE 등)은 전용면적 1자리 반올림 기준으로 합친다.
    """
    fallback = fallback or {}
    if not isinstance(brif, dict):
        return None
    nm = str(brif.get("단지명") or fallback.get("nm") or "").strip()
    sgg = str(brif.get("시군구명") or fallback.get("sgg") or "").strip()
    emd = str(brif.get("법정동명") or brif.get("읍면동명") or fallback.get("emd") or "").strip()
    bjd = str(brif.get("법정동코드") or fallback.get("bjd") or "").strip()
    if not nm:
        return None

    hh_total = _to_int(brif.get("총세대수"))
    ym = str(brif.get("준공년월") or "").strip()

    groups = {}
    for m in (mpri_list or []):
        if not isinstance(m, dict):
            continue
        area_raw = m.get("전용면적")
        try:
            if float(area_raw or 0) <= 0:
                continue
        except Exception:
            continue
        area_key = _round1(area_raw)
        hh = max(0, _to_int(m.get("세대수")))
        g = groups.setdefault(area_key, {"area": area_key, "households": 0})
        g["households"] += hh

    types = []
    for area in sorted(groups):
        g = groups[area]
        pyeong = max(1, int(round(area / 3.3058)))
        types.append({"area": area, "pyeong": pyeong, "households": g["households"]})

    hh_sum = sum(t["households"] for t in types)
    hh = hh_total if hh_total > 0 else hh_sum
    if hh <= 0 and not types:
        return None
    entry = {
        "sgg": sgg,
        "emd": emd,
        "nm": nm,
        "hh": hh,
        "ym": ym,
        "bjd": bjd,
        "types": types,
    }
    if brif.get("시세여부") is not None:
        entry["kb_price_yn"] = str(brif.get("시세여부") or "")
    return entry


def fetch_struct_for_cid(cid, fallback=None, sleep_sec=0.0):
    """단지번호 하나의 brif + mpriByType 를 조회해 구조 엔트리를 반환한다."""
    if sleep_sec > 0:
        time.sleep(sleep_sec)
    brif = _kb_get("/land-complex/complex/brif", {"단지기본일련번호": str(cid)})
    if not isinstance(brif, dict):
        return None, "brif_none"
    entry = build_struct_entry(brif, [], fallback=fallback)
    if not entry:
        # brif만으로도 이름/주소는 있을 수 있으나 구조가 전무 → skip 처리용 신호
        return None, "no_basic"
    mpri = _kb_get("/land-complex/complex/mpriByType", {"단지기본일련번호": str(cid)})
    entry = build_struct_entry(brif, mpri if isinstance(mpri, list) else [], fallback=fallback)
    if not entry or not entry.get("types"):
        return None, "no_types"
    return entry, "ok"


# ---------------------------------------------------------------------------
# 3) 메인 수집 루프
# ---------------------------------------------------------------------------
def main(argv=None):
    ap = argparse.ArgumentParser(description="KB 구조(세대수·준공·타입) 증분 수집")
    ap.add_argument("--plan", action="store_true", help="후보/예상 호출 건수만 출력")
    ap.add_argument("--matched-only", action="store_true", help="RT_ 이름 매칭 단지만 수집")
    ap.add_argument("--include-extra", action="store_true", help="RT_ 동의 kb_pool 미보유(시세 N) 단지도 수집")
    ap.add_argument("--extra-limit", type=int, default=DEFAULT_EXTRA_LIMIT, help="추가(비매칭) 단지 최대 처리 건수")
    ap.add_argument("--limit", type=int, default=0, help="이번 실행에서 새로 호출할 최대 건수(0=무제한)")
    ap.add_argument("--refresh", action="store_true", help="이미 캐시에 있는 단지도 다시 조회")
    ap.add_argument("--workers", type=int, default=4, help="brif/mpriByType 병렬 호출 수")
    ap.add_argument("--pool-file", default=POOL_FILE)
    ap.add_argument("--out", default=STRUCT_FILE)
    args = ap.parse_args(argv)

    from build_site import normalize_apt_name, normalize_apt_name_secondary  # noqa: E402

    pool = load_json(args.pool_file, {})
    pool_meta = pool.get("meta") or {}
    numeric_pool = {str(k) for k in pool_meta.keys() if str(k).isdigit()}
    targets = build_targets(pool)
    kapt_list = load_json(KAPT_LIST_CACHE_FILE, [])
    cache = load_json(args.out, {})
    if not isinstance(cache, dict):
        cache = {}

    _log(f"🎯 RT_ 단지 {len(targets):,}개 · 기존 구조 캐시 {len(cache):,}개")

    resolver = BjdResolver(kapt_list if isinstance(kapt_list, list) else [])
    by_dong = defaultdict(list)
    unresolved = []
    for t in targets:
        bjd = resolver.resolve(t["sgg"], t["emd"])
        if not bjd:
            unresolved.append(t)
            continue
        t["bjd"] = bjd
        t["p"] = normalize_apt_name(t["nm"], t["sgg"], t["emd"])
        t["s"] = normalize_apt_name_secondary(t["nm"], t["sgg"], t["emd"])
        by_dong[bjd].append(t)

    _log(f"🗺️ 법정동코드 해석: {len(by_dong):,}개 동 / {sum(len(v) for v in by_dong.values()):,}개 단지 "
         f"(미해석 {len(unresolved):,}개)")
    if unresolved:
        _log("   미해석 예: " + ", ".join(f"{t['sgg']} {t['emd']}" for t in unresolved[:8]))

    # 동별 hscmList 조회 (동당 1회) → RT_ 이름 매칭 / 비보유 후보 분류
    def _fetch_hscm(bjd):
        data = _kb_get("/land-complex/complexComm/hscmList", {"법정동코드": bjd})
        return bjd, data if isinstance(data, list) else []

    hscm_by_bjd = {}
    bjds = sorted(by_dong.keys())
    _log(f"📡 hscmList 조회 시작: {len(bjds):,}개 법정동 ...")
    with ThreadPoolExecutor(max_workers=4) as ex:
        for bjd, data in ex.map(_fetch_hscm, bjds):
            hscm_by_bjd[bjd] = data
    _log(f"📡 hscmList 완료: {sum(len(v) for v in hscm_by_bjd.values()):,}개 단지 목록 수신")

    matched = {}   # kb_cid -> {"fallback": {...}, "rt_cids": [...]}
    extras = {}    # kb_cid -> {"fallback": {...}}
    for bjd, tlist in by_dong.items():
        items = hscm_by_bjd.get(bjd) or []
        p_map = defaultdict(list)
        s_map = defaultdict(list)
        for t in tlist:
            if t["p"]:
                p_map[t["p"]].append(t)
            if t["s"]:
                s_map[t["s"]].append(t)
        for it in items:
            if not isinstance(it, dict):
                continue
            kb_cid = str(it.get("단지기본일련번호") or "").strip()
            if not kb_cid:
                continue
            kind = str(it.get("매물종별구분") or "")
            kind_nm = str(it.get("매물종별구분명") or "")
            if kind not in ("01",) and "아파트" not in kind_nm and "주상복합" not in kind_nm:
                continue
            kb_nm = str(it.get("단지명") or "").strip()
            sample = tlist[0]
            pk = normalize_apt_name(kb_nm, sample["sgg"], sample["emd"])
            sk = normalize_apt_name_secondary(kb_nm, sample["sgg"], sample["emd"])
            hits = []
            if pk:
                hits.extend(p_map.get(pk, []))
            if sk:
                for t in s_map.get(sk, []):
                    if t not in hits:
                        hits.append(t)
            if pk:
                for t in s_map.get(pk, []):
                    if t not in hits:
                        hits.append(t)
            if hits:
                # 우선 매칭(1차 키)이 있으면 그 대상만, 없으면 보조 키 매칭 대상
                primary_hits = [t for t in hits if t["p"] == pk]
                use = primary_hits or hits
                ent = matched.setdefault(kb_cid, {
                    "fallback": {"sgg": sample["sgg"], "emd": sample["emd"], "nm": sample["nm"], "bjd": bjd},
                    "rt_cids": [], "kb_nm": kb_nm,
                })
                for t in use:
                    if t["cid"] not in ent["rt_cids"]:
                        ent["rt_cids"].append(t["cid"])
            elif kb_cid not in numeric_pool:
                extras.setdefault(kb_cid, {
                    "fallback": {"sgg": sample["sgg"], "emd": sample["emd"], "nm": kb_nm, "bjd": bjd},
                    "kb_nm": kb_nm,
                })

    _log(f"🧩 분류: RT_ 이름 매칭 {len(matched):,}개 · kb_pool 미보유(시세 N 후보) {len(extras):,}개")
    _log(f"   매칭된 RT_ cid {sum(len(v['rt_cids']) for v in matched.values()):,} / {len(targets):,}")
    if args.plan:
        todo_m = [c for c in matched if args.refresh or c not in cache]
        todo_e = [c for c in extras if args.refresh or c not in cache]
        _log(f"📋 [plan] 매칭 미수집 {len(todo_m):,}개 (호출 최대 {len(todo_m) * 2:,}회) · "
             f"추가 후보 미수집 {len(todo_e):,}개")
        # 동별 미수집 상위 미리보기
        cnt = defaultdict(int)
        cid_bjd = {}
        for c in todo_m:
            cid_bjd[c] = matched[c]["fallback"]["bjd"]
        for c, b in cid_bjd.items():
            cnt[b] += 1
        _log("   매칭 많은 동: " + ", ".join(f"{b}:{n}" for b, n in sorted(cnt.items(), key=lambda x: -x[1])[:8]))
        return 0

    # 실제 수집 대상 목록 (부산 법정동 26xxx 우선 → 나머지)
    matched_todo = [(cid, info) for cid, info in matched.items()
                    if args.refresh or cid not in cache]
    matched_todo.sort(key=lambda x: (
        0 if str(x[1]["fallback"].get("bjd") or "").startswith("26") else 1,
        str(x[1]["fallback"].get("bjd") or ""), x[0]))
    work = [("matched", cid, info) for cid, info in matched_todo]
    if args.include_extra and not args.matched_only:
        extra_todo = [(cid, info) for cid, info in extras.items()
                      if args.refresh or cid not in cache]
        # 부산(26)·서울(11)·경기(41) 순서 없이 안정 정렬(법정동코드, cid)
        extra_todo.sort(key=lambda x: (str(x[1]["fallback"].get("bjd") or ""), x[0]))
        if args.extra_limit > 0:
            extra_todo = extra_todo[:args.extra_limit]
        for cid, info in extra_todo:
            work.append(("extra", cid, info))
    if args.limit and args.limit > 0 and len(work) > args.limit:
        # 매칭 우선 정렬이라 앞쪽(--limit)이 매칭 단지부터 채워진다
        work = work[:args.limit]

    if not work:
        _log("✅ 새로 수집할 단지가 없습니다.")
        return 0

    _log(f"🚀 구조 수집 시작: {len(work):,}개 단지 (workers={args.workers}, 저장 간격 {SAVE_EVERY})")

    today = datetime.date.today().isoformat()
    todo_count = len(work)
    done = 0
    ok_count = 0
    skip_count = 0

    def _run(job):
        phase, cid, info = job
        entry, status = fetch_struct_for_cid(cid, fallback=info.get("fallback"))
        return phase, cid, info, entry, status

    def _save():
        save_json_atomic(args.out, cache)

    pending_since_save = 0
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
        for phase, cid, info, entry, status in ex.map(_run, work):
            done += 1
            if entry:
                entry["updated"] = today
                entry["source"] = "kb_struct"
                if info.get("rt_cids"):
                    entry["rt_cids"] = sorted(set(info["rt_cids"]))
                cache[cid] = entry
                ok_count += 1
            else:
                # 재조회 방지용 가벼운 기록 (구조 없음)
                cache[cid] = {
                    "skip": status,
                    "sgg": info["fallback"].get("sgg", ""),
                    "emd": info["fallback"].get("emd", ""),
                    "nm": info.get("kb_nm") or info["fallback"].get("nm", ""),
                    "bjd": info["fallback"].get("bjd", ""),
                    "updated": today,
                }
                skip_count += 1
            pending_since_save += 1
            if pending_since_save >= SAVE_EVERY:
                _save()
                pending_since_save = 0
                _log(f"   진행 {done:,}/{todo_count:,} · 구조 확보 {ok_count:,} · 스킵 {skip_count:,} "
                     f"(캐시 {len(cache):,})")
    _save()
    _log(f"🎉 구조 수집 완료: {done:,}개 처리 · 구조 확보 {ok_count:,} · 스킵 {skip_count:,} "
         f"→ {args.out} 총 {len(cache):,}건")
    return 0


if __name__ == "__main__":
    sys.exit(main())
