import os
import re
import sys
import json
import time
import shutil
import requests
from datetime import datetime, timezone, timedelta
from concurrent.futures import ThreadPoolExecutor

KST = timezone(timedelta(hours=9))
NOW_STR = datetime.now(KST).strftime("%Y.%m.%d")
ISO_DATE = datetime.now(KST).strftime("%Y-%m-%d")

SITE_BASE_URL = "https://jikno20-apt.pages.dev"
TELEGRAM_URL = "https://t.me/jikno20_radar"
CACHE_FILE = "kb_prices_cache.json"

KB_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Referer": "https://kbland.kr/",
}

def fmt_eok(man):
    man = int(round(man))
    if man <= 0:
        return "데이터 없음"
    eok = man // 10000
    rem = man % 10000
    if eok > 0 and rem > 0:
        return f"{eok}억 {rem:,}만"
    elif eok > 0:
        return f"{eok}억"
    return f"{rem:,}만"

def check_toheo(sgg, emd, rc="0"):
    sgg = str(sgg or "").strip()
    emd = str(emd or "").strip()
    if sgg == "강남구" and emd in ("압구정동", "삼성동", "청담동", "대치동"):
        return True
    if sgg == "송파구" and emd == "잠실동":
        return True
    if str(rc) == "1" and sgg in ("강남구", "서초구", "송파구", "용산구", "양천구", "영등포구", "성동구"):
        return True
    return False

def calc_acq_and_fee(sale_man):
    if sale_man <= 0:
        return 0, 0
    if sale_man <= 60000:
        tax_rate = 0.011
    elif sale_man <= 90000:
        base_r = ((sale_man / 10000.0) * (2.0 / 3.0) - 3.0) / 100.0
        tax_rate = max(0.011, base_r * 1.1)
    else:
        tax_rate = 0.033

    if sale_man < 20000:
        fee_rate = 0.005
    elif sale_man < 90000:
        fee_rate = 0.004
    elif sale_man < 120000:
        fee_rate = 0.005
    elif sale_man < 150000:
        fee_rate = 0.006
    else:
        fee_rate = 0.007

    return int(round(sale_man * tax_rate)), int(round(sale_man * fee_rate))

def _norm_name(name):
    s = re.sub(r"\(.*?\)", "", str(name or ""))
    s = re.sub(r"[^가-힣a-zA-Z0-9]", "", s)
    return s.lower()

def classify_region(info, default_grp):
    bjd = str(info.get("bjd") or "").strip()
    sido = str(info.get("sido") or "").strip()
    sgg = str(info.get("sgg") or "").strip()
    seoul_gu = ("강남구","서초구","송파구","강동구","용산구","성동구","광진구","마포구","서대문구","은평구","종로구","중구","성북구","강북구","도봉구","노원구","동대문구","중랑구","영등포구","동작구","관악구","강서구","양천구","구로구","금천구")
    busan_gu = ("해운대구","수영구","동래구","연제구","남구","부산진구","북구","사하구","금정구","강서구","기장군","사상구","영도구","동구","서구","중구")
    if bjd.startswith("11") or "서울" in sido:
        return "SEOUL"
    if bjd.startswith("26") or "부산" in sido:
        return "BUSAN"
    if bjd.startswith(("41", "28")) or "경기" in sido or "인천" in sido:
        return "METRO"
    if sgg in ("성남시 분당구", "과천시", "연수구") or any(x in sgg for x in ("수원시","용인시","성남시","화성시","하남시","고양시","안양시","광명시","부천시","평택시","남양주시","김포시","파주시","시흥시","의정부시","구리시","군포시","의왕시","광주시","오산시","이천시","안성시","양주시","포천시","여주시","남동구","부평구","계양구","미추홀구")):
        return "METRO"
    if default_grp == "BUSAN" and any(g == sgg or sgg.endswith(" " + g) for g in busan_gu):
        return "BUSAN"
    if sgg in seoul_gu:
        return "SEOUL"
    if any(g == sgg or sgg.endswith(" " + g) for g in busan_gu):
        return "BUSAN"
    return "LOCAL"

def load_realtrade_map():
    candidates = ["realtrade_weekly_cache.json", r"C:\작업\realtrade_weekly_cache.json"]
    raw_list = []
    for path in candidates:
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, list):
                    raw_list = data
                    break
            except Exception:
                pass

    rt_map = {}
    for row in raw_list:
        gu = str(row.get("region_name") or "").strip().split()[-1]
        apt = _norm_name(row.get("apt_nm"))
        deal_amt = int(row.get("deal_amt") or 0)
        if not gu or not apt or deal_amt <= 0:
            continue
        ymd = str(row.get("deal_ymd") or "")
        ymd_fmt = f"{ymd[:4]}.{ymd[4:6]}.{ymd[6:8]}" if len(ymd) == 8 else ymd
        diff_avg = round(float(row.get("diff_avg") or 0.0), 1)
        sig_type = str(row.get("sig_type") or "NORMAL")
        if diff_avg <= -4.5:
            sig_type = "DROP"
        elif diff_avg >= 1.5:
            sig_type = "SURGE"

        rec = {
            "deal_amt": deal_amt,
            "deal_ymd": ymd,
            "deal_date": ymd_fmt,
            "area": round(float(row.get("area") or 84.0), 1),
            "pyeong": int(row.get("pyeong") or 25),
            "diff_avg": diff_avg,
            "sig_type": sig_type,
        }
        key = (gu, apt)
        if key not in rt_map or ymd > rt_map[key]["deal_ymd"]:
            rt_map[key] = rec
    return rt_map

REALTRADE_MAP = load_realtrade_map()

def fetch_complex_price(args):
    cid, region_group, info = args
    sgg = info.get("sgg", "").strip()
    emd = info.get("emd", "").strip()
    nm = info.get("nm", "").strip()
    hh = int(info.get("hh") or 0)
    ym = str(info.get("ym") or "2015.01")

    if not sgg or not nm or hh < 150:
        return None

    url = "https://api.kbland.kr/land-complex/complex/mpriByType"
    mpri_list = None
    for _ in range(2):
        try:
            time.sleep(0.05)
            r = requests.get(url, params={"단지기본일련번호": str(cid)}, headers=KB_HEADERS, timeout=6)
            if r.status_code == 200:
                js = r.json()
                if str(js.get("dataHeader", {}).get("resultCode")) == "10000":
                    mpri_list = js.get("dataBody", {}).get("data")
                    break
        except Exception:
            time.sleep(0.35)

    if not isinstance(mpri_list, list) or not mpri_list:
        return None

    types_clean = []
    target = None
    for m in mpri_list:
        sale_avg = int(m.get("매매일반거래가") or 0)
        ex_ar = float(m.get("전용면적") or 0)
        if sale_avg <= 0 or ex_ar < 40.0:
            continue
        sale_high = int(m.get("매매상한가") or sale_avg)
        sale_low = int(m.get("매매하한가") or sale_avg)
        lease_avg = int(m.get("전세일반거래가") or 0)
        pyeong = max(1, round(float(m.get("전용면적평") or (ex_ar / 3.3058))))
        t_obj = {
            "area": round(ex_ar, 1),
            "pyeong": pyeong,
            "sale_avg": sale_avg,
            "sale_high": sale_high,
            "sale_low": sale_low,
            "lease_avg": lease_avg,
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

    sale_avg = target["sale_avg"]
    lease_avg = target["lease_avg"]
    gap_man = max(0, sale_avg - lease_avg) if lease_avg > 0 else 0
    j_ratio = round((lease_avg / sale_avg) * 100, 1) if (lease_avg > 0 and sale_avg > 0) else 0.0
    pp_pyeong = int(sale_avg / max(1.0, target["area"] / 3.3058))
    live_cash_man = int(round(sale_avg * 0.30))
    r_code = classify_region(info, region_group)

    return {
        "cid": str(cid),
        "group": r_code,
        "sgg": sgg,
        "emd": emd,
        "nm": nm,
        "hh": hh,
        "ym": ym,
        "rc": str(info.get("rc") or "0"),
        "rep": target,
        "types": types_clean,
        "gap_man": gap_man,
        "live_cash_man": live_cash_man,
        "j_ratio": j_ratio,
        "pp_pyeong": pp_pyeong,
    }

def evaluate_decision_metrics(item):
    rep = item["rep"]
    rt = item.get("rt")
    sale_avg = rep["sale_avg"]
    sale_high = rep.get("sale_high") or sale_avg
    sale_low = rep.get("sale_low") or sale_avg
    j_ratio = item["j_ratio"]
    hh = item["hh"]
    gap_man = item["gap_man"]
    is_toheo = check_toheo(item["sgg"], item["emd"], item.get("rc", "0"))

    gap_high = round(((sale_avg - sale_high) / sale_high * 100.0), 1) if sale_high > 0 else 0.0
    band_spread = round(((sale_high - sale_low) / sale_avg * 100.0), 1) if sale_avg > 0 else 0.0
    tax_man, fee_man = calc_acq_and_fee(sale_avg)
    extra_cost_man = tax_man + fee_man

    if rt and rt["diff_avg"] < 0:
        disc_pts = int(round(min(50.0, abs(rt["diff_avg"]) * 5.5 + 12.0)))
    else:
        disc_pts = int(round(min(45.0, abs(min(0.0, gap_high)) * 3.8)))

    j_pts = int(round(min(30.0, max(0.0, (j_ratio - 40.0) * 0.75)))) if j_ratio > 0 else 0
    hh_pts = int(round(min(20.0, (hh / 1500.0) * 20.0)))
    bargain_score = min(99, max(10, disc_pts + j_pts + hh_pts))

    tags = []
    reason_line = ""
    if rt and rt["sig_type"] == "DROP":
        sig_code = "DROP"
        tags.append(f"시세 대비 {rt['diff_avg']:+.1f}%")
        tags.append("급매 실거래")
        reason_line = f"KB시세({fmt_eok(sale_avg)}) 대비 {abs(rt['diff_avg']):.1f}% 낮은 실거래({fmt_eok(rt['deal_amt'])}) 체결"
    elif rt and rt["sig_type"] == "SURGE":
        sig_code = "SURGE"
        tags.append(f"시세 대비 {rt['diff_avg']:+.1f}%")
        tags.append("상한돌파 거래" if j_ratio < 65 else f"전세가율 {j_ratio:.0f}% 지지")
        reason_line = f"전세가율 {j_ratio:.0f}% 하방 지지 속 급매 소진되며 상한 돌파 체결" if j_ratio >= 65 else "거래 회전율 상승과 함께 KB 상한선을 뚫는 실거래 출현"
    elif gap_high >= -1.8:
        sig_code = "KB_TOP"
        tags.append(f"상한선 {gap_high:+.1f}%")
        tags.append("급매 소진" if j_ratio >= 65 else "호가 상향")
        reason_line = f"전세가율 {j_ratio:.0f}% 상승 압력이 매매 상한선을 밀어 올리는 구간" if j_ratio >= 65 else "매물 잠김 속 호가 상한선 근접 (실거래 동반 여부 점검 필요)"
    elif gap_high <= -8.5:
        sig_code = "KB_LOW"
        tags.append(f"상한 대비 {gap_high:+.1f}%")
        tags.append("저평가 밴드")
        reason_line = f"KB 상한가({fmt_eok(sale_high)}) 대비 {abs(gap_high):.1f}% 눌린 저평가 밴드"
    elif rt:
        sig_code = "RT_NORM"
        tags.append(f"실거래 {rt['diff_avg']:+.1f}%")
        tags.append("최근 거래반영")
        reason_line = f"최근 실거래({fmt_eok(rt['deal_amt'])})가 KB 일반가 밴드 내 정상 안착"
    else:
        sig_code = "NORMAL"
        if j_ratio == 0:
            tags.append("전세 데이터 없음(점수 제외)")
        elif j_ratio >= 70.0:
            tags.append(f"전세가율 {j_ratio:.0f}% 탄탄")
        if hh >= 1000:
            tags.append(f"{hh:,}세대 대단지")

    warn_level = ""
    warn_label = ""
    if j_ratio >= 82.0:
        warn_level = "RED"
        warn_label = f"전세가율 과열 ({j_ratio:.0f}% · 역전세 위험)"
    elif sig_code == "KB_TOP" and not rt and band_spread >= 14.0:
        warn_level = "RED"
        warn_label = "거래 없는 호가 상승 주의 (상하한 격차 과다)"
    elif gap_man >= 100000 or (0 < j_ratio <= 42.0):
        warn_level = "YELLOW"
        warn_label = f"갭 확대 구간 (필요 갭 {fmt_eok(gap_man)})"

    if is_toheo:
        tags = (["토허제·실거주전용"] + tags)[:2]
        if not warn_level:
            warn_level = "YELLOW"
            warn_label = "토지거래허가구역 (실거주 2년 의무 · 갭투자 불가)"
        if reason_line:
            reason_line += " · 토허제 구역으로 실거주 매수만 가능"

    return {
        "is_toheo": is_toheo,
        "sig_code": sig_code,
        "tags": tags[:2],
        "reason_line": reason_line,
        "bargain_score": bargain_score,
        "disc_pts": disc_pts,
        "j_pts": j_pts,
        "hh_pts": hh_pts,
        "warn_level": warn_level,
        "warn_label": warn_label,
        "tax_man": tax_man,
        "fee_man": fee_man,
        "extra_cost_man": extra_cost_man,
    }

def render_detail_html(item, related_items):
    rep = item["rep"]
    rt = item.get("rt")
    dm = evaluate_decision_metrics(item)
    title = f"아파트 레이더 | {item['sgg']} {item['nm']} 실부담금·급매점수·전세가율"
    desc = f"{item['sgg']} {item['emd']} {item['nm']}({item['hh']:,}세대) 매매 {fmt_eok(rep['sale_avg'])}, 실부담금 계산 및 급매 점수 {dm['bargain_score']}점."

    rt_str = f"{fmt_eok(rt['deal_amt'])} ({rt['deal_date']})" if rt else "데이터 없음"
    warn_html = f'<div class="warn-box {dm["warn_level"]}">⚠️ {dm["warn_label"]}</div>' if dm["warn_label"] else ""
    ltv_txt = "규제지역 대출 추정 (LTV 50%)" if dm["is_toheo"] else "실거주 대출 가능액 (LTV 70%)"
    ltv_amt = int(rep["sale_avg"] * (0.5 if dm["is_toheo"] else 0.7))
    live_total = (rep["sale_avg"] - ltv_amt) + dm["extra_cost_man"]
    gap_total_str = "토허제 · 갭투자 불가" if dm["is_toheo"] else (fmt_eok(item["gap_man"] + dm["extra_cost_man"]) if item["gap_man"] else "데이터 없음")

    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title}</title>
<meta name="description" content="{desc}">
<link rel="canonical" href="{SITE_BASE_URL}/apt/{item['cid']}.html">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Pretendard", "Malgun Gothic", sans-serif; background: #F4F6F9; color: #111827; font-size: 16px; line-height: 1.5; }}
  .nav {{ background: #0F172A; color: #FFFFFF; padding: 14px 16px; display: flex; justify-content: space-between; align-items: center; }}
  .nav a {{ color: #FFFFFF; text-decoration: none; font-weight: 800; font-size: 15px; }}
  .wrap {{ max-width: 540px; margin: 16px auto; padding: 0 16px 80px; }}
  .card {{ background: #FFFFFF; border-radius: 18px; padding: 20px; margin-bottom: 12px; box-shadow: 0 2px 10px rgba(15,23,42,0.04); }}
  h1 {{ font-size: 22px; font-weight: 900; margin-bottom: 4px; }}
  .sub {{ font-size: 14px; color: #6B7280; }}
  .prc {{ font-size: 24px; font-weight: 900; color: #111827; margin: 12px 0 6px; }}
  .row {{ display: flex; justify-content: space-between; padding: 10px 0; border-bottom: 1px solid #F3F4F6; font-size: 15px; }}
  .row:last-child {{ border-bottom: none; }}
  .warn-box {{ padding: 12px; border-radius: 12px; font-size: 14px; font-weight: 700; margin-top: 10px; }}
  .warn-box.RED {{ background: #FEF2F2; color: #DC2626; }}
  .warn-box.YELLOW {{ background: #FFFBEB; color: #D97706; }}
  .btn-main {{ display: block; width: 100%; text-align: center; background: #2563EB; color: #FFFFFF; font-weight: 800; font-size: 16px; padding: 15px; border-radius: 14px; text-decoration: none; margin-top: 14px; }}
</style>
</head>
<body>
<div class="nav">
  <a href="/">← 아파트 레이더 목록</a>
  <a href="{TELEGRAM_URL}" target="_blank">08:30 알람</a>
</div>
<div class="wrap">
  <div class="card">
    <div class="sub">{item['sgg']} {item['emd']} · {item['hh']:,}세대 · {NOW_STR} KB시세 기준</div>
    <h1>{item['nm']}</h1>
    <div class="prc">매매 {fmt_eok(rep['sale_avg'])} <span style="font-size:15px;color:#16A34A;">(급매 {dm['bargain_score']}점)</span></div>
    {warn_html}
  </div>
  <div class="card">
    <h2 style="font-size:17px;margin-bottom:8px;">💰 실부담금 내역 (전용 {rep['area']}㎡ 기준)</h2>
    <div class="row"><span>KB 매매 일반가</span><strong>{fmt_eok(rep['sale_avg'])}</strong></div>
    <div class="row"><span>{ltv_txt}</span><strong>-{fmt_eok(ltv_amt)}</strong></div>
    <div class="row"><span>취득세 추정 (1주택 기준)</span><strong>+{fmt_eok(dm['tax_man'])}</strong></div>
    <div class="row"><span>중개수수료 추정 (상한 기준)</span><strong>+{fmt_eok(dm['fee_man'])}</strong></div>
    <div class="row" style="color:#2563EB;font-weight:800;"><span>실거주 총 실부담 현금</span><strong>{fmt_eok(live_total)}</strong></div>
    <div class="row" style="color:#16A34A;font-weight:800;"><span>갭투자 총 실부담 현금</span><strong>{gap_total_str}</strong></div>
  </div>
  <div class="card">
    <h2 style="font-size:17px;margin-bottom:8px;">📊 전세가율 · 최근 실거래</h2>
    <div class="row"><span>전세가율 (KB 전세 {fmt_eok(rep['lease_avg'])})</span><strong>{f"{item['j_ratio']}%" if item['j_ratio'] > 0 else "데이터 없음"}</strong></div>
    <div class="row"><span>최근 국토부 실거래</span><strong>{rt_str}</strong></div>
  </div>
  <a href="/?q={item['nm']}" class="btn-main">내 예산으로 다른 단지와 비교하기</a>
</div>
</body>
</html>"""

def render_index_html(items):
    items_sorted = sorted(items, key=lambda x: x["hh"], reverse=True)

    rows_data = []
    for x in items_sorted:
        rt = x.get("rt")
        dm = evaluate_decision_metrics(x)
        rep = x["rep"]
        t1 = dm["tags"][0] if len(dm["tags"]) > 0 else ""
        t2 = dm["tags"][1] if len(dm["tags"]) > 1 else ""
        rows_data.append([
            x["cid"],
            x["group"],
            x["sgg"],
            x["emd"],
            x["nm"],
            x["hh"],
            rep["sale_avg"],
            rep["lease_avg"],
            x["j_ratio"],
            x["gap_man"],
            x["live_cash_man"],
            dm["tax_man"],
            dm["fee_man"],
            dm["bargain_score"],
            dm["disc_pts"],
            dm["j_pts"],
            dm["hh_pts"],
            dm["sig_code"],
            t1,
            t2,
            dm["reason_line"],
            dm["warn_level"],
            dm["warn_label"],
            rt["deal_date"] if rt else "",
            rt["deal_amt"] if rt else 0,
            rep["area"],
            1 if dm["is_toheo"] else 0,
        ])

    rows_json = json.dumps(rows_data, ensure_ascii=False, separators=(",", ":"))

    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>아파트 레이더 | 내 예산으로 가능한 단지·급매 점수·전세가율</title>
<meta name="description" content="내 예산으로 어디까지 가능할까? 대출·취득세·중개수수료까지 뺀 실부담금 역산, 급매 점수, 상한돌파, 전세가율 위험 점검까지 한 손으로 3초 안에 확인하세요.">
<style>
  :root {{
    --green: #16A34A;
    --red: #DC2626;
    --yellow: #D97706;
    --blue: #2563EB;
    --bg: #F3F5F8;
    --card: #FFFFFF;
    --text: #111827;
    --muted: #6B7280;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; -webkit-tap-highlight-color: transparent; }}
  html, body {{ width: 100%; overflow-x: hidden; background: var(--bg); color: var(--text); font-family: -apple-system, BlinkMacSystemFont, "Pretendard", "Malgun Gothic", sans-serif; font-size: 16px; line-height: 1.45; }}

  /* 헤더 한 줄만 네이비 */
  .brand-bar {{ background: #0F172A; color: #FFFFFF; height: 48px; padding: 0 16px; display: flex; justify-content: space-between; align-items: center; }}
  .brand-bar .logo {{ font-size: 15px; font-weight: 800; letter-spacing: -0.3px; display: flex; align-items: center; gap: 6px; }}
  .brand-bar .dot {{ width: 7px; height: 7px; border-radius: 50%; background: #38BDF8; }}
  .brand-bar .tg-link {{ color: #93C5FD; text-decoration: none; font-size: 13px; font-weight: 700; min-height: 44px; display: inline-flex; align-items: center; }}

  .container {{ max-width: 540px; margin: 0 auto; padding: 16px 16px 90px; }}

  /* 1. 질문형 큰 제목 + 업데이트 시각 한 줄 */
  .title-area {{ margin-bottom: 14px; }}
  .title-area h1 {{ font-size: 24px; font-weight: 900; letter-spacing: -0.6px; color: var(--text); line-height: 1.25; }}
  .title-area .sub-line {{ font-size: 13px; color: var(--muted); margin-top: 4px; font-weight: 500; }}

  /* 2. 예산 입력 카드 (토스/핀테크 스타일 소프트 카드, 16px 이상 입력 폰트) */
  .budget-card {{ background: var(--card); border-radius: 16px; padding: 16px; margin-bottom: 12px; box-shadow: 0 2px 10px rgba(15,23,42,0.04); }}
  .b-top {{ display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 12px; }}
  .b-label {{ font-size: 14px; font-weight: 700; color: var(--muted); }}
  .mode-toggle {{ display: inline-flex; background: #F1F5F9; border-radius: 10px; padding: 3px; }}
  .mode-btn {{ border: none; background: transparent; padding: 6px 11px; font-size: 13px; font-weight: 700; color: var(--muted); border-radius: 8px; cursor: pointer; min-height: 34px; }}
  .mode-btn.active {{ background: #FFFFFF; color: var(--blue); box-shadow: 0 1px 3px rgba(0,0,0,0.08); }}

  .input-row {{ display: flex; align-items: center; justify-content: space-between; background: #F8FAFC; border-radius: 12px; padding: 8px 14px; margin-bottom: 12px; border: 1.5px solid transparent; transition: 0.15s; }}
  .input-row:focus-within {{ background: #FFFFFF; border-color: var(--blue); }}
  .cash-human {{ font-size: 19px; font-weight: 900; color: var(--blue); letter-spacing: -0.4px; white-space: nowrap; }}
  .num-box {{ display: flex; align-items: center; gap: 4px; }}
  .num-box input {{ width: 92px; border: none; outline: none; font-size: 18px; font-weight: 800; color: var(--text); text-align: right; background: transparent; }}
  .num-box span {{ font-size: 14px; font-weight: 700; color: var(--muted); }}

  input[type="range"] {{ width: 100%; accent-color: var(--blue); height: 6px; cursor: pointer; }}
  .b-hint {{ font-size: 13px; color: var(--muted); margin-top: 8px; display: flex; justify-content: space-between; align-items: center; }}
  .b-hint strong {{ color: var(--blue); font-weight: 800; }}

  /* 가로 스크롤 칩 + 검색바 */
  .chip-row {{ display: flex; gap: 7px; overflow-x: auto; padding-bottom: 8px; margin-bottom: 8px; scrollbar-width: none; }}
  .chip-row::-webkit-scrollbar {{ display: none; }}
  .chip {{ flex: 0 0 auto; height: 36px; padding: 0 14px; border-radius: 99px; border: none; background: #FFFFFF; color: #374151; font-size: 14px; font-weight: 700; cursor: pointer; box-shadow: 0 1px 3px rgba(15,23,42,0.05); }}
  .chip.active {{ background: var(--blue); color: #FFFFFF; }}

  .search-wrap {{ margin-bottom: 10px; }}
  .search-wrap input {{ width: 100%; height: 44px; padding: 0 14px; border: 1.5px solid #E5E7EB; border-radius: 12px; font-size: 16px; background: #FFFFFF; color: var(--text); outline: none; }}
  .search-wrap input:focus {{ border-color: var(--blue); }}

  .status-line {{ font-size: 13px; color: var(--muted); font-weight: 600; margin-bottom: 10px; }}

  /* 3. 단지 카드 규칙 */
  .card-list {{ display: flex; flex-direction: column; gap: 12px; }}
  .apt-card {{ background: var(--card); border-radius: 16px; padding: 16px; cursor: pointer; box-shadow: 0 2px 8px rgba(15,23,42,0.04); border: 1px solid #EEF2F6; transition: transform 0.1s; }}
  .apt-card:active {{ transform: scale(0.99); }}
  .apt-card.warn-RED {{ border-left: 5px solid var(--red); }}
  .apt-card.warn-YELLOW {{ border-left: 5px solid var(--yellow); }}

  .c-row1 {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 8px; margin-bottom: 6px; }}
  .c-name {{ font-size: 17px; font-weight: 800; color: var(--text); letter-spacing: -0.3px; }}
  .c-loc {{ font-size: 13px; color: var(--muted); font-weight: 500; margin-top: 1px; }}
  .score-badge {{ flex: 0 0 auto; font-size: 13px; font-weight: 800; padding: 4px 9px; border-radius: 8px; }}
  .sb-green {{ background: #DCFCE7; color: var(--green); }}
  .sb-blue {{ background: #DBEAFE; color: var(--blue); }}
  .sb-gray {{ background: #F3F4F6; color: var(--muted); }}

  .c-row2 {{ display: flex; align-items: baseline; flex-wrap: wrap; gap: 8px; margin-bottom: 8px; }}
  .c-price {{ font-size: 22px; font-weight: 900; color: var(--text); letter-spacing: -0.5px; }}
  .ok-pill {{ font-size: 13px; font-weight: 800; padding: 3px 8px; border-radius: 6px; }}
  .ok-yes {{ background: #DCFCE7; color: var(--green); }}
  .ok-no {{ background: #FEE2E2; color: var(--red); }}
  .ok-warn {{ background: #FEF3C7; color: var(--yellow); }}

  .c-row3 {{ display: flex; align-items: center; flex-wrap: wrap; gap: 6px; font-size: 13px; color: var(--muted); }}
  .r-tag {{ background: #F3F4F6; color: #374151; font-weight: 700; padding: 2px 8px; border-radius: 6px; font-size: 13px; }}
  .r-tag.surge {{ background: #FEF2F2; color: var(--red); }}
  .r-tag.drop {{ background: #F0FDF4; color: var(--green); }}

  .skel {{ background: #E5E7EB; border-radius: 16px; height: 116px; animation: pulse 1.2s infinite ease-in-out; }}
  @keyframes pulse {{ 0%, 100% {{ opacity: 0.6; }} 50% {{ opacity: 1; }} }}

  .empty-card {{ background: #FFFFFF; border-radius: 16px; padding: 24px 18px; text-align: center; box-shadow: 0 2px 8px rgba(15,23,42,0.04); }}
  .empty-card h3 {{ font-size: 18px; font-weight: 800; margin-bottom: 8px; }}
  .empty-card p {{ font-size: 15px; color: var(--muted); margin-bottom: 16px; }}
  .suggest-btn {{ background: var(--blue); color: #FFFFFF; border: none; border-radius: 12px; padding: 14px 20px; font-size: 16px; font-weight: 800; cursor: pointer; width: 100%; min-height: 48px; }}

  .more-btn {{ width: 100%; height: 48px; margin-top: 12px; background: #FFFFFF; border: 1px solid #E5E7EB; border-radius: 12px; font-size: 15px; font-weight: 800; color: var(--blue); cursor: pointer; }}

  /* 4. 하단 고정 탭 */
  .bottom-nav {{ position: fixed; bottom: 0; left: 0; right: 0; height: 62px; background: #FFFFFF; border-top: 1px solid #E5E7EB; display: flex; justify-content: space-around; align-items: center; z-index: 40; padding-bottom: env(safe-area-inset-bottom); }}
  .b-tab {{ flex: 1; height: 100%; border: none; background: transparent; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px; font-size: 13px; font-weight: 500; color: var(--muted); cursor: pointer; min-width: 44px; min-height: 44px; }}
  .b-tab span.ico {{ font-size: 18px; line-height: 1; }}
  .b-tab.active {{ color: var(--blue); font-weight: 900; }}

  /* 7. 바텀시트 */
  .sheet-backdrop {{ position: fixed; inset: 0; background: rgba(15,23,42,0.55); z-index: 50; display: none; align-items: flex-end; justify-content: center; }}
  .sheet-backdrop.open {{ display: flex; }}
  .sheet {{ background: #FFFFFF; width: 100%; max-width: 540px; max-height: 88vh; border-radius: 20px 20px 0 0; padding: 14px 18px 26px; overflow-y: auto; }}
  .sheet-handle {{ width: 40px; height: 4px; background: #D1D5DB; border-radius: 99px; margin: 0 auto 14px; }}
  .sheet-head {{ display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 14px; }}
  .sheet-close {{ border: none; background: #F3F4F6; width: 36px; height: 36px; border-radius: 50%; font-size: 18px; font-weight: 800; cursor: pointer; }}
  .sec-box {{ border: 1px solid #E5E7EB; border-radius: 14px; padding: 14px; margin-bottom: 12px; }}
  .sec-box h4 {{ font-size: 15px; font-weight: 800; margin-bottom: 8px; }}
  .kv {{ display: flex; justify-content: space-between; font-size: 14px; padding: 6px 0; border-bottom: 1px solid #F9FAFB; }}
  .kv:last-child {{ border-bottom: none; }}
  .kv.total {{ font-size: 16px; font-weight: 900; color: var(--blue); border-top: 1px solid #E5E7EB; margin-top: 4px; padding-top: 10px; }}
  .sheet-save-btn {{ width: 100%; height: 52px; border: none; border-radius: 14px; background: var(--blue); color: #FFFFFF; font-size: 16px; font-weight: 800; cursor: pointer; margin-top: 6px; }}
  .sheet-save-btn.saved {{ background: var(--green); }}
</style>
</head>
<body>
<div class="brand-bar">
  <span class="logo"><span class="dot"></span>아파트 레이더</span>
  <a href="{TELEGRAM_URL}" target="_blank" class="tg-link">08:30 변화 알람 ›</a>
</div>

<div class="container">
  <div class="title-area">
    <h1>내 예산으로 어디까지 가능할까?</h1>
    <div class="sub-line">아파트 레이더 · 전국 {len(items):,}개 단지 · 매일 08:30 업데이트 ({NOW_STR})</div>
  </div>

  <div class="budget-card">
    <div class="b-top">
      <span class="b-label">내 보유 현금</span>
      <div class="mode-toggle">
        <button class="mode-btn active" id="m-LIVE" onclick="setMode('LIVE')">실거주(대출포함)</button>
        <button class="mode-btn" id="m-GAP" onclick="setMode('GAP')">전세 낀 갭투자</button>
      </div>
    </div>
    <div class="input-row">
      <div class="cash-human" id="cashHuman">3억 원</div>
      <div class="num-box">
        <input type="number" id="cashNum" value="30000" min="0" max="300000" step="1000" oninput="onCashInput()">
        <span>만 원</span>
      </div>
    </div>
    <input type="range" id="cashRange" min="5000" max="150000" step="1000" value="30000" oninput="onRangeInput()">
    <div class="b-hint">
      <span>대출·취득세·중개비 반영 실부담금</span>
      <strong id="budgetMatchHint">계산 중...</strong>
    </div>
  </div>

  <div class="chip-row">
    <button class="chip active" id="chip-BUDGET" onclick="setChip('BUDGET')">내 예산 가능</button>
    <button class="chip" id="chip-BARGAIN" onclick="setChip('BARGAIN')">급매 점수순</button>
    <button class="chip" id="chip-SURGE" onclick="setChip('SURGE')">상한돌파</button>
    <button class="chip" id="chip-SAFE" onclick="setChip('SAFE')">전세가율 안전</button>
    <button class="chip" id="chip-BUSAN" onclick="setChip('BUSAN')">부산</button>
    <button class="chip" id="chip-SEOUL" onclick="setChip('SEOUL')">서울</button>
  </div>

  <div class="search-wrap">
    <input type="text" id="qInput" placeholder="단지명, 구, 동 검색 (예: 해운대센트럴푸르지오)" oninput="onSearchInput()">
  </div>

  <div class="status-line" id="statusLine">데이터 불러오는 중...</div>

  <div class="card-list" id="cardList">
    <div class="skel"></div>
    <div class="skel"></div>
  </div>
  <button class="more-btn" id="moreBtn" onclick="loadMore()" style="display:none;">단지 더 보기</button>
</div>

<nav class="bottom-nav">
  <button class="b-tab active" id="tab-BUDGET" onclick="setBottomTab('BUDGET')">
    <span class="ico">💰</span><span>예산 역산</span>
  </button>
  <button class="b-tab" id="tab-BARGAIN" onclick="setBottomTab('BARGAIN')">
    <span class="ico">💎</span><span>급매</span>
  </button>
  <button class="b-tab" id="tab-SURGE" onclick="setBottomTab('SURGE')">
    <span class="ico">🚀</span><span>상한돌파</span>
  </button>
  <button class="b-tab" id="tab-FAV" onclick="setBottomTab('FAV')">
    <span class="ico">⭐</span><span id="favTabTxt">관심 단지</span>
  </button>
</nav>

<div class="sheet-backdrop" id="sheetBackdrop" onclick="closeSheet(event)">
  <div class="sheet" onclick="event.stopPropagation()">
    <div class="sheet-handle"></div>
    <div class="sheet-head">
      <div>
        <div style="font-size:13px;color:#6B7280;" id="shLoc">-</div>
        <h2 style="font-size:20px;font-weight:900;" id="shName">-</h2>
      </div>
      <button class="sheet-close" onclick="closeSheet()">✕</button>
    </div>

    <div class="sec-box">
      <h4>1. 실부담금 내역 (추정치 · 전용 <span id="shArea">-</span>㎡)</h4>
      <div class="kv"><span>KB 매매 일반가 ({NOW_STR})</span><strong id="shSale">-</strong></div>
      <div class="kv"><span id="shDeductLbl">대출 가능액 (LTV 70%)</span><strong id="shDeduct">-</strong></div>
      <div class="kv"><span>취득세 추정 (1주택 기본세율)</span><strong id="shTax">-</strong></div>
      <div class="kv"><span>중개수수료 추정 (법정 상한)</span><strong id="shFee">-</strong></div>
      <div class="kv total"><span>필요 총 실부담 현금</span><strong id="shTotal">-</strong></div>
    </div>

    <div class="sec-box">
      <h4>2. 급매 점수 구성 (<span id="shScore">-</span>점 / 100점)</h4>
      <div class="kv"><span>시세 대비 할인·낙폭 점수 (50점 만점)</span><strong id="shPtsDisc">-</strong></div>
      <div class="kv"><span>전세가율 하방 안전마진 (30점 만점)</span><strong id="shPtsJ">-</strong></div>
      <div class="kv"><span>단지 세대수·환금성 (20점 만점)</span><strong id="shPtsHh">-</strong></div>
      <div style="font-size:13px;color:#2563EB;font-weight:700;margin-top:8px;" id="shReason">-</div>
    </div>

    <div class="sec-box">
      <h4>3. 전세가율 · 최근 실거래 추이</h4>
      <div class="kv"><span>KB 전세 일반가 · 전세가율</span><strong id="shJeonse">-</strong></div>
      <div class="kv"><span>최근 국토부 실거래가</span><strong id="shRt">-</strong></div>
    </div>

    <div class="sec-box" id="shWarnBox">
      <h4>4. 위험 점검 항목</h4>
      <div style="font-size:14px;font-weight:700;" id="shWarnTxt">-</div>
    </div>

    <button class="sheet-save-btn" id="shSaveBtn" onclick="toggleSheetFav()">관심 단지 저장</button>
  </div>
</div>

<script>
const ROWS = {rows_json};
const ROW_MAP = new Map(ROWS.map(r => [r[0], r]));
const DATA_DATE = "{NOW_STR}";

let curMode = "LIVE";
let curChip = "BUDGET";
let curTab = "BUDGET";
let showLimit = 25;
let currentSheetCid = null;

function fmtEok(m) {{
  m = Math.round(m || 0);
  if (m <= 0) return "데이터 없음";
  const e = Math.floor(m / 10000);
  const r = m % 10000;
  if (e > 0 && r > 0) return e + "억 " + r.toLocaleString() + "만";
  if (e > 0) return e + "억 원";
  return r.toLocaleString() + "만 원";
}}

function getFavs() {{
  try {{
    return JSON.parse(localStorage.getItem("jikno_favs") || "[]");
  }} catch (e) {{
    return [];
  }}
}}
function updateFavBadge() {{
  const cnt = getFavs().length;
  document.getElementById("favTabTxt").innerText = cnt > 0 ? ("관심 (" + cnt + ")") : "관심 단지";
}}

function getCash() {{
  return Math.max(0, parseInt(document.getElementById("cashNum").value, 10) || 0);
}}
function onCashInput() {{
  const v = getCash();
  document.getElementById("cashRange").value = Math.min(150000, Math.max(5000, v));
  document.getElementById("cashHuman").innerText = v > 0 ? fmtEok(v) : "0원";
  showLimit = 25;
  renderList();
}}
function onRangeInput() {{
  const v = parseInt(document.getElementById("cashRange").value, 10) || 30000;
  document.getElementById("cashNum").value = v;
  document.getElementById("cashHuman").innerText = fmtEok(v);
  showLimit = 25;
  renderList();
}}

function onSearchInput() {{
  const kw = document.getElementById("qInput").value.trim();
  // 단지명을 직접 검색할 때는 예산 제한에 가려지지 않도록 자동으로 전체 범위로 전환
  if (kw && curChip === "BUDGET") {{
    curChip = "BARGAIN";
    document.querySelectorAll(".chip").forEach(el => el.classList.remove("active"));
    document.getElementById("chip-BARGAIN").classList.add("active");
  }}
  showLimit = 25;
  renderList();
}}

function setMode(m) {{
  curMode = m;
  document.getElementById("m-LIVE").classList.toggle("active", m === "LIVE");
  document.getElementById("m-GAP").classList.toggle("active", m === "GAP");
  showLimit = 25;
  renderList();
}}

function setChip(c) {{
  curChip = c;
  document.querySelectorAll(".chip").forEach(el => el.classList.remove("active"));
  const el = document.getElementById("chip-" + c);
  if (el) el.classList.add("active");
  showLimit = 25;
  renderList();
}}

function setBottomTab(t) {{
  curTab = t;
  document.querySelectorAll(".b-tab").forEach(el => el.classList.remove("active"));
  document.getElementById("tab-" + t).classList.add("active");
  if (t === "BUDGET") setChip("BUDGET");
  else if (t === "BARGAIN") setChip("BARGAIN");
  else if (t === "SURGE") setChip("SURGE");
  else {{
    showLimit = 25;
    renderList();
  }}
}}

function calcRealBurden(d, mode) {{
  const extra = d[11] + d[12];
  const isToheo = d[26] === 1;
  if (mode === "GAP") {{
    if (isToheo) return -1;
    return d[9] > 0 ? (d[9] + extra) : 0;
  }}
  if (isToheo) {{
    return Math.round(d[6] * 0.50) + extra;
  }}
  return d[10] + extra;
}}

function addExtraCash(addMan) {{
  const next = getCash() + addMan;
  document.getElementById("cashNum").value = next;
  onCashInput();
}}

function renderList() {{
  const cash = getCash();
  const kw = document.getElementById("qInput").value.trim().toLowerCase().replace(/\s+/g, "");
  const favs = getFavs();

  let affordableAll = 0;
  for (let i = 0; i < ROWS.length; i++) {{
    const req = calcRealBurden(ROWS[i], curMode);
    if (req > 0 && req <= cash) affordableAll++;
  }}
  document.getElementById("budgetMatchHint").innerText = "가능 " + affordableAll.toLocaleString() + "곳";

  let list = ROWS.filter(d => {{
    if (curTab === "FAV" && !favs.includes(d[0])) return false;
    if (curChip === "BUSAN" && d[1] !== "BUSAN") return false;
    if (curChip === "SEOUL" && d[1] !== "SEOUL") return false;
    if (curChip === "SURGE" && d[17] !== "SURGE" && d[17] !== "KB_TOP") return false;
    if (curChip === "SAFE" && (d[8] <= 0 || d[8] > 78 || d[21] === "RED")) return false;
    if (curChip === "BUDGET" && curTab !== "FAV" && !kw) {{
      const req = calcRealBurden(d, curMode);
      if (req <= 0 || req > cash) return false;
    }}
    if (kw) {{
      const targetStr = (d[4] + d[2] + d[3]).toLowerCase().replace(/\s+/g, "");
      if (!targetStr.includes(kw)) return false;
    }}
    return true;
  }});

  list.sort((a, b) => {{
    if (curChip === "SURGE") {{
      const sa = (a[17] === "SURGE" ? 2 : 1);
      const sb = (b[17] === "SURGE" ? 2 : 1);
      return sb - sa || b[13] - a[13];
    }}
    return b[13] - a[13] || b[5] - a[5];
  }});

  document.getElementById("statusLine").innerText =
    "조건 일치 " + list.length.toLocaleString() + "개 단지 · KB시세(" + DATA_DATE + ") 기준";

  const container = document.getElementById("cardList");
  if (list.length === 0) {{
    let stepAdd = 5000;
    let opened = 0;
    for (const step of [3000, 5000, 10000, 20000, 30000]) {{
      const cnt = ROWS.filter(d => {{
        if (curChip === "BUSAN" && d[1] !== "BUSAN") return false;
        if (curChip === "SEOUL" && d[1] !== "SEOUL") return false;
        const req = calcRealBurden(d, curMode);
        return req > 0 && req <= (cash + step);
      }}).length;
      if (cnt > 0) {{
        stepAdd = step;
        opened = cnt;
        break;
      }}
    }}

    container.innerHTML =
      '<div class="empty-card">' +
      '<h3>조건에 맞는 단지가 0개입니다</h3>' +
      '<p>' + (opened > 0 && !kw ? ('보유 현금을 <strong>' + fmtEok(stepAdd) + '</strong> 더 확보하면 <strong>' + opened.toLocaleString() + '개 단지</strong>가 열립니다.') : '검색어나 지역 필터를 넓혀서 확인해 보세요.') + '</p>' +
      (opened > 0 && !kw ? ('<button class="suggest-btn" onclick="addExtraCash(' + stepAdd + ')">+' + fmtEok(stepAdd) + ' 높여서 ' + opened.toLocaleString() + '개 단지 보기</button>') : '') +
      '</div>';
    document.getElementById("moreBtn").style.display = "none";
    return;
  }}

  container.innerHTML = list.slice(0, showLimit).map(d => {{
    const score = d[13];
    const sbCls = score >= 80 ? "sb-green" : (score >= 60 ? "sb-blue" : "sb-gray");
    const sbTxt = score >= 80 ? (score + "점 지금 봐야 할 급매") : (score >= 60 ? (score + "점 관심") : (score + "점 보통"));

    const req = calcRealBurden(d, curMode);
    const canBuy = req > 0 && req <= cash;
    let okHtml = "";
    if (req === -1) {{
      okHtml = '<span class="ok-pill ok-warn">토허제 · 갭투자 불가</span>';
    }} else if (req === 0) {{
      okHtml = '<span class="ok-pill" style="background:#F3F4F6;color:#6B7280;">전세 데이터 없음</span>';
    }} else if (canBuy) {{
      okHtml = '<span class="ok-pill ok-yes">실부담 ' + fmtEok(req) + ' · 가능</span>';
    }} else {{
      okHtml = '<span class="ok-pill ok-no">실부담 ' + fmtEok(req) + ' · ' + fmtEok(req - cash) + ' 부족</span>';
    }}

    const warnCls = d[21] ? ("warn-" + d[21]) : "";
    const jTxt = d[8] > 0 ? ("전세가율 " + d[8] + "%") : "전세 데이터 없음";
    const rtTxt = d[23] ? ("거래 " + d[23]) : "최근 거래 없음";
    const tag1Cls = (d[17] === "SURGE" || d[17] === "KB_TOP") ? "surge" : (d[17] === "DROP" ? "drop" : "");
    const tag1 = d[18] ? ('<span class="r-tag ' + tag1Cls + '">' + d[18] + '</span>') : "";
    const tag2 = d[19] ? ('<span class="r-tag">' + d[19] + '</span>') : "";

    return (
      '<div class="apt-card ' + warnCls + '" onclick="openSheet(\'' + d[0] + '\')">' +
        '<div class="c-row1">' +
          '<div><div class="c-name">' + d[4] + '</div><div class="c-loc">' + d[2] + ' ' + d[3] + ' · ' + d[5].toLocaleString() + '세대</div></div>' +
          '<span class="score-badge ' + sbCls + '">' + sbTxt + '</span>' +
        '</div>' +
        '<div class="c-row2"><span class="c-price">' + fmtEok(d[6]) + '</span>' + okHtml + '</div>' +
        '<div class="c-row3"><span>' + jTxt + ' · ' + rtTxt + '</span>' + tag1 + tag2 + '</div>' +
      '</div>'
    );
  }}).join("");

  document.getElementById("moreBtn").style.display = list.length > showLimit ? "block" : "none";
}}

function loadMore() {{
  showLimit += 25;
  renderList();
}}

function openSheet(cid) {{
  const d = ROW_MAP.get(cid);
  if (!d) return;
  currentSheetCid = cid;

  document.getElementById("shLoc").innerText = d[2] + " " + d[3] + " · " + d[5].toLocaleString() + "세대";
  document.getElementById("shName").innerText = d[4];
  document.getElementById("shArea").innerText = d[25];
  document.getElementById("shSale").innerText = fmtEok(d[6]);

  const isToheo = d[26] === 1;
  if (curMode === "GAP") {{
    document.getElementById("shDeductLbl").innerText = isToheo ? "토지거래허가구역 (갭투자 불가)" : "전세 보증금 차감 (KB 전세 일반가)";
    document.getElementById("shDeduct").innerText = isToheo ? "실거주 2년 의무" : (d[7] > 0 ? ("-" + fmtEok(d[7])) : "데이터 없음");
  }} else if (isToheo) {{
    document.getElementById("shDeductLbl").innerText = "규제지역 대출 추정 (LTV 50%)";
    document.getElementById("shDeduct").innerText = "-" + fmtEok(Math.round(d[6] * 0.5));
  }} else {{
    document.getElementById("shDeductLbl").innerText = "대출 가능액 추정 (LTV 70%)";
    document.getElementById("shDeduct").innerText = "-" + fmtEok(Math.round(d[6] * 0.7));
  }}

  document.getElementById("shTax").innerText = "+" + fmtEok(d[11]);
  document.getElementById("shFee").innerText = "+" + fmtEok(d[12]);
  const totalBurden = calcRealBurden(d, curMode);
  document.getElementById("shTotal").innerText = totalBurden === -1 ? "토허제 갭투자 불가 (실거주 탭 선택)" : (totalBurden > 0 ? fmtEok(totalBurden) : "전세 데이터 없음");

  document.getElementById("shScore").innerText = d[13];
  document.getElementById("shPtsDisc").innerText = d[14] + "점";
  document.getElementById("shPtsJ").innerText = d[8] > 0 ? (d[15] + "점") : "0점 (전세 데이터 없음)";
  document.getElementById("shPtsHh").innerText = d[16] + "점";
  document.getElementById("shReason").innerText = d[20] || "KB 일반가 밴드 내 안정 흐름";

  document.getElementById("shJeonse").innerText = d[8] > 0 ? (fmtEok(d[7]) + " (" + d[8] + "%)") : "데이터 없음";
  document.getElementById("shRt").innerText = d[24] > 0 ? (fmtEok(d[24]) + " (" + d[23] + ")") : "데이터 없음";

  const warnBox = document.getElementById("shWarnBox");
  const warnTxt = document.getElementById("shWarnTxt");
  if (d[22]) {{
    warnBox.style.borderColor = d[21] === "RED" ? "#DC2626" : "#D97706";
    warnTxt.style.color = d[21] === "RED" ? "#DC2626" : "#D97706";
    warnTxt.innerText = "⚠️ " + d[22];
  }} else {{
    warnBox.style.borderColor = "#E5E7EB";
    warnTxt.style.color = "#16A34A";
    warnTxt.innerText = "✅ 전세가율 과열·무거래 호가 급등 등 특이 위험 신호 없음";
  }}

  syncSheetFavBtn();
  document.getElementById("sheetBackdrop").classList.add("open");
}}

function closeSheet() {{
  document.getElementById("sheetBackdrop").classList.remove("open");
}}

function syncSheetFavBtn() {{
  const favs = getFavs();
  const btn = document.getElementById("shSaveBtn");
  const isSaved = favs.includes(currentSheetCid);
  btn.classList.toggle("saved", isSaved);
  btn.innerText = isSaved ? "✓ 관심 단지 저장됨 (해제하려면 탭)" : "관심 단지 저장";
}}

function toggleSheetFav() {{
  if (!currentSheetCid) return;
  let favs = getFavs();
  if (favs.includes(currentSheetCid)) favs = favs.filter(x => x !== currentSheetCid);
  else favs.push(currentSheetCid);
  localStorage.setItem("jikno_favs", JSON.stringify(favs));
  updateFavBadge();
  syncSheetFavBtn();
  if (curTab === "FAV") renderList();
}}

const initQ = new URLSearchParams(location.search).get("q");
if (initQ) document.getElementById("qInput").value = initQ;

updateFavBadge();
renderList();
</script>
</body>
</html>"""

def main():
    force_refresh = "--refresh" in sys.argv
    with open("kb_pool.json", encoding="utf-8") as f:
        pool = json.load(f)

    meta = pool.get("meta", {})
    use_cache_only = (not force_refresh) and os.path.exists(CACHE_FILE)
    cached = {}
    if use_cache_only:
        try:
            with open(CACHE_FILE, encoding="utf-8") as f:
                cached = json.load(f)
        except Exception:
            cached = {}

    tasks = []
    results = []
    for grp, id_list in [("NAT", pool.get("nat", [])), ("BUSAN", pool.get("busan", []))]:
        for cid in id_list:
            scid = str(cid)
            info = meta.get(scid)
            if not info:
                continue
            if scid in cached:
                item = cached[scid]
                item["group"] = classify_region(info, grp)
                item["rc"] = str(info.get("rc") or item.get("rc") or "0")
                results.append(item)
            elif not use_cache_only:
                tasks.append((scid, grp, info))

    print(f"캐시 히트: {len(results)}개 | 신규 KB시세 조회 대상: {len(tasks)}개...", flush=True)

    if tasks:
        batch_size = 1500
        for i in range(0, len(tasks), batch_size):
            batch = tasks[i:i + batch_size]
            with ThreadPoolExecutor(max_workers=8) as ex:
                for res in ex.map(fetch_complex_price, batch):
                    if res:
                        results.append(res)
                        cached[res["cid"]] = res
            with open(CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump(cached, f, ensure_ascii=False)

    matched_rt = 0
    for item in results:
        gu_short = item["sgg"].split()[-1]
        rt_info = REALTRADE_MAP.get((gu_short, _norm_name(item["nm"])))
        item["rt"] = rt_info
        if rt_info:
            matched_rt += 1

    print(f"최종 유효 시세: {len(results)}개 단지 (실거래 매칭 {matched_rt}개)", flush=True)

    if os.path.exists("dist"):
        shutil.rmtree("dist")
    os.makedirs("dist/apt", exist_ok=True)

    by_sgg = {}
    for item in results:
        by_sgg.setdefault(item["sgg"], []).append(item)

    sitemap_urls = [f"{SITE_BASE_URL}/"]
    for item in results:
        peers = [x for x in by_sgg.get(item["sgg"], []) if x["cid"] != item["cid"]]
        peers.sort(key=lambda x: x["hh"], reverse=True)
        html = render_detail_html(item, peers)
        with open(f"dist/apt/{item['cid']}.html", "w", encoding="utf-8") as f:
            f.write(html)
        sitemap_urls.append(f"{SITE_BASE_URL}/apt/{item['cid']}.html")

    with open("dist/index.html", "w", encoding="utf-8") as f:
        f.write(render_index_html(results))

    sitemap_xml = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    for u in sitemap_urls:
        sitemap_xml += f"  <url><loc>{u}</loc><lastmod>{ISO_DATE}</lastmod><changefreq>weekly</changefreq></url>\n"
    sitemap_xml += "</urlset>\n"
    with open("dist/sitemap.xml", "w", encoding="utf-8") as f:
        f.write(sitemap_xml)

    with open("dist/robots.txt", "w", encoding="utf-8") as f:
        f.write(f"User-agent: *\nAllow: /\nSitemap: {SITE_BASE_URL}/sitemap.xml\n")

    with open("dist/google894f2b1e5c838284.html", "w", encoding="utf-8") as f:
        f.write("google-site-verification: google894f2b1e5c838284.html\n")

    with open("dist/naver88d08aa267b4ce5fe3521adc264171ae.html", "w", encoding="utf-8") as f:
        f.write("naver-site-verification: naver88d08aa267b4ce5fe3521adc264171ae.html\n")

    print(f"🎉 빌드 완료! dist/ 내 총 {len(results) + 1}개 페이지 생성됨.", flush=True)

if __name__ == "__main__":
    main()
