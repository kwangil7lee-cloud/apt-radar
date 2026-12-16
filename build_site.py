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
        return "-"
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
        disc_pts = min(50.0, abs(rt["diff_avg"]) * 5.5 + 12.0)
    else:
        disc_pts = min(45.0, abs(min(0.0, gap_high)) * 3.8)
    j_pts = min(30.0, max(0.0, (j_ratio - 40.0) * 0.75)) if j_ratio > 0 else 5.0
    hh_pts = min(20.0, (hh / 1500.0) * 20.0)
    bargain_score = int(round(min(99, max(12, disc_pts + j_pts + hh_pts))))

    reason_line = ""
    if rt and rt["sig_type"] == "DROP":
        sig_code = "DROP"
        sig_label = f"💎 급매실거래 {rt['diff_avg']:+.1f}%"
        reason_line = f"💡 판단근거: KB일반가 대비 {abs(rt['diff_avg']):.1f}% 할인 실거래 체결 · 급매 {bargain_score}점"
    elif rt and rt["sig_type"] == "SURGE":
        sig_code = "SURGE"
        sig_label = f"🚀 상한돌파 {rt['diff_avg']:+.1f}%"
        reason_line = f"💡 돌파원인: 전세가율 {j_ratio:.0f}% 하방 지지 속 급매 소진되며 상한 돌파 체결" if j_ratio >= 65 else "💡 돌파원인: KB 시세 상단 뚫는 실거래 출현으로 호가 상향 압력 확대"
    elif gap_high >= -1.8:
        sig_code = "KB_TOP"
        sig_label = f"🔥 상한선근접 ({gap_high:+.1f}%)"
        reason_line = f"💡 돌파원인: 전세가율 {j_ratio:.0f}% 상승 압력이 매매 상한선을 밀어 올리는 구간" if j_ratio >= 65 else "💡 돌파원인: 매물 잠김 속 호가 상한선 근접 · 실거래 동반 여부 체크 필요"
    elif gap_high <= -8.5:
        sig_code = "KB_LOW"
        sig_label = f"📉 저평가밴드 ({gap_high:+.1f}%)"
        reason_line = f"💡 판단근거: 상한가 대비 {abs(gap_high):.1f}% 눌린 저평가 구간 · 급매 {bargain_score}점"
    elif rt:
        sig_code = "RT_NORM"
        sig_label = f"📡 실거래 {rt['diff_avg']:+.1f}%"
        reason_line = f"💡 판단근거: 최근 실거래가 KB 밴드 내 안착 · 전세가율 {j_ratio:.0f}% 수준"
    else:
        sig_code = "NORMAL"
        sig_label = ""

    warn_code = ""
    warn_label = ""
    if j_ratio >= 82.0:
        warn_code = "J_OVERHEAT"
        warn_label = f"🚨 전세가율 과열 ({j_ratio:.0f}%)"
    elif sig_code == "KB_TOP" and not rt and band_spread >= 14.0:
        warn_code = "NO_TRADE_UP"
        warn_label = "🚨 거래없는 호가상승 주의"
    elif gap_man >= 100000 or (0 < j_ratio <= 42.0):
        warn_code = "GAP_WIDE"
        warn_label = f"🚨 갭 확대 ({fmt_eok(gap_man)})"

    if is_toheo:
        warn_code = warn_code or "TOHEO"
        warn_label = "⚠️ 토허제·실거주전용(갭불가)"
        reason_line = (reason_line + " · 토지거래허가구역(실거주 2년 의무)") if reason_line else "⚠️ 토지거래허가구역: 전세 낀 갭투자 불가 · 실거주 매수만 가능"

    return {
        "is_toheo": is_toheo,
        "sig_code": sig_code,
        "sig_label": sig_label,
        "reason_line": reason_line,
        "bargain_score": bargain_score,
        "warn_code": warn_code,
        "warn_label": warn_label,
        "extra_cost_man": extra_cost_man,
    }

def render_detail_html(item, related_items):
    rep = item["rep"]
    rt = item.get("rt")
    dm = evaluate_decision_metrics(item)
    title = f"[{item['sgg']} {item['emd']}] {item['nm']} 실부담금·급매점수·기회비용 분석 ({ISO_DATE[:4]})"
    desc = f"{item['sgg']} {item['emd']} {item['nm']}({item['hh']:,}세대) 매매 {fmt_eok(rep['sale_avg'])}, 세금·중개보수 포함 실부담금 및 급매 점수 {dm['bargain_score']}점."

    low_p = rep.get("sale_low") or rep["sale_avg"]
    high_p = rep.get("sale_high") or rep["sale_avg"]
    span = max(1, high_p - low_p)
    avg_pos = min(100, max(0, round((rep["sale_avg"] - low_p) / span * 100)))
    rt_pos = min(100, max(0, round((rt["deal_amt"] - low_p) / span * 100))) if rt else avg_pos

    ltv_rate = 0.50 if dm["is_toheo"] else 0.70
    live_total = int(round(rep["sale_avg"] * (1.0 - ltv_rate))) + dm["extra_cost_man"]
    gap_total_txt = "토허제·갭불가" if dm["is_toheo"] else (fmt_eok(item["gap_man"] + dm["extra_cost_man"]) if item["gap_man"] else "-")

    reason_html = f'<div style="margin-top:12px;background:rgba(2,132,199,0.15);border:1px solid rgba(56,189,248,0.35);color:#E0F2FE;padding:10px 14px;border-radius:10px;font-size:13px;font-weight:700;">{dm["reason_line"]}</div>' if dm["reason_line"] else ""
    warn_html = f'<span style="background:rgba(239,68,68,0.2);color:#FCA5A5;border:1px solid rgba(239,68,68,0.4);font-weight:800;font-size:12px;padding:4px 10px;border-radius:6px;">{dm["warn_label"]}</span>' if dm["warn_label"] else ""

    types_rows = ""
    for t in item["types"]:
        g = max(0, t["sale_avg"] - t["lease_avg"]) if t["lease_avg"] > 0 else 0
        jr = round(t["lease_avg"] / t["sale_avg"] * 100, 1) if (t["lease_avg"] > 0 and t["sale_avg"] > 0) else 0
        tx, fe = calc_acq_and_fee(t["sale_avg"])
        real_g = "토허제 불가" if dm["is_toheo"] else (fmt_eok(g + tx + fe) if g > 0 else "-")
        types_rows += f"""
        <tr>
          <td>전용 <strong>{t['area']}㎡</strong> ({t['pyeong']}평)</td>
          <td class="num"><strong>{fmt_eok(t['sale_avg'])}</strong></td>
          <td class="num">{fmt_eok(t['lease_avg']) if t['lease_avg'] else '-'}</td>
          <td class="num">{f"{jr}%" if jr else '-'}</td>
          <td class="num accent">{real_g}</td>
        </tr>
        """

    rel_links = ""
    for r in related_items[:6]:
        rel_links += f"""
        <a href="/apt/{r['cid']}.html" class="rel-card">
          <div class="rel-top">{r['sgg']} {r['emd']} · {r['hh']:,}세대</div>
          <div class="rel-nm">{r['nm']}</div>
          <div class="rel-prc">{fmt_eok(r['rep']['sale_avg'])} <span>(전세가율 {r['j_ratio']}%)</span></div>
        </a>
        """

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
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Pretendard", "Malgun Gothic", sans-serif; background: #0B1120; color: #F8FAFC; line-height: 1.5; }}
  .topbar {{ background: #060A14; border-bottom: 1px solid #1E293B; padding: 14px 20px; display: flex; justify-content: space-between; align-items: center; }}
  .topbar a {{ color: #F8FAFC; text-decoration: none; font-weight: 900; font-size: 15px; }}
  .topbar .tg-top {{ background: #0284C7; padding: 6px 13px; border-radius: 8px; font-size: 13px; }}
  .wrap {{ max-width: 840px; margin: 24px auto; padding: 0 16px 60px; }}
  .breadcrumb {{ font-size: 13px; color: #94A3B8; margin-bottom: 12px; display: flex; justify-content: space-between; align-items: center; }}
  .breadcrumb a {{ color: #38BDF8; text-decoration: none; }}
  .hero {{ background: #111827; border: 1px solid #1E293B; border-radius: 18px; padding: 24px; margin-bottom: 18px; }}
  .badges {{ display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 10px; }}
  .badge {{ background: rgba(56,189,248,0.14); color: #38BDF8; border: 1px solid rgba(56,189,248,0.3); font-weight: 800; font-size: 12px; padding: 4px 10px; border-radius: 6px; }}
  .score-b {{ background: rgba(16,185,129,0.18); color: #34D399; border: 1px solid rgba(16,185,129,0.35); font-weight: 900; font-size: 12px; padding: 4px 10px; border-radius: 6px; }}
  h1 {{ font-size: 26px; font-weight: 900; margin-bottom: 6px; color: #FFFFFF; }}
  .meta {{ font-size: 14px; color: #94A3B8; }}
  .band-wrap {{ margin-top: 16px; background: #0F172A; border: 1px solid #1E293B; border-radius: 12px; padding: 14px 16px; }}
  .band-labels {{ display: flex; justify-content: space-between; font-size: 12px; color: #94A3B8; margin-bottom: 8px; }}
  .band-track {{ position: relative; height: 10px; background: #1E293B; border-radius: 99px; }}
  .band-fill {{ position: absolute; left: 0; top: 0; height: 100%; background: linear-gradient(90deg, #0284C7, #38BDF8); border-radius: 99px; }}
  .band-dot {{ position: absolute; top: -4px; width: 18px; height: 18px; border-radius: 50%; background: #F43F5E; border: 3px solid #FFFFFF; transform: translateX(-50%); }}
  .kpi-grid {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px; margin-top: 16px; }}
  @media (min-width: 640px) {{ .kpi-grid {{ grid-template-columns: repeat(4, 1fr); }} }}
  .kpi {{ background: #0F172A; border: 1px solid #1E293B; border-radius: 12px; padding: 14px; }}
  .kpi-lbl {{ font-size: 12px; color: #94A3B8; font-weight: 600; }}
  .kpi-val {{ font-size: 19px; font-weight: 900; color: #FFFFFF; margin-top: 4px; }}
  .kpi-sub {{ font-size: 11px; color: #64748B; margin-top: 3px; }}
  .accent {{ color: #FB7185; }}
  .blue {{ color: #38BDF8; }}
  .box {{ background: #111827; border: 1px solid #1E293B; border-radius: 18px; padding: 24px; margin-bottom: 18px; }}
  h2 {{ font-size: 18px; font-weight: 800; margin-bottom: 14px; color: #F8FAFC; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 14px; }}
  th {{ background: #0F172A; text-align: left; padding: 10px; border-bottom: 1px solid #334155; color: #94A3B8; font-weight: 700; }}
  th.num, td.num {{ text-align: right; }}
  td {{ padding: 11px 10px; border-bottom: 1px solid #1E293B; color: #E2E8F0; }}
  .rel-grid {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 10px; }}
  @media (min-width: 640px) {{ .rel-grid {{ grid-template-columns: repeat(3, 1fr); }} }}
  .rel-card {{ display: block; background: #0F172A; border: 1px solid #1E293B; border-radius: 10px; padding: 12px; text-decoration: none; color: inherit; }}
  .rel-top {{ font-size: 11px; color: #94A3B8; }}
  .rel-nm {{ font-size: 14px; font-weight: 800; margin: 2px 0; color: #F8FAFC; }}
  .rel-prc {{ font-size: 13px; font-weight: 700; color: #38BDF8; }}
</style>
</head>
<body>
<div class="topbar">
  <a href="/">⚡ JIKNO20 DECISION TERMINAL</a>
  <a href="{TELEGRAM_URL}" target="_blank" class="tg-top">📲 매일 08:30 변화 알람</a>
</div>
<div class="wrap">
  <div class="breadcrumb">
    <div><a href="/">터미널 홈</a> &gt; {item['sgg']} &gt; {item['emd']} &gt; {item['nm']}</div>
  </div>
  <div class="hero">
    <div class="badges">
      <span class="badge">{item['sgg']} {item['emd']} · {NOW_STR}</span>
      <span class="score-b">급매 {dm['bargain_score']}점 / 100</span>
      {warn_html}
    </div>
    <h1>{item['nm']}</h1>
    <div class="meta">총 {item['hh']:,}세대 · 준공 {item['ym']} · 기준 전용 {rep['area']}㎡({rep['pyeong']}평) · 평당 {item['pp_pyeong']:,}만 원</div>
    {reason_html}
    <div class="band-wrap">
      <div class="band-labels">
        <span>KB 하한 {fmt_eok(low_p)}</span>
        <span>시세 밴드 위치 ({avg_pos}%)</span>
        <span>KB 상한 {fmt_eok(high_p)}</span>
      </div>
      <div class="band-track">
        <div class="band-fill" style="width:{avg_pos}%;"></div>
        <div class="band-dot" style="left:{rt_pos}%;"></div>
      </div>
    </div>
    <div class="kpi-grid">
      <div class="kpi">
        <div class="kpi-lbl">KB 매매 일반가</div>
        <div class="kpi-val">{fmt_eok(rep['sale_avg'])}</div>
        <div class="kpi-sub">취득세+복비 약 {fmt_eok(dm['extra_cost_man'])}</div>
      </div>
      <div class="kpi">
        <div class="kpi-lbl">실거주 총 실부담금</div>
        <div class="kpi-val blue">{fmt_eok(live_total)}</div>
        <div class="kpi-sub">LTV {int(ltv_rate*100)}% + 세금·복비</div>
      </div>
      <div class="kpi">
        <div class="kpi-lbl">전세가율</div>
        <div class="kpi-val accent">{item['j_ratio']}%</div>
        <div class="kpi-sub">전세 {fmt_eok(rep['lease_avg'])}</div>
      </div>
      <div class="kpi">
        <div class="kpi-lbl">갭투자 총 실부담금</div>
        <div class="kpi-val">{gap_total_txt}</div>
        <div class="kpi-sub">순수갭 {fmt_eok(item['gap_man'])} + 부대비</div>
      </div>
    </div>
  </div>
  <div class="box">
    <h2>📐 평형별 KB시세 · 전세가율 · 총 실부담금(세금·중개비 포함)</h2>
    <table>
      <thead>
        <tr>
          <th>면적(평형)</th>
          <th class="num">매매 일반가</th>
          <th class="num">전세 일반가</th>
          <th class="num">전세가율</th>
          <th class="num">갭+세금·복비</th>
        </tr>
      </thead>
      <tbody>{types_rows}</tbody>
    </table>
  </div>
  <div class="box">
    <h2>🏘️ {item['sgg']} 인근 주요 단지 비교</h2>
    <div class="rel-grid">{rel_links}</div>
  </div>
</div>
</body>
</html>"""

def build_rows_and_index(items):
    items_sorted = sorted(items, key=lambda x: x["hh"], reverse=True)

    cnt_seoul = sum(1 for x in items if x["group"] == "SEOUL")
    cnt_metro = sum(1 for x in items if x["group"] == "METRO")
    cnt_busan = sum(1 for x in items if x["group"] == "BUSAN")
    cnt_local = sum(1 for x in items if x["group"] == "LOCAL")

    cnt_surge = 0
    cnt_drop = 0
    cnt_warn = 0
    cnt_rt = sum(1 for x in items if x.get("rt"))

    # [0:cid, 1:grp, 2:sgg, 3:emd, 4:nm, 5:hh, 6:sale_man, 7:j_ratio, 8:gap_man, 9:live_man,
    #  10:sig_code, 11:sig_label, 12:bargain_score, 13:band_pct, 14:rt_txt,
    #  15:extra_cost_man, 16:reason_line, 17:warn_code, 18:warn_label, 19:is_toheo]
    search_rows = []
    for x in items_sorted:
        rt = x.get("rt")
        dm = evaluate_decision_metrics(x)
        sc = dm["sig_code"]
        if sc in ("SURGE", "KB_TOP"):
            cnt_surge += 1
        if sc in ("DROP", "KB_LOW"):
            cnt_drop += 1
        if dm["warn_code"]:
            cnt_warn += 1

        rep = x["rep"]
        low_p = rep.get("sale_low") or rep["sale_avg"]
        high_p = rep.get("sale_high") or rep["sale_avg"]
        span = max(1, high_p - low_p)
        cur_p = rt["deal_amt"] if rt else rep["sale_avg"]
        band_pct = min(100, max(0, round((cur_p - low_p) / span * 100)))

        search_rows.append([
            x["cid"],
            x["group"],
            x["sgg"],
            x["emd"],
            x["nm"],
            x["hh"],
            rep["sale_avg"],
            x["j_ratio"],
            x["gap_man"],
            x["live_cash_man"],
            sc,
            dm["sig_label"],
            dm["bargain_score"],
            band_pct,
            f"{fmt_eok(rt['deal_amt'])} ({rt['diff_avg']:+.1f}%)" if rt else "",
            dm["extra_cost_man"],
            dm["reason_line"],
            dm["warn_code"],
            dm["warn_label"],
            1 if dm["is_toheo"] else 0,
        ])

    html = f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>직노20퍼센트 전국 {len(items):,}개 아파트 매수 판단 터미널 · 실부담금·급매점수·토허제 반영 ({ISO_DATE[:4]})</title>
<meta name="description" content="대출·취득세·중개수수료까지 뺀 총 실부담금 역산, 급매 점수 100점 정렬, 상한돌파 원인, 토지거래허가구역 갭투자 차단까지 한 번에 결정하세요.">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Pretendard", "Malgun Gothic", sans-serif; background: #0B1120; color: #F8FAFC; line-height: 1.5; }}
  .topbar {{ background: #060A14; border-bottom: 1px solid #1E293B; padding: 13px 20px; display: flex; justify-content: space-between; align-items: center; }}
  .brand {{ font-size: 15px; font-weight: 900; letter-spacing: -0.3px; color: #FFFFFF; display: flex; align-items: center; gap: 8px; }}
  .brand span {{ background: #0284C7; font-size: 11px; padding: 2px 7px; border-radius: 5px; }}
  .tg-btn {{ background: #1E293B; border: 1px solid #334155; color: #38BDF8; text-decoration: none; font-size: 12px; font-weight: 800; padding: 6px 12px; border-radius: 8px; }}
  .hero {{ background: radial-gradient(circle at top center, #172554 0%, #0B1120 72%); padding: 26px 16px 22px; border-bottom: 1px solid #1E293B; }}
  .hero-in {{ max-width: 1040px; margin: 0 auto; }}
  .hero-top {{ margin-bottom: 16px; }}
  .hero h1 {{ font-size: 24px; font-weight: 900; letter-spacing: -0.5px; color: #FFFFFF; }}
  .hero p {{ font-size: 13px; color: #94A3B8; margin-top: 4px; }}
  .kpi-strip {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 10px; margin-bottom: 16px; }}
  @media (min-width: 640px) {{ .kpi-strip {{ grid-template-columns: repeat(4, 1fr); }} }}
  .k-card {{ background: rgba(15, 23, 42, 0.85); border: 1px solid #1E293B; border-radius: 12px; padding: 12px 14px; cursor: pointer; transition: 0.15s; }}
  .k-card:hover {{ border-color: #38BDF8; }}
  .k-lbl {{ font-size: 11px; font-weight: 700; color: #94A3B8; }}
  .k-val {{ font-size: 19px; font-weight: 900; margin-top: 2px; font-variant-numeric: tabular-nums; }}
  .c-cyan {{ color: #38BDF8; }}
  .c-rose {{ color: #FB7185; }}
  .c-emerald {{ color: #34D399; }}
  .c-amber {{ color: #FBBF24; }}

  .cmd-box {{ background: #111827; border: 1px solid #334155; border-radius: 14px; padding: 14px; display: grid; grid-template-columns: 1fr; gap: 10px; }}
  @media (min-width: 768px) {{ .cmd-box {{ grid-template-columns: 1.2fr 1fr 1fr 1.5fr; }} }}
  .c-field label {{ display: block; font-size: 11px; font-weight: 700; color: #94A3B8; margin-bottom: 4px; }}
  .c-field select, .c-field input {{ width: 100%; padding: 10px 12px; border-radius: 8px; border: 1px solid #334155; background: #0B1120; color: #FFFFFF; font-size: 14px; font-weight: 800; }}
  .c-field input::placeholder {{ color: #64748B; font-weight: 500; }}

  .wrap {{ max-width: 1040px; margin: 20px auto; padding: 0 16px 64px; }}
  .filter-row {{ display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px; margin-bottom: 12px; }}
  .tabs {{ display: flex; gap: 6px; flex-wrap: wrap; }}
  .tab {{ background: #111827; border: 1px solid #1E293B; color: #CBD5E1; padding: 7px 12px; border-radius: 8px; font-size: 12px; font-weight: 800; cursor: pointer; }}
  .tab.active {{ background: #0284C7; color: #FFFFFF; border-color: #0284C7; }}
  .tab.fav-tab {{ color: #FBBF24; border-color: rgba(251,191,36,0.4); }}
  .tab.fav-tab.active {{ background: #D97706; color: #FFFFFF; border-color: #D97706; }}

  .sig-chips {{ display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 14px; }}
  .chip {{ background: #0F172A; border: 1px solid #334155; color: #94A3B8; padding: 6px 11px; border-radius: 99px; font-size: 12px; font-weight: 800; cursor: pointer; }}
  .chip.active {{ background: #F8FAFC; color: #0B1120; border-color: #F8FAFC; }}
  .chip.c-s.active {{ background: #E11D48; color: #FFFFFF; border-color: #E11D48; }}
  .chip.c-d.active {{ background: #059669; color: #FFFFFF; border-color: #059669; }}
  .chip.c-w.active {{ background: #B91C1C; color: #FFFFFF; border-color: #EF4444; }}

  .status-bar {{ display: flex; justify-content: space-between; align-items: center; font-size: 12px; color: #94A3B8; margin-bottom: 12px; flex-wrap: wrap; gap: 8px; }}

  .grid {{ display: grid; grid-template-columns: 1fr; gap: 12px; }}
  @media (min-width: 680px) {{ .grid {{ grid-template-columns: repeat(2, 1fr); }} }}

  .apt-card {{ position: relative; display: block; background: #111827; border: 1px solid #1E293B; border-left: 4px solid #334155; border-radius: 12px; padding: 15px 16px; text-decoration: none; color: inherit; transition: 0.15s; }}
  .apt-card:hover {{ border-color: #38BDF8; transform: translateY(-1px); }}
  .apt-card.edge-surge {{ border-left-color: #F43F5E; }}
  .apt-card.edge-drop {{ border-left-color: #10B981; }}
  .apt-card.edge-warn {{ border-left-color: #EF4444; }}

  .ac-head {{ display: flex; justify-content: space-between; align-items: center; gap: 6px; margin-bottom: 6px; flex-wrap: wrap; }}
  .ac-loc {{ font-size: 12px; color: #94A3B8; font-weight: 600; }}
  .pill-row {{ display: flex; gap: 5px; align-items: center; flex-wrap: wrap; }}
  .b-score {{ font-size: 11px; font-weight: 900; padding: 2px 7px; border-radius: 5px; background: rgba(16,185,129,0.16); color: #34D399; }}
  .sig-tag {{ font-size: 11px; font-weight: 800; padding: 2px 7px; border-radius: 5px; background: #1E293B; color: #CBD5E1; }}
  .sig-tag.t-surge {{ background: rgba(244,63,94,0.18); color: #FB7185; }}
  .sig-tag.t-drop {{ background: rgba(16,185,129,0.18); color: #34D399; }}
  .warn-tag {{ font-size: 11px; font-weight: 800; padding: 2px 7px; border-radius: 5px; background: rgba(239,68,68,0.22); color: #FCA5A5; border: 1px solid rgba(239,68,68,0.45); }}
  .star-btn {{ background: none; border: none; color: #64748B; font-size: 16px; cursor: pointer; padding: 0 2px; line-height: 1; }}
  .star-btn.on {{ color: #FBBF24; }}

  .ac-mid {{ display: flex; justify-content: space-between; align-items: baseline; gap: 8px; margin-bottom: 6px; }}
  .ac-nm {{ font-size: 17px; font-weight: 900; color: #FFFFFF; letter-spacing: -0.3px; }}
  .ac-prc {{ font-size: 18px; font-weight: 900; color: #38BDF8; font-variant-numeric: tabular-nums; white-space: nowrap; }}

  .reason-line {{ font-size: 12px; color: #BAE6FD; background: rgba(2,132,199,0.12); padding: 5px 9px; border-radius: 6px; margin-bottom: 8px; font-weight: 600; }}

  .mini-bar {{ height: 4px; background: #1E293B; border-radius: 99px; overflow: hidden; margin-bottom: 8px; }}
  .mini-fill {{ height: 100%; background: linear-gradient(90deg, #0284C7, #38BDF8); }}
  .edge-surge .mini-fill {{ background: linear-gradient(90deg, #F43F5E, #FB7185); }}
  .edge-drop .mini-fill {{ background: linear-gradient(90deg, #059669, #34D399); }}

  .ac-foot {{ display: flex; justify-content: space-between; align-items: center; font-size: 12px; color: #94A3B8; flex-wrap: wrap; gap: 6px; }}
  .ac-foot strong {{ color: #F8FAFC; }}
  .rt-inline {{ font-size: 11px; font-weight: 800; color: #34D399; }}

  .more-btn {{ width: 100%; margin-top: 16px; padding: 13px; background: #1E293B; border: 1px solid #334155; color: #F8FAFC; font-size: 13px; font-weight: 800; border-radius: 10px; cursor: pointer; }}
  .more-btn:hover {{ background: #334155; }}

  .cta {{ background: linear-gradient(135deg, #0284C7 0%, #1E3A8A 100%); border-radius: 16px; padding: 22px; margin-top: 30px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 14px; }}
  .cta a {{ background: #0B1120; color: #FFFFFF; text-decoration: none; font-weight: 800; padding: 11px 20px; border-radius: 9px; font-size: 14px; }}
</style>
</head>
<body>
<div class="topbar">
  <div class="brand">⚡ JIKNO20 DECISION TERMINAL <span>판단 앱</span></div>
  <a href="{TELEGRAM_URL}" target="_blank" class="tg-btn">📲 매일 08:30 변화 알람</a>
</div>

<div class="hero">
  <div class="hero-in">
    <div class="hero-top">
      <h1>전국 {len(items):,}개 아파트 매수 판단 · 총 실부담금 역산 터미널</h1>
      <p>{NOW_STR} 기준 · 대출·취득세·중개보수 + 토허제(갭불가·LTV50%) + 급매 점수 + 위험 경고등</p>
    </div>

    <div class="kpi-strip">
      <div class="k-card" onclick="quickSort('BARGAIN')">
        <div class="k-lbl">💎 급매·저평가 포착</div>
        <div class="k-val c-emerald">{cnt_drop:,}개 (점수순)</div>
      </div>
      <div class="k-card" onclick="quickSig('SURGE_ALL')">
        <div class="k-lbl">🚀 상한선 돌파·근접</div>
        <div class="k-val c-rose">{cnt_surge:,}개 (원인분석)</div>
      </div>
      <div class="k-card" onclick="quickSig('WARN')">
        <div class="k-lbl">🚨 위험 경고등 · 토허제</div>
        <div class="k-val c-amber">{cnt_warn:,}개 주의</div>
      </div>
      <div class="k-card" onclick="quickFav()">
        <div class="k-lbl">⭐ 내 관심단지 보관함</div>
        <div class="k-val c-cyan" id="favCountKpi">0개 저장됨</div>
      </div>
    </div>

    <div class="cmd-box">
      <div class="c-field">
        <label>① 매수 전략 (세금·중개비·토허제 반영)</label>
        <select id="modeSel" onchange="resetAndRender()">
          <option value="GAP">전세 낀 갭투자 총 실부담금</option>
          <option value="LIVE70">실거주 (LTV 70%·토허제50%)</option>
          <option value="LIVE80">생애최초 (LTV 80%) 실부담금</option>
        </select>
      </div>
      <div class="c-field">
        <label>② 내 총 실부담 현금 한도</label>
        <select id="cashSel" onchange="resetAndRender()">
          <option value="0">전체 예산 보기</option>
          <option value="10000">1억 원 이하</option>
          <option value="20000">2억 원 이하</option>
          <option value="30000">3억 원 이하</option>
          <option value="50000">5억 원 이하</option>
          <option value="100000">10억 원 이하</option>
        </select>
      </div>
      <div class="c-field">
        <label>③ 판단 정렬 기준</label>
        <select id="sortSel" onchange="resetAndRender()">
          <option value="BARGAIN">급매 점수 높은 순 (지금 볼 단지)</option>
          <option value="SIG">상한돌파·실거래 시그널 우선</option>
          <option value="REAL_ASC">총 실부담금 적은 순</option>
          <option value="JRATIO">전세가율 높은 순</option>
          <option value="HH">세대수 큰 순</option>
        </select>
      </div>
      <div class="c-field">
        <label>④ 단지명 · 시 · 구 · 동 검색</label>
        <input type="text" id="q" placeholder="예: 해운대구, 해운대센트럴푸르지오, 래미안" oninput="resetAndRender()">
      </div>
    </div>
  </div>
</div>

<div class="wrap">
  <div class="filter-row">
    <div class="tabs">
      <button class="tab active" onclick="setGrp('ALL', this)">전국 ({len(items):,})</button>
      <button class="tab" onclick="setGrp('SEOUL', this)">서울 ({cnt_seoul:,})</button>
      <button class="tab" onclick="setGrp('METRO', this)">경기·인천 ({cnt_metro:,})</button>
      <button class="tab" onclick="setGrp('BUSAN', this)">부산 ({cnt_busan:,})</button>
      <button class="tab" onclick="setGrp('LOCAL', this)">광역시·지방 ({cnt_local:,})</button>
      <button class="tab fav-tab" id="tab-FAV" onclick="setGrp('FAV', this)">⭐ 내 관심단지</button>
    </div>
  </div>

  <div class="sig-chips">
    <button class="chip active" id="chip-ALL" onclick="setSig('ALL')">전체 보기</button>
    <button class="chip c-d" id="chip-DROP_ALL" onclick="setSig('DROP_ALL')">💎 급매·저평가 ({cnt_drop:,})</button>
    <button class="chip c-s" id="chip-SURGE_ALL" onclick="setSig('SURGE_ALL')">🚀 상한 돌파·근접 ({cnt_surge:,})</button>
    <button class="chip c-w" id="chip-WARN" onclick="setSig('WARN')">🚨 위험 경고등·토허제 ({cnt_warn:,})</button>
    <button class="chip" id="chip-RT" onclick="setSig('RT')">📡 최근 실거래 ({cnt_rt})</button>
    <button class="chip" id="chip-SAFE_ONLY" onclick="setSig('SAFE_ONLY')">✅ 경고등 없는 안전단지</button>
  </div>

  <div class="status-bar">
    <span id="resStat">데이터 로딩 중...</span>
    <span>* 토허제(강남·송파·주요 재건축)는 갭투자 자동 제외 및 LTV 50% 적용</span>
  </div>

  <div id="listGrid" class="grid"></div>
  <button id="moreBtn" class="more-btn" onclick="loadMore()" style="display:none;">+ 더 많은 단지 불러오기</button>

  <div class="cta">
    <div>
      <strong style="font-size:16px;">📲 매일 아침 08:30 관심 단지 가격·거래·전세가율 변화 브리핑</strong>
      <div style="font-size:13px;color:#E0F2FE;margin-top:3px;">변동이 포착된 날 아침 08:30, 가격·실거래·전세가율 핵심 변화만 텔레그램으로 짧게 받아보세요.</div>
    </div>
    <a href="{TELEGRAM_URL}" target="_blank">08:30 변화 알람 무료 구독</a>
  </div>
</div>

<script>
let ROWS = [];
let curGrp = "ALL";
let curSig = "ALL";
let limitCnt = 40;
let filteredCache = [];

function getFavs() {{
  try {{ return JSON.parse(localStorage.getItem("jikno_favs") || "[]"); }} catch (e) {{ return []; }}
}}
function updateFavKpi() {{
  const cnt = getFavs().length;
  document.getElementById("favCountKpi").innerText = cnt + "개 저장됨";
  document.getElementById("tab-FAV").innerText = "⭐ 내 관심단지 (" + cnt + ")";
}}
function toggleCardFav(e, cid) {{
  e.preventDefault();
  e.stopPropagation();
  let favs = getFavs();
  if (favs.includes(cid)) favs = favs.filter(x => x !== cid);
  else favs.push(cid);
  localStorage.setItem("jikno_favs", JSON.stringify(favs));
  updateFavKpi();
  renderCards();
}}

function fmtEok(m) {{
  m = Math.max(0, Math.round(m));
  if (m === 0) return "-";
  const e = Math.floor(m / 10000);
  const r = m % 10000;
  if (e > 0 && r > 0) return e + "억 " + r.toLocaleString() + "만";
  if (e > 0) return e + "억";
  return r.toLocaleString() + "만";
}}

function getRealBurden(d, mode) {{
  const sale = d[6];
  const cost = d[15];
  const isToheo = d[19] === 1;
  if (mode === "GAP") {{
    if (isToheo) return -1;
    return d[8] > 0 ? (d[8] + cost) : 0;
  }}
  if (mode === "LIVE80") {{
    return Math.round(sale * 0.20) + cost;
  }}
  if (isToheo) {{
    return Math.round(sale * 0.50) + cost;
  }}
  return Math.round(sale * 0.30) + cost;
}}

function setGrp(g, btn) {{
  curGrp = g;
  document.querySelectorAll(".tab").forEach(b => b.classList.remove("active"));
  btn.classList.add("active");
  resetAndRender();
}}

function setSig(s) {{
  curSig = s;
  document.querySelectorAll(".chip").forEach(c => c.classList.remove("active"));
  const el = document.getElementById("chip-" + s);
  if (el) el.classList.add("active");
  resetAndRender();
}}

function quickSig(s) {{
  setSig(s);
  document.getElementById("listGrid").scrollIntoView({{ behavior: "smooth", block: "start" }});
}}
function quickSort(s) {{
  document.getElementById("sortSel").value = s;
  setSig("ALL");
  document.getElementById("listGrid").scrollIntoView({{ behavior: "smooth", block: "start" }});
}}
function quickFav() {{
  setGrp("FAV", document.getElementById("tab-FAV"));
  document.getElementById("listGrid").scrollIntoView({{ behavior: "smooth", block: "start" }});
}}

function resetAndRender() {{
  limitCnt = 40;
  const kw = document.getElementById("q").value.trim().toLowerCase().replace(/\\s+/g, "");
  const mode = document.getElementById("modeSel").value;
  const maxCash = parseInt(document.getElementById("cashSel").value, 10) || 0;
  const sortBy = document.getElementById("sortSel").value;
  const favs = getFavs();

  filteredCache = ROWS.filter(d => {{
    if (curGrp === "FAV") {{
      if (!favs.includes(d[0])) return false;
    }} else if (curGrp !== "ALL" && d[1] !== curGrp) {{
      return false;
    }}
    if (curSig === "SURGE_ALL" && d[10] !== "SURGE" && d[10] !== "KB_TOP") return false;
    if (curSig === "DROP_ALL" && d[10] !== "DROP" && d[10] !== "KB_LOW") return false;
    if (curSig === "WARN" && !d[17]) return false;
    if (curSig === "SAFE_ONLY" && d[17]) return false;
    if (curSig === "RT" && !d[14]) return false;

    if (maxCash > 0) {{
      const req = getRealBurden(d, mode);
      if (req <= 0 || req > maxCash) return false;
    }}
    if (!kw) return true;
    const hay = (d[4] + d[2] + d[3]).toLowerCase().replace(/\\s+/g, "");
    return hay.includes(kw);
  }});

  const sigWeight = {{ "DROP": 5, "SURGE": 5, "KB_TOP": 3, "KB_LOW": 3, "RT_NORM": 2, "NORMAL": 0 }};
  filteredCache.sort((a, b) => {{
    if (sortBy === "BARGAIN") {{
      if (b[12] !== a[12]) return b[12] - a[12];
      return b[5] - a[5];
    }}
    if (sortBy === "SIG") {{
      const wa = sigWeight[a[10]] || 0;
      const wb = sigWeight[b[10]] || 0;
      if (wb !== wa) return wb - wa;
      return b[12] - a[12];
    }}
    if (sortBy === "REAL_ASC") {{
      const ra = getRealBurden(a, mode) > 0 ? getRealBurden(a, mode) : 9999999;
      const rb = getRealBurden(b, mode) > 0 ? getRealBurden(b, mode) : 9999999;
      return ra - rb;
    }}
    if (sortBy === "JRATIO") return b[7] - a[7];
    return b[5] - a[5];
  }});

  renderCards();
}}

function loadMore() {{
  limitCnt += 40;
  renderCards();
}}

function renderCards() {{
  const mode = document.getElementById("modeSel").value;
  const favs = getFavs();
  document.getElementById("resStat").innerText =
    "조건 일치 단지: 총 " + filteredCache.length.toLocaleString() + "개 (현재 " + Math.min(limitCnt, filteredCache.length).toLocaleString() + "개 표시)";

  document.getElementById("listGrid").innerHTML = filteredCache.slice(0, limitCnt).map(d => {{
    const sc = d[10];
    const isSurge = (sc === "SURGE" || sc === "KB_TOP");
    const isDrop = (sc === "DROP" || sc === "KB_LOW");
    const hasWarn = Boolean(d[17]);
    const edgeCls = hasWarn ? "edge-warn" : (isSurge ? "edge-surge" : (isDrop ? "edge-drop" : ""));
    const tagCls = isSurge ? "t-surge" : (isDrop ? "t-drop" : "");
    const badge = d[11] ? ('<span class="sig-tag ' + tagCls + '">' + d[11] + '</span>') : "";
    const warnBadge = hasWarn ? ('<span class="warn-tag">' + d[18] + '</span>') : "";
    const isFav = favs.includes(d[0]);
    const burden = getRealBurden(d, mode);
    const burdenTxt = burden === -1 ? "토허제·갭불가" : fmtEok(burden);
    const modeLbl = mode === "GAP" ? "갭+세금·복비" : (mode === "LIVE80" ? "LTV80%+부대비" : (d[19]===1 ? "토허제LTV50%+부대비" : "LTV70%+부대비"));

    return (
      '<a href="/apt/' + d[0] + '.html" class="apt-card ' + edgeCls + '">' +
        '<div class="ac-head">' +
          '<span class="ac-loc">' + d[2] + ' ' + d[3] + ' · ' + d[5].toLocaleString() + '세대</span>' +
          '<div class="pill-row">' +
            '<span class="b-score">급매 ' + d[12] + '점</span>' +
            badge + warnBadge +
            '<button class="star-btn ' + (isFav ? "on" : "") + '" onclick="toggleCardFav(event, \'' + d[0] + '\')">' + (isFav ? "★" : "☆") + '</button>' +
          '</div>' +
        '</div>' +
        '<div class="ac-mid">' +
          '<span class="ac-nm">' + d[4] + '</span>' +
          '<span class="ac-prc">' + fmtEok(d[6]) + '</span>' +
        '</div>' +
        (d[16] ? ('<div class="reason-line">' + d[16] + '</div>') : "") +
        '<div class="mini-bar"><div class="mini-fill" style="width:' + d[13] + '%;"></div></div>' +
        '<div class="ac-foot">' +
          '<span>' + modeLbl + ' <strong>' + burdenTxt + '</strong> · 전세가율 <strong>' + d[7] + '%</strong></span>' +
          (d[14] ? ('<span class="rt-inline">📡 실거래 ' + d[14] + '</span>') : "") +
        '</div>' +
      '</a>'
    );
  }}).join("");

  document.getElementById("moreBtn").style.display =
    filteredCache.length > limitCnt ? "block" : "none";
}}

updateFavKpi();
fetch("/data.json?v=" + Date.now())
  .then(r => r.json())
  .then(data => {{
    ROWS = data;
    resetAndRender();
  }})
  .catch(err => {{
    document.getElementById("resStat").innerText = "데이터 로드 오류: 새로고침 해주세요.";
  }});
</script>
</body>
</html>"""
    return search_rows, html

def main():
    with open("kb_pool.json", encoding="utf-8") as f:
        pool = json.load(f)

    meta = pool.get("meta", {})
    cached = {}
    if os.path.exists(CACHE_FILE):
        with open(CACHE_FILE, encoding="utf-8") as f:
            cached = json.load(f)

    results = []
    for grp, id_list in [("NAT", pool.get("nat", [])), ("BUSAN", pool.get("busan", []))]:
        for cid in id_list:
            scid = str(cid)
            info = meta.get(scid)
            if not info or scid not in cached:
                continue
            item = cached[scid]
            item["group"] = classify_region(info, grp)
            item["rc"] = str(info.get("rc") or item.get("rc") or "0")
            results.append(item)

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

    search_rows, index_html = build_rows_and_index(results)
    with open("dist/data.json", "w", encoding="utf-8") as f:
        json.dump(search_rows, f, ensure_ascii=False, separators=(",", ":"))

    with open("dist/index.html", "w", encoding="utf-8") as f:
        f.write(index_html)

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

    print(f"🎉 원복 및 data.json 분리 빌드 완료! 총 {len(results) + 1}개 HTML + data.json 생성됨.", flush=True)

if __name__ == "__main__":
    main()
