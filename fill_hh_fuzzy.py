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

def get_json_retry(url, retries=3, delay=3):
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=15) as r:
                data = json.loads(r.read().decode("utf-8", errors="ignore"))
            if "OpenAPI_ServiceResponse" in data:
                err = data["OpenAPI_ServiceResponse"].get("cmmMsgHeader", {}).get("returnReasonCode")
                print(f"  ⚠️ API 응답 에러({err}), {delay}초 후 재시도 ({i+1}/{retries})")
                time.sleep(delay)
                continue
            return data
        except Exception as e:
            print(f"  ⚠️ 요청 실패({e}), {delay}초 후 재시도 ({i+1}/{retries})")
            time.sleep(delay)
    return None

LIST_URL = "https://apis.data.go.kr/1613000/AptListService4/getTotalAptList4"
BASIS_URL = "https://apis.data.go.kr/1613000/AptBasisInfoServiceV6/getAphusBassInfoV6"
CACHE_PATH = "kapt_list_cache.json"

# 1. 캐시가 있으면 재사용, 없으면 API로 수집 후 저장
if os.path.exists(CACHE_PATH):
    with open(CACHE_PATH, "r", encoding="utf-8") as f:
        all_items = json.load(f)
    print(f"📂 로컬 캐시 로드 완료: {len(all_items)}개 단지")
else:
    all_items = []
    page = 1
    while True:
        data = get_json_retry(f"{LIST_URL}?serviceKey={key_q}&pageNo={page}&numOfRows=1000&_type=json")
        if not data:
            raise SystemExit(f"❌ {page}페이지 수집 실패 (포털 서버가 아직 불안정합니다. 잠시 후 다시 실행해 주세요.)")
        items = data.get("response", {}).get("body", {}).get("items", [])
        if isinstance(items, dict):
            items = items.get("item", [])
        if not items:
            break
        all_items.extend(items)
        print(f"  - 목록 수집 {page}페이지 완료 (누적 {len(all_items)}개)")
        if len(items) < 1000:
            break
        page += 1
        time.sleep(0.3)
    with open(CACHE_PATH, "w", encoding="utf-8") as f:
        json.dump(all_items, f, ensure_ascii=False)
    print(f"💾 캐시 저장 완료: {CACHE_PATH} ({len(all_items)}개)")

# 2. 인덱싱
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
print(f"📌 2차 매칭 대상 (hh==0): {len(targets)}건")

filled = 0
hh_cache = {}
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
        if best_code in hh_cache:
            hh = hh_cache[best_code]
        else:
            dres = get_json_retry(f"{BASIS_URL}?serviceKey={key_q}&kaptCode={best_code}&_type=json", retries=2, delay=1)
            item = (dres or {}).get("response", {}).get("body", {}).get("item", {})
            hh = int(item.get("kaptdaCnt") or 0)
            hh_cache[best_code] = hh
        if hh > 0:
            info["hh"] = hh
            filled += 1

    if idx % 200 == 0:
        print(f"  - 진행 {idx}/{len(targets)}건 (추가 채워짐: {filled}건)")

with open("kb_pool.json", "w", encoding="utf-8") as f:
    json.dump(pool, f, ensure_ascii=False)
print(f"🎉 완료! 추가로 {filled}건에 실제 세대수를 채워 넣었습니다.")
