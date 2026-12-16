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

def calc_acq_and_fee(sale_man):
    """1주택 기본 취득세(농특세·지방교육세 포함 근사치) + 법정 중개수수료 상한(만 원)"""
    if sale_man <= 0:
        return 0, 0
    if sale_man <= 60000:
        tax_rate = 0.011
    elif sale_man <= 90000:
        # 6억~9억 구간 1~3% 선형 비례 + 부가세 10%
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

    tax_man = int(round(sale_man * tax_rate))
    fee_man = int(round(sale_man * fee_rate))
    return tax_man, fee_man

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
        "rep": target,
        "types": types_clean,
        "gap_man": gap_man,
        "live_cash_man": live_cash_man,
        "j_ratio": j_ratio,
        "pp_pyeong": pp_pyeong,
    }

def evaluate_decision_metrics(item):
    """
    판단 엔진 핵심 산출:
    1) 시그널 코드 & 상한돌파 한 줄 이유(reason_line)
    2) 급매 점수(bargain_score: 0~100)
    3) 위험 경고등(warn_code, warn_label)
    4) 실부담금 계산용 취득세·중개보수(cost_man)
    """
    rep = item["rep"]
    rt = item.get("rt")
    sale_avg = rep["sale_avg"]
    sale_high = rep.get("sale_high") or sale_avg
    sale_low = rep.get("sale_low") or sale_avg
    j_ratio = item["j_ratio"]
    hh = item["hh"]
    gap_man = item["gap_man"]

    gap_high = round(((sale_avg - sale_high) / sale_high * 100.0), 1) if sale_high > 0 else 0.0
    band_spread = round(((sale_high - sale_low) / sale_avg * 100.0), 1) if sale_avg > 0 else 0.0
    tax_man, fee_man = calc_acq_and_fee(sale_avg)
    extra_cost_man = tax_man + fee_man

    # 1. 급매 점수 (100점 만점: 시세 할인/낙폭 50점 + 전세가율 안전마진 30점 + 대단지 환금성 20점)
    if rt and rt["diff_avg"] < 0:
        disc_pts = min(50.0, abs(rt["diff_avg"]) * 5.5 + 12.0)
    else:
        disc_pts = min(45.0, abs(min(0.0, gap_high)) * 3.8)
    j_pts = min(30.0, max(0.0, (j_ratio - 40.0) * 0.75)) if j_ratio > 0 else 8.0
    hh_pts = min(20.0, (hh / 1500.0) * 20.0)
    bargain_score = int(round(min(99, max(12, disc_pts + j_pts + hh_pts))))

    # 2. 시그널 & 상한돌파/급매 한 줄 이유 생성
    reason_line = ""
    if rt and rt["sig_type"] == "DROP":
        sig_code = "DROP"
        sig_label = f"💎 급매실거래 {rt['diff_avg']:+.1f}%"
        reason_line = f"💡 판단근거: KB일반가 대비 {abs(rt['diff_avg']):.1f}% 할인 실거래 체결 · 급매 점수 {bargain_score}점"
    elif rt and rt["sig_type"] == "SURGE":
        sig_code = "SURGE"
        sig_label = f"🚀 상한돌파 {rt['diff_avg']:+.1f}%"
        if j_ratio >= 65.0:
            reason_line = f"💡 돌파원인: 전세가율 {j_ratio:.0f}% 하방 지지 속 급매 소진되며 신고가 강세 체결"
        elif hh >= 1000:
            reason_line = f"💡 돌파원인: {hh:,}세대 대단지 거래 회전율 상승 및 상단 매물 소화"
        else:
            reason_line = f"💡 돌파원인: KB 시세 상단 뚫는 실거래 출현으로 호가 상향 압력 확대"
    elif gap_high >= -1.8:
        sig_code = "KB_TOP"
        sig_label = f"🔥 상한선근접 ({gap_high:+.1f}%)"
        if j_ratio >= 68.0:
            reason_line = f"💡 돌파원인: 전세가율 {j_ratio:.0f}% 상승 압력이 매매 상한선을 밀어 올리는 구간"
        else:
            reason_line = f"💡 돌파원인: 매물 잠김 속 호가 상한선 근접 · 실거래 동반 여부 체크 필요"
    elif gap_high <= -8.5:
        sig_code = "KB_LOW"
        sig_label = f"📉 저평가밴드 ({gap_high:+.1f}%)"
        reason_line = f"💡 판단근거: 상한가 대비 {abs(gap_high):.1f}% 눌린 저평가 구간 · 급매 점수 {bargain_score}점"
    elif rt:
        sig_code = "RT_NORM"
        sig_label = f"📡 실거래 {rt['diff_avg']:+.1f}%"
        reason_line = f"💡 판단근거: 최근 실거래가 KB 밴드 내 안착 · 전세가율 {j_ratio:.0f}% 수준"
    else:
        sig_code = "NORMAL"
        sig_label = ""

    # 3. 위험 경고등 (빨간불 판별)
    warn_code = ""
    warn_label = ""
    if j_ratio >= 82.0:
        warn_code = "J_OVERHEAT"
        warn_label = f"🚨 전세가율 과열 ({j_ratio:.0f}%)"
    elif (sig_code == "KB_TOP" and not rt and band_spread >= 14.0):
        warn_code = "NO_TRADE_UP"
        warn_label = "🚨 거래없는 호가상승 주의"
    elif gap_man >= 100000 or (0 < j_ratio <= 42.0):
        warn_code = "GAP_WIDE"
        warn_label = f"🚨 갭 확대·현금잠김 ({fmt_eok(gap_man)})"

    return {
        "sig_code": sig_code,
        "sig_label": sig_label,
        "reason_line": reason_line,
        "bargain_score": bargain_score,
        "warn_code": warn_code,
        "warn_label": warn_label,
        "tax_man": tax_man,
        "fee_man": fee_man,
        "extra_cost_man": extra_cost_man,
        "gap_high": gap_high,
    }

def render_detail_html(item, related_items):
    rep = item["rep"]
    rt = item.get("rt")
    dm = evaluate_decision_metrics(item)
    title = f"[{item['sgg']} {item['emd']}] {item['nm']} 실부담금·급매점수·상한돌파 판단 리포트 ({ISO_DATE[:4]})"
    desc = (
        f"{item['sgg']} {item['emd']} {item['nm']}({item['hh']:,}세대) "
        f"매매 {fmt_eok(rep['sale_avg'])}, 취득세·중개보수 포함 실부담금 계산 및 급매 점수 {dm['bargain_score']}점 분석."
    )

    rt_banner_html = ""
    if rt:
        diff = rt["diff_avg"]
        diff_man = rt["deal_amt"] - rep["sale_avg"]
        if diff <= -4.5:
            tag_cls = "rt-drop"
            tag_txt = f"💎 진짜 급매 체결 (KB시세 대비 {diff:+.1f}% · {fmt_eok(abs(diff_man))} 저렴)"
        elif diff >= 1.5:
            tag_cls = "rt-surge"
            tag_txt = f"🚀 상한 돌파 체결 (KB시세 대비 {diff:+.1f}% · +{fmt_eok(diff_man)})"
        else:
            tag_cls = "rt-norm"
            tag_txt = f"📡 최근 실거래 반영 (KB시세 대비 {diff:+.1f}%)"

        rt_banner_html = f"""
        <div class="rt-box {tag_cls}">
          <div class="rt-tag">{tag_txt}</div>
          <div class="rt-main">국토부 실거래 <strong>{fmt_eok(rt['deal_amt'])}</strong> <span>({rt['deal_date']} 계약 · 전용 {rt['area']}㎡ / {rt['pyeong']}평)</span></div>
        </div>
        """

    reason_html = f'<div class="reason-box">{dm["reason_line"]}</div>' if dm["reason_line"] else ""
    warn_html = f'<span class="warn-pill">{dm["warn_label"]}</span>' if dm["warn_label"] else '<span class="safe-pill">✅ 위험 경고등 정상</span>'

    low_p = rep.get("sale_low") or rep["sale_avg"]
    high_p = rep.get("sale_high") or rep["sale_avg"]
    span = max(1, high_p - low_p)
    avg_pos = min(100, max(0, round((rep["sale_avg"] - low_p) / span * 100)))
    rt_pos = min(100, max(0, round((rt["deal_amt"] - low_p) / span * 100))) if rt else avg_pos

    types_rows = ""
    for t in item["types"]:
        g = max(0, t["sale_avg"] - t["lease_avg"]) if t["lease_avg"] > 0 else 0
        jr = round(t["lease_avg"] / t["sale_avg"] * 100, 1) if (t["lease_avg"] > 0 and t["sale_avg"] > 0) else 0
        tx, fe = calc_acq_and_fee(t["sale_avg"])
        real_gap = g + tx + fe if g > 0 else 0
        types_rows += f"""
        <tr>
          <td>전용 <strong>{t['area']}㎡</strong> ({t['pyeong']}평)</td>
          <td class="num"><strong>{fmt_eok(t['sale_avg'])}</strong></td>
          <td class="num">{fmt_eok(t['lease_avg']) if t['lease_avg'] else '-'}</td>
          <td class="num">{f"{jr}%" if jr else '-'}</td>
          <td class="num accent">{fmt_eok(real_gap) if real_gap else '-'}</td>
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

    init_seed = (item["gap_man"] + dm["extra_cost_man"]) if item["gap_man"] > 0 else (item["live_cash_man"] + dm["extra_cost_man"])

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
  .breadcrumb {{ font-size: 13px; color: #94A3B8; margin-bottom: 12px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; }}
  .breadcrumb a {{ color: #38BDF8; text-decoration: none; }}
  .fav-btn {{ background: #1E293B; border: 1px solid #334155; color: #FBBF24; padding: 6px 12px; border-radius: 8px; font-size: 12px; font-weight: 800; cursor: pointer; }}
  .fav-btn.on {{ background: rgba(251,191,36,0.18); border-color: #FBBF24; }}
  .hero {{ background: #111827; border: 1px solid #1E293B; border-radius: 18px; padding: 24px; margin-bottom: 18px; }}
  .top-badges {{ display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin-bottom: 10px; }}
  .badge {{ background: rgba(56,189,248,0.14); color: #38BDF8; border: 1px solid rgba(56,189,248,0.3); font-weight: 800; font-size: 12px; padding: 4px 10px; border-radius: 6px; }}
  .score-pill {{ background: rgba(16,185,129,0.16); color: #34D399; border: 1px solid rgba(16,185,129,0.35); font-weight: 900; font-size: 12px; padding: 4px 10px; border-radius: 6px; }}
  .warn-pill {{ background: rgba(244,63,94,0.18); color: #FB7185; border: 1px solid rgba(244,63,94,0.4); font-weight: 800; font-size: 12px; padding: 4px 10px; border-radius: 6px; }}
  .safe-pill {{ background: #1E293B; color: #94A3B8; font-weight: 700; font-size: 12px; padding: 4px 10px; border-radius: 6px; }}
  h1 {{ font-size: 28px; font-weight: 900; letter-spacing: -0.6px; margin-bottom: 6px; color: #FFFFFF; }}
  .meta {{ font-size: 14px; color: #94A3B8; }}
  .reason-box {{ margin-top: 14px; background: rgba(2,132,199,0.14); border: 1px solid rgba(56,189,248,0.35); color: #E0F2FE; padding: 11px 14px; border-radius: 10px; font-size: 13px; font-weight: 700; }}
  .rt-box {{ margin-top: 14px; border-radius: 12px; padding: 14px 16px; border: 1px solid #334155; background: #1E293B; }}
  .rt-box.rt-drop {{ background: rgba(16,185,129,0.12); border-color: #10B981; }}
  .rt-box.rt-surge {{ background: rgba(244,63,94,0.14); border-color: #F43F5E; }}
  .rt-tag {{ font-size: 12px; font-weight: 800; margin-bottom: 4px; color: #38BDF8; }}
  .rt-drop .rt-tag {{ color: #34D399; }}
  .rt-surge .rt-tag {{ color: #FB7185; }}
  .rt-main {{ font-size: 16px; color: #F1F5F9; }}
  .rt-main strong {{ font-size: 20px; font-weight: 900; color: #FFFFFF; }}
  .rt-main span {{ font-size: 13px; color: #94A3B8; }}
  .band-wrap {{ margin-top: 16px; background: #0F172A; border: 1px solid #1E293B; border-radius: 12px; padding: 14px 16px; }}
  .band-labels {{ display: flex; justify-content: space-between; font-size: 12px; color: #94A3B8; margin-bottom: 8px; }}
  .band-track {{ position: relative; height: 10px; background: #1E293B; border-radius: 99px; }}
  .band-fill {{ position: absolute; left: 0; top: 0; height: 100%; background: linear-gradient(90deg, #0284C7, #38BDF8); border-radius: 99px; }}
  .band-dot {{ position: absolute; top: -4px; width: 18px; height: 18px; border-radius: 50%; background: #F43F5E; border: 3px solid #FFFFFF; transform: translateX(-50%); }}
  .kpi-grid {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px; margin-top: 16px; }}
  @media (min-width: 640px) {{ .kpi-grid {{ grid-template-columns: repeat(4, 1fr); }} }}
  .kpi {{ background: #0F172A; border: 1px solid #1E293B; border-radius: 12px; padding: 14px; }}
  .kpi-lbl {{ font-size: 12px; color: #94A3B8; font-weight: 600; }}
  .kpi-val {{ font-size: 20px; font-weight: 900; color: #FFFFFF; margin-top: 4px; }}
  .kpi-sub {{ font-size: 11px; color: #64748B; margin-top: 3px; }}
  .accent {{ color: #FB7185; }}
  .blue {{ color: #38BDF8; }}
  .box {{ background: #111827; border: 1px solid #1E293B; border-radius: 18px; padding: 24px; margin-bottom: 18px; }}
  h2 {{ font-size: 18px; font-weight: 800; margin-bottom: 14px; color: #F8FAFC; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 14px; }}
  th {{ background: #0F172A; text-align: left; padding: 10px; border-bottom: 1px solid #334155; color: #94A3B8; font-weight: 700; }}
  th.num, td.num {{ text-align: right; }}
  td {{ padding: 11px 10px; border-bottom: 1px solid #1E293B; color: #E2E8F0; }}
  .calc-grid {{ display: grid; grid-template-columns: 1fr; gap: 12px; }}
  @media (min-width: 640px) {{ .calc-grid {{ grid-template-columns: repeat(3, 1fr); }} }}
  .field label {{ display: block; font-size: 12px; font-weight: 700; color: #94A3B8; margin-bottom: 4px; }}
  .field input {{ width: 100%; padding: 10px 12px; border: 1px solid #334155; background: #0F172A; color: #FFFFFF; border-radius: 8px; font-size: 15px; font-weight: 700; }}
  .calc-res {{ background: #0F172A; border: 1px solid #334155; border-radius: 12px; padding: 16px; margin-top: 14px; display: flex; justify-content: space-around; text-align: center; gap: 8px; flex-wrap: wrap; }}
  .calc-res div span {{ display: block; font-size: 12px; color: #94A3B8; }}
  .calc-res div strong {{ font-size: 19px; color: #38BDF8; }}
  .vs-grid {{ display: grid; grid-template-columns: 1fr; gap: 12px; margin-top: 14px; }}
  @media (min-width: 640px) {{ .vs-grid {{ grid-template-columns: repeat(2, 1fr); }} }}
  .vs-card {{ border: 1px solid #334155; border-radius: 12px; padding: 16px; background: #0F172A; }}
  .vs-card.win {{ border-color: #38BDF8; background: rgba(2,132,199,0.14); }}
  .vs-title {{ font-size: 13px; font-weight: 800; color: #94A3B8; margin-bottom: 6px; }}
  .vs-val {{ font-size: 22px; font-weight: 900; color: #FFFFFF; }}
  .vs-sub {{ font-size: 12px; color: #94A3B8; margin-top: 4px; }}
  .cta-banner {{ background: linear-gradient(135deg, #0284C7 0%, #1D4ED8 100%); color: #FFFFFF; border-radius: 18px; padding: 24px; text-align: center; margin-bottom: 18px; }}
  .cta-banner h3 {{ font-size: 19px; font-weight: 900; margin-bottom: 8px; }}
  .cta-banner p {{ font-size: 14px; color: #E0F2FE; margin-bottom: 16px; }}
  .cta-btn {{ display: inline-block; background: #0B1120; color: #FFFFFF; font-weight: 800; font-size: 15px; padding: 12px 24px; border-radius: 10px; text-decoration: none; }}
  .rel-grid {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 10px; }}
  @media (min-width: 640px) {{ .rel-grid {{ grid-template-columns: repeat(3, 1fr); }} }}
  .rel-card {{ display: block; background: #0F172A; border: 1px solid #1E293B; border-radius: 10px; padding: 12px; text-decoration: none; color: inherit; }}
  .rel-card:hover {{ border-color: #38BDF8; }}
  .rel-top {{ font-size: 11px; color: #94A3B8; }}
  .rel-nm {{ font-size: 14px; font-weight: 800; margin: 2px 0; color: #F8FAFC; }}
  .rel-prc {{ font-size: 13px; font-weight: 700; color: #38BDF8; }}
  .rel-prc span {{ color: #64748B; font-weight: 500; }}
</style>
</head>
<body>
<div class="topbar">
  <a href="/">⚡ JIKNO20 DECISION TERMINAL</a>
  <a href="{TELEGRAM_URL}" target="_blank" class="tg-top">📲 매일 08:30 변화 알람</a>
</div>
<div class="wrap">
  <div class="breadcrumb">
    <div><a href="/">판단 터미널 홈</a> &gt; {item['sgg']} &gt; {item['emd']} &gt; {item['nm']}</div>
    <button class="fav-btn" id="favBtn" onclick="toggleFav()">☆ 내 관심단지 저장</button>
  </div>

  <div class="hero">
    <div class="top-badges">
      <span class="badge">{item['sgg']} {item['emd']} · {NOW_STR}</span>
      <span class="score-pill">급매 점수 {dm['bargain_score']}점 / 100</span>
      {warn_html}
    </div>
    <h1>{item['nm']}</h1>
    <div class="meta">총 {item['hh']:,}세대 · 준공 {item['ym']} · 기준 전용 {rep['area']}㎡({rep['pyeong']}평) · 평당 {item['pp_pyeong']:,}만 원</div>
    {reason_html}
    {rt_banner_html}

    <div class="band-wrap">
      <div class="band-labels">
        <span>KB 하한 {fmt_eok(low_p)}</span>
        <span>시세 밴드 위치 (일반가 {avg_pos}%{f" · 실거래 {rt_pos}%" if rt else ""})</span>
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
        <div class="kpi-sub">취득세+중개비 약 {fmt_eok(dm['extra_cost_man'])}</div>
      </div>
      <div class="kpi">
        <div class="kpi-lbl">실거주 총 실부담금</div>
        <div class="kpi-val blue">{fmt_eok(item['live_cash_man'] + dm['extra_cost_man'])}</div>
        <div class="kpi-sub">LTV70% 자기자본+부대비용</div>
      </div>
      <div class="kpi">
        <div class="kpi-lbl">전세가율</div>
        <div class="kpi-val accent">{item['j_ratio']}%</div>
        <div class="kpi-sub">전세 {fmt_eok(rep['lease_avg']) if rep['lease_avg'] else '-'}</div>
      </div>
      <div class="kpi">
        <div class="kpi-lbl">갭투자 총 실부담금</div>
        <div class="kpi-val">{fmt_eok(item['gap_man'] + dm['extra_cost_man']) if item['gap_man'] else '-'}</div>
        <div class="kpi-sub">순수갭 {fmt_eok(item['gap_man'])} + 세금·복비</div>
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
          <th class="num">갭+세금·복비 실부담</th>
        </tr>
      </thead>
      <tbody>{types_rows}</tbody>
    </table>
  </div>

  <div class="box">
    <h2>🧮 {item['nm']} 부대비용 포함 실부담금 · 대출 계산기</h2>
    <div class="calc-grid">
      <div class="field">
        <label>희망 매수가 (만 원)</label>
        <input type="number" id="inSale" value="{rep['sale_avg']}" oninput="calcAll()">
      </div>
      <div class="field">
        <label>전세 보증금 / 대출금 (만 원)</label>
        <input type="number" id="inLease" value="{rep['lease_avg']}" oninput="calcAll()">
      </div>
      <div class="field">
        <label>취득세+중개수수료 합계 (만 원)</label>
        <input type="number" id="inCost" value="{dm['extra_cost_man']}" oninput="calcAll()">
      </div>
    </div>
    <div class="calc-res">
      <div><span>최종 총 실부담 현금</span><strong id="outCash">-</strong></div>
      <div><span>레버리지(전세/LTV) 비율</span><strong id="outRatio">-</strong></div>
      <div><span>연 4.2% 대출 시 월이자</span><strong id="outInt">-</strong></div>
    </div>
  </div>

  <div class="box">
    <h2>⚖️ 종합투자자 기회비용 비교: 이 아파트 vs S&amp;P500·배당 ETF (5년)</h2>
    <p style="font-size:13px;color:#94A3B8;margin-bottom:12px;">취득세·중개수수료까지 합산한 <strong>최종 총 실부담 현금</strong>을 부동산에 투입했을 때와, 동일 원금을 절세계좌 ETF(연 7.5%)에 5년 복리 투자했을 때의 세후 순자산을 비교합니다.</p>
    <div class="calc-grid">
      <div class="field">
        <label>예상 아파트 연 상승률 (%)</label>
        <input type="number" id="inAptGr" value="3.5" step="0.5" oninput="calcAll()">
      </div>
      <div class="field">
        <label>ETF 연 복리 수익률 (%)</label>
        <input type="number" id="inEtfGr" value="7.5" step="0.5" oninput="calcAll()">
      </div>
      <div class="field">
        <label>보유 기간 (년)</label>
        <input type="number" id="inYears" value="5" min="1" max="20" oninput="calcAll()">
      </div>
    </div>
    <div class="vs-grid">
      <div class="vs-card" id="cardApt">
        <div class="vs-title">🏢 {item['nm']} 보유 시 순자산 (부대비용 차감 후)</div>
        <div class="vs-val" id="outAptNet">-</div>
        <div class="vs-sub" id="outAptSub">-</div>
      </div>
      <div class="vs-card" id="cardEtf">
        <div class="vs-title">📈 동일 실부담 현금 ETF 복리 투자 시 순자산</div>
        <div class="vs-val" id="outEtfNet">-</div>
        <div class="vs-sub" id="outEtfSub">-</div>
      </div>
    </div>
  </div>

  <div class="cta-banner">
    <h3>📡 매일 아침 08:30 관심 단지 가격·거래·전세가율 변화 브리핑</h3>
    <p>저장한 관심 단지 및 핵심구의 가격·실거래·전세가율 변화만 매일 아침 08:30 텔레그램으로 짧게 받아보세요.</p>
    <a href="{TELEGRAM_URL}" target="_blank" class="cta-btn">👉 직노20퍼센트 08:30 변화 알람 구독하기</a>
  </div>

  <div class="box">
    <h2>🏘️ {item['sgg']} 인근 주요 단지 비교</h2>
    <div class="rel-grid">{rel_links}</div>
  </div>
</div>

<script>
const CID = "{item['cid']}";
function updateFavBtn() {{
  const favs = JSON.parse(localStorage.getItem("jikno_favs") || "[]");
  const btn = document.getElementById("favBtn");
  if (favs.includes(CID)) {{
    btn.classList.add("on");
    btn.innerText = "★ 관심단지 저장됨";
  }} else {{
    btn.classList.remove("on");
    btn.innerText = "☆ 내 관심단지 저장";
  }}
}}
function toggleFav() {{
  let favs = JSON.parse(localStorage.getItem("jikno_favs") || "[]");
  if (favs.includes(CID)) favs = favs.filter(x => x !== CID);
  else favs.push(CID);
  localStorage.setItem("jikno_favs", JSON.stringify(favs));
  updateFavBtn();
}}
updateFavBtn();

function fmtEok(m) {{
  m = Math.max(0, Math.round(m));
  if (m === 0) return "0원";
  const e = Math.floor(m / 10000);
  const r = m % 10000;
  if (e > 0 && r > 0) return e + "억 " + r.toLocaleString() + "만";
  if (e > 0) return e + "억";
  return r.toLocaleString() + "만";
}}
function calcAll() {{
  const s = parseFloat(document.getElementById("inSale").value) || 0;
  const l = parseFloat(document.getElementById("inLease").value) || 0;
  const c = parseFloat(document.getElementById("inCost").value) || 0;
  const pureCash = Math.max(0, s - l);
  const totalCash = pureCash + c;
  const ratio = s > 0 ? ((l / s) * 100).toFixed(1) : "0.0";
  const monthlyInt = Math.round((l * 0.042) / 12);
  document.getElementById("outCash").innerText = fmtEok(totalCash);
  document.getElementById("outRatio").innerText = ratio + "%";
  document.getElementById("outInt").innerText = "월 " + monthlyInt.toLocaleString() + "만";

  const aptGr = (parseFloat(document.getElementById("inAptGr").value) || 0) / 100;
  const etfGr = (parseFloat(document.getElementById("inEtfGr").value) || 0) / 100;
  const yrs = Math.max(1, parseInt(document.getElementById("inYears").value) || 5);
  const baseSeed = totalCash > 0 ? totalCash : {init_seed};

  const futureApt = s * Math.pow(1 + aptGr, yrs);
  const aptGain = futureApt - s - c;
  const aptNet = baseSeed + aptGain;
  const etfNet = baseSeed * Math.pow(1 + etfGr, yrs);
  const etfGain = etfNet - baseSeed;

  document.getElementById("outAptNet").innerText = fmtEok(aptNet);
  document.getElementById("outAptSub").innerText = yrs + "년 후 예상 시세 " + fmtEok(futureApt) + " (부대비용 차감 순수익 " + (aptGain >= 0 ? "+" : "") + fmtEok(aptGain) + ")";
  document.getElementById("outEtfNet").innerText = fmtEok(etfNet);
  document.getElementById("outEtfSub").innerText = "실부담원금 " + fmtEok(baseSeed) + " → 복리수익 +" + fmtEok(etfGain);

  document.getElementById("cardApt").classList.toggle("win", aptNet >= etfNet);
  document.getElementById("cardEtf").classList.toggle("win", etfNet > aptNet);
}}
calcAll();
</script>
</body>
</html>"""

def render_index_html(items):
    items_sorted = sorted(items, key=lambda x: x["hh"], reverse=True)

    cnt_seoul = sum(1 for x in items if x["group"] == "SEOUL")
    cnt_metro = sum(1 for x in items if x["group"] == "METRO")
    cnt_busan = sum(1 for x in items if x["group"] == "BUSAN")
    cnt_local = sum(1 for x in items if x["group"] == "LOCAL")

    cnt_surge = 0
    cnt_drop = 0
    cnt_warn = 0
    cnt_rt = sum(1 for x in items if x.get("rt"))

    # 경량 튜플 포맷:
    # [0:cid, 1:grp, 2:sgg, 3:emd, 4:nm, 5:hh, 6:sale_man, 7:j_ratio, 8:gap_man, 9:live_man,
    #  10:sig_code, 11:sig_label, 12:bargain_score, 13:band_pct, 14:rt_txt,
    #  15:extra_cost_man, 16:reason_line, 17:warn_code, 18:warn_label]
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
        ])

    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>직노20퍼센트 전국 {len(items):,}개 아파트 매수 판단 앱 · 실부담금·급매점수·위험경고등 ({ISO_DATE[:4]})</title>
<meta name="description" content="대출·취득세·중개수수료까지 뺀 진짜 실부담금 역산, 급매 점수 100점 정렬, 상한돌파 원인 분석, 위험 경고등까지 한 번에 결정하세요.">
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
  .k-val {{ font-size: 20px; font-weight: 900; margin-top: 2px; font-variant-numeric: tabular-nums; }}
  .c-cyan {{ color: #38BDF8; }}
  .c-rose {{ color: #FB7185; }}
  .c-emerald {{ color: #34D399; }}
  .c-amber {{ color: #FBBF24; }}

  .cmd-box {{ background: #111827; border: 1px solid #334155; border-radius: 14px; padding: 14px; display: grid; grid-template-columns: 1fr; gap: 10px; }}
  @media (min-width: 768px) {{ .cmd-box {{ grid-template-columns: 1.15fr 1fr 1fr 1.55fr; }} }}
  .c-field label {{ display: block; font-size: 11px; font-weight: 700; color: #94A3B8; margin-bottom: 4px; }}
  .c-field select, .c-field input {{ width: 100%; padding: 10px 12px; border-radius: 8px; border: 1px solid #334155; background: #0B1120; color: #FFFFFF; font-size: 13px; font-weight: 800; }}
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
  <a href="{TELEGRAM_URL}" target="_blank" class="tg-btn">📲 매일 08:30 관심단지 변화 알람</a>
</div>

<div class="hero">
  <div class="hero-in">
    <div class="hero-top">
      <h1>전국 {len(items):,}개 아파트 매수 판단 · 총 실부담금 역산 터미널</h1>
      <p>{NOW_STR} 기준 · 대출·취득세·중개보수까지 뺀 진짜 실부담금 + 급매 점수 + 위험 경고등</p>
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
        <div class="k-lbl">🚨 위험 경고등 (빨간불)</div>
        <div class="k-val c-amber">{cnt_warn:,}개 주의</div>
      </div>
      <div class="k-card" onclick="quickFav()">
        <div class="k-lbl">⭐ 내 관심단지 보관함</div>
        <div class="k-val c-cyan" id="favCountKpi">0개 저장됨</div>
      </div>
    </div>

    <div class="cmd-box">
      <div class="c-field">
        <label>① 매수 전략 (세금·중개비 자동 합산)</label>
        <select id="modeSel" onchange="resetAndRender()">
          <option value="GAP">전세 낀 갭투자 총 실부담금</option>
          <option value="LIVE70">실거주 (LTV 70%) 총 실부담금</option>
          <option value="LIVE80">생애최초 (LTV 80%) 총 실부담금</option>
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
        <input type="text" id="q" placeholder="예: 해운대구, 센텀파크, 래미안, 분당구" oninput="resetAndRender()">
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
    <button class="chip c-w" id="chip-WARN" onclick="setSig('WARN')">🚨 위험 경고등 ({cnt_warn:,})</button>
    <button class="chip" id="chip-RT" onclick="setSig('RT')">📡 최근 실거래 ({cnt_rt})</button>
    <button class="chip" id="chip-SAFE_ONLY" onclick="setSig('SAFE_ONLY')">✅ 경고등 없는 안전단지</button>
  </div>

  <div class="status-bar">
    <span id="resStat">로딩 중...</span>
    <span>* 실부담금 = 자기자본(매매-전세/대출) + 취득세 + 중개수수료 합산액</span>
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
const ROWS = {json.dumps(search_rows, ensure_ascii=False, separators=(",", ":"))};
let curGrp = "ALL";
let curSig = "ALL";
let limitCnt = 40;
let filteredCache = [];

function getFavs() {{
  return JSON.parse(localStorage.getItem("jikno_favs") || "[]");
}}
function updateFavKpi() {{
  const cnt = getFavs().length;
  document.getElementById("favCountKpi").innerText = cnt + "개 저장됨";
  document.getElementById("tab-FAV").innerText = `⭐ 내 관심단지 (${{cnt}})`;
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
  if (mode === "GAP") {{
    return d[8] > 0 ? (d[8] + cost) : 0;
  }}
  if (mode === "LIVE80") {{
    return Math.round(sale * 0.20) + cost;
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
  const kw = document.getElementById("q").value.trim().toLowerCase();
  const mode = document.getElementById("modeSel").value;
  const maxCash = parseInt(document.getElementById("cashSel").value) || 0;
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
    return (d[4] + " " + d[2] + " " + d[3]).toLowerCase().includes(kw);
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
      const ra = getRealBurden(a, mode) || 9999999;
      const rb = getRealBurden(b, mode) || 9999999;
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
    `조건 일치 단지: 총 ${{filteredCache.length.toLocaleString()}}개 (현재 ${{Math.min(limitCnt, filteredCache.length).toLocaleString()}}개 표시)`;

  document.getElementById("listGrid").innerHTML = filteredCache.slice(0, limitCnt).map(d => {{
    const sc = d[10];
    const isSurge = (sc === "SURGE" || sc === "KB_TOP");
    const isDrop = (sc === "DROP" || sc === "KB_LOW");
    const hasWarn = Boolean(d[17]);
    const edgeCls = hasWarn ? "edge-warn" : (isSurge ? "edge-surge" : (isDrop ? "edge-drop" : ""));
    const tagCls = isSurge ? "t-surge" : (isDrop ? "t-drop" : "");
    const badge = d[11] ? `<span class="sig-tag ${{tagCls}}">${{d[11]}}</span>` : "";
    const warnBadge = hasWarn ? `<span class="warn-tag">${{d[18]}}</span>` : "";
    const isFav = favs.includes(d[0]);
    const burden = getRealBurden(d, mode);
    const modeLbl = mode === "GAP" ? "갭+세금·복비 실부담" : (mode === "LIVE80" ? "LTV80%+부대비" : "LTV70%+부대비");

    return `
      <a href="/apt/${{d[0]}}.html" class="apt-card ${{edgeCls}}">
        <div class="ac-head">
          <span class="ac-loc">${{d[2]}} ${{d[3]}} · ${{d[5].toLocaleString()}}세대</span>
          <div class="pill-row">
            <span class="b-score">급매 ${{d[12]}}점</span>
            ${{badge}}
            ${{warnBadge}}
            <button class="star-btn ${{isFav ? "on" : ""}}" onclick="toggleCardFav(event, '${{d[0]}}')" title="관심단지 저장">${{isFav ? "★" : "☆"}}</button>
          </div>
        </div>
        <div class="ac-mid">
          <span class="ac-nm">${{d[4]}}</span>
          <span class="ac-prc">${{fmtEok(d[6])}}</span>
        </div>
        ${{d[16] ? `<div class="reason-line">${{d[16]}}</div>` : ""}}
        <div class="mini-bar"><div class="mini-fill" style="width:${{d[13]}}%;"></div></div>
        <div class="ac-foot">
          <span>${{modeLbl}} <strong>${{fmtEok(burden)}}</strong> · 전세가율 <strong>${{d[7]}}%</strong></span>
          ${{d[14] ? `<span class="rt-inline">📡 실거래 ${{d[14]}}</span>` : ""}}
        </div>
      </a>
    `;
  }}).join("");

  document.getElementById("moreBtn").style.display =
    filteredCache.length > limitCnt ? "block" : "none";
}}

updateFavKpi();
resetAndRender();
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
            print(f"시세 수집 진행 {min(i + batch_size, len(tasks))}/{len(tasks)} -> 누적 유효 시세 {len(results)}개 저장", flush=True)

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

    print(f"🎉 판단 앱 빌드 완료! dist/ 내 총 {len(results) + 1}개 HTML 페이지 생성됨.", flush=True)

if __name__ == "__main__":
    main()
