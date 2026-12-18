import os, json, re, time, urllib.request, urllib.parse
from difflib import SequenceMatcher

def load_env(path=r"C:\작업\.env"):
    env = {}
    if not os.path.exists(path):
        return env
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env

def norm(s):
    s = re.sub(r"\(.*?\)", "", str(s or ""))
    s = re.sub(r"(아파트|APT|apt|주상복합|오피스텔|도시형생활주택)$", "", s.strip())
    s = re.sub(r"[^가-힣a-zA-Z0-9]", "", s)
    return s.lower()

env = load_env()
api_key = env.get("MOLIT_API_KEY", "")
key_q = api_key if "%" in api_key else urllib.parse.quote(api_key, safe="")

BASIS_URL = "https://apis.data.go.kr/1613000/AptBasisInfoServiceV6/getAphusBassInfoV6"
CACHE_PATH = "kapt_list_cache.json"
HH_CACHE_PATH = "kapt_hh_cache.json"

with open(CACHE_PATH, "r", encoding="utf-8") as f:
    all_items = json.load(f)

hh_cache = {}
if os.path.exists(HH_CACHE_PATH):
    with open(HH_CACHE_PATH, "r", encoding="utf-8") as f:
        hh_cache = json.load(f)
print(f"📂 세대수 캐시 로드: {len(hh_cache)}건")

def get_hh(kapt_code):
    if kapt_code in hh_cache:
        return hh_cache[kapt_code]
    url = f"{BASIS_URL}?serviceKey={key_q}&kaptCode={kapt_code}&_type=json"
    for i in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=15) as r:
                data = json.loads(r.read().decode("utf-8", errors="ignore"))
            if "OpenAPI_ServiceResponse" in data:
                time.sleep(1.5)
                continue
            item = data.get("response", {}).get("body", {}).get("item", {})
            hh = int(item.get("kaptdaCnt") or 0)
            hh_cache[kapt_code] = hh
            time.sleep(0.25)  # 서버 부하 방지
            return hh
        except Exception:
            time.sleep(1.5)
    return 0

by_sgg_emd, by_sgg = {}, {}
for it in all_items:
    sgg = norm(it.get("as2", ""))
    emd = norm(it.get("as3", ""))
    nm = norm(it.get("kaptName", ""))
    code = it.get("kaptCode")
    if not (code and nm):
        continue
    by_sgg_emd.setdefault((sgg, emd), []).append((code, nm))
    by_sgg.setdefault(sgg, []).append((code, nm))

with open("kb_pool.json", "r", encoding="utf-8") as f:
    pool = json.load(f)

meta = pool.get("meta", {})
targets = [(cid, info) for cid, info in meta.items() if isinstance(info, dict) and info.get("hh", 0) == 0]
print(f"📌 남은 매칭 대상 (hh==0): {len(targets)}건")

filled = 0
for idx, (cid, info) in enumerate(targets, 1):
    sgg = norm(info.get("sgg", ""))
    emd = norm(info.get("emd", ""))
    nm = norm(info.get("nm", ""))
    if not nm:
        continue

    cands = by_sgg_emd.get((sgg, emd), []) or by_sgg.get(sgg, [])
    if not cands:
        continue

    best_code, best_score = None, 0.0
    for code, cnm in cands:
        if cnm == nm:
            best_code, best_score = code, 1.0
            break
        ratio = SequenceMatcher(None, nm, cnm).ratio()
        if (nm in cnm or cnm in nm) and min(len(nm), len(cnm)) >= 4:
            ratio = max(ratio, 0.88)
        if ratio > best_score:
            best_score, best_code = ratio, code

    if best_code and best_score >= 0.80:
        hh = get_hh(best_code)
        if hh > 0:
            info["hh"] = hh
            filled += 1

    if idx % 100 == 0:
        with open(HH_CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump(hh_cache, f, ensure_ascii=False)
        with open("kb_pool.json", "w", encoding="utf-8") as f:
            json.dump(pool, f, ensure_ascii=False)
        print(f"  - 진행 {idx}/{len(targets)}건 (추가 채워짐: {filled}건, 캐시 중간 저장)")

with open(HH_CACHE_PATH, "w", encoding="utf-8") as f:
    json.dump(hh_cache, f, ensure_ascii=False)
with open("kb_pool.json", "w", encoding="utf-8") as f:
    json.dump(pool, f, ensure_ascii=False)

print(f"🎉 완료! 추가로 {filled}건에 실제 세대수를 채워 넣었습니다.")
