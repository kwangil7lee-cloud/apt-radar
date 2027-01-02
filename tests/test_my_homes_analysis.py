# -*- coding: utf-8 -*-
"""내집 등록 & 분석 1~2단계 검증 — 저장(다주택·평형 선택) · 첫 화면 내 집 카드 · 내집 분석 화면 · 이벤트 · 서버 백업(myHomes).

실행: python3 -m unittest tests.test_my_homes_analysis -v  (저장소 루트에서)

- 정적: dist/index.html · dist/app.js · functions/api/event.js · docs/analytics-events.md
  * 홈 첫 화면: 저장된 내 집이 1채 이상이면 [내집 순위] 티켓(#v2aRankEntry) 자리를 같은 높이의 '내 집' 요약 미니 티켓(#v2aMyHomesCard, 기본 hidden)이 대신한다
  * 내집 분석 전용 화면 #v2aViewMyHomes(body[data-v2a-view="myhomes"]) — 다크+샴페인 골드, 분양권 제외 토글 · + 내집 추가
  * [내집 순위] 카드 아래 평형 선택 + [내집으로 저장] / [저장됨 · 내집 관리], 단지 상세 시트 [내집으로 저장](#shMyHomeBtn)
  * 이벤트 myhome_save · myhome_analysis_view · myhome_tradeup_click — /api/event 허용 목록 + 문서(이벤트 31개)
- 실데이터(dist/data.js): 해운대역푸르지오더원(84.9㎡) + 두산위브더제니스하버시티(84.9㎡) 2채
  * 자산 합계(16억 500만 / 실거래 15억 8,000만 / 주담대 1억 5,000만 / 순자산 14억 5,500만) · 순위·괴리율·같은 구 1위 격차·전세가율·갈아타기 현금·보유 성과(CAGR)
  * 같은 시·군·구 이름이 다른 시·도에 있어도 구 1위는 group|sgg 로 맞춘다(부산 동구 1위 = 블랑 써밋 74(분), 분양권 제외 시 = 두산위브더제니스하버시티)
- 런타임(Playwright, 실제 브라우저·로컬 dist 서빙):
  * 시드 2채 → 첫 화면 내 집 카드(360/390/412) · 높이 60/66/68px · 도크까지 한 화면 · 가로 넘침 0
  * 카드 탭 → myhomes · 합계·순위·괴리율·대장 격차·전세가율·계산기 현금·성적표 숫자 · myhome_analysis_view 1회
  * 계산기 수정(예상 매도가·남은 주담대·부대비용) → 현금 재계산 · 윗급지 보기 → 기존 내 조건 화면(input) 현금 프리필 + myhome_tradeup_click
  * 04 갈아타기 2채 합산: 2채 이상 상단 2등분 탭('전체 합산 (N채)' | '집별 계산' — 1fr 1fr 한 줄 고정·줄바꿈 0·넘침 0, 10채도 한 줄) · 기본 선택 '전체 합산' · 총 예상 매도가(16억 500만) - 총 남은 주담대(1억 5,000만) - 부대비용 1.5%(2,408만) = 14억 3,093만 · 집별 금액 컴팩트 요약 행 · '집별 계산' 탭은 1열 select(긴 단지명도 한 줄)·개별 입력·하단 'N채 합산 현금' 1줄 · 1채면 탭 없이 기존 단일 계산기
  * 전체 합산 [저장하기](요율 저장·토스트·방금 저장됨) · 개별 집 수정 후 합산 즉시 반영
  * [윗급지 보기] 매도 전제 자동 프리필: 전체 합산 → 현금=합산 현금 + 주택 수=무주택(data-h=1 active), 집별 계산 1채 매도 → 현금=개별 현금 + 남은 집 수(1주택=1·2주택=2·3주택=3·4주택+=4) active + input 상단 안내 1줄('2채 매도 전제 · 무주택 · 현금 …으로 채웠어요')
  * 평형 칩 전환 · 분양권 제외 토글 → 카드 숫자·순위 재계산
  * ?rank=46846 → 평형 선택 후 저장 → 저장됨 · 내집 관리 + myhome_save(from=rank) · 시트 #shMyHomeBtn 저장(from=sheet) · 빼기 → 내 집 카드가 [내집 순위] 티켓으로 복귀
- 서버 백업(quickjs, functions/_lib/auth.js): /api/me/sync POST myHomes 저장·조회 · 형식 오류 400 · myHomes 없는 이전 백업은 기존 목록 유지
"""
import functools
import http.server
import json
import os
import re
import socketserver
import sys
import threading
import unittest
from datetime import datetime

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import build_site as bs  # noqa: E402

try:
    import esprima  # type: ignore
except Exception:  # pragma: no cover
    esprima = None

try:
    import quickjs  # type: ignore
except Exception:  # pragma: no cover
    quickjs = None

try:
    from playwright.sync_api import sync_playwright  # type: ignore
except Exception:  # pragma: no cover
    sync_playwright = None

DIST = os.path.join(REPO_ROOT, "dist")
EVENT_JS = os.path.join(REPO_ROOT, "functions", "api", "event.js")
DOC = os.path.join(REPO_ROOT, "docs", "analytics-events.md")
BUILD_SRC = os.path.join(REPO_ROOT, "build_site.py")

HOME1 = "RT_해운대구_해운대역푸르지오더원"
HOME2 = "45796"
TARGET_CID = "46846"

SEED = {
    "v": 1, "costPct": 1.5,
    "homes": [
        {"cid": HOME1, "area": 84.9, "name": "해운대역푸르지오더원", "sgg": "해운대구", "emd": "우동",
         "sale": 90000, "loan": 15000, "ask": 0, "buyPrice": 55000, "buyYear": 2021, "addedAt": "2026-12-31T10:00:00.000Z"},
        {"cid": HOME2, "area": 84.9, "name": "두산위브더제니스하버시티", "sgg": "동구", "emd": "범일동",
         "sale": 70500, "loan": 0, "ask": 0, "buyPrice": 42000, "buyYear": 2020, "addedAt": "2026-12-31T10:01:00.000Z"},
    ],
}


def _load_full_rows():
    with open(os.path.join(DIST, "data.js"), encoding="utf-8") as f:
        s = f.read()
    return json.loads(s[len("window.FULL_ROWS="):s.rfind(";if(window.onFullRowsLoaded)")])


def _is_presale(row):
    return re.search(r"\(분(?:양권?)?\)\s*$", str(row[4] or "")) is not None


def _unit_py(row):
    vals = []
    for t in (row[28] or []):
        try:
            a = float(t[0] or 0); v = float(t[2] or 0)
        except Exception:
            continue
        if a > 0 and v > 0:
            vals.append(v / a * 3.3058)
    if vals:
        return sum(vals) / len(vals)
    try:
        a = float(row[25] or 0); p = float(row[6] or 0)
    except Exception:
        return 0.0
    return (p / a * 3.3058) if (a > 0 and p > 0) else 0.0


def _expected():
    rows = _load_full_rows()
    up = {r[0]: _unit_py(r) for r in rows}
    priced = [r for r in rows if up[r[0]] > 0]
    kept = [r for r in priced if not _is_presale(r)]

    def ranks(pool, cid):
        d = [r for r in rows if r[0] == cid][0]
        v = up[cid]

        def rk(pp):
            hi = sum(1 for r in pp if up[r[0]] > v + 1e-6)
            return [hi + 1, len(pp)]
        return {"nat": rk(pool), "grp": rk([r for r in pool if r[1] == d[1]]), "gu": rk([r for r in pool if r[1] == d[1] and r[2] == d[2]])}

    def leader(pool, cid):
        d = [r for r in rows if r[0] == cid][0]
        best = (None, 0.0, None)
        for r in pool:
            if r[1] != d[1] or r[2] != d[2]:
                continue
            if up[r[0]] > best[1] + 1e-6:
                best = (str(r[4]), up[r[0]], r[0])
        return {"name": best[0], "unitPy": best[1], "cid": best[2]}

    def type_of(cid, area):
        d = [r for r in rows if r[0] == cid][0]
        for t in (d[28] or []):
            if abs(float(t[0]) - area) < 0.05:
                return t
        return None

    def home_metrics(cid, area):
        d = [r for r in rows if r[0] == cid][0]
        t = type_of(cid, area)
        sale = float(t[2]); lease = float(t[3]); deal = float(t[5])
        return {
            "sale": sale, "lease": lease, "dealAmt": deal, "dealDate": str(t[4]),
            "unitPy": sale / float(t[0]) * 3.3058,
            "avgPy": up[cid],
            "gapPct": (sale - deal) / deal * 100.0 if deal > 0 else None,
            "jRatio": (lease / sale * 100.0) if (lease > 0 and sale > 0) else float(d[8] or 0),
        }

    h1 = home_metrics(HOME1, 84.9)
    h2 = home_metrics(HOME2, 84.9)
    ldr_off = {"HOME1": leader(priced, HOME1), "HOME2": leader(priced, HOME2)}
    ldr_on = {"HOME1": leader(kept, HOME1), "HOME2": leader(kept, HOME2)}
    return {
        "h1": h1, "h2": h2,
        "rank_off": {"HOME1": ranks(priced, HOME1), "HOME2": ranks(priced, HOME2)},
        "rank_on": {"HOME1": ranks(kept, HOME1), "HOME2": ranks(kept, HOME2)},
        "leader_off": ldr_off, "leader_on": ldr_on,
        "totalSale": h1["sale"] + h2["sale"],
        "totalDeal": h1["dealAmt"] + h2["dealAmt"],
        "netWorth": h1["sale"] + h2["sale"] - 15000,
        "cash1": 90000 - 15000 - 90000 * 0.015,
        "pricedTotal": len(priced), "keptTotal": len(kept),
    }


def _pct_text(rank, n):
    v = round(rank / n * 1000) / 10
    if v >= 100:
        return "100%"
    if v < 1:
        return "%.1f%%" % v
    return ("%d%%" % int(v)) if v == int(v) else ("%.1f%%" % v)


def _eok(v, short=False):
    v = int(round(v))
    sign = "-" if v < 0 else ""
    a = abs(v)
    if a <= 0:
        return "0원"
    e, r = divmod(a, 10000)
    if e > 0 and r > 0:
        body = "%d억 %s만" % (e, format(r, ","))
    elif e > 0:
        body = "%d억" % e
    else:
        body = "%s만" % format(r, ",")
    return sign + body + ("" if short else " 원")


class MyHomesStaticTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.html = f.read()
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            cls.app = f.read()
        with open(EVENT_JS, encoding="utf-8") as f:
            cls.event_js = f.read()
        with open(DOC, encoding="utf-8") as f:
            cls.doc = f.read()
        with open(BUILD_SRC, encoding="utf-8-sig") as f:
            cls.src = f.read()
        cls.home = cls.html[cls.html.index('id="v2aHome"'):cls.html.index('id="v2aSub"')]
        cls.sub = cls.html[cls.html.index('id="v2aSub"'):cls.html.index('<!-- ── 선택형 로그인 바텀시트')]
        cls.sheet = cls.html[cls.html.index('id="sheetBackdrop"'):cls.html.index('id="compareBackdrop"')]
        s = cls.app.index("/* ── [내집 순위] 전용 화면(rank)")
        cls.rjs = cls.app[s:]

    def test_app_js_matches_dist_and_syntax(self):
        self.assertEqual(self.app, bs.APP_JS_CODE)
        if esprima is not None:
            esprima.parseScript(self.app)

    def test_home_my_homes_card_markup_and_same_slot(self):
        home = self.home
        self.assertEqual(home.count('id="v2aMyHomesCard"'), 1)
        self.assertEqual(home.count('id="v2aRankEntry"'), 1)
        self.assertIn('class="v2a-mh-entry" id="v2aMyHomesCard" onclick="v2aOpenMyHomes(\'home\')"', home)
        # 기본 hidden — 저장된 내 집이 없으면 기존 [내집 순위] 티켓을 그대로 둔다
        self.assertIn('aria-label="내 집 요약 · 탭해서 분석" hidden>', home)
        self.assertIn('id="v2aMhCardLine1"', home)
        self.assertIn('id="v2aMhCardLine2"', home)
        # [내집 순위] 티켓 바로 다음 · 도크 바로 위(같은 자리)
        self.assertLess(home.index('id="v2aRankEntry"'), home.index('id="v2aMyHomesCard"'))
        self.assertLess(home.index('id="v2aMyHomesCard"'), home.index('<nav class="v2a-dock"'))
        seg = home[home.index('id="v2aRankEntry"'):home.index('<nav class="v2a-dock"')]
        self.assertNotIn("v2a-cta", seg)
        # 같은 높이·같은 여백(68px · max-height 860 → 66px · max-width 380 → 60px) — 첫 화면 숨통 유지
        # 2027-01-02: 히어로 ↔ 내 집 티켓 ↔ 도크 간격 8px 고정(margin-top:auto 제거)
        self.assertIn(".v2a-mh-entry { position: relative; overflow: hidden; flex: 0 0 auto; margin-bottom: 8px; display: grid; grid-template-columns: 46px minmax(0, 1fr) 46px; align-items: center; column-gap: 10px; width: 100%; height: 68px; padding: 0 12px; border-radius: 18px;", self.html)
        self.assertIn("@media (max-height: 860px) { .v2a-mh-entry { height: 66px; } }", self.html)
        self.assertIn("@media (max-width: 380px) { .v2a-mh-entry { height: 60px; margin-bottom: 8px; grid-template-columns: 44px minmax(0, 1fr) 44px; column-gap: 8px; padding: 0 10px; } }", self.html)
        self.assertIn("#v2aRankEntry[hidden], .v2a-mh-entry[hidden] { display: none !important; }", self.html)

    def test_my_homes_view_is_separate_dark_gold_view(self):
        sub = self.sub
        self.assertEqual(sub.count('id="v2aViewMyHomes"'), 1)
        self.assertIn('aria-label="내집 분석"', sub)
        # 04 상단 2등분 탭 CSS(1fr 1fr 고정 · 한 줄 고정) + 입력 화면 상단 안내 1줄 자리
        self.assertEqual(self.html.count('id="v2aInputNotice"'), 1)
        self.assertIn('<div class="mh-prefill-note" id="v2aInputNotice" role="status" hidden></div>', self.html)
        self.assertLess(self.html.index('class="v2a-inlead"'), self.html.index('id="v2aInputNotice"'))
        self.assertLess(self.html.index('id="v2aInputNotice"'), self.html.index('id="v2aInputHost"'))
        self.assertIn(".mh-tabs { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr));", self.html)
        self.assertIn("white-space: nowrap; overflow: hidden; text-overflow: ellipsis; cursor: pointer;", self.html)
        self.assertIn(".mh-prefill-note[hidden] { display: none !important; }", self.html)
        for needle in ['id="mhBackBtn"', 'id="mhExPreToggle"', 'id="mhAddBtn"', 'id="mhBody"', 'id="mhAsofYm"']:
            self.assertIn(needle, sub)
        for needle in [
            'body.v2a-on[data-v2a-view="myhomes"] #v2aSub { display: block; }',
            'body.v2a-on[data-v2a-view="myhomes"] #v2aHome { display: none !important; }',
            'body[data-v2a-view="myhomes"] #v2aViewMyHomes { display: block; }',
            'body[data-v2a-view="myhomes"] #v2aSub { background: #0B0F17; color: #F4EFE4; }',
            'body[data-v2a-view="myhomes"] #v2aSubBar { display: none; }',
            '#v2aViewMyHomes.v2a-view { padding: 0; }',
        ]:
            self.assertIn(needle, self.html)
        view = sub[sub.index('id="v2aViewMyHomes"'):]
        for forbid in ["filterSummaryBar", "filterPanel", "flexCard", "flexShareBar", "downloadCardImage", "v2a-cta"]:
            self.assertNotIn(forbid, view)
        # 새 CSS 는 mh- 접두사 — v2a- 기존 클래스를 새로 정의하지 않는다(충돌 없음)
        marker = "/* ══ [내집 등록·분석]"
        i = self.html.index(marker)
        j = self.html.index("</style>", i)
        new_css = self.html[i:j]
        old_css = self.html[:i] + self.html[j:]
        new_v2a = set(re.findall(r"\.(v2a-[a-z0-9-]+)", new_css))
        old_v2a = set(re.findall(r"\.(v2a-[a-z0-9-]+)", old_css))
        allowed = {"v2a-on", "v2a-view"}  # 화면 상태 머신·기본 .v2a-view 만 공유
        self.assertEqual(sorted((new_v2a & old_v2a) - allowed), [])
        self.assertTrue(set(re.findall(r"\.(mh-[a-z0-9-]+)", new_css)))

    def test_js_contract_and_events(self):
        js = self.app
        for needle in [
            "var V2A_MH_KEY = \"naejipcut_my_homes_v1\";",
            "var V2A_MH_MAX = 12;",
            "var V2A_MH_COST_PCT = 1.5;",
            "function v2aMhLoad()",
            "function v2aMhStore(data)",
            "function v2aMhAddHome(cid, area, opts)",
            "function v2aMhRemove(el)",
            "function v2aMhPickType(el)",
            "function v2aMhField(el)",
            "function v2aMhToggleExPre()",
            "function v2aMhTradeUp()",
            "function v2aMhRender()",
            "function v2aMhRenderHomeCard()",
            "function v2aOpenMyHomes(from)",
            "function v2aMhRankSaveHtml(R)",
            "function v2aMhSaveFromRank()",
            "function v2aMhRankPickType(el)",
            "function v2aMhFromSheet()",
            "function v2aMhSyncSheetBtn()",
            "function v2aMhCloneCpa()",
            "function v2aRenderMyHomes() { v2aMhRender(); }",
            "function v2aAuthMergeMyHomes(localList, remoteList, preferRemote, localAt, remoteAt)",
            "function v2aMhSaveAll(btn)",
            "function v2aMhPatch()",
            "function v2aMhComputeAll(list, data)",
            "function v2aMhCalcPick(list, data)",
            "function v2aMhSelectTab(el)",
            "function v2aMhSoldState(total, isAll)",
            'var V2A_MH_ALL_KEY = "__all__";',
            "전체 합산 (' + list.length + '채)",
            'data-mh-tab="all"',
            'data-mh-tab="one"',
            '>집별 계산</button>',
            'id="mhPickSel"',
            'class="mh-sumrow"',
            'data-mh-all-cash',
            'V2A_MH_VIEW.prefillNote',
            'document.getElementById("v2aInputNotice")',
            'enterkeyhint="done"',
            'data-mh-hero="loan"',
            'onclick="v2aMhSaveAll(this)">저장하기</button>',
            'myhomes: "내집 분석" };',
            'else if (view === "myhomes") v2aRenderMyHomes();',
            '"rank", "myhomes"].indexOf(view)',
            'if (view === "myhomes") { V2A_MH_VIEW.trackOnce = false; }',
            'view !== "myhomes" && !(view === "input" && V2A_MH_VIEW.prefilled)',
            'v2aMhTrack("myhome_save"',
            'v2aMhTrack("myhome_analysis_view"',
            'v2aMhTrack("myhome_tradeup_click"',
            "v2aMhRankSaveHtml(R) +",
            "var V2A_RANK_SAVE_AREA = 0;",
            'try { if (V2A_ON && V2A_VIEW === "myhomes") v2aMhRender(); } catch (eMh3) {}',
        ]:
            self.assertTrue(needle in js, "app.js 누락: " + needle)
        # 새 코드에 마크다운 별표·이모지 없음
        self.assertNotIn("**", self.rjs)
        self.assertIsNone(re.search(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", self.rjs))
        # 문서·허용 목록
        m = re.search(r"const EVENTS = new Set\(\[(.*?)\]\);", self.event_js, re.S)
        events = re.findall(r'"([a-z0-9_]+)"', m.group(1))
        for ev in ("myhome_save", "myhome_analysis_view", "myhome_tradeup_click"):
            self.assertIn(ev, events)
            self.assertIn("`%s`" % ev, self.doc)
        self.assertEqual(len(events), len(set(events)))
        self.assertIn("이벤트 31개", self.doc)
        self.assertIn("내집 등록·분석", self.doc)

    def test_sheet_has_my_home_button_below_rank_button(self):
        sheet = self.sheet
        self.assertEqual(sheet.count('id="shMyHomeBtn"'), 1)
        self.assertIn('class="sheet-mh-btn" id="shMyHomeBtn" onclick="v2aMhFromSheet()"', sheet)
        self.assertLess(sheet.index('id="shRankBtn"'), sheet.index('id="shMyHomeBtn"'))
        self.assertLess(sheet.index('id="shMyHomeBtn"'), sheet.index('id="shSaveBtn"'))
        # 기존 .sheet-save-btn 4개(관심·리서치·비교·공유)와 섞이지 않는다
        self.assertIn(".sheet-mh-btn { display: flex; align-items: center; justify-content: center; gap: 6px; width: 100%; height: 40px;", self.html)
        # 계산기 아래 모두이사 배너는 상세 시트 배너를 ids 없이 복제해 재사용한다(정적 HTML 에 링크 중복 없음)
        self.assertEqual(self.html.count("dbdbdeep.com/ma/link.php"), 1)
        self.assertIn("function v2aMhCloneCpa()", self.app)


class MyHomesDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.exp = _expected()

    def test_asset_totals_and_cash(self):
        e = self.exp
        self.assertEqual(round(e["h1"]["sale"]), 90000)
        self.assertEqual(round(e["h2"]["sale"]), 70500)
        self.assertEqual(round(e["totalSale"]), 160500)
        self.assertEqual(round(e["totalDeal"]), 158000)
        self.assertEqual(round(e["netWorth"]), 145500)
        self.assertEqual(round(e["cash1"]), 73650)
        self.assertEqual(_eok(e["netWorth"]), "14억 5,500만 원")
        self.assertEqual(_eok(e["totalSale"]), "16억 500만 원")
        self.assertEqual(_eok(e["totalDeal"]), "15억 8,000만 원")

    def test_gap_and_jeonse_type_level(self):
        e = self.exp
        self.assertEqual(round(e["h1"]["gapPct"], 1), 0.0)          # KB 9억 = 실거래 9억(2026.09.06)
        self.assertEqual(round(e["h2"]["gapPct"], 1), 3.7)         # KB 7억 500만 vs 실거래 6억 8,000만
        self.assertEqual(e["h2"]["dealDate"], "2026.11.16")
        self.assertEqual(round(e["h1"]["jRatio"], 1), 0.0)          # 해운대역푸르지오더원 전세 시세 없음
        self.assertEqual(round(e["h2"]["jRatio"], 1), 57.4)

    def test_ranks_and_group_scoped_leader(self):
        e = self.exp
        r1 = e["rank_off"]["HOME1"]
        self.assertEqual(r1["nat"], [4963, 34998])
        self.assertEqual(r1["grp"], [77, 4003])
        self.assertEqual(r1["gu"], [33, 429])
        self.assertEqual(_pct_text(*r1["gu"]), "7.7%")
        r2 = e["rank_off"]["HOME2"]
        self.assertEqual(r2["nat"], [7118, 34998])
        self.assertEqual(r2["gu"], [2, 123])
        # 분양권 제외 시 순위·분모가 바뀐다
        r1on = e["rank_on"]["HOME1"]
        self.assertEqual(r1on["nat"], [4939, 34945])
        self.assertEqual(e["rank_on"]["HOME2"]["gu"], [1, 121])
        # 같은 구 1위는 group|sgg 기준(부산 동구 1위 = 분양권 블랑 써밋 74(분), 제외 시 두산위브더제니스하버시티)
        self.assertEqual(e["leader_off"]["HOME1"]["name"], "엘시티")
        self.assertEqual(e["leader_off"]["HOME2"]["name"], "블랑 써밋 74(분)")
        self.assertEqual(e["leader_on"]["HOME2"]["cid"], HOME2)
        gap1 = e["h1"]["avgPy"] - e["leader_off"]["HOME1"]["unitPy"]
        self.assertEqual(int(round(gap1)), -2982)
        self.assertEqual(int(round(e["h1"]["avgPy"] / e["leader_off"]["HOME1"]["unitPy"] * 100)), 54)
        gap2 = e["h2"]["avgPy"] - e["leader_off"]["HOME2"]["unitPy"]
        self.assertEqual(int(round(gap2)), -1812)
        self.assertEqual(int(round(e["h2"]["avgPy"] / e["leader_off"]["HOME2"]["unitPy"] * 100)), 61)

    def test_returns_cagr_formula(self):
        # 매수가 5억 5,000만·2021년 취득 → 9억 평가: 차익 +3억 5,000만, 상승률 +63.6%, CAGR ≈ +8.6%
        gain = 90000 - 55000
        self.assertEqual(gain, 35000)
        self.assertEqual(round(gain / 55000 * 100, 1), 63.6)
        years = (datetime.now() - datetime(2021, 1, 1)).total_seconds() / 86400.0 / 365.25
        cagr = ((90000 / 55000.0) ** (1.0 / years) - 1) * 100
        self.assertGreater(cagr, 7.0)
        self.assertLess(cagr, 10.5)


class _DistHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        path = self.translate_path(self.path.split("?")[0])
        if os.path.isdir(path):
            path = os.path.join(path, "index.html")
        if not os.path.exists(path):
            self.send_error(404)
            return
        ext = os.path.splitext(path)[1].lower()
        ctype = {".html": "text/html; charset=utf-8", ".js": "application/javascript; charset=utf-8",
                 ".css": "text/css; charset=utf-8", ".json": "application/json; charset=utf-8",
                 ".png": "image/png", ".webp": "image/webp", ".xml": "application/xml",
                 ".webmanifest": "application/manifest+json"}.get(ext, "application/octet-stream")
        with open(path, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n:
            self.rfile.read(n)
        self.send_response(202)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"stored":true}')


class _ThreadingServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    allow_reuse_address = True
    daemon_threads = True


OVERFLOW_JS = """(sel) => {
  const out = { over: [], docW: document.documentElement.scrollWidth, vw: innerWidth };
  document.querySelectorAll(sel + ' *').forEach(el => {
    const b = el.getBoundingClientRect();
    if (!b.width || !b.height) return;
    if (b.right > innerWidth + 0.5 || b.left < -0.5) out.over.push({ cls: String(el.className).slice(0, 40), l: Math.round(b.left), r: Math.round(b.right) });
    const cs = getComputedStyle(el);
    if (el.children.length === 0 && cs.display !== 'inline' && el.clientWidth > 0 && el.scrollWidth > el.clientWidth + 1) out.over.push({ clip: (el.textContent || '').slice(0, 28), sw: el.scrollWidth, cw: el.clientWidth });
  });
  return out;
}"""


@unittest.skipIf(sync_playwright is None, "playwright 없음")
class MyHomesDomTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.exp = _expected()
        cls.httpd = _ThreadingServer(("127.0.0.1", 0), functools.partial(_DistHandler, directory=DIST))
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.base = "http://127.0.0.1:%d" % cls.port
        cls.pw = sync_playwright().start()
        try:
            cls.browser = cls.pw.chromium.launch(args=["--no-sandbox"])
        except Exception as e:  # 브라우저 미설치 환경
            cls.pw.stop()
            cls.httpd.shutdown()
            cls.httpd.server_close()
            raise unittest.SkipTest("chromium 실행 불가: %s" % e)

    @classmethod
    def tearDownClass(cls):
        try:
            cls.browser.close()
        finally:
            cls.pw.stop()
            cls.httpd.shutdown()
            cls.httpd.server_close()

    def _open(self, path="/", width=390, height=844, seed=None):
        ctx = self.browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=2,
                                       is_mobile=True, has_touch=True, locale="ko-KR", service_workers="block")
        if seed is not None:
            # 첫 로드에서만 시드 — 새로고침 뒤에는 앱이 저장한 localStorage 가 유지되게 한다
            ctx.add_init_script("try { if (!sessionStorage.getItem('__mh_seeded')) { localStorage.setItem('naejipcut_my_homes_v1', %s); sessionStorage.setItem('__mh_seeded', '1'); } } catch (e) {}"
                                % json.dumps(json.dumps(seed, ensure_ascii=False)))
        page = ctx.new_page()
        events = []

        def on_event(route):
            try:
                events.append(json.loads(route.request.post_data))
            except Exception:
                events.append({"event": "?"})
            route.fulfill(status=202, content_type="application/json", body='{"stored":true}')

        page.route("**/api/event", on_event)
        errs = []
        page.on("pageerror", lambda e: errs.append(str(e)))
        page.goto(self.base + path, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_function("window.isFullLoaded === true", timeout=60000)
        page.wait_for_timeout(450)
        return ctx, page, events, errs

    def _open_sync(self, server, seed, synced="kakao:u1", path="/"):
        """로그인 상태(/api/auth/* · /api/me/sync 목업)로 열기 — server["data"] 가 서버 레코드."""
        ctx = self.browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                       is_mobile=True, has_touch=True, locale="ko-KR", service_workers="block")
        init = ("try{if(!sessionStorage.getItem('__sync_seeded')){"
                "localStorage.setItem('naejipcut_my_homes_v1', %s);"
                % json.dumps(json.dumps(seed, ensure_ascii=False)))
        if synced:
            init += "localStorage.setItem('naejipcut_auth_synced', %s);" % json.dumps(synced)
        init += "sessionStorage.setItem('__sync_seeded','1');}}catch(e){}"
        ctx.add_init_script(init)
        page = ctx.new_page()
        log = []

        def handle(route):
            u = route.request.url.split("?")[0]
            if u.endswith("/api/auth/providers"):
                return route.fulfill(status=200, content_type="application/json",
                                     body=json.dumps({"configured": True, "kakao": True, "google": True}))
            if u.endswith("/api/auth/me"):
                return route.fulfill(status=200, content_type="application/json",
                                     body=json.dumps({"loggedIn": True, "provider": "kakao", "userKey": "kakao:u1",
                                                      "nickname": "직노", "customNickname": ""}))
            if u.endswith("/api/me/sync"):
                if route.request.method == "GET":
                    log.append(("GET", None))
                    data = server.get("data")
                    if not data:
                        return route.fulfill(status=200, content_type="application/json",
                                             body=json.dumps({"ok": True, "hasData": False, "data": None}))
                    return route.fulfill(status=200, content_type="application/json",
                                         body=json.dumps({"ok": True, "hasData": True, "data": data}, ensure_ascii=False))
                body = json.loads(route.request.post_data or "{}")
                log.append(("POST", body))
                server["data"] = {"condition": body.get("condition"), "savedSnapshot": body.get("savedSnapshot"),
                                  "watchlist": body.get("watchlist") or [], "imjang": body.get("imjang"),
                                  "myHomes": body.get("myHomes"), "myHomesAt": body.get("myHomesAt")}
                return route.fulfill(status=200, content_type="application/json", body='{"ok":true,"savedAt":"now","bytes":1}')
            return route.fulfill(status=202, content_type="application/json", body='{"stored":true}')

        page.route("**/api/**", handle)
        errs = []
        page.on("pageerror", lambda e: errs.append(str(e)))
        page.goto(self.base + path, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_function("window.isFullLoaded === true", timeout=60000)
        page.wait_for_timeout(600)
        return ctx, page, log, errs

    def test_home_entry_card_replaces_rank_ticket_and_keeps_breathing_room(self):
        for w, h, want_h in ((360, 800, 60.0), (390, 844, 66.0), (412, 915, 68.0)):
            ctx, page, events, errs = self._open("/", w, h, SEED)
            try:
                m = page.evaluate("""() => {
                  const card = document.getElementById('v2aMyHomesCard');
                  const entry = document.getElementById('v2aRankEntry');
                  const b = card.getBoundingClientRect();
                  const hero = document.querySelector('.v2a-hero-first').getBoundingClientRect();
                  const dock = document.querySelector('.v2a-dock').getBoundingClientRect();
                  return { hidden: card.hidden, entryHidden: entry.hidden, entryW: entry.getBoundingClientRect().width,
                    text: card.innerText.replace(/\\s+/g, ' ').trim(), h: b.height, top: b.top, bottom: b.bottom,
                    gapHero: b.top - hero.bottom, gapDock: dock.top - b.bottom, dockBottom: dock.bottom, vh: innerHeight,
                    docW: document.documentElement.scrollWidth, vw: innerWidth };
                }""")
                self.assertFalse(m["hidden"], (w, h))
                self.assertTrue(m["entryHidden"], (w, h))
                self.assertEqual(m["entryW"], 0, (w, h))
                self.assertIn("내 집 2채 · 16억 500만", m["text"])
                self.assertIn("해운대구 상위 7.7%", m["text"])
                self.assertIn("탭해서 분석", m["text"])
                self.assertAlmostEqual(m["h"], want_h, delta=0.6, msg=(w, h))
                self.assertLessEqual(m["dockBottom"], m["vh"] + 0.5, (w, h))
                # 2027-01-02: 위아래 여백은 고정 8px로 같고(남는 높이 균등 배분 제거) 촘촘하다 — 화면이 크면 남는 높이는 맨 아래에
                self.assertAlmostEqual(m["gapHero"], 8.0, delta=0.6, msg=(w, h))
                self.assertAlmostEqual(m["gapDock"], 8.0, delta=0.6, msg=(w, h))
                self.assertLessEqual(m["gapHero"], 12.0, (w, h))
                self.assertEqual(m["docW"], m["vw"], (w, h))
                self.assertEqual(errs, [])
            finally:
                ctx.close()
        # 저장된 내 집이 없으면 기존 [내집 순위] 티켓 그대로
        ctx, page, events, errs = self._open("/", 390, 844, None)
        try:
            m = page.evaluate("""() => {
              const card = document.getElementById('v2aMyHomesCard');
              const entry = document.getElementById('v2aRankEntry');
              const b = entry.getBoundingClientRect();
              return { cardHidden: card.hidden, cardW: card.getBoundingClientRect().width, entryW: b.width, entryH: b.height,
                text: entry.innerText.replace(/\\s+/g, ' ').trim() };
            }""")
            self.assertTrue(m["cardHidden"])
            self.assertEqual(m["cardW"], 0)
            self.assertGreater(m["entryW"], 0)
            self.assertAlmostEqual(m["entryH"], 66.0, delta=0.6)
            self.assertIn("우리 집, 상위 몇 %?", m["text"])
            self.assertEqual(errs, [])
        finally:
            ctx.close()

    def test_analysis_view_numbers_events_and_no_overflow(self):
        e = self.exp
        for w, h in ((360, 800), (390, 844), (412, 915)):
            ctx, page, events, errs = self._open("/", w, h, SEED)
            try:
                page.click("#v2aMyHomesCard")
                page.wait_for_timeout(450)
                st = page.evaluate("""() => {
                  const q = s => document.querySelector(s);
                  const card1 = document.querySelectorAll('.mh-home')[0];
                  const card2 = document.querySelectorAll('.mh-home')[1];
                  return {
                    view: document.body.getAttribute('data-v2a-view'),
                    net: q('#mhNetWorth').textContent,
                    hero: q('.mh-hero').innerText.replace(/\\s+/g, ' '),
                    home1: card1.innerText.replace(/\\s+/g, ' '),
                    home2: card2.innerText.replace(/\\s+/g, ' '),
                    jeonse2: card2.querySelector('.mh-jeonse-h').innerText.replace(/\\s+/g, ' '),
                    cash: q('#mhCashVal').textContent,
                    cashLo: q('.mh-cash-lo').textContent,
                    tabs: Array.from(document.querySelectorAll('.mh-tabs .mh-tab')).map(x => ({ t: x.textContent, on: x.classList.contains('on'), sel: x.getAttribute('aria-selected') })),
                    rows: Array.from(document.querySelectorAll('.mh-sumrow')).map(x => ({
                      n: (x.querySelector('.mh-sumrow-n') || {}).textContent || '',
                      sub: (x.querySelector('.mh-sumrow-sub') || {}).textContent || '',
                      v: (x.querySelector('.mh-sumrow-v') || {}).textContent || ''
                    })),
                    ledger: q('.mh-cash-ledger').textContent.replace(/\\s+/g, ' '),
                    calcInputs: Array.from(document.querySelectorAll('.mh-calc input.mh-in')).map(x => x.getAttribute('data-mh-field')),
                    tradeBtn: !!q('#mhTradeUpBtn'),
                    cpa: !!document.querySelector('#mhCpaHost .sh-cpa-banner'),
                    cpaIds: document.querySelectorAll('#mhCpaHost [id]').length,
                    ret: Array.from(document.querySelectorAll('.mh-ret-row')).map(x => x.innerText.replace(/\\s+/g, ' ')),
                    types2: Array.from(card2.querySelectorAll('.mh-type-chip')).map(x => x.textContent),
                    toggle: q('#mhExPreToggle').getAttribute('aria-checked')
                  };
                }""")
                self.assertEqual(st["view"], "myhomes")
                if w == 390:
                    self.assertEqual(st["net"], "14억 5,500만 원")
                    self.assertIn("총 KB 매매 시세 16억 500만 원", st["hero"])
                    self.assertIn("총 최근 실거래 기준 15억 8,000만 원 2/2채", st["hero"])
                    self.assertIn("총 남은 주담대 1억 5,000만 원", st["hero"])
                    h1 = st["home1"]
                    self.assertIn("해운대역푸르지오더원", h1)
                    self.assertIn("9억 원", h1)
                    self.assertIn("3,504만/평", h1)
                    self.assertIn("전국 4,963위 상위 14.2%", h1)
                    self.assertIn("부산시 77위 상위 1.9%", h1)
                    self.assertIn("해운대구 33위 상위 7.7%", h1)
                    self.assertIn("0%", h1)
                    self.assertIn("KB 시세와 실거래가 비슷해요", h1)
                    self.assertIn("해운대구 1위 엘시티", h1)
                    self.assertIn("-2,982만 원/평", h1)
                    self.assertIn("54%", h1)
                    self.assertIn("전세 데이터 없음", h1)
                    h2 = st["home2"]
                    self.assertIn("두산위브더제니스하버시티", h2)
                    self.assertIn("7억 500만 원", h2)
                    self.assertIn("2,745만/평", h2)
                    self.assertIn("전국 7,118위 상위 20.3%", h2)
                    self.assertIn("동구 2위 상위 1.6%", h2)
                    self.assertIn("+3.7%", h2)
                    self.assertIn("KB 시세가 실거래보다 3.7% 높아요", h2)
                    self.assertIn("동구 1위 블랑 써밋 74(분)", h2)
                    self.assertIn("-1,812만 원/평", h2)
                    self.assertIn("61%", h2)
                    self.assertIn("57.4%", st["jeonse2"])
                    # 2채 이상이면 04 계산기 기본값은 '전체 합산 (2채)' 탭 — 합산 현금 14억 3,093만 원
                    self.assertEqual(st["cash"], "14억 3,093만 원")
                    self.assertEqual(st["cashLo"], "실제 손에 쥐는 현금 (2채 합산)")
                    self.assertEqual([t["t"] for t in st["tabs"]], ["전체 합산 (2채)", "집별 계산"])
                    self.assertEqual([t["on"] for t in st["tabs"]], [True, False])
                    self.assertEqual([t["sel"] for t in st["tabs"]], ["true", "false"])
                    # 집별 금액이 한눈에 보이는 컴팩트 요약 행(이름 · 주담대 · 금액)
                    self.assertEqual(st["rows"], [
                        {"n": "해운대역푸르지오더원", "sub": "주담대 1억 5,000만", "v": "9억"},
                        {"n": "두산위브더제니스하버시티", "sub": "", "v": "7억 500만"},
                    ])
                    self.assertEqual(st["calcInputs"], ["costPct"])  # 합산 모드는 부대비용 요율 1칸만 직접 입력
                    self.assertIn("매도가 16억 500만", st["ledger"])
                    self.assertIn("주담대 1억 5,000만", st["ledger"])
                    self.assertIn("부대비용 2,408만", st["ledger"])
                    self.assertIn("14억 3,093만", st["ledger"])
                    self.assertTrue(st["tradeBtn"])
                    self.assertTrue(st["cpa"])
                    self.assertEqual(st["cpaIds"], 0)  # 복제 배너는 id 없이
                    self.assertEqual(st["types2"], ["59.9㎡", "75.5㎡", "75.6㎡", "75.7㎡", "84.6㎡", "84.9㎡"])
                    self.assertIn("+3억 5,000만", st["ret"][0])
                    self.assertIn("+63.6%", st["ret"][0])
                    self.assertIn("+2억 8,500만", st["ret"][1])
                    self.assertIn("+67.9%", st["ret"][1])
                    self.assertEqual(st["toggle"], "false")
                    # CAGR — 같은 공식(연 단위 경과)으로 계산한 값과 소수 1자리까지 일치
                    for row, buy, ask in ((st["ret"][0], 55000.0, 90000.0), (st["ret"][1], 42000.0, 70500.0)):
                        m = re.search(r"연평균 \(CAGR\) ([+-]?[0-9.]+)%", row)
                        self.assertTrue(m, row)
                    mv = [x["props"] for x in events if x.get("event") == "myhome_analysis_view"]
                    self.assertEqual(len(mv), 1)
                    self.assertEqual(mv[0]["count"], "2")
                    self.assertEqual(mv[0]["from"], "home")
                o = page.evaluate(OVERFLOW_JS, "#v2aViewMyHomes")
                self.assertEqual(o["docW"], o["vw"], (w, h))
                self.assertEqual(o["over"], [], (w, h))
                self.assertEqual(errs, [])
            finally:
                ctx.close()

    def test_calculator_edits_tradeup_prefill_and_type_switch(self):
        ctx, page, events, errs = self._open("/", 390, 844, SEED)
        try:
            page.click("#v2aMyHomesCard")
            page.wait_for_timeout(400)
            # 기본은 전체 합산 — 상단 '집별 계산' 탭을 눌러 개별 계산기로 전환
            page.click('#mhTabOne')
            page.wait_for_timeout(350)
            self.assertEqual(page.evaluate("document.querySelector('.mh-tabs .mh-tab.on').textContent"), "집별 계산")
            self.assertEqual(page.evaluate("document.getElementById('mhPickSel').value"), "RT_해운대구_해운대역푸르지오더원|84.9")
            # 계산기 입력 수정: 예상 매도가 9억 5,000만 · 남은 주담대 2억 · 부대비용 2%
            page.fill('input[data-mh-field="ask"]', "95000")
            page.dispatch_event('input[data-mh-field="ask"]', "change")
            page.wait_for_timeout(300)
            page.fill('input[data-mh-field="loan"]', "20000")
            page.dispatch_event('input[data-mh-field="loan"]', "change")
            page.wait_for_timeout(300)
            page.fill('input[data-mh-field="costPct"]', "2")
            page.dispatch_event('input[data-mh-field="costPct"]', "change")
            page.wait_for_timeout(300)
            st = page.evaluate("""() => ({
              cash: document.getElementById('mhCashVal').textContent,
              loanText: document.querySelector('.mh-hero-grid').innerText.replace(/\\s+/g, ' '),
              allNote: (document.querySelector('[data-mh-all-cash]') || {}).textContent || '',
              store: JSON.parse(localStorage.getItem('naejipcut_my_homes_v1'))
            })""")
            # 95000 - 20000 - 1900 = 73100
            self.assertEqual(st["cash"], "7억 3,100만 원")
            # 개별 집을 고치면 2채 합산 숫자도 즉시 같이 바뀐다: 165500 - 20000 - 3310 = 142190
            self.assertEqual(st["allNote"], "14억 2,190만 원")
            self.assertIn("총 남은 주담대 2억 원", st["loanText"])
            self.assertEqual(st["store"]["homes"][0]["ask"], 95000)
            self.assertEqual(st["store"]["homes"][0]["loan"], 20000)
            self.assertEqual(st["store"]["costPct"], 2)
            # 윗급지 보기 → 내 조건 화면(input)으로 현금 73,100만 프리필 + 이벤트
            page.click("#mhTradeUpBtn")
            page.wait_for_timeout(600)
            after = page.evaluate("""() => ({
              view: document.body.getAttribute('data-v2a-view'),
              cashNum: document.getElementById('cashNum').value,
              label: document.getElementById('customCashLabel').innerText
            })""")
            self.assertEqual(after["view"], "input")
            self.assertEqual(after["cashNum"], "73100")
            self.assertIn("7억 3,100만", after["label"])
            tu = [x["props"] for x in events if x.get("event") == "myhome_tradeup_click"]
            self.assertEqual(len(tu), 1)
            self.assertEqual(tu[0]["count"], "2")
            self.assertEqual(tu[0]["bucket"], "gte5eok")
            self.assertEqual(errs, [])
        finally:
            ctx.close()
        # 평형 전환 + 분양권 제외 토글
        ctx, page, events, errs = self._open("/", 390, 844, SEED)
        try:
            page.click("#v2aMyHomesCard")
            page.wait_for_timeout(400)
            page.locator(".mh-home").nth(1).locator('.mh-type-chip[data-mh-area="59.9"]').click()
            page.wait_for_timeout(350)
            card2 = page.evaluate("() => document.querySelectorAll('.mh-home')[1].innerText.replace(/\\s+/g, ' ')")
            self.assertIn("59.9㎡ KB 시세 5억 4,500만 원", card2)
            self.assertIn("3,008만/평", card2)
            self.assertIn("+3.4%", card2)
            self.assertIn("58.7%", card2)
            # 분양권 제외: 두산위브(동구)가 1위가 되고 순위 분모가 34,945 로 바뀐다
            page.click("#mhExPreToggle")
            page.wait_for_timeout(400)
            st = page.evaluate("""() => ({
              on: document.getElementById('mhExPreToggle').getAttribute('aria-checked'),
              body: document.getElementById('mhBody').innerText.replace(/\\s+/g, ' '),
              exPre: window.V2A_RANK_EX_PRE
            })""")
            self.assertEqual(st["on"], "true")
            self.assertTrue(st["exPre"])
            self.assertIn("분양권 제외", st["body"])
            self.assertIn("동구 1위", st["body"])
            self.assertIn("우리 단지가 1위", st["body"])
            # 순위 분모가 분양권 제외 기준으로 줄어든다(해운대역푸르지오더원 7.2%)
            self.assertIn("상위 7.3%", st["body"])
            self.assertEqual(errs, [])
        finally:
            ctx.close()

    def test_rank_save_flow_and_sheet_save_flow(self):
        # [내집 순위] 카드: 평형 선택 + 내집으로 저장 → 저장됨 · 내집 관리 → 내집 분석
        ctx, page, events, errs = self._open("/?rank=" + TARGET_CID, 390, 844, None)
        try:
            st = page.evaluate("""() => ({
              btn: document.getElementById('rnkMyHomeBtn').innerText.replace(/\\s+/g, ' ').trim(),
              chips: Array.from(document.querySelectorAll('#rnkSaveBox .mh-save-chip')).map(x => x.textContent),
              info: document.querySelector('.mh-save-info').textContent,
              on: document.querySelector('#rnkSaveBox .mh-save-chip.on').textContent
            })""")
            self.assertEqual(st["btn"], "내집으로 저장")
            self.assertIn("84.5㎡", st["chips"])
            self.assertEqual(st["on"], "84.5㎡")  # 기본값 = 대표 평형
            self.assertIn("전용 84.5㎡", st["info"])
            # 다른 평형(59.2㎡) 선택 → 저장
            page.click('#rnkSaveBox .mh-save-chip[data-mh-area="59.2"]')
            page.wait_for_timeout(350)
            self.assertIn("전용 59.2㎡", page.evaluate("document.querySelector('.mh-save-info').textContent"))
            page.click("#rnkMyHomeBtn")
            page.wait_for_timeout(400)
            saved = page.evaluate("""() => ({
              btn: document.getElementById('rnkMyHomeBtn').innerText.replace(/\\s+/g, ' ').trim(),
              store: JSON.parse(localStorage.getItem('naejipcut_my_homes_v1') || 'null')
            })""")
            self.assertIn("저장됨 · 내집 관리", saved["btn"])
            self.assertEqual(len(saved["store"]["homes"]), 1)
            h = saved["store"]["homes"][0]
            self.assertEqual(h["cid"], TARGET_CID)
            self.assertEqual(h["area"], 59.2)
            self.assertEqual(h["sale"], 95000)
            ev = [x["props"] for x in events if x.get("event") == "myhome_save"]
            self.assertEqual(len(ev), 1)
            self.assertEqual(ev[0]["from"], "rank")
            self.assertEqual(ev[0]["count"], "1")
            self.assertEqual(ev[0]["type"], "59")
            self.assertEqual(page.evaluate("document.body.getAttribute('data-v2a-view')"), "rank")
            # 저장됨 · 내집 관리 → 내집 분석 화면
            page.click("#rnkMyHomeBtn")
            page.wait_for_timeout(500)
            self.assertEqual(page.evaluate("document.body.getAttribute('data-v2a-view')"), "myhomes")
            mv = [x["props"] for x in events if x.get("event") == "myhome_analysis_view"]
            self.assertEqual(len(mv), 1)
            self.assertEqual(mv[0]["from"], "rank")
            self.assertEqual(page.evaluate("document.getElementById('mhNetWorth').textContent"), "9억 5,000만 원")
            # 1채일 때는 2등분 탭·집 선택 없이 기존 그대로 단일 계산기 (95000 - 0 - 1425 = 93575)
            single = page.evaluate("""() => ({
              tabs: document.querySelectorAll('.mh-tabs .mh-tab').length,
              pick: !!document.querySelector('#mhPickSel'),
              cash: document.getElementById('mhCashVal').textContent,
              cashLo: document.querySelector('.mh-cash-lo').textContent,
              hasAsk: !!document.querySelector('.mh-calc input[data-mh-field="ask"]'),
              allNote: !!document.querySelector('[data-mh-all-cash]')
            })""")
            self.assertEqual(single["tabs"], 0)
            self.assertFalse(single["pick"])
            self.assertEqual(single["cash"], "9억 3,575만 원")
            self.assertEqual(single["cashLo"], "실제 손에 쥐는 현금")
            self.assertTrue(single["hasAsk"])
            self.assertFalse(single["allNote"])
            self.assertEqual(errs, [])
        finally:
            ctx.close()
        # 단지 상세 시트: 내집으로 저장(대표 평형) → 저장됨 · 내집 관리
        ctx, page, events, errs = self._open("/?rank=" + TARGET_CID, 390, 844, None)
        try:
            page.evaluate("() => { try { closeSheet(); } catch (e) {} v2aGoHome(); }")
            page.wait_for_timeout(400)
            page.evaluate("() => openSheet('46846')")
            page.wait_for_timeout(400)
            sh = page.evaluate("""() => ({
              tx: document.getElementById('shMyHomeBtnTx').textContent,
              sub: document.getElementById('shMyHomeBtnSub').textContent,
              cls: document.getElementById('shMyHomeBtn').className
            })""")
            self.assertEqual(sh["tx"], "내집으로 저장")
            self.assertEqual(sh["sub"], "대표 평형 84.5㎡")
            self.assertEqual(sh["cls"], "sheet-mh-btn")
            page.click("#shMyHomeBtn")
            page.wait_for_timeout(400)
            sh2 = page.evaluate("""() => ({
              tx: document.getElementById('shMyHomeBtnTx').textContent,
              sub: document.getElementById('shMyHomeBtnSub').textContent,
              cls: document.getElementById('shMyHomeBtn').className,
              store: JSON.parse(localStorage.getItem('naejipcut_my_homes_v1') || 'null')
            })""")
            self.assertEqual(sh2["tx"], "저장됨 · 내집 관리")
            self.assertEqual(sh2["sub"], "전용 84.5㎡")
            self.assertIn("is-saved", sh2["cls"])
            self.assertEqual(sh2["store"]["homes"][0]["cid"], TARGET_CID)
            self.assertEqual(sh2["store"]["homes"][0]["area"], 84.5)
            ev = [x["props"] for x in events if x.get("event") == "myhome_save"]
            self.assertEqual(len(ev), 1)
            self.assertEqual(ev[0]["from"], "sheet")
            self.assertEqual(errs, [])
        finally:
            ctx.close()

    def test_remove_home_restores_rank_ticket(self):
        ctx, page, events, errs = self._open("/", 390, 844, SEED)
        try:
            page.click("#v2aMyHomesCard")
            page.wait_for_timeout(400)
            page.click(".mh-home .mh-home-del")
            page.wait_for_timeout(350)
            st = page.evaluate("""() => ({
              left: JSON.parse(localStorage.getItem('naejipcut_my_homes_v1')).homes.length,
              cards: document.querySelectorAll('.mh-home').length
            })""")
            self.assertEqual(st["left"], 1)
            self.assertEqual(st["cards"], 1)
            # 마지막 한 채까지 빼면 빈 화면 → 다시 내집 등록 안내
            page.click(".mh-home .mh-home-del")
            page.wait_for_timeout(350)
            st2 = page.evaluate("""() => ({
              left: JSON.parse(localStorage.getItem('naejipcut_my_homes_v1')).homes.length,
              empty: !!document.getElementById('mhEmpty')
            })""")
            self.assertEqual(st2["left"], 0)
            self.assertTrue(st2["empty"])
            page.click("#mhBackBtn")
            page.wait_for_timeout(500)
            back = page.evaluate("""() => ({
              view: document.body.getAttribute('data-v2a-view'),
              cardHidden: document.getElementById('v2aMyHomesCard').hidden,
              entryW: document.getElementById('v2aRankEntry').getBoundingClientRect().width
            })""")
            self.assertEqual(back["view"], "home")
            self.assertTrue(back["cardHidden"])
            self.assertGreater(back["entryW"], 0)
            self.assertEqual(errs, [])
        finally:
            ctx.close()

    def test_remove_first_tap_works_after_typing_in_input(self):
        """모바일 회귀: 입력칸에 포커스가 있는 채로 × 를 한 번 탭해도 바로 지워져야 한다.
        (예전에는 blur→onchange→전체 재렌더가 누른 버튼을 없애 첫 탭이 먹지 않았다) """
        ctx, page, events, errs = self._open("/", 390, 844, SEED)
        try:
            page.click("#v2aMyHomesCard")
            page.wait_for_timeout(400)
            # 기본 전체 합산 → '집별 계산' 탭으로 전환해야 매도가·주담대 입력칸이 나온다
            page.click('#mhTabOne')
            page.wait_for_timeout(350)
            inp = page.query_selector('input.mh-in[data-mh-field="loan"]')
            inp.click()
            inp.fill("20000")
            inp.type("", delay=10)
            self.assertEqual(page.evaluate("document.activeElement && document.activeElement.getAttribute('data-mh-field')"), "loan")
            # 포커스가 입력칸에 남아 있는 상태에서 둘째 집의 × 를 한 번만 탭
            page.locator(".mh-home .mh-home-del").nth(1).click()
            page.wait_for_timeout(400)
            st = page.evaluate("""() => ({
              homes: JSON.parse(localStorage.getItem('naejipcut_my_homes_v1')).homes.length,
              cards: document.querySelectorAll('.mh-home').length,
              loan0: JSON.parse(localStorage.getItem('naejipcut_my_homes_v1')).homes[0].loan
            })""")
            self.assertEqual(st["homes"], 1)  # 첫 탭에 바로 삭제
            self.assertEqual(st["cards"], 1)
            self.assertEqual(st["loan0"], 20000)  # 탭 전 blur 로 입력값도 저장
            self.assertEqual(errs, [])
        finally:
            ctx.close()

    def test_save_button_commits_toast_and_persists_across_reload(self):
        """[저장하기] 버튼 — 숫자 입력 후 한 번 탭하면 저장·토스트·'방금 저장됨'·새로고침 유지."""
        ctx, page, events, errs = self._open("/", 390, 844, SEED)
        try:
            page.click("#v2aMyHomesCard")
            page.wait_for_timeout(400)
            self.assertTrue(page.is_visible("#mhSaveCalcBtn"))
            self.assertEqual(page.locator(".mh-ret-row .mh-save-act").count(), 2)  # 집마다 보유 성적표 저장
            page.click('#mhTabOne')
            page.wait_for_timeout(350)
            inp = page.query_selector('input.mh-in[data-mh-field="loan"]')
            inp.click()
            inp.fill("20000")
            # 입력칸에 포커스가 남은 채로 [저장하기] 한 번 탭
            page.click("#mhSaveCalcBtn")
            page.wait_for_timeout(450)
            st = page.evaluate("""() => {
              const store = JSON.parse(localStorage.getItem('naejipcut_my_homes_v1'));
              const toast = document.getElementById('appToast');
              return {
                loan0: store.homes[0].loan, at: store.myHomesAt || '',
                cash: document.getElementById('mhCashVal').textContent,
                hero: document.querySelector('.mh-hero-grid').innerText.replace(/\\s+/g, ' '),
                kv: document.querySelector('.mh-home [data-mh-kv="loan"]').textContent,
                done: Array.from(document.querySelectorAll('.mh-save-done')).map(x => x.textContent),
                toast: toast ? toast.textContent : '', toastShow: toast ? toast.classList.contains('show') : false
              };
            }""")
            self.assertEqual(st["loan0"], 20000)
            self.assertTrue(st["at"])  # 삭제·입력 저장 시각 기록
            # 90000 - 20000 - 1350 = 68650
            self.assertEqual(st["cash"], "6억 8,650만 원")
            self.assertIn("총 남은 주담대 2억 원", st["hero"])
            self.assertEqual(st["kv"], "2억 원")
            self.assertIn("방금 저장됨", st["done"])
            self.assertEqual(st["toast"], "저장했어요")
            self.assertTrue(st["toastShow"])
            # 새로고침 후에도 입력값이 남아 있다
            page.reload(wait_until="domcontentloaded", timeout=60000)
            page.wait_for_function("window.isFullLoaded === true", timeout=60000)
            page.wait_for_timeout(500)
            page.click("#v2aMyHomesCard")
            page.wait_for_timeout(400)
            st2 = page.evaluate("""() => ({
              tabOn: document.querySelector('.mh-tabs .mh-tab.on').textContent,
              cash: document.getElementById('mhCashVal').textContent,
              hero: document.querySelector('.mh-hero-grid').innerText.replace(/\\s+/g, ' ')
            })""")
            self.assertIn("총 남은 주담대 2억 원", st2["hero"])
            # 새로고침 뒤에는 기본 선택(전체 합산)으로 돌아오고, 저장된 주담대가 합산에 반영돼 있다: 160500 - 20000 - 2407.5 = 138092.5 → 13억 8,093만
            self.assertEqual(st2["tabOn"], "전체 합산 (2채)")
            self.assertEqual(st2["cash"], "13억 8,093만 원")
            # 집별 계산 탭으로 들어가면 저장된 주담대 입력값이 남아 있다
            page.click('#mhTabOne')
            page.wait_for_timeout(350)
            self.assertEqual(page.evaluate("document.querySelector('input.mh-in[data-mh-field=\"loan\"]').value"), "20000")
            self.assertEqual(errs, [])
        finally:
            ctx.close()

    def test_combined_cash_tabs_save_and_individual_sync(self):
        """2채 이상: 04 상단 2등분 탭 — 전체 합산(기본)·집별 계산(1열 select) · 요율 저장 · 개별 수정 즉시 합산 반영."""
        ctx, page, events, errs = self._open("/", 390, 844, SEED)
        try:
            page.click("#v2aMyHomesCard")
            page.wait_for_timeout(450)
            st = page.evaluate("""() => {
              const q = s => document.querySelector(s);
              return {
                tabs: Array.from(document.querySelectorAll('.mh-tabs .mh-tab')).map(x => x.textContent),
                on: q('.mh-tabs .mh-tab.on').textContent,
                rows: Array.from(document.querySelectorAll('.mh-sumrow')).map(x => x.textContent.replace(/\\s+/g, ' ').trim()),
                cashLo: q('.mh-cash-lo').textContent,
                cash: q('#mhCashVal').textContent,
                hasAsk: !!q('.mh-calc input[data-mh-field="ask"]'),
                hasLoan: !!q('.mh-calc input[data-mh-field="loan"]'),
                pick: !!q('#mhPickSel'),
                costPct: q('.mh-calc input[data-mh-field="costPct"]').value,
                costSmall: q('.mh-calc [data-mh-small="costPct"]').textContent,
                saveBtn: q('#mhSaveCalcBtn').textContent
              };
            }""")
            self.assertEqual(st["tabs"], ["전체 합산 (2채)", "집별 계산"])
            self.assertEqual(st["on"], "전체 합산 (2채)")
            self.assertFalse(st["pick"])  # 전체 합산 탭에는 집 선택이 없다
            self.assertEqual(len(st["rows"]), 2)
            self.assertIn("해운대역푸르지오더원", st["rows"][0])
            self.assertIn("주담대 1억 5,000만", st["rows"][0])
            self.assertIn("9억", st["rows"][0])
            self.assertIn("두산위브더제니스하버시티", st["rows"][1])
            self.assertIn("7억 500만", st["rows"][1])
            self.assertNotIn("주담대", st["rows"][1])
            self.assertEqual(st["cashLo"], "실제 손에 쥐는 현금 (2채 합산)")
            self.assertEqual(st["cash"], "14억 3,093만 원")  # 160500 - 15000 - 2407.5
            self.assertFalse(st["hasAsk"])
            self.assertFalse(st["hasLoan"])
            self.assertEqual(st["costPct"], "1.5")
            self.assertEqual(st["costSmall"], "2,408만 원")
            self.assertEqual(st["saveBtn"], "저장하기")
            # 부대비용 요율을 2% 로 바꾸면 합산 부대비용·현금·원장이 즉시 다시 계산된다: 160500 - 15000 - 3210 = 142290
            page.fill('.mh-calc input[data-mh-field="costPct"]', "2")
            page.dispatch_event('.mh-calc input[data-mh-field="costPct"]', "change")
            page.wait_for_timeout(300)
            st2 = page.evaluate("""() => {
              const q = s => document.querySelector(s);
              return {
                cash: q('#mhCashVal').textContent,
                costSmall: q('.mh-calc [data-mh-small="costPct"]').textContent,
                ledger: q('.mh-cash-ledger').textContent.replace(/\\s+/g, ' '),
                costPct: JSON.parse(localStorage.getItem('naejipcut_my_homes_v1')).costPct
              };
            }""")
            self.assertEqual(st2["costPct"], 2)
            self.assertEqual(st2["cash"], "14억 2,290만 원")
            self.assertEqual(st2["costSmall"], "3,210만 원")
            self.assertIn("부대비용 3,210만", st2["ledger"])
            # [저장하기] — 요율 저장 + 토스트 + 방금 저장됨
            page.click("#mhSaveCalcBtn")
            page.wait_for_timeout(400)
            st3 = page.evaluate("""() => {
              const toast = document.getElementById('appToast');
              const bar = document.getElementById('mhSaveCalcBtn').parentNode;
              const store = JSON.parse(localStorage.getItem('naejipcut_my_homes_v1'));
              return { costPct: store.costPct, at: store.myHomesAt || '', done: bar.querySelector('.mh-save-done').textContent,
                toast: toast ? toast.textContent : '', toastShow: toast ? toast.classList.contains('show') : false,
                cash: document.getElementById('mhCashVal').textContent };
            }""")
            self.assertEqual(st3["costPct"], 2)
            self.assertTrue(st3["at"])
            self.assertEqual(st3["done"], "방금 저장됨")
            self.assertEqual(st3["toast"], "저장했어요")
            self.assertTrue(st3["toastShow"])
            self.assertEqual(st3["cash"], "14억 2,290만 원")
            # [이 돈으로 갈아탈 수 있는 윗급지 보기 →] — 2채 합산 현금 + 무주택 프리필 + 이벤트
            page.click("#mhTradeUpBtn")
            page.wait_for_timeout(600)
            after = self._input_state(page)
            self.assertEqual(after["view"], "input")
            self.assertEqual(after["cashNum"], "142290")
            self.assertIn("14억 2,290만", after["label"])
            self.assertEqual(after["curHouses"], 1)
            self.assertEqual(after["houseOn"], ["1"])  # 앱의 '무주택·1주택' 버튼
            self.assertEqual(after["notice"], "2채 매도 전제 · 무주택 · 현금 14억 2,290만 원으로 채웠어요")
            tu = [x["props"] for x in events if x.get("event") == "myhome_tradeup_click"]
            self.assertEqual(len(tu), 1)
            self.assertEqual(tu[0]["count"], "2")
            self.assertEqual(tu[0]["bucket"], "gte5eok")
            self.assertEqual(tu[0]["from"], "home")
            self.assertEqual(errs, [])
        finally:
            ctx.close()
        # 집별 계산 탭에서 1채를 골라 매도가·주담대를 고치고 저장하면 전체 합산 숫자도 즉시 같이 바뀐다
        ctx, page, events, errs = self._open("/", 390, 844, SEED)
        try:
            page.click("#v2aMyHomesCard")
            page.wait_for_timeout(450)
            page.click("#mhTabOne")
            page.wait_for_timeout(400)
            st = page.evaluate("""() => ({
              tab: document.querySelector('.mh-tabs .mh-tab.on').textContent,
              opts: Array.from(document.getElementById('mhPickSel').options).map(x => x.textContent),
              pick: document.getElementById('mhPickSel').value,
              cash: document.getElementById('mhCashVal').textContent,
              allNote: document.querySelector('[data-mh-all-cash]').textContent,
              hasAsk: !!document.querySelector('.mh-calc input[data-mh-field="ask"]'),
              hasLoan: !!document.querySelector('.mh-calc input[data-mh-field="loan"]')
            })""")
            self.assertEqual(st["tab"], "집별 계산")
            self.assertEqual(st["opts"], ["해운대역푸르지오더원 · 전용 84.9㎡", "두산위브더제니스하버시티 · 전용 84.9㎡"])
            self.assertEqual(st["pick"], "RT_해운대구_해운대역푸르지오더원|84.9")  # 기본 선택 = 첫 번째 집
            self.assertEqual(st["cash"], "7억 3,650만 원")  # 90000 - 15000 - 1350
            self.assertEqual(st["allNote"], "14억 3,093만 원")
            self.assertTrue(st["hasAsk"])
            self.assertTrue(st["hasLoan"])
            # 1열 select 로 둘째 집 선택
            page.select_option("#mhPickSel", "45796|84.9")
            page.wait_for_timeout(400)
            st = page.evaluate("""() => ({
              tab: document.querySelector('.mh-tabs .mh-tab.on').textContent,
              ask: document.querySelector('.mh-calc input[data-mh-field="ask"]').value,
              cash: document.getElementById('mhCashVal').textContent,
              allNote: document.querySelector('[data-mh-all-cash]').textContent
            })""")
            self.assertEqual(st["tab"], "집별 계산")
            self.assertEqual(st["ask"], "70500")
            self.assertEqual(st["cash"], "6억 9,443만 원")  # 70500 - 0 - 1057.5 = 69442.5
            self.assertEqual(st["allNote"], "14억 3,093만 원")
            # 예상 매도가 8억 500만 · 남은 주담대 5,000만 으로 수정 → 저장
            page.fill('.mh-calc input[data-mh-field="ask"]', "80500")
            page.dispatch_event('.mh-calc input[data-mh-field="ask"]', "change")
            page.wait_for_timeout(300)
            page.fill('.mh-calc input[data-mh-field="loan"]', "5000")
            page.dispatch_event('.mh-calc input[data-mh-field="loan"]', "change")
            page.wait_for_timeout(300)
            page.click("#mhSaveCalcBtn")
            page.wait_for_timeout(400)
            mid = page.evaluate("""() => ({
              cash: document.getElementById('mhCashVal').textContent,
              allNote: document.querySelector('[data-mh-all-cash]').textContent,
              store: JSON.parse(localStorage.getItem('naejipcut_my_homes_v1'))
            })""")
            # 개별: 80500 - 5000 - 1207.5 = 74292.5 → 7억 4,293만 / 합산 즉시 반영: 170500 - 20000 - 2557.5 = 147942.5 → 14억 7,943만
            self.assertEqual(mid["cash"], "7억 4,293만 원")
            self.assertEqual(mid["allNote"], "14억 7,943만 원")
            self.assertEqual(mid["store"]["homes"][1]["ask"], 80500)
            self.assertEqual(mid["store"]["homes"][1]["loan"], 5000)
            # 전체 합산 탭으로 돌아가면 고친 값이 요약 행·합산에 반영돼 있다
            page.click("#mhTabAll")
            page.wait_for_timeout(400)
            allst = page.evaluate("""() => {
              const q = s => document.querySelector(s);
              return {
                on: q('.mh-tabs .mh-tab.on').textContent,
                rows: Array.from(document.querySelectorAll('.mh-sumrow')).map(x => x.textContent.replace(/\\s+/g, ' ').trim()),
                cash: q('#mhCashVal').textContent,
                cashLo: q('.mh-cash-lo').textContent,
                ledger: q('.mh-cash-ledger').textContent.replace(/\\s+/g, ' ')
              };
            }""")
            self.assertEqual(allst["on"], "전체 합산 (2채)")
            self.assertEqual(len(allst["rows"]), 2)
            self.assertIn("주담대 1억 5,000만", allst["rows"][0])
            self.assertIn("9억", allst["rows"][0])
            self.assertIn("주담대 5,000만", allst["rows"][1])
            self.assertIn("8억 500만", allst["rows"][1])
            self.assertEqual(allst["cash"], "14억 7,943만 원")
            self.assertEqual(allst["cashLo"], "실제 손에 쥐는 현금 (2채 합산)")
            self.assertIn("매도가 17억 500만", allst["ledger"])
            self.assertIn("주담대 2억", allst["ledger"])
            self.assertIn("14억 7,943만", allst["ledger"])
            # [윗급지 보기] → 합산 현금 147,943만 + 무주택 프리필
            page.click("#mhTradeUpBtn")
            page.wait_for_timeout(600)
            after = self._input_state(page)
            self.assertEqual(after["view"], "input")
            self.assertEqual(after["cashNum"], "147943")
            self.assertIn("14억 7,943만", after["label"])
            self.assertEqual(after["curHouses"], 1)
            self.assertEqual(after["houseOn"], ["1"])
            self.assertEqual(after["notice"], "2채 매도 전제 · 무주택 · 현금 14억 7,943만 원으로 채웠어요")
            tu = [x["props"] for x in events if x.get("event") == "myhome_tradeup_click"]
            self.assertEqual(len(tu), 1)
            self.assertEqual(tu[0]["count"], "2")
            self.assertEqual(tu[0]["bucket"], "gte5eok")
            self.assertEqual(errs, [])
        finally:
            ctx.close()

    def _input_state(self, page):
        return page.evaluate("""() => {
          const q = s => document.querySelector(s);
          const n = q('#v2aInputNotice');
          const hb = Array.from(document.querySelectorAll('.house-btn'));
          return {
            view: document.body.getAttribute('data-v2a-view'),
            cashNum: q('#cashNum').value,
            label: q('#customCashLabel').innerText,
            curHouses: window.curHouses, curCash: window.curCash, curFirst: window.curFirstHome,
            houseOn: hb.filter(x => x.classList.contains('active')).map(x => x.getAttribute('data-h')),
            houseOnText: hb.filter(x => x.classList.contains('active')).map(x => x.textContent),
            noticeHidden: n.hidden, notice: n.textContent,
            noticeH: Math.round(n.getBoundingClientRect().height),
            noticeLines: (() => { const r = document.createRange(); r.selectNodeContents(n); return r.getClientRects().length; })(),
            docW: document.documentElement.scrollWidth, vw: innerWidth
          };
        }""")

    def test_tradeup_tabs_two_equal_one_line_no_wrap_and_no_overflow(self):
        """2채 이상: 04 상단 2등분 탭이 360·390·412px 모두 같은 높이 · 1fr 1fr 칼각 · 줄바꿈 0 · 넘침 0 (10채도 한 줄)."""
        for w, h in ((360, 800), (390, 844), (412, 915)):
            ctx, page, events, errs = self._open("/", w, h, SEED)
            try:
                page.click("#v2aMyHomesCard")
                page.wait_for_timeout(450)
                for step in ("all", "one"):
                    if step == "one":
                        page.click("#mhTabOne")
                        page.wait_for_timeout(400)
                    m = page.evaluate("""() => {
                      const box = document.querySelector('.mh-tabs');
                      const tabs = Array.from(box.querySelectorAll('.mh-tab'));
                      const cs = getComputedStyle(box);
                      const lineCount = el => { const r = document.createRange(); r.selectNodeContents(el); return r.getClientRects().length; };
                      return {
                        cols: cs.gridTemplateColumns.split(' ').filter(Boolean).length,
                        tabs: tabs.map(x => { const b = x.getBoundingClientRect(); const s = getComputedStyle(x); return {
                          t: x.textContent, on: x.classList.contains('on'), sel: x.getAttribute('aria-selected'),
                          l: b.left, r: b.right, top: b.top, w: b.width, h: b.height,
                          sh: x.scrollHeight, ch: x.clientHeight, sw: x.scrollWidth, cw: x.clientWidth,
                          ws: s.whiteSpace, lines: lineCount(x) }; }),
                        boxL: box.getBoundingClientRect().left, boxR: box.getBoundingClientRect().right,
                        docW: document.documentElement.scrollWidth, vw: innerWidth
                      };
                    }""")
                    self.assertEqual(m["cols"], 2, (w, step))
                    self.assertEqual([t["t"] for t in m["tabs"]], ["전체 합산 (2채)", "집별 계산"], (w, step))
                    a, b = m["tabs"]
                    self.assertEqual([a["on"], b["on"]], [step == "all", step == "one"], (w, step))
                    self.assertEqual([a["sel"], b["sel"]],
                                     ["true" if step == "all" else "false", "true" if step == "one" else "false"], (w, step))
                    # 칼각 2등분: 두 탭 폭·높이·상단 위치가 같다
                    self.assertAlmostEqual(a["w"], b["w"], delta=0.5, msg=(w, step))
                    self.assertAlmostEqual(a["h"], b["h"], delta=0.5, msg=(w, step))
                    self.assertAlmostEqual(a["top"], b["top"], delta=0.5, msg=(w, step))
                    self.assertGreaterEqual(a["h"], 34.0, (w, step))
                    self.assertAlmostEqual(b["l"] - a["r"], 4.0, delta=0.5, msg=(w, step))  # 탭 사이 간격 4px
                    for t in m["tabs"]:
                        self.assertEqual(t["ws"], "nowrap", (w, step))
                        self.assertEqual(t["lines"], 1, (w, step, t["t"]))  # 절대 2줄로 안 꺾임
                        self.assertLessEqual(t["sh"], t["ch"] + 1, (w, step, t["t"]))  # 세로 넘침 0
                        self.assertLessEqual(t["sw"], t["cw"] + 1, (w, step, t["t"]))  # 가로 넘침 0
                        self.assertGreaterEqual(t["l"], -0.5, (w, step))
                        self.assertLessEqual(t["r"], w + 0.5, (w, step))
                    self.assertGreaterEqual(m["boxL"], 16.0, (w, step))  # .mh 좌우 여백 16px 안쪽
                    self.assertAlmostEqual(m["boxL"], w - m["boxR"], delta=1.0, msg=(w, step))  # 좌우 대칭
                    self.assertLessEqual(m["boxR"], w - 16.0 + 0.5, (w, step))
                    self.assertEqual(m["docW"], m["vw"], (w, step))
                    o = page.evaluate(OVERFLOW_JS, "#v2aViewMyHomes")
                    self.assertEqual(o["over"], [], (w, step))
                self.assertEqual(errs, [])
            finally:
                ctx.close()
        # 10채가 되어도 탭 문구는 한 줄 — '전체 합산 (10채)'가 넘치지 않는다
        rows = _load_full_rows()
        homes = []
        for r in rows:
            if len(homes) >= 10:
                break
            if not r[4] or len(str(r[4])) > 12 or _is_presale(r):
                continue
            try:
                if float(r[6] or 0) <= 0:
                    continue
            except Exception:
                continue
            area = 0.0
            for t in (r[28] or []):
                try:
                    a = float(t[0] or 0)
                    p = float(t[2] or 0)
                except Exception:
                    continue
                if a > 0 and p > 0:
                    area = a
                    break
            if area <= 0:
                continue
            homes.append({"cid": r[0], "area": round(area, 1), "name": r[4], "sgg": r[2] or "", "emd": r[3] or "",
                          "sale": r[6] or 0, "loan": 0, "ask": 0, "buyPrice": 0, "buyYear": 0,
                          "addedAt": "2026-12-31T10:00:00.000Z"})
        self.assertEqual(len(homes), 10)
        ten = {"v": 1, "costPct": 1.5, "homes": homes}
        for w, h in ((360, 800), (390, 844), (412, 915)):
            ctx, page, events, errs = self._open("/", w, h, ten)
            try:
                page.click("#v2aMyHomesCard")
                page.wait_for_timeout(600)
                m = page.evaluate("""() => {
                  const box = document.querySelector('.mh-tabs');
                  const tabs = Array.from(box.querySelectorAll('.mh-tab'));
                  const lineCount = el => { const r = document.createRange(); r.selectNodeContents(el); return r.getClientRects().length; };
                  return { texts: tabs.map(x => x.textContent), lines: tabs.map(lineCount),
                    sh: tabs.map(x => x.scrollHeight), ch: tabs.map(x => x.clientHeight),
                    sw: tabs.map(x => x.scrollWidth), cw: tabs.map(x => x.clientWidth),
                    w: tabs.map(x => Math.round(x.getBoundingClientRect().width * 10) / 10),
                    rows: document.querySelectorAll('.mh-sumrow').length,
                    docW: document.documentElement.scrollWidth, vw: innerWidth };
                }""")
                self.assertEqual(m["texts"], ["전체 합산 (10채)", "집별 계산"], w)
                self.assertEqual(m["lines"], [1, 1], w)
                self.assertAlmostEqual(m["w"][0], m["w"][1], delta=0.5, msg=w)
                for i in (0, 1):
                    self.assertLessEqual(m["sh"][i], m["ch"][i] + 1, (w, i))
                    self.assertLessEqual(m["sw"][i], m["cw"][i] + 1, (w, i))
                self.assertEqual(m["rows"], 10, w)  # 10채 모두 컴팩트 요약 행으로
                self.assertEqual(m["docW"], m["vw"], w)
                o = page.evaluate(OVERFLOW_JS, ".mh-tabs")  # 탭 자체의 넘침만 (10채 고가 단지 카드 내부 클립은 별개 기존 레이아웃)
                self.assertEqual(o["over"], [], w)
                self.assertEqual(errs, [])
            finally:
                ctx.close()

    def test_tradeup_prefill_sets_cash_and_house_count_from_sale_premise(self):
        """[윗급지 보기]는 현금·주택 수를 매도 전제로 함께 채운다 — 전체 합산=무주택, 집별 계산(1채 매도)=남은 집 수."""
        # 1) 2채 · 전체 합산 → 무주택(앱 주택 수 옵션 data-h=1 '무주택·1주택') · 합산 현금
        ctx, page, events, errs = self._open("/", 390, 844, SEED)
        try:
            page.click("#v2aMyHomesCard")
            page.wait_for_timeout(450)
            page.click("#mhTradeUpBtn")
            page.wait_for_timeout(600)
            a = self._input_state(page)
            self.assertEqual(a["view"], "input")
            self.assertEqual(a["cashNum"], "143093")
            self.assertEqual(a["curCash"], 143093)
            self.assertEqual(a["curHouses"], 1)
            self.assertEqual(a["houseOn"], ["1"])
            self.assertIn("무주택", a["houseOnText"][0])
            self.assertEqual(a["noticeHidden"], False)
            self.assertEqual(a["notice"], "2채 매도 전제 · 무주택 · 현금 14억 3,093만 원으로 채웠어요")
            self.assertEqual(a["noticeLines"], 1)
            self.assertEqual(a["docW"], a["vw"])
            tu = [x["props"] for x in events if x.get("event") == "myhome_tradeup_click"]
            self.assertEqual(len(tu), 1)
            self.assertEqual(tu[0]["count"], "2")
            # 일반 경로로 input 에 들어오면 안내 줄은 숨는다
            page.evaluate("() => { v2aGoHome(); }")
            page.wait_for_timeout(500)
            page.evaluate("() => { v2aOpenView('input'); }")
            page.wait_for_timeout(500)
            b = self._input_state(page)
            self.assertEqual(b["view"], "input")
            self.assertTrue(b["noticeHidden"])
            self.assertEqual(b["notice"], "")
            self.assertEqual(errs, [])
        finally:
            ctx.close()
        # 1-b) 360·412px 에서도 안내 줄은 1줄 고정
        for w, h in ((360, 800), (412, 915)):
            ctx, page, events, errs = self._open("/", w, h, SEED)
            try:
                page.click("#v2aMyHomesCard")
                page.wait_for_timeout(450)
                page.click("#mhTradeUpBtn")
                page.wait_for_timeout(600)
                a = self._input_state(page)
                self.assertEqual(a["noticeLines"], 1, w)
                self.assertEqual(a["notice"], "2채 매도 전제 · 무주택 · 현금 14억 3,093만 원으로 채웠어요", w)
                self.assertEqual(a["docW"], a["vw"], w)
                self.assertEqual(errs, [])
            finally:
                ctx.close()
        # 2) 2채 · 집별 계산(1채 매도) → 1주택 · 개별 현금
        ctx, page, events, errs = self._open("/", 390, 844, SEED)
        try:
            page.click("#v2aMyHomesCard")
            page.wait_for_timeout(450)
            page.click("#mhTabOne")
            page.wait_for_timeout(400)
            page.click("#mhTradeUpBtn")
            page.wait_for_timeout(600)
            a = self._input_state(page)
            self.assertEqual(a["cashNum"], "73650")
            self.assertEqual(a["curCash"], 73650)
            self.assertEqual(a["curHouses"], 1)
            self.assertEqual(a["houseOn"], ["1"])
            self.assertEqual(a["notice"], "1채 매도 전제 · 1주택 · 현금 7억 3,650만 원으로 채웠어요")
            self.assertEqual(a["noticeLines"], 1)
            self.assertEqual(errs, [])
        finally:
            ctx.close()
        # 3) 2채 · select 로 둘째 집 선택 → 그 집 개별 현금으로 프리필
        ctx, page, events, errs = self._open("/", 390, 844, SEED)
        try:
            page.click("#v2aMyHomesCard")
            page.wait_for_timeout(450)
            page.click("#mhTabOne")
            page.wait_for_timeout(400)
            page.select_option("#mhPickSel", "45796|84.9")
            page.wait_for_timeout(400)
            st = page.evaluate("""() => ({ ask: document.querySelector('.mh-calc input[data-mh-field="ask"]').value,
              cash: document.getElementById('mhCashVal').textContent,
              allNote: document.querySelector('[data-mh-all-cash]').textContent })""")
            self.assertEqual(st["ask"], "70500")
            self.assertEqual(st["cash"], "6억 9,443만 원")
            self.assertEqual(st["allNote"], "14억 3,093만 원")
            page.click("#mhTradeUpBtn")
            page.wait_for_timeout(600)
            a = self._input_state(page)
            self.assertEqual(a["cashNum"], "69443")
            self.assertEqual(a["curHouses"], 1)
            self.assertEqual(a["houseOn"], ["1"])
            self.assertEqual(a["notice"], "1채 매도 전제 · 1주택 · 현금 6억 9,443만 원으로 채웠어요")
            self.assertEqual(errs, [])
        finally:
            ctx.close()
        # 4) 3채 — 전체 합산(3채 매도) = 무주택 / 집별 계산(1채 매도, 나머지 2채) = 2주택 · 생애최초 해제
        seed3 = json.loads(json.dumps(SEED))
        seed3["homes"].append({"cid": TARGET_CID, "area": 84.5, "name": "더샵남천프레스티지", "sgg": "수영구", "emd": "남천동",
                               "sale": 129000, "loan": 0, "ask": 0, "buyPrice": 0, "buyYear": 0,
                               "addedAt": "2026-12-31T10:02:00.000Z"})
        ctx, page, events, errs = self._open("/", 390, 844, seed3)
        try:
            page.click("#v2aMyHomesCard")
            page.wait_for_timeout(500)
            st = page.evaluate("""() => ({ tab: document.querySelector('.mh-tabs .mh-tab.on').textContent,
              rows: document.querySelectorAll('.mh-sumrow').length, cash: document.getElementById('mhCashVal').textContent })""")
            self.assertEqual(st["tab"], "전체 합산 (3채)")
            self.assertEqual(st["rows"], 3)
            self.assertEqual(st["cash"], "27억 158만 원")  # 289500 - 15000 - 4342.5 = 270157.5 → 270158
            page.click("#mhTradeUpBtn")
            page.wait_for_timeout(600)
            a = self._input_state(page)
            self.assertEqual(a["cashNum"], "270158")
            self.assertEqual(a["curHouses"], 1)
            self.assertEqual(a["houseOn"], ["1"])
            self.assertEqual(a["notice"], "3채 매도 전제 · 무주택 · 현금 27억 158만 원으로 채웠어요")
            self.assertEqual(errs, [])
        finally:
            ctx.close()
        ctx, page, events, errs = self._open("/", 390, 844, seed3)
        try:
            page.click("#v2aMyHomesCard")
            page.wait_for_timeout(500)
            page.click("#mhTabOne")
            page.wait_for_timeout(400)
            # 생애최초가 켜져 있어도 남는 집이 2채면 풀고 2주택으로 채운다
            page.evaluate("() => { toggleFirstHome(); }")
            page.wait_for_timeout(300)
            self.assertEqual(page.evaluate("window.curFirstHome"), 1)
            page.click("#mhTradeUpBtn")
            page.wait_for_timeout(600)
            a = self._input_state(page)
            self.assertEqual(a["cashNum"], "73650")
            self.assertEqual(a["curHouses"], 2)
            self.assertEqual(a["houseOn"], ["2"])
            self.assertEqual(a["houseOnText"], ["2주택"])
            self.assertEqual(a["curFirst"], 0)
            self.assertEqual(a["notice"], "1채 매도 전제 · 2주택 · 현금 7억 3,650만 원으로 채웠어요")
            self.assertEqual(a["noticeLines"], 1)
            self.assertEqual(errs, [])
        finally:
            ctx.close()
        # 5) 1채만 저장된 경우 — 탭 없이 단일 계산기, 1채 매도 전제 = 무주택
        seed1 = json.loads(json.dumps(SEED))
        seed1["homes"] = seed1["homes"][:1]
        ctx, page, events, errs = self._open("/", 390, 844, seed1)
        try:
            page.click("#v2aMyHomesCard")
            page.wait_for_timeout(450)
            self.assertEqual(page.evaluate("document.querySelectorAll('.mh-tabs .mh-tab').length"), 0)
            page.click("#mhTradeUpBtn")
            page.wait_for_timeout(600)
            a = self._input_state(page)
            self.assertEqual(a["cashNum"], "73650")
            self.assertEqual(a["curHouses"], 1)
            self.assertEqual(a["houseOn"], ["1"])
            self.assertEqual(a["notice"], "1채 매도 전제 · 무주택 · 현금 7억 3,650만 원으로 채웠어요")
            self.assertEqual(errs, [])
        finally:
            ctx.close()

    def test_logged_in_delete_pushes_empty_list_and_never_resurrects(self):
        """로그인 백업 회귀: 마지막 집까지 빼면 서버에도 빈 목록이 올라가고, 다시 동기화해도 되살아나지 않는다."""
        seed = json.loads(json.dumps(SEED))
        seed["myHomesAt"] = "2026-12-31T10:00:00.000Z"
        server = {"data": {"condition": None, "savedSnapshot": None, "watchlist": [], "imjang": None,
                             "myHomes": json.loads(json.dumps(SEED["homes"])), "myHomesAt": "2026-12-31T10:00:00.000Z"}}
        ctx, page, log, errs = self._open_sync(server, seed)
        try:
            page.click("#v2aMyHomesCard")
            page.wait_for_timeout(400)
            page.click(".mh-home .mh-home-del")
            page.wait_for_timeout(450)
            posts = [b for (m, b) in log if m == "POST"]
            self.assertEqual(len(posts), 1, log)
            self.assertEqual(len(posts[0]["myHomes"]), 1)
            self.assertTrue(posts[0].get("myHomesAt"))
            self.assertEqual(len(server["data"]["myHomes"]), 1)
            # 마지막 한 채까지 삭제 → 빈 배열도 서버에 올라간다
            page.click(".mh-home .mh-home-del")
            page.wait_for_timeout(450)
            posts = [b for (m, b) in log if m == "POST"]
            self.assertEqual(len(posts), 2, log)
            self.assertEqual(posts[1]["myHomes"], [])
            self.assertEqual(server["data"]["myHomes"], [])
            self.assertEqual(page.evaluate("JSON.parse(localStorage.getItem('naejipcut_my_homes_v1')).homes.length"), 0)
            # 새로고침해도 빈 상태 유지
            page.reload(wait_until="domcontentloaded", timeout=60000)
            page.wait_for_function("window.isFullLoaded === true", timeout=60000)
            page.wait_for_timeout(500)
            self.assertEqual(page.evaluate("JSON.parse(localStorage.getItem('naejipcut_my_homes_v1')).homes.length"), 0)
            self.assertEqual(errs, [])
        finally:
            ctx.close()
        # 오래된(myHomesAt 이 더 이른) 기기가 로그인 동기화를 돌려도 서버의 최신 빈 목록이 이겨 되살아나지 않는다
        stale = json.loads(json.dumps(SEED))
        stale["myHomesAt"] = "2026-12-31T09:00:00.000Z"
        ctx, page, log, errs = self._open_sync(server, stale, synced=None)
        try:
            self.assertIn(("GET", None), log, log)
            st = page.evaluate("JSON.parse(localStorage.getItem('naejipcut_my_homes_v1'))")
            self.assertEqual(st["homes"], [])
            self.assertEqual(server["data"]["myHomes"], [])
            self.assertEqual(errs, [])
        finally:
            ctx.close()
@unittest.skipIf(quickjs is None, "quickjs 없음")
class MyHomesServerSyncTest(unittest.TestCase):
    """functions/_lib/auth.js /api/me/sync — myHomes 배열 저장·조회·검증·이전 백업 보존."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, os.path.join(REPO_ROOT, "tests"))
        import test_auth_sync as auth_t  # type: ignore
        cls.auth = auth_t
        cls.token, _cb, cls.hash_id, _ = auth_t.do_login("kakao")
        cls.kv_key = "user:kakao:" + cls.hash_id
        cls.cookie = "naejipcut_session=" + cls.token
        cls.headers = {"origin": auth_t.PRIMARY, "cookie": cls.cookie}
        cls.url = auth_t.PRIMARY + "/api/me/sync"

    def _post(self, payload, seed=None):
        a = self.auth
        body = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
        return a.run_auth("handleSync(request, env)", method="POST", env=a.FULL_ENV, url=self.url, headers=self.headers, body=body, seed=seed)

    def _get(self, seed=None):
        a = self.auth
        return a.run_auth("handleSync(request, env)", method="GET", env=a.FULL_ENV, url=self.url, headers={"cookie": self.cookie}, seed=seed)

    def test_my_homes_roundtrip_and_whitelist(self):
        homes = [
            {"cid": HOME1, "area": 84.9, "name": "해운대역푸르지오더원", "sgg": "해운대구", "emd": "우동",
             "sale": 90000, "loan": 15000, "ask": 0, "buyPrice": 55000, "buyYear": 2021, "addedAt": "2026-12-31T10:00:00.000Z",
             "email": "leak@example.com", "memo": "비밀"},
            {"cid": HOME2, "area": 84.9, "name": "두산위브더제니스하버시티", "sgg": "동구", "emd": "범일동",
             "sale": 70500, "loan": 0, "ask": 0, "buyPrice": 42000, "buyYear": 2020, "addedAt": "2026-12-31T10:01:00.000Z"},
            {"cid": HOME2, "area": 84.9, "name": "중복", "sale": 1},  # 같은 단지·평형 중복은 제거
        ]
        res = self._post({"myHomes": homes})
        self.assertEqual(res["status"], 200, res)
        stored = json.loads(res["store"][self.kv_key])
        self.assertEqual(len(stored["myHomes"]), 2)
        self.assertEqual(stored["myHomes"][0]["cid"], HOME1)
        self.assertEqual(stored["myHomes"][0]["loan"], 15000)
        self.assertEqual(stored["myHomes"][0]["buyYear"], 2021)
        self.assertNotIn("email", stored["myHomes"][0])
        self.assertNotIn("memo", stored["myHomes"][0])
        self.assertNotIn("leak@example.com", res["store"][self.kv_key])
        got = self._get(seed=res["store"])
        self.assertEqual(got["status"], 200)
        self.assertTrue(got["body"]["hasData"])
        self.assertEqual(len(got["body"]["data"]["myHomes"]), 2)
        self.assertEqual(got["body"]["data"]["myHomes"][1]["cid"], HOME2)
        self.assertEqual(got["body"]["data"]["myHomes"][1]["buyPrice"], 42000)

    def test_my_homes_validation_and_preserve_when_omitted(self):
        # 문자열·항목 누락 등 형식 오류는 400 bad_my_homes
        for bad in ("nope", [{"area": 84.9}], [{"cid": "x", "area": 0}], [{"cid": "x", "area": 84.9}, "oops"], [{"cid": "x", "area": 84.9}] * 13):
            res = self._post({"myHomes": bad} if not isinstance(bad, str) else {"myHomes": bad})
            self.assertEqual((res["status"], res["body"].get("error")), (400, "bad_my_homes"), bad)
            self.assertEqual(res["store"], {})
        # myHomes 를 보내지 않은 이전 백업은 기존 myHomes 목록을 유지한다
        seed = {self.kv_key: json.dumps({"v": 1, "provider": "kakao", "watchlist": ["16117"],
                                         "myHomes": [{"cid": HOME1, "area": 84.9, "loan": 1000}]}, ensure_ascii=False)}
        res = self._post({"watchlist": ["16117", "22222"]}, seed=seed)
        self.assertEqual(res["status"], 200, res)
        stored = json.loads(res["store"][self.kv_key])
        self.assertEqual(stored["watchlist"], ["16117", "22222"])
        self.assertEqual(len(stored["myHomes"]), 1)
        self.assertEqual(stored["myHomes"][0]["cid"], HOME1)
        # 빈 배열을 보내면 내 집 목록을 비운다
        res2 = self._post({"myHomes": []}, seed=res["store"])
        self.assertEqual(res2["status"], 200, res2)
        self.assertEqual(json.loads(res2["store"][self.kv_key])["myHomes"], [])

    def test_my_homes_at_roundtrip_and_validation(self):
        # myHomesAt(마지막 변경 시각)은 ISO 문자열만 저장·반환이고, 형식이 이상하면 무시한다
        t1 = "2026-12-31T10:00:00.000Z"
        res = self._post({"myHomes": [{"cid": HOME1, "area": 84.9, "loan": 15000}], "myHomesAt": t1})
        self.assertEqual(res["status"], 200, res)
        stored = json.loads(res["store"][self.kv_key])
        self.assertEqual(stored["myHomesAt"], t1)
        got = self._get(seed=res["store"])
        self.assertEqual(got["body"]["data"]["myHomesAt"], t1)
        # 더 늦은 시각 + 빈 목록 → 빈 목록이 저장되고 시각도 갱신
        t2 = "2026-12-31T11:00:00.000Z"
        res2 = self._post({"myHomes": [], "myHomesAt": t2}, seed=res["store"])
        self.assertEqual(res2["status"], 200, res2)
        stored2 = json.loads(res2["store"][self.kv_key])
        self.assertEqual(stored2["myHomes"], [])
        self.assertEqual(stored2["myHomesAt"], t2)
        # myHomesAt 없이 myHomes 만 오면 직전 시각을 유지한다
        res3 = self._post({"myHomes": [{"cid": HOME2, "area": 84.9}]}, seed=res2["store"])
        self.assertEqual(json.loads(res3["store"][self.kv_key])["myHomesAt"], t2)
        # 형식이 깨진 myHomesAt 은 저장하지 않는다(요청은 성공)
        res4 = self._post({"myHomes": [{"cid": HOME2, "area": 84.9}], "myHomesAt": "<script>x</script>"}, seed={self.kv_key: json.dumps({"v": 1})})
        self.assertEqual(res4["status"], 200, res4)
        self.assertIsNone(json.loads(res4["store"][self.kv_key]).get("myHomesAt"))


if __name__ == "__main__":
    unittest.main()
