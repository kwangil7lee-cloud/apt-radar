import os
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

def fetch_complex_price(args):
    cid, region_group, info = args
    sgg = info.get("sgg", "").strip()
    emd = info.get("emd", "").strip()
    nm = info.get("nm", "").strip()
    hh = int(info.get("hh") or 0)
    ym = str(info.get("ym") or "2015.01")

    if not sgg or not nm or hh < 300:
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
            time.sleep(0.3)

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
    sale_high = target["sale_high"]
    lease_avg = target["lease_avg"]
    gap_man = max(0, sale_avg - lease_avg) if lease_avg > 0 else 0
    j_ratio = round((lease_avg / sale_avg) * 100, 1) if (lease_avg > 0 and sale_avg > 0) else 0.0
    pp_pyeong = int(sale_avg / max(1.0, target["area"] / 3.3058))

    return {
        "cid": str(cid),
        "group": region_group,
        "sgg": sgg,
        "emd": emd,
        "nm": nm,
        "hh": hh,
        "ym": ym,
        "rep": target,
        "types": types_clean,
        "gap_man": gap_man,
        "j_ratio": j_ratio,
        "pp_pyeong": pp_pyeong,
    }

def render_detail_html(item, related_items):
    rep = item["rep"]
    title = f"[{item['sgg']} {item['emd']}] {item['nm']} KB시세·전세가율·갭투자 계산기 ({ISO_DATE[:4]} 최신)"
    desc = (
        f"{item['sgg']} {item['emd']} {item['nm']}({item['hh']:,}세대, {item['ym']} 준공) "
        f"전용 {rep['area']}㎡({rep['pyeong']}평) 매매 KB일반가 {fmt_eok(rep['sale_avg'])}, "
        f"전세가 {fmt_eok(rep['lease_avg'])}, 전세가율 {item['j_ratio']}%, 실투자 갭 {fmt_eok(item['gap_man'])}."
    )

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
  .kpi-grid {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px; margin-top: 20px; }}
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
  .calc-res {{ background: #0F172A; color: #F8FAFC; border-radius: 12px; padding: 16px; margin-top: 14px; display: flex; justify-content: space-around; text-align: center; }}
  .calc-res div span {{ display: block; font-size: 12px; color: #94A3B8; }}
  .calc-res div strong {{ font-size: 20px; color: #38BDF8; }}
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
  <a href="/">🏢 직노20퍼센트 아파트 시세·갭 레이더</a>
  <a href="{TELEGRAM_URL}" target="_blank" class="tg-top">📲 무료 급매 알람</a>
</div>
<div class="wrap">
  <div class="breadcrumb"><a href="/">홈</a> &gt; {item['sgg']} &gt; {item['emd']} &gt; {item['nm']}</div>

  <div class="hero">
    <span class="badge">{item['sgg']} {item['emd']} · {NOW_STR} 기준</span>
    <h1>{item['nm']}</h1>
    <div class="meta">총 {item['hh']:,}세대 대단지 · 준공 {item['ym']} · 기준 전용 {rep['area']}㎡({rep['pyeong']}평) · 평당 {item['pp_pyeong']:,}만 원</div>

    <div class="kpi-grid">
      <div class="kpi">
        <div class="kpi-lbl">KB 매매 일반가</div>
        <div class="kpi-val">{fmt_eok(rep['sale_avg'])}</div>
        <div class="kpi-sub">상한 {fmt_eok(rep['sale_high'])}</div>
      </div>
      <div class="kpi">
        <div class="kpi-lbl">KB 전세 일반가</div>
        <div class="kpi-val blue">{fmt_eok(rep['lease_avg']) if rep['lease_avg'] else '-'}</div>
        <div class="kpi-sub">하한 {fmt_eok(rep['sale_low'])}</div>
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
        <input type="number" id="inSale" value="{rep['sale_avg']}" oninput="calcGap()">
      </div>
      <div class="field">
        <label>전세 보증금 / 대출금 (만 원)</label>
        <input type="number" id="inLease" value="{rep['lease_avg']}" oninput="calcGap()">
      </div>
      <div class="field">
        <label>대출 연금리 (% · 이자 계산용)</label>
        <input type="number" id="inRate" value="4.2" step="0.1" oninput="calcGap()">
      </div>
    </div>
    <div class="calc-res">
      <div><span>필요 실투자금 (현금)</span><strong id="outCash">-</strong></div>
      <div><span>계산 전세가율/LTV</span><strong id="outRatio">-</strong></div>
      <div><span>보증금만큼 대출 시 월이자</span><strong id="outInt">-</strong></div>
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
function calcGap() {{
  const s = parseFloat(document.getElementById("inSale").value) || 0;
  const l = parseFloat(document.getElementById("inLease").value) || 0;
  const r = parseFloat(document.getElementById("inRate").value) || 0;
  const cash = Math.max(0, s - l);
  const ratio = s > 0 ? ((l / s) * 100).toFixed(1) : "0.0";
  const monthlyInt = Math.round((l * (r / 100)) / 12);
  document.getElementById("outCash").innerText = fmtEok(cash);
  document.getElementById("outRatio").innerText = ratio + "%";
  document.getElementById("outInt").innerText = "월 " + monthlyInt.toLocaleString() + "만";
}}
calcGap();
</script>
</body>
</html>"""

def render_index_html(items):
    items_sorted = sorted(items, key=lambda x: x["hh"], reverse=True)
    top_gap = sorted([x for x in items if x["j_ratio"] > 0], key=lambda x: x["j_ratio"], reverse=True)[:10]

    search_data = [
        {
            "c": x["cid"],
            "g": x["group"],
            "s": x["sgg"],
            "e": x["emd"],
            "n": x["nm"],
            "h": x["hh"],
            "p": fmt_eok(x["rep"]["sale_avg"]),
            "j": x["j_ratio"],
            "gap": fmt_eok(x["gap_man"]),
        }
        for x in items_sorted
    ]

    top_cards = ""
    for x in top_gap:
        top_cards += f"""
        <a href="/apt/{x['cid']}.html" class="top-card">
          <div class="tc-sgg">{x['sgg']} {x['emd']} · {x['hh']:,}세대</div>
          <div class="tc-nm">{x['nm']}</div>
          <div class="tc-prc">매매 {fmt_eok(x['rep']['sale_avg'])} · 전세가율 <strong>{x['j_ratio']}%</strong> (갭 {fmt_eok(x['gap_man'])})</div>
        </a>
        """

    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>전국·부산 {len(items):,}개 대단지 아파트 KB시세·전세가율·갭투자 조회기 ({ISO_DATE[:4]})</title>
<meta name="description" content="서울 핵심구 및 부산 전역 {len(items):,}개 대단지 아파트의 최신 KB시세, 평형별 전세가율, 실투자 갭(Gap) 금액을 1초 만에 검색하세요.">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Pretendard", "Malgun Gothic", sans-serif; background: #F1F5F9; color: #0F172A; line-height: 1.5; }}
  .header {{ background: #0F172A; color: #FFFFFF; padding: 36px 20px; text-align: center; }}
  .header h1 {{ font-size: 26px; font-weight: 900; margin-bottom: 8px; }}
  .header p {{ font-size: 14px; color: #94A3B8; margin-bottom: 20px; }}
  .search-box {{ max-width: 640px; margin: 0 auto; }}
  .search-box input {{ width: 100%; padding: 15px 18px; border-radius: 12px; border: none; font-size: 16px; font-weight: 700; box-shadow: 0 4px 16px rgba(0,0,0,0.25); }}
  .wrap {{ max-width: 960px; margin: 24px auto; padding: 0 16px 60px; }}
  .tabs {{ display: flex; gap: 8px; margin-bottom: 16px; flex-wrap: wrap; }}
  .tab {{ background: #FFFFFF; border: 1px solid #CBD5E1; padding: 8px 14px; border-radius: 8px; font-size: 13px; font-weight: 700; cursor: pointer; }}
  .tab.active {{ background: #0284C7; color: #FFFFFF; border-color: #0284C7; }}
  .sec-title {{ font-size: 18px; font-weight: 800; margin: 22px 0 12px; }}
  .grid {{ display: grid; grid-template-columns: 1fr; gap: 10px; }}
  @media (min-width: 640px) {{ .grid {{ grid-template-columns: repeat(2, 1fr); }} }}
  .top-card {{ display: block; background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 12px; padding: 14px 16px; text-decoration: none; color: inherit; }}
  .top-card:hover {{ border-color: #0284C7; }}
  .tc-sgg {{ font-size: 12px; color: #64748B; }}
  .tc-nm {{ font-size: 16px; font-weight: 800; margin: 2px 0; }}
  .tc-prc {{ font-size: 13px; color: #334155; }}
  .tc-prc strong {{ color: #E11D48; }}
  .cta {{ background: #0F172A; color: #FFFFFF; border-radius: 14px; padding: 20px; margin-top: 28px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; }}
  .cta a {{ background: #0284C7; color: #FFFFFF; text-decoration: none; font-weight: 800; padding: 10px 18px; border-radius: 8px; font-size: 14px; }}
</style>
</head>
<body>
<div class="header">
  <h1>🏢 직노20퍼센트 아파트 시세·갭 레이더</h1>
  <p>{NOW_STR} 기준 · 전국 핵심지 &amp; 부산 전역 {len(items):,}개 대단지 실시간 분석</p>
  <div class="search-box">
    <input type="text" id="q" placeholder="단지명, 구, 동 이름을 입력하세요 (예: 센텀파크, 래미안, 해운대구)" oninput="filterList()">
  </div>
</div>

<div class="wrap">
  <div class="tabs">
    <button class="tab active" onclick="setGrp('ALL', this)">전체 ({len(items):,})</button>
    <button class="tab" onclick="setGrp('NAT', this)">전국 핵심지</button>
    <button class="tab" onclick="setGrp('BUSAN', this)">부산 전역</button>
  </div>

  <div id="listGrid" class="grid"></div>

  <div class="sec-title">🔥 전세가율 상위 핵심 대단지 TOP 10</div>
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
const DATA = {json.dumps(search_data, ensure_ascii=False)};
let curGrp = "ALL";
function setGrp(g, btn) {{
  curGrp = g;
  document.querySelectorAll(".tab").forEach(b => b.classList.remove("active"));
  btn.classList.add("active");
  filterList();
}}
function filterList() {{
  const kw = document.getElementById("q").value.trim().toLowerCase();
  const filtered = DATA.filter(d => {{
    if (curGrp !== "ALL" && d.g !== curGrp) return false;
    if (!kw) return true;
    return (d.n + " " + d.s + " " + d.e).toLowerCase().includes(kw);
  }}).slice(0, 40);

  document.getElementById("listGrid").innerHTML = filtered.map(d => `
    <a href="/apt/${{d.c}}.html" class="top-card">
      <div class="tc-sgg">${{d.s}} ${{d.e}} · ${{d.h.toLocaleString()}}세대</div>
      <div class="tc-nm">${{d.n}}</div>
      <div class="tc-prc">매매 ${{d.p}} · 전세가율 <strong>${{d.j}}%</strong> (갭 ${{d.gap}})</div>
    </a>
  `).join("");
}}
filterList();
</script>
</body>
</html>"""

def main():
    with open("kb_pool.json", encoding="utf-8") as f:
        pool = json.load(f)

    meta = pool.get("meta", {})
    tasks = []
    for grp, id_list in [("NAT", pool.get("nat", [])), ("BUSAN", pool.get("busan", []))]:
        for cid in id_list:
            info = meta.get(str(cid))
            if info:
                tasks.append((str(cid), grp, info))

    print(f"총 {len(tasks)}개 단지 KB시세 병렬 수집 시작...")
    results = []
    with ThreadPoolExecutor(max_workers=8) as ex:
        for res in ex.map(fetch_complex_price, tasks):
            if res:
                results.append(res)

    print(f"유효 시세 확보 완료: {len(results)}개 단지")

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

    print(f"빌드 완료! dist/ 내 총 {len(results) + 1}개 HTML 페이지 + sitemap.xml 생성됨.")

if __name__ == "__main__":
    main()
