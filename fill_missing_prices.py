import json, time, requests
from concurrent.futures import ThreadPoolExecutor

POOL_FILE = "kb_pool.json"
CACHE_FILE = "kb_prices_cache.json"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Referer": "https://kbland.kr/",
}

pool = json.load(open(POOL_FILE, encoding="utf-8"))
cache = json.load(open(CACHE_FILE, encoding="utf-8"))
meta = pool.get("meta", {})
busan_set = set(str(x) for x in pool.get("busan", []))

# 아직 시세 캐시에 없는 숫자 ID만 추출
all_ids = [str(x) for x in (pool.get("nat", []) + pool.get("busan", [])) if str(x).isdigit()]
missing = [cid for cid in all_ids if cid not in cache]
print(f"기존 캐시: {len(cache):,}개 | 신규 시세 수집 대상: {len(missing):,}개", flush=True)

def fetch_one(cid):
    info = meta.get(cid)
    if not isinstance(info, dict):
        return None
    sgg = str(info.get("sgg") or "").strip()
    emd = str(info.get("emd") or "").strip()
    nm = str(info.get("nm") or "").strip()
    hh = int(info.get("hh") or 0)
    ym = str(info.get("ym") or "2015.01")
    if not sgg or not nm:
        return None

    for _ in range(2):
        try:
            time.sleep(0.05)
            r = requests.get(
                "https://api.kbland.kr/land-complex/complex/mpriByType",
                params={"단지기본일련번호": cid},
                headers=HEADERS,
                timeout=6,
            )
            if r.status_code != 200:
                time.sleep(0.25)
                continue
            mpri_list = r.json().get("dataBody", {}).get("data")
            if not isinstance(mpri_list, list) or not mpri_list:
                return None

            types_clean, target = [], None
            for m in mpri_list:
                sale_avg = int(m.get("매매일반거래가") or 0)
                ex_ar = float(m.get("전용면적") or 0)
                if sale_avg <= 0 or ex_ar < 20.0:
                    continue
                t_obj = {
                    "area": round(ex_ar, 1),
                    "pyeong": max(1, round(float(m.get("전용면적평") or (ex_ar / 3.3058)))),
                    "sale_avg": sale_avg,
                    "sale_high": int(m.get("매매상한가") or sale_avg),
                    "sale_low": int(m.get("매매하한가") or sale_avg),
                    "lease_avg": int(m.get("전세일반거래가") or 0),
                }
                types_clean.append(t_obj)
                if target is None and ex_ar >= 59.0:
                    target = t_obj
                if 80.0 <= ex_ar <= 86.0:
                    target = t_obj

            if not types_clean:
                return None
            if target is None:
                target = types_clean[0]

            sa = target["sale_avg"]
            la = target["lease_avg"]
            gap = max(0, sa - la) if la > 0 else 0
            jr = round((la / sa) * 100, 1) if (la > 0 and sa > 0) else 0.0
            pp = int(sa / max(1.0, target["area"] / 3.3058))

            return (cid, {
                "cid": cid,
                "group": "busan" if cid in busan_set else "nat",
                "sgg": sgg,
                "emd": emd,
                "nm": nm,
                "hh": hh,
                "ym": ym,
                "rep": target,
                "types": types_clean,
                "gap_man": gap,
                "j_ratio": jr,
                "pp_pyeong": pp,
            })
        except Exception:
            time.sleep(0.3)
    return None

added_total = 0
for i in range(0, len(missing), 1000):
    batch = missing[i:i+1000]
    added = 0
    with ThreadPoolExecutor(max_workers=6) as ex:
        for res in ex.map(fetch_one, batch):
            if res:
                k, v = res
                cache[k] = v
                added += 1
    added_total += added
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False)
    print(f"진행 {min(i+1000, len(missing)):,}/{len(missing):,} (+{added}개 시세 확보) -> 누적 캐시 {len(cache):,}개", flush=True)

print(f"🎉 신규 시세 수집 완료! 총 {added_total:,}개 추가 -> 전체 {len(cache):,}개")
