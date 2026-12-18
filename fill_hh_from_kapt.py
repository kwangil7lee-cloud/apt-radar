import os, json, re, time, urllib.request, urllib.parse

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

def clean_nm(s):
    s = re.sub(r"\(.*?\)", "", str(s or ""))
    s = re.sub(r"[^가-힣a-zA-Z0-9]", "", s)
    return s.lower()

env = load_env()
api_key = env.get("MOLIT_API_KEY", "")
if not api_key:
    raise SystemExit("❌ C:\\작업\\.env 에서 MOLIT_API_KEY 를 찾지 못했습니다.")

key_q = api_key if "%" in api_key else urllib.parse.quote(api_key, safe="")

def get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode("utf-8", errors="ignore"))

with open("kb_pool.json", "r", encoding="utf-8") as f:
    pool = json.load(f)

meta = pool.get("meta", {})
targets = [
    (cid, info) for cid, info in meta.items()
    if isinstance(info, dict) and (info.get("hh", 0) == 0)
]
print(f"📌 세대수 채우기 대상: {len(targets)}건")

# 1. AptListService4 연결 테스트
LIST_URL = "https://apis.data.go.kr/1613000/AptListService4/getTotalAptList4"
BASIS_URL = "https://apis.data.go.kr/1613000/AptBasisInfoServiceV6/getAphusBassInfoV6"

try:
    res = get_json(f"{LIST_URL}?serviceKey={key_q}&pageNo=1&numOfRows=5&_type=json")
    print("✅ AptListService4 연결 성공:", str(res)[:200])
except urllib.error.HTTPError as e:
    print(f"❌ AptListService4 HTTP {e.code}:", e.read().decode("utf-8", "ignore")[:300])
    raise SystemExit(1)

# 2. 전체 단지 목록 수집
apt_map = {}
page = 1
while True:
    url = f"{LIST_URL}?serviceKey={key_q}&pageNo={page}&numOfRows=1000&_type=json"
    data = get_json(url)
    items = data.get("response", {}).get("body", {}).get("items", [])
    if isinstance(items, dict):
        items = items.get("item", [])
    if not items:
        break
    for it in items:
        nm_c = clean_nm(it.get("kaptName", ""))
        code = it.get("kaptCode")
        if nm_c and code:
            apt_map.setdefault(nm_c, []).append((code, str(it.get("as2", "")), str(it.get("as3", ""))))
    if len(items) < 1000:
        break
    page += 1
    print(f"  - 목록 수집 {page-1}페이지 완료 (누적 {len(apt_map)}개 명칭)")

# 3. 대상 단지 매칭 및 기본정보(V6) 세대수 조회
filled = 0
hh_cache = {}
for idx, (cid, info) in enumerate(targets, 1):
    nm_c = clean_nm(info.get("nm", ""))
    sgg = str(info.get("sgg", ""))
    cands = apt_map.get(nm_c, [])
    if not cands:
        continue
    best_code = cands[0][0]
    for code, as2, as3 in cands:
        if sgg and (sgg in as2 or as2 in sgg):
            best_code = code
            break
    if best_code in hh_cache:
        hh = hh_cache[best_code]
    else:
        try:
            dres = get_json(f"{BASIS_URL}?serviceKey={key_q}&kaptCode={best_code}&_type=json")
            item = dres.get("response", {}).get("body", {}).get("item", {})
            hh = int(item.get("kaptdaCnt") or 0)
            hh_cache[best_code] = hh
        except Exception:
            hh = 0
    if hh > 0:
        info["hh"] = hh
        filled += 1
    if idx % 100 == 0:
        print(f"  - 진행 {idx}/{len(targets)}건 (채워짐: {filled}건)")

with open("kb_pool.json", "w", encoding="utf-8") as f:
    json.dump(pool, f, ensure_ascii=False)
print(f"🎉 완료! 총 {filled}건에 실제 세대수를 채워 넣었습니다.")
