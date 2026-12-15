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
        elif diff_avg >= 2.0:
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

def render_detail_html(item, related_items):
    rep = item["rep"]
    rt = item.get("rt")
    title = f"[{item['sgg']} {item['emd']}] {item['nm']} 실거래·KB시세·갭투자·주식 기회비용 비교 ({ISO_DATE[:4]})"
    desc = (
        f"{item['sgg']} {item['emd']} {item['nm']}({item['hh']:,}세대, {item['ym']} 준공) "
        f"전용 {rep['area']}㎡({rep['pyeong']}평) 매매 KB일반가 {fmt_eok(rep['sale_avg'])}, "
        f"전세가 {fmt_eok(rep['lease_avg'])}, 전세가율 {item['j_ratio']}%, 실투자 갭 {fmt_eok(item['gap_man'])}."
    )

    rt_banner_html = ""
    if rt:
        diff = rt["diff_avg"]
        diff_man = rt["deal_amt"] - rep["sale_avg"]
        if diff <= -4.5:
            tag_cls = "rt-drop"
            tag_txt = f"💎 진짜 급매 체결 (KB시세 대비 {diff:+.1f}% · {fmt_eok(abs(diff_man))} 저렴)"
        elif diff >= 2.0:
            tag_cls = "rt-surge"
            tag_txt = f"🚀 상한 돌파 체결 (KB시세 대비 {diff:+.1f}% · +{fmt_eok(diff_man)})"
        else:
            tag_cls = "rt-norm"
            tag_txt = f"🆕 최근 실거래 반영 (KB시세 대비 {diff:+.1f}%)"

        rt_banner_html = f"""
        <div class="rt-box {tag_cls}">
          <div class="rt-tag">{tag_txt}</div>
          <div class="rt-main">최근 국토부 실거래 <strong>{fmt_eok(rt['deal_amt'])}</strong> <span>({rt['deal_date']} 계약 · 전용 {rt['area']}㎡ / {rt['pyeong']}평)</span></div>
        </div>
        """

    types_rows = ""
    for t in item["types"]:
        g = max(0, t["sale_avg"] - t["lease_avg"]) if t["lease_avg"] > 0 else 0
        jr = round(t["lease_avg"] / t["sale_avg"] * 100, 1) if (t["lease_avg"] > 0 and t["sale_avg"] > 0) else 0
        types_rows += f"""
        <tr>
          <td>전용 <strong>{t['area']}㎡</strong> ({t['pyeong']}평)</td>
          <td class="num"><strong>{fmt_eok(t['sale_avg'])}</strong></td>
          <td class="num sub">{fmt_eok(t['sale_low'])} ~ {fmt_eok(t['sale_high'])}</td>
          <td class="num">{fmt_eok(t['lease_avg']) if t['lease_avg'] else '-'}</td>
          <td class="num">{f"{jr}% ({fmt_eok(g)})" if jr else '-'}</td>
        </tr>
        """

    rel_links = ""
    for r in related_items[:6]:
        rel_links += f"""
        <a href="/apt/{r['cid']}.html" class="rel-card">
          <div class="rel-top">{r['sgg']} {r['emd']}</div>
          <div class="rel-nm">{r['nm']}</div>
          <div class="rel-prc">{fmt_eok(r['rep']['sale_avg'])} <span>(전세가율 {r['j_ratio']}%)</span></div>
        </a>
        """

    init_seed = item["gap_man"] if item["gap_man"] > 0 else item["live_cash_man"]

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
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Pretendard", "Malgun Gothic", sans-serif; background: #F1F5F9; color: #0F172A; line-height: 1.5; }}
  .topbar {{ background: #0F172A; color: #F8FAFC; padding: 14px 20px; display: flex; justify-content: space-between; align-items: center; }}
  .topbar a {{ color: #F8FAFC; text-decoration: none; font-weight: 800; font-size: 16px; }}
  .topbar .tg-top {{ background: #0284C7; padding: 6px 12px; border-radius: 8px; font-size: 13px; }}
  .wrap {{ max-width: 820px; margin: 24px auto; padding: 0 16px 60px; }}
  .breadcrumb {{ font-size: 13px; color: #64748B; margin-bottom: 12px; }}
  .breadcrumb a {{ color: #475569; text-decoration: none; }}
  .hero {{ background: #FFFFFF; border-radius: 16px; padding: 24px; box-shadow: 0 2px 10px rgba(15,23,42,0.05); margin-bottom: 18px; }}
  .badge {{ display: inline-block; background: #EFF6FF; color: #1D4ED8; font-weight: 700; font-size: 12px; padding: 4px 10px; border-radius: 6px; margin-bottom: 8px; }}
  h1 {{ font-size: 26px; font-weight: 900; letter-spacing: -0.5px; margin-bottom: 6px; }}
  .meta {{ font-size: 14px; color: #64748B; }}
  .rt-box {{ margin-top: 16px; border-radius: 12px; padding: 14px 16px; border: 1px solid #CBD5E1; background: #F8FAFC; }}
  .rt-box.rt-drop {{ background: #ECFDF5; border-color: #10B981; }}
  .rt-box.rt-surge {{ background: #FFF1F2; border-color: #F43F5E; }}
  .rt-tag {{ font-size: 12px; font-weight: 800; margin-bottom: 4px; color: #0F172A; }}
  .rt-drop .rt-tag {{ color: #047857; }}
  .rt-surge .rt-tag {{ color: #BE123C; }}
  .rt-main {{ font-size: 16px; color: #0F172A; }}
  .rt-main strong {{ font-size: 19px; font-weight: 900; }}
  .rt-main span {{ font-size: 13px; color: #475569; }}
  .kpi-grid {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px; margin-top: 18px; }}
  @media (min-width: 640px) {{ .kpi-grid {{ grid-template-columns: repeat(4, 1fr); }} }}
  .kpi {{ background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 12px; padding: 14px; }}
  .kpi-lbl {{ font-size: 12px; color: #64748B; font-weight: 600; }}
  .kpi-val {{ font-size: 20px; font-weight: 900; color: #0F172A; margin-top: 4px; }}
  .kpi-sub {{ font-size: 12px; color: #475569; margin-top: 2px; }}
  .accent {{ color: #E11D48; }}
  .blue {{ color: #0284C7; }}
  .box {{ background: #FFFFFF; border-radius: 16px; padding: 24px; box-shadow: 0 2px 10px rgba(15,23,42,0.05); margin-bottom: 18px; }}
  h2 {{ font-size: 18px; font-weight: 800; margin-bottom: 14px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 14px; }}
  th {{ background: #F8FAFC; text-align: left; padding: 10px; border-bottom: 2px solid #E2E8F0; color: #475569; font-weight: 700; }}
  th.num, td.num {{ text-align: right; }}
  td {{ padding: 11px 10px; border-bottom: 1px solid #F1F5F9; }}
  td.sub {{ color: #64748B; font-size: 13px; }}
  .calc-grid {{ display: grid; grid-template-columns: 1fr; gap: 12px; }}
  @media (min-width: 640px) {{ .calc-grid {{ grid-template-columns: repeat(3, 1fr); }} }}
  .field label {{ display: block; font-size: 12px; font-weight: 700; color: #475569; margin-bottom: 4px; }}
  .field input {{ width: 100%; padding: 10px 12px; border: 1px solid #CBD5E1; border-radius: 8px; font-size: 15px; font-weight: 700; }}
  .calc-res {{ background: #0F172A; color: #F8FAFC; border-radius: 12px; padding: 16px; margin-top: 14px; display: flex; justify-content: space-around; text-align: center; gap: 8px; flex-wrap: wrap; }}
  .calc-res div span {{ display: block; font-size: 12px; color: #94A3B8; }}
  .calc-res div strong {{ font-size: 19px; color: #38BDF8; }}
  .vs-grid {{ display: grid; grid-template-columns: 1fr; gap: 12px; margin-top: 14px; }}
  @media (min-width: 640px) {{ .vs-grid {{ grid-template-columns: repeat(2, 1fr); }} }}
  .vs-card {{ border: 1px solid #E2E8F0; border-radius: 12px; padding: 16px; background: #F8FAFC; }}
  .vs-card.win {{ border-color: #0284C7; background: #F0F9FF; }}
  .vs-title {{ font-size: 13px; font-weight: 800; color: #475569; margin-bottom: 6px; }}
  .vs-val {{ font-size: 22px; font-weight: 900; color: #0F172A; }}
  .vs-sub {{ font-size: 12px; color: #64748B; margin-top: 4px; }}
  .cta-banner {{ background: linear-gradient(135deg, #0F172A 0%, #1E293B 100%); color: #FFFFFF; border-radius: 16px; padding: 24px; text-align: center; margin-bottom: 18px; }}
  .cta-banner h3 {{ font-size: 19px; font-weight: 800; margin-bottom: 8px; }}
  .cta-banner p {{ font-size: 14px; color: #CBD5E1; margin-bottom: 16px; }}
  .cta-btn {{ display: inline-block; background: #0284C7; color: #FFFFFF; font-weight: 800; font-size: 15px; padding: 12px 24px; border-radius: 10px; text-decoration: none; }}
  .rel-grid {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 10px; }}
  @media (min-width: 640px) {{ .rel-grid {{ grid-template-columns: repeat(3, 1fr); }} }}
  .rel-card {{ display: block; background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 10px; padding: 12px; text-decoration: none; color: inherit; }}
  .rel-card:hover {{ border-color: #0284C7; }}
  .rel-top {{ font-size: 11px; color: #64748B; }}
  .rel-nm {{ font-size: 14px; font-weight: 800; margin: 2px 0; }}
  .rel-prc {{ font-size: 13px; font-weight: 700; color: #0284C7; }}
  .rel-prc span {{ color: #64748B; font-weight: 500; }}
</style>
</head>
<body>
<div class="topbar">
  <a href="/">🏢 직노20퍼센트 전국 아파트 시세·급매 레이더</a>
  <a href="{TELEGRAM_URL}" target="_blank" class="tg-top">📲 무료 급매 알람</a>
</div>
<div class="wrap">
  <div class="breadcrumb"><a href="/">홈</a> &gt; {item['sgg']} &gt; {item['emd']} &gt; {item['nm']}</div>

  <div class="hero">
    <span class="badge">{item['sgg']} {item['emd']} · {NOW_STR} 기준</span>
    <h1>{item['nm']}</h1>
    <div class="meta">총 {item['hh']:,}세대 · 준공 {item['ym']} · 기준 전용 {rep['area']}㎡({rep['pyeong']}평) · 평당 {item['pp_pyeong']:,}만 원</div>
    {rt_banner_html}

    <div class="kpi-grid">
      <div class="kpi">
        <div class="kpi-lbl">KB 매매 일반가</div>
        <div class="kpi-val">{fmt_eok(rep['sale_avg'])}</div>
        <div class="kpi-sub">상한 {fmt_eok(rep['sale_high'])}</div>
      </div>
      <div class="kpi">
        <div class="kpi-lbl">KB 전세 일반가</div>
        <div class="kpi-val blue">{fmt_eok(rep['lease_avg']) if rep['lease_avg'] else '-'}</div>
        <div class="kpi-sub">실거주 최소현금 {fmt_eok(item['live_cash_man'])}</div>
      </div>
      <div class="kpi">
        <div class="kpi-lbl">전세가율</div>
        <div class="kpi-val accent">{item['j_ratio']}%</div>
        <div class="kpi-sub">전세/매매 비율</div>
      </div>
      <div class="kpi">
        <div class="kpi-lbl">실투자 갭(Gap)</div>
        <div class="kpi-val">{fmt_eok(item['gap_man']) if item['gap_man'] else '-'}</div>
        <div class="kpi-sub">매매 - 전세 차액</div>
      </div>
    </div>
  </div>

  <div class="box">
    <h2>📐 평형별 KB시세 · 전세가율 · 갭 요약</h2>
    <table>
      <thead>
        <tr>
          <th>면적(평형)</th>
          <th class="num">매매 일반가</th>
          <th class="num">하한 ~ 상한</th>
          <th class="num">전세 일반가</th>
          <th class="num">전세가율 (갭)</th>
        </tr>
      </thead>
      <tbody>{types_rows}</tbody>
    </table>
  </div>

  <div class="box">
    <h2>🧮 {item['nm']} 실시간 갭투자 · 주담대 계산기</h2>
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
        <label>대출 연금리 (% · 이자 계산용)</label>
        <input type="number" id="inRate" value="4.2" step="0.1" oninput="calcAll()">
      </div>
    </div>
    <div class="calc-res">
      <div><span>필요 실투자금 (현금)</span><strong id="outCash">-</strong></div>
      <div><span>계산 전세가율/LTV</span><strong id="outRatio">-</strong></div>
      <div><span>보증금만큼 대출 시 월이자</span><strong id="outInt">-</strong></div>
    </div>
  </div>

  <div class="box">
    <h2>⚖️ 종합투자자 기회비용 비교: 이 아파트 vs S&amp;P500·배당 ETF (5년)</h2>
    <p style="font-size:13px;color:#64748B;margin-bottom:12px;">위 계산기의 <strong>필요 실투자금(자기자본)</strong>을 부동산 레버리지로 넣었을 때와, 동일 원금을 절세계좌(ISA·연금저축) ETF에 5년간 복리 투자했을 때의 세후 순자산을 비교합니다.</p>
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
        <div class="vs-title">🏢 {item['nm']} 레버리지 보유 시 순자산</div>
        <div class="vs-val" id="outAptNet">-</div>
        <div class="vs-sub" id="outAptSub">-</div>
      </div>
      <div class="vs-card" id="cardEtf">
        <div class="vs-title">📈 동일 현금 ETF 복리 투자 시 순자산</div>
        <div class="vs-val" id="outEtfNet">-</div>
        <div class="vs-sub" id="outEtfSub">-</div>
      </div>
    </div>
  </div>

  <div class="cta-banner">
    <h3>📡 {item['nm']} 급매·신고가 매일 아침 07:30 무료 수신</h3>
    <p>국토부 실거래가 &amp; KB시세 상한 돌파 단지를 매일 아침 텔레그램으로 자동 브리핑해 드립니다.</p>
    <a href="{TELEGRAM_URL}" target="_blank" class="cta-btn">👉 직노20퍼센트 텔레그램 무료 구독하기</a>
  </div>

  <div class="box">
    <h2>🏘️ {item['sgg']} 인근 주요 단지 비교</h2>
    <div class="rel-grid">{rel_links}</div>
  </div>
</div>

<script>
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
  const r = parseFloat(document.getElementById("inRate").value) || 0;
  const cash = Math.max(0, s - l);
  const ratio = s > 0 ? ((l / s) * 100).toFixed(1) : "0.0";
  const monthlyInt = Math.round((l * (r / 100)) / 12);
  document.getElementById("outCash").innerText = fmtEok(cash);
  document.getElementById("outRatio").innerText = ratio + "%";
  document.getElementById("outInt").innerText = "월 " + monthlyInt.toLocaleString() + "만";

  const aptGr = (parseFloat(document.getElementById("inAptGr").value) || 0) / 100;
  const etfGr = (parseFloat(document.getElementById("inEtfGr").value) || 0) / 100;
  const yrs = Math.max(1, parseInt(document.getElementById("inYears").value) || 5);
  const baseSeed = cash > 0 ? cash : {init_seed};

  const futureApt = s * Math.pow(1 + aptGr, yrs);
  const aptGain = futureApt - s;
  const aptNet = baseSeed + aptGain;
  const etfNet = baseSeed * Math.pow(1 + etfGr, yrs);
  const etfGain = etfNet - baseSeed;

  document.getElementById("outAptNet").innerText = fmtEok(aptNet);
  document.getElementById("outAptSub").innerText = yrs + "년 후 예상 시세 " + fmtEok(futureApt) + " (시세차익 +" + fmtEok(aptGain) + ")";
  document.getElementById("outEtfNet").innerText = fmtEok(etfNet);
  document.getElementById("outEtfSub").innerText = "원금 " + fmtEok(baseSeed) + " → 복리수익 +" + fmtEok(etfGain);

  document.getElementById("cardApt").classList.toggle("win", aptNet >= etfNet);
  document.getElementById("cardEtf").classList.toggle("win", etfNet > aptNet);
}}
calcAll();
</script>
</body>
</html>"""

def render_index_html(items):
    items_sorted = sorted(items, key=lambda x: x["hh"], reverse=True)
    rt_matched = [x for x in items_sorted if x.get("rt")]
    rt_matched.sort(key=lambda x: (x["rt"]["deal_ymd"], -x["rt"]["diff_avg"]), reverse=True)
    top_gap = sorted([x for x in items if x["j_ratio"] > 0], key=lambda x: x["j_ratio"], reverse=True)[:10]

    cnt_seoul = sum(1 for x in items if x["group"] == "SEOUL")
    cnt_metro = sum(1 for x in items if x["group"] == "METRO")
    cnt_busan = sum(1 for x in items if x["group"] == "BUSAN")
    cnt_local = sum(1 for x in items if x["group"] == "LOCAL")

    search_rows = []
    for x in items_sorted:
        rt = x.get("rt")
        search_rows.append([
            x["cid"],
            x["group"],
            x["sgg"],
            x["emd"],
            x["nm"],
            x["hh"],
            x["rep"]["sale_avg"],
            x["j_ratio"],
            x["gap_man"],
            x["live_cash_man"],
            rt["sig_type"] if rt else "",
            f"{fmt_eok(rt['deal_amt'])} ({rt['diff_avg']:+.1f}%)" if rt else "",
        ])

    rt_cards = ""
    for x in rt_matched[:8]:
        rt = x["rt"]
        badge_bg = "#ECFDF5;color:#047857" if rt["sig_type"] == "DROP" else ("#FFF1F2;color:#BE123C" if rt["sig_type"] == "SURGE" else "#EFF6FF;color:#1D4ED8")
        badge_lbl = "💎 진짜 급매" if rt["sig_type"] == "DROP" else ("🚀 상한 돌파" if rt["sig_type"] == "SURGE" else "🆕 최근 실거래")
        rt_cards += f"""
        <a href="/apt/{x['cid']}.html" class="top-card">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;">
            <span class="tc-sgg">{x['sgg']} {x['emd']} · {rt['deal_date']}</span>
            <span style="font-size:11px;font-weight:800;padding:2px 7px;border-radius:5px;background:{badge_bg};">{badge_lbl}</span>
          </div>
          <div class="tc-nm">{x['nm']}</div>
          <div class="tc-prc">실거래 <strong>{fmt_eok(rt['deal_amt'])}</strong> (KB대비 {rt['diff_avg']:+.1f}%) · 갭 {fmt_eok(x['gap_man'])}</div>
        </a>
        """

    top_cards = ""
    for x in top_gap:
        top_cards += f"""
        <a href="/apt/{x['cid']}.html" class="top-card">
          <div class="tc-sgg">{x['sgg']} {x['emd']} · {x['hh']:,}세대</div>
          <div class="tc-nm">{x['nm']}</div>
          <div class="tc-prc">매매 {fmt_eok(x['rep']['sale_avg'])} · 전세가율 <strong>{x['j_ratio']}%</strong> (갭 {fmt_eok(x['gap_man'])})</div>
        </a>
        """

    rt_section_html = f"""
    <div class="sec-title">📡 최근 실거래 × KB시세 괴리 포착 단지 ({len(rt_matched)}개 매칭)</div>
    <div class="grid">{rt_cards}</div>
    """ if rt_cards else ""

    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>전국 {len(items):,}개 대단지 아파트 실거래·KB시세·내 현금 역산 검색기 ({ISO_DATE[:4]})</title>
<meta name="description" content="가용 현금만 입력하면 지금 당장 살 수 있는 서울·경기·인천·부산·전국 {len(items):,}개 대단지 아파트를 1초 만에 찾아드립니다.">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Pretendard", "Malgun Gothic", sans-serif; background: #F1F5F9; color: #0F172A; line-height: 1.5; }}
  .header {{ background: #0F172A; color: #FFFFFF; padding: 32px 20px; text-align: center; }}
  .header h1 {{ font-size: 25px; font-weight: 900; margin-bottom: 8px; }}
  .header p {{ font-size: 14px; color: #94A3B8; margin-bottom: 18px; }}
  .budget-bar {{ max-width: 780px; margin: 0 auto 10px; background: #1E293B; border: 1px solid #334155; border-radius: 14px; padding: 14px; display: grid; grid-template-columns: 1fr; gap: 10px; text-align: left; }}
  @media (min-width: 640px) {{ .budget-bar {{ grid-template-columns: 1fr 1fr 1.4fr; }} }}
  .b-item label {{ display: block; font-size: 11px; font-weight: 700; color: #94A3B8; margin-bottom: 4px; }}
  .b-item select, .b-item input {{ width: 100%; padding: 10px 12px; border-radius: 9px; border: none; font-size: 14px; font-weight: 800; background: #FFFFFF; color: #0F172A; }}
  .wrap {{ max-width: 960px; margin: 22px auto; padding: 0 16px 60px; }}
  .tabs {{ display: flex; gap: 8px; margin-bottom: 14px; flex-wrap: wrap; }}
  .tab {{ background: #FFFFFF; border: 1px solid #CBD5E1; padding: 8px 13px; border-radius: 8px; font-size: 13px; font-weight: 700; cursor: pointer; }}
  .tab.active {{ background: #0284C7; color: #FFFFFF; border-color: #0284C7; }}
  .res-stat {{ font-size: 13px; font-weight: 700; color: #475569; margin-bottom: 10px; }}
  .sec-title {{ font-size: 18px; font-weight: 800; margin: 24px 0 12px; }}
  .grid {{ display: grid; grid-template-columns: 1fr; gap: 10px; }}
  @media (min-width: 640px) {{ .grid {{ grid-template-columns: repeat(2, 1fr); }} }}
  .top-card {{ display: block; background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 12px; padding: 14px 16px; text-decoration: none; color: inherit; }}
  .top-card:hover {{ border-color: #0284C7; }}
  .tc-sgg {{ font-size: 12px; color: #64748B; }}
  .tc-nm {{ font-size: 16px; font-weight: 800; margin: 2px 0; }}
  .tc-prc {{ font-size: 13px; color: #334155; }}
  .tc-prc strong {{ color: #E11D48; }}
  .rt-pill {{ display: inline-block; margin-top: 5px; font-size: 11px; font-weight: 800; background: #ECFDF5; color: #047857; padding: 2px 8px; border-radius: 5px; }}
  .cta {{ background: #0F172A; color: #FFFFFF; border-radius: 14px; padding: 20px; margin-top: 28px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; }}
  .cta a {{ background: #0284C7; color: #FFFFFF; text-decoration: none; font-weight: 800; padding: 10px 18px; border-radius: 8px; font-size: 14px; }}
</style>
</head>
<body>
<div class="header">
  <h1>🏢 직노20퍼센트 전국 아파트 시세·급매·예산 역산 레이더</h1>
  <p>{NOW_STR} 기준 · 내 현금으로 지금 살 수 있는 전국 {len(items):,}개 대단지 전수 분석</p>
  <div class="budget-bar">
    <div class="b-item">
      <label>① 매수 방식</label>
      <select id="modeSel" onchange="filterList()">
        <option value="GAP">전세 낀 갭투자 기준</option>
        <option value="LIVE">실거주 (LTV 70% 대출) 기준</option>
      </select>
    </div>
    <div class="b-item">
      <label>② 내 가용 현금 한도</label>
      <select id="cashSel" onchange="filterList()">
        <option value="0">전체 예산 보기</option>
        <option value="10000">1억 원 이하</option>
        <option value="20000">2억 원 이하</option>
        <option value="30000">3억 원 이하</option>
        <option value="50000">5억 원 이하</option>
        <option value="100000">10억 원 이하</option>
      </select>
    </div>
    <div class="b-item">
      <label>③ 단지명 · 시 · 구 · 동 검색</label>
      <input type="text" id="q" placeholder="예: 센텀파크, 래미안, 분당구, 해운대구" oninput="filterList()">
    </div>
  </div>
</div>

<div class="wrap">
  <div class="tabs">
    <button class="tab active" onclick="setGrp('ALL', this)">전국 전체 ({len(items):,})</button>
    <button class="tab" onclick="setGrp('SEOUL', this)">서울 ({cnt_seoul:,})</button>
    <button class="tab" onclick="setGrp('METRO', this)">경기·인천 ({cnt_metro:,})</button>
    <button class="tab" onclick="setGrp('BUSAN', this)">부산 ({cnt_busan:,})</button>
    <button class="tab" onclick="setGrp('LOCAL', this)">광역시·지방 ({cnt_local:,})</button>
    <button class="tab" onclick="setGrp('RT', this)">📡 최근 실거래 ({len(rt_matched)})</button>
  </div>

  <div class="res-stat" id="resStat"></div>
  <div id="listGrid" class="grid"></div>

  {rt_section_html}

  <div class="sec-title">🔥 전국 전세가율 상위 핵심 대단지 TOP 10</div>
  <div class="grid">{top_cards}</div>

  <div class="cta">
    <div>
      <strong>📲 매일 아침 07:30 국토부 실거래 &amp; 급매 레이더</strong>
      <div style="font-size:13px;color:#94A3B8;">신고가·급매 체결 단지를 매일 아침 무료로 받아보세요.</div>
    </div>
    <a href="{TELEGRAM_URL}" target="_blank">텔레그램 무료 입장</a>
  </div>
</div>

<script>
const ROWS = {json.dumps(search_rows, ensure_ascii=False, separators=(",", ":"))};
let curGrp = "ALL";
function fmtEok(m) {{
  m = Math.max(0, Math.round(m));
  if (m === 0) return "-";
  const e = Math.floor(m / 10000);
  const r = m % 10000;
  if (e > 0 && r > 0) return e + "억 " + r.toLocaleString() + "만";
  if (e > 0) return e + "억";
  return r.toLocaleString() + "만";
}}
function setGrp(g, btn) {{
  curGrp = g;
  document.querySelectorAll(".tab").forEach(b => b.classList.remove("active"));
  btn.classList.add("active");
  filterList();
}}
function filterList() {{
  const kw = document.getElementById("q").value.trim().toLowerCase();
  const mode = document.getElementById("modeSel").value;
  const maxCash = parseInt(document.getElementById("cashSel").value) || 0;

  const allMatched = ROWS.filter(d => {{
    if (curGrp === "RT") {{
      if (!d[10]) return false;
    }} else if (curGrp !== "ALL" && d[1] !== curGrp) {{
      return false;
    }}
    if (maxCash > 0) {{
      const req = mode === "GAP" ? d[8] : d[9];
      if (req <= 0 || req > maxCash) return false;
    }}
    if (!kw) return true;
    return (d[4] + " " + d[2] + " " + d[3]).toLowerCase().includes(kw);
  }});

  document.getElementById("resStat").innerText =
    `조건 일치 단지: 총 ${{allMatched.length.toLocaleString()}}개 (세대수 순 상위 40개 표시)`;

  document.getElementById("listGrid").innerHTML = allMatched.slice(0, 40).map(d => `
    <a href="/apt/${{d[0]}}.html" class="top-card">
      <div class="tc-sgg">${{d[2]}} ${{d[3]}} · ${{d[5].toLocaleString()}}세대</div>
      <div class="tc-nm">${{d[4]}}</div>
      <div class="tc-prc">매매 ${{fmtEok(d[6])}} · 전세가율 <strong>${{d[7]}}%</strong> (갭 ${{fmtEok(d[8])}} / 실거주현금 ${{fmtEok(d[9])}})</div>
      ${{d[11] ? `<div class="rt-pill">📡 최근 실거래 ${{d[11]}}</div>` : ""}}
    </a>
  `).join("");
}}
filterList();
</script>
</body>
</html>"""

def main():
    force_refresh = "--refresh" in sys.argv
    with open("kb_pool.json", encoding="utf-8") as f:
        pool = json.load(f)

    meta = pool.get("meta", {})
    cached = {}
    use_cache_only = (not force_refresh) and os.path.exists(CACHE_FILE)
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

    print(f"🎉 전국 빌드 완료! dist/ 내 총 {len(results) + 1}개 HTML 페이지 + sitemap.xml 생성됨.", flush=True)

if __name__ == "__main__":
    main()
