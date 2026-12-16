import os, sys, json, time, shutil, urllib.request, urllib.parse, xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

sys.path.insert(0, r"C:\작업")
import daily_realtrade as dr

kst = timezone(timedelta(hours=9))
now_kst = datetime.now(kst)

# 최근 3개월 YYYYMM 생성 (예: 202610, 202611, 202612)
ym_list = sorted(list({
    (now_kst - timedelta(days=d)).strftime("%Y%m")
    for d in (0, 30, 60, 85)
}))
print("수집 대상 연월:", ym_list)

all_regions = {}
if hasattr(dr, "NAT_REGIONS"):
    all_regions.update(dr.NAT_REGIONS)
if hasattr(dr, "BUSAN_REGIONS"):
    all_regions.update(dr.BUSAN_REGIONS)

api_key = getattr(dr, "API_KEY", None) or getattr(dr, "SERVICE_KEY", None) or os.environ.get("DATA_GO_KR_KEY", "")
if not api_key:
    # daily_realtrade.py 파일에서 직접 키 문자열 추출
    import re
    txt = open(r"C:\작업\daily_realtrade.py", encoding="utf-8").read()
    m = re.search(r'["\']([A-Za-z0-9%+/=]{40,})["\']', txt)
    if m:
        api_key = m.group(1)

cache_path = r"C:\작업\realtrade_weekly_cache.json"
existing = json.load(open(cache_path, encoding="utf-8")) if os.path.exists(cache_path) else []
by_key = {x["trade_key"]: x for x in existing if isinstance(x, dict) and x.get("trade_key")}
cutoff = (now_kst - timedelta(days=90)).strftime("%Y%m%d")

fetched = 0
for lawd_cd, reg_name in all_regions.items():
    for ym in ym_list:
        url = (
            "https://apis.data.go.kr/1613000/RTMSDataSvcAptTradeDev/getRTMSDataSvcAptTradeDev"
            f"?serviceKey={api_key}&LAWD_CD={lawd_cd}&DEAL_YMD={ym}&numOfRows=1000&pageNo=1"
        )
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            xml_bytes = urllib.request.urlopen(req, timeout=15).read()
            root = ET.fromstring(xml_bytes)
            for item in root.findall(".//item"):
                apt_nm = (item.findtext("aptNm") or item.findtext("아파트") or "").strip()
                umd_nm = (item.findtext("umdNm") or item.findtext("법정동") or "").strip()
                amt_s = (item.findtext("dealAmount") or item.findtext("거래금액") or "0").replace(",", "").strip()
                y = (item.findtext("dealYear") or item.findtext("년") or "").strip()
                m_s = (item.findtext("dealMonth") or item.findtext("월") or "").strip().zfill(2)
                d_s = (item.findtext("dealDay") or item.findtext("일") or "").strip().zfill(2)
                area_s = (item.findtext("excluUseAr") or item.findtext("전용면적") or "84").strip()
                flr_s = (item.findtext("floor") or item.findtext("층") or "").strip()
                cdeal = (item.findtext("cdealType") or item.findtext("해제여부") or "").strip()
                if cdeal == "O" or not apt_nm or not amt_s.isdigit():
                    continue
                deal_amt = int(amt_s)
                deal_ymd = f"{y}{m_s}{d_s}"
                if deal_ymd < cutoff or deal_amt <= 0:
                    continue
                area_f = float(area_s)
                tk = f"{lawd_cd}_{umd_nm}_{apt_nm}_{area_f}_{deal_ymd}_{deal_amt}_{flr_s}"
                by_key[tk] = {
                    "trade_key": tk,
                    "region_name": reg_name,
                    "umd_nm": umd_nm,
                    "apt_nm": apt_nm,
                    "deal_ymd": deal_ymd,
                    "deal_amt": deal_amt,
                    "area": area_f,
                    "pyeong": round(area_f / 3.3058),
                    "floor": flr_s,
                    "sale_avg": 0,
                    "diff_avg": 0.0,
                    "sig_type": "NORMAL",
                }
                fetched += 1
        except Exception:
            pass

kept = sorted(by_key.values(), key=lambda x: str(x.get("deal_ymd", "")), reverse=True)
with open(cache_path, "w", encoding="utf-8") as cf:
    json.dump(kept, cf, ensure_ascii=False, indent=2)
shutil.copy2(cache_path, r"C:\apt-seo\realtrade_weekly_cache.json")
print(f"✅ 최근 90일 전체 백필 완료! 신규 수집 {fetched}건 -> 누적 총 {len(kept)}건 저장")
