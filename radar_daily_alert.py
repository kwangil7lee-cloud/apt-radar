import os
import json
import requests
from datetime import datetime, timezone, timedelta

KST = timezone(timedelta(hours=9))
NOW_STR = datetime.now(KST).strftime("%Y.%m.%d")

TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
SITE_URL = "https://apt-radar-5gh.pages.dev"

SNAP_FILE = "prev_radar_snapshot.json"
DATA_JS_FILE = "dist/data.js"

def fmt_eok(man):
    man = int(round(man or 0))
    if man <= 0:
        return "-"
    e = man // 10000
    r = man % 10000
    if e > 0 and r > 0:
        return f"{e}억 {r:,}만"
    if e > 0:
        return f"{e}억"
    return f"{r:,}만"

def load_current_rows():
    if not os.path.exists(DATA_JS_FILE):
        return []
    raw = open(DATA_JS_FILE, encoding="utf-8").read()
    prefix = "window.FULL_ROWS="
    suffix = ";if(window.onFullRowsLoaded)"
    if prefix not in raw:
        return []
    json_str = raw.split(prefix, 1)[1].split(suffix, 1)[0]
    return json.loads(json_str)

def main():
    rows = load_current_rows()
    if not rows:
        print("데이터 없음: dist/data.js 확인 필요")
        return

    # 현재 스냅샷 맵: cid -> {sale, j_ratio, score, sig, rt_amt, nm, sgg, emd}
    cur_map = {}
    for d in rows:
        cur_map[d[0]] = {
            "cid": d[0],
            "grp": d[1],
            "sgg": d[2],
            "emd": d[3],
            "nm": d[4],
            "sale": d[6],
            "j_ratio": d[8],
            "score": d[13],
            "sig": d[17],
            "rt_date": d[23],
            "rt_amt": d[24],
        }

    prev_map = {}
    is_first_run = not os.path.exists(SNAP_FILE)
    if not is_first_run:
        try:
            with open(SNAP_FILE, encoding="utf-8") as f:
                prev_map = json.load(f)
        except Exception:
            prev_map = {}

    drops = []       # 시세 하락 또는 신규 급매(85점+)
    surges = []      # 시세 상승 또는 신규 상한돌파 실거래
    warns = []       # 전세가율 80% 이상 신규 진입

    for cid, c in cur_map.items():
        p = prev_map.get(cid)
        if not p:
            # 신규 편입 단지 중 급매 85점 이상 또는 상한돌파 실거래만 포착
            if c["sig"] == "SURGE" and c["rt_amt"] > 0:
                surges.append((c, f"신규 실거래 {fmt_eok(c['rt_amt'])}"))
            elif c["score"] >= 88:
                drops.append((c, f"신규 급매 {c['score']}점 · {fmt_eok(c['sale'])}"))
            continue

        # 1) KB 일반가 변동 감지
        if p["sale"] > 0 and c["sale"] != p["sale"]:
            diff = c["sale"] - p["sale"]
            pct = round(diff / p["sale"] * 100, 1)
            if diff < 0:
                drops.append((c, f"{fmt_eok(p['sale'])} → {fmt_eok(c['sale'])} ({pct:+.1f}%)"))
            else:
                surges.append((c, f"{fmt_eok(p['sale'])} → {fmt_eok(c['sale'])} ({pct:+.1f}%)"))

        # 2) 신규 실거래 포착 감지
        elif c["rt_amt"] > 0 and c["rt_amt"] != p.get("rt_amt", 0):
            if c["sig"] == "DROP":
                drops.append((c, f"급매 실거래 {fmt_eok(c['rt_amt'])} (급매 {c['score']}점)"))
            elif c["sig"] == "SURGE":
                surges.append((c, f"상한돌파 실거래 {fmt_eok(c['rt_amt'])}"))

        # 3) 전세가율 80% 위험선 신규 돌파
        if p.get("j_ratio", 0) < 80.0 and c["j_ratio"] >= 80.0:
            warns.append((c, f"전세가율 {p.get('j_ratio', 0)}% → {c['j_ratio']}%"))

    # 기준일(첫 실행)에는 스냅샷만 저장하고 상위 핵심 브리핑 1회 발송
    with open(SNAP_FILE, "w", encoding="utf-8") as f:
        json.dump(cur_map, f, ensure_ascii=False)

    if is_first_run:
        top_drops = sorted([x for x in cur_map.values() if x["score"] >= 85], key=lambda x: x["sale"], reverse=True)[:3]
        top_surges = sorted([x for x in cur_map.values() if x["sig"] == "SURGE"], key=lambda x: x["sale"], reverse=True)[:3]
        lines = [
            f"📡 <b>[아파트 레이더 · {NOW_STR} 08:30 브리핑]</b>",
            f"전국 {len(cur_map):,}개 단지 스캔 완료 (기준 스냅샷 저장됨)\n",
            "<b>💎 오늘 주목할 고가 급매 TOP 3</b>"
        ]
        for x in top_drops:
            lines.append(f"• {x['sgg']} <b>{x['nm']}</b> {fmt_eok(x['sale'])} (급매 {x['score']}점)")
        lines.append("\n<b>🚀 상한선 돌파 포착 TOP 3</b>")
        for x in top_surges:
            lines.append(f"• {x['sgg']} <b>{x['nm']}</b> {fmt_eok(x['sale'])}")
        lines.append(f"\n👉 내 예산으로 실부담금 계산하기:\n{SITE_URL}")
        msg = "\n".join(lines)
    else:
        total_changes = len(drops) + len(surges) + len(warns)
        if total_changes == 0:
            print(f"[{NOW_STR}] 전일 대비 시세·실거래 변동 0건 → 알람 발송 생략")
            return

        drops.sort(key=lambda x: x[0]["sale"], reverse=True)
        surges.sort(key=lambda x: x[0]["sale"], reverse=True)
        warns.sort(key=lambda x: x[0]["j_ratio"], reverse=True)

        lines = [
            f"📡 <b>[아파트 레이더 · {NOW_STR} 08:30 변화 알람]</b>",
            f"어제 대비 <b>총 {total_changes}건</b>의 가격·거래 변화가 포착되었습니다.\n"
        ]
        if drops:
            lines.append("<b>💎 하락 · 급매 포착</b>")
            for c, desc in drops[:4]:
                lines.append(f"• {c['sgg']} <b>{c['nm']}</b> · {desc}")
            lines.append("")
        if surges:
            lines.append("<b>🚀 상승 · 상한돌파</b>")
            for c, desc in surges[:4]:
                lines.append(f"• {c['sgg']} <b>{c['nm']}</b> · {desc}")
            lines.append("")
        if warns:
            lines.append("<b>🚨 전세가율 80% 과열 진입</b>")
            for c, desc in warns[:3]:
                lines.append(f"• {c['sgg']} <b>{c['nm']}</b> · {desc}")
            lines.append("")

        lines.append(f"👉 내 예산으로 가능한지 3초 조회:\n{SITE_URL}")
        msg = "\n".join(lines)

    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        print("텔레그램 환경변수 미설정. 생성된 메시지 미리보기:\n" + msg)
        return

    resp = requests.post(
        f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
        json={
            "chat_id": TELEGRAM_CHAT_ID,
            "text": msg,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        },
        timeout=10
    )
    print(f"텔레그램 발송 완료 (status={resp.status_code})")

if __name__ == "__main__":
    main()
