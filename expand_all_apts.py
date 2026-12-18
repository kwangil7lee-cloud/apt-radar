import os
import json
import time
import requests
from concurrent.futures import ThreadPoolExecutor

POOL_FILE = "kb_pool.json"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Referer": "https://kbland.kr/",
}

with open(POOL_FILE, "r", encoding="utf-8") as f:
    pool = json.load(f)

nat_raw = pool.get("nat", [])
busan_raw = pool.get("busan", [])
nat_set = set(int(x) for x in nat_raw if str(x).isdigit())
busan_set = set(int(x) for x in busan_raw if str(x).isdigit())
nat_rt = [x for x in nat_raw if not str(x).isdigit()]
busan_rt = [x for x in busan_raw if not str(x).isdigit()]
meta = pool.get("meta", {})

def scan_one(cid):
    scid = str(cid)
    if scid in meta and meta[scid].get("sgg"):
        return None
    for _ in range(2):
        try:
            time.sleep(0.05)
            r = requests.get(
                "https://api.kbland.kr/land-complex/complex/brif",
                params={"단지기본일련번호": scid},
                headers=HEADERS,
                timeout=5,
            )
            if r.status_code != 200:
                time.sleep(0.25)
                continue
            data = r.json().get("dataBody", {}).get("data")
            if not isinstance(data, dict) or not data.get("단지명"):
                return None

            # 세대수 제한 해제 (모든 아파트·주상복합 포함)
            hh = int(data.get("총세대수") or 0)
            if hh < 1 or data.get("시세여부") != "Y":
                return None

            sgg = str(data.get("시군구명") or "").strip()
            emd = str(data.get("법정동명") or data.get("읍면동명") or "").strip()
            nm = str(data.get("단지명") or "").strip()
            ym = str(data.get("준공년월") or "2015.01").strip()
            bjd = str(data.get("법정동코드") or "").strip()
            sido = str(data.get("시도명") or "").strip()

            if not sgg or not nm:
                return None

            is_busan = bjd.startswith("26") or ("부산" in sido)
            return (cid, is_busan, {
                "sgg": sgg,
                "emd": emd,
                "nm": nm,
                "hh": hh,
                "ym": ym,
                "bjd": bjd,
                "sido": sido,
                "rc": str(data.get("재건축여부") or "0"),
                "cnt": int(data.get("매매건수") or 0),
            })
        except Exception:
            time.sleep(0.3)
    return None

print(f"기존 보유: 전국 {len(nat_set):,}개, 부산 {len(busan_set):,}개 | 전수 확장(모든 아파트·주복, 1~43000) 시작...", flush=True)

for start in range(1, 43001, 2500):
    end = start + 2500
    added = 0
    with ThreadPoolExecutor(max_workers=6) as ex:
        for res in ex.map(scan_one, range(start, end)):
            if res:
                cid, is_busan, info = res
                meta[str(cid)] = info
                if is_busan:
                    busan_set.add(cid)
                else:
                    nat_set.add(cid)
                added += 1

    pool["nat"] = sorted(nat_set) + nat_rt
    pool["busan"] = sorted(busan_set) + busan_rt
    pool["meta"] = meta
    with open(POOL_FILE, "w", encoding="utf-8") as f:
        json.dump(pool, f, ensure_ascii=False)
    print(f"진행 {end-1}/43000 (+{added}개 신규) -> 총 전국 {len(nat_set):,}개, 부산 {len(busan_set):,}개 (합계 {len(nat_set)+len(busan_set):,}개)", flush=True)

print("🎉 전국 모든 아파트·주상복합 전수 스캔 완료!", flush=True)
