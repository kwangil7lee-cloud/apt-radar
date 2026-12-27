"""내집컷 심리 넛지(앵커링 대비 · 디폴트 효과 · 보유 효과 1줄) 검증 테스트.

실행: python3 -m unittest discover -s tests -v  (저장소 루트에서)

- 빌드 계산: v2a_anchor_for 가 같은 SSOT 공식(calc_real_cash_info_man · _calc_pmt_man)만으로
  '은행 최대 한도'와 '월급이 편한 안전 컷'(월 원리금 ≤ 세후 월급의 25%)을 계산하는지
  (경계값: 한도 +1만 원이면 현금 초과 · 안전 컷 +1만 원이면 부담률 26% 이상), GAP·소득 0·현금 0 처리
- 정적 마크업: 첫 방문 히어로 예시 카드의 앵커 블록(실제 계산값) · 재방문 #v2aAnchor · '저장됨' 알약
  입력 화면 1줄 마이크로 카피 + 미리 채워진 디폴트(현금 2억 · 연봉 6천 · 전국) · 저장 CTA 위 보유 효과 1줄
- 런타임(quickjs): v2aAnchorFor 가 Python 계산과 숫자까지 같고, v2aRenderHome·v2aRenderSurvive 가
  #v2aAnchor · 요약 카드에 실제 계산값을 채우고 GAP·소득 없음에서 안전하게 숨기는지
"""
import json
import os
import re
import sys
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
if TESTS_DIR not in sys.path:
    sys.path.insert(0, TESTS_DIR)

import build_site as bs  # noqa: E402

try:
    import quickjs  # type: ignore
except Exception:  # pragma: no cover
    quickjs = None

try:
    import esprima  # type: ignore
except Exception:  # pragma: no cover
    esprima = None

DIST = os.path.join(REPO_ROOT, "dist")
LOAN_START = "// ── 주택 보유·구입 조건별 LTV·한도 정책"
LOAN_END = "function syncFirstHomeBtn()"
PMT_START = "function calcPMTMan(loanMan, annualRatePct, years) {"
PMT_END = "function estimateNetMonthlyMan"
V2A_JS_START = "/* ── V2A 홈(첫 화면 A안)"
BOOT_START = 'var initQ = new URLSearchParams(location.search).get("q");'


def _extract(app, start, end):
    s = app.index(start)
    e = app.index(end, s)
    return app[s:e]


def _v2a_block(html):
    i = html.index("<!-- ── V2A 홈")
    j = html.index('<!-- 상단 딥 네이비 리서치 콘솔 -->')
    return html[i:j]


def _v2a_sub(html):
    i = html.index("<!-- ── V2A 전용 서브 화면")
    j = html.index("<!-- ── 선택형 로그인 바텀시트")
    return html[i:j]


# 같은 조건을 두 언어로 계산해 비교할 때 쓰는 표본
SAMPLE_CONDS = [
    {"mode": "LIVE", "cash": 20000, "inc": 7700, "houses": 1, "first": 0, "net": 0},   # 첫 방문 예시
    {"mode": "LIVE", "cash": 20000, "inc": 6000, "houses": 1, "first": 0, "net": 0},   # 입력 디폴트
    {"mode": "LIVE", "cash": 30000, "inc": 10000, "houses": 1, "first": 0, "net": 0},  # 기존 저장 조건 예
    {"mode": "LIVE", "cash": 10000, "inc": 5000, "houses": 1, "first": 1, "net": 0},   # 생애최초
    {"mode": "LIVE", "cash": 20000, "inc": 6000, "houses": 2, "first": 0, "net": 0},   # 2주택 60%
    {"mode": "LIVE", "cash": 50000, "inc": 10000, "houses": 1, "first": 0, "net": 650},  # 월 실수령 직접 입력
    {"mode": "LIVE", "cash": 20000, "inc": 0, "houses": 1, "first": 0, "net": 0},      # 소득 없음
    {"mode": "GAP", "cash": 20000, "inc": 6000, "houses": 1, "first": 0, "net": 0},    # 갭투자 → None
    {"mode": "LIVE", "cash": 0, "inc": 6000, "houses": 1, "first": 0, "net": 0},       # 현금 0 → None
]


class NudgeBuildTimeTest(unittest.TestCase):
    def _row(self, sale, hh=800, area=84.0, toheo=0, group="BUSAN", sgg="해운대구", emd="우동", nm="테스트단지"):
        r = [0] * 29
        r[1] = group
        r[2] = sgg
        r[3] = emd
        r[4] = nm
        r[5] = hh
        r[6] = sale
        r[25] = area
        r[26] = toheo
        return r

    def test_anchor_uses_ssot_formula_and_boundaries(self):
        for cond in SAMPLE_CONDS[:6]:
            a = bs.v2a_anchor_for(cond)
            self.assertTrue(a and a["ok"], cond)
            bank, safe = a["bank_max"], a["safe_max"]
            cash = cond["cash"]
            inc = cond["inc"]
            houses = cond["houses"]
            first = cond["first"]

            def info(p):
                return bs.calc_real_cash_info_man(p, bs.V2A_ANCHOR_AREA, False, bs.V2A_ANCHOR_GROUP,
                                                  houses=houses, first_home=first, income_man=inc, mode="LIVE")

            # 은행 최대 한도 = 필요 현금(대출·취득세·중개보수 반영)이 보유 현금 이하인 최대 매매가
            self.assertLessEqual(info(bank)["real_cash"], cash)
            self.assertGreater(info(bank + 1)["real_cash"], cash)
            # 안전 컷 ≤ 은행 최대 한도
            self.assertLessEqual(safe, bank)
            self.assertTrue(a["has_safe"])
            if cond.get("net"):
                self.assertEqual(a["net_man"], cond["net"])
            else:
                self.assertEqual(a["net_man"], bs.v2a_net_monthly_man(inc))
            # 안전 컷 = 월 원리금이 세후 월급의 25%(안정 경계) 이하인 최대 매매가
            pct_at = int(round(bs._calc_pmt_man(info(safe)["loan"], 4.0, 30) / float(a["net_man"]) * 100))
            pct_over = int(round(bs._calc_pmt_man(info(safe + 1)["loan"], 4.0, 30) / float(a["net_man"]) * 100))
            self.assertLessEqual(pct_at, 25)
            self.assertGreater(pct_over, 25)
            self.assertEqual(a["safe_pct"], pct_at)
            self.assertEqual(a["ratio_pct"], int(round(safe / float(bank) * 100)))

    def test_anchor_example_numbers(self):
        # 첫 방문 예시(현금 2억 · 연소득 7,700만): 은행 최대 한도 6.3억 → 월급이 편한 안전 컷 4억
        a = bs.v2a_anchor_for({"mode": "LIVE", "cash": bs.V2A_EXAMPLE_CASH, "inc": bs.V2A_EXAMPLE_INC})
        self.assertEqual(a["bank_max"], 62976)
        self.assertEqual(a["safe_max"], 39648)
        self.assertEqual(bs.v2a_eok_short(a["bank_max"]), "6.3억")
        self.assertEqual(bs.v2a_eok_short(a["safe_max"]), "4억")
        self.assertEqual(a["ratio_pct"], 63)
        # 입력 디폴트(현금 2억 · 연봉 6천): 5.5억 → 3.2억
        b = bs.v2a_anchor_for({"mode": "LIVE", "cash": 20000, "inc": 6000})
        self.assertEqual(bs.v2a_eok_short(b["bank_max"]), "5.5억")
        self.assertEqual(bs.v2a_eok_short(b["safe_max"]), "3.2억")
        # 기존 대표 조건(현금 3억 · 연봉 1억): 8.7억 → 5억
        c = bs.v2a_anchor_for({"mode": "LIVE", "cash": 30000, "inc": 10000})
        self.assertEqual(bs.v2a_eok_short(c["bank_max"]), "8.7억")
        self.assertEqual(bs.v2a_eok_short(c["safe_max"]), "5억")

    def test_anchor_edge_cases(self):
        # GAP(전세 낀 갭투자)·현금 0 은 앵커 없음 → 홈에서 숨김
        self.assertIsNone(bs.v2a_anchor_for({"mode": "GAP", "cash": 20000, "inc": 6000}))
        self.assertIsNone(bs.v2a_anchor_for({"mode": "LIVE", "cash": 0, "inc": 6000}))
        # 소득 0(제한없음): 은행 최대 한도만 계산하고 안전 컷은 '연봉을 넣으면' 안내
        n = bs.v2a_anchor_for({"mode": "LIVE", "cash": 20000, "inc": 0})
        self.assertTrue(n["ok"])
        self.assertGreater(n["bank_max"], 0)
        self.assertFalse(n["has_safe"])
        self.assertEqual(n["safe_max"], 0)
        self.assertIn("연봉을 넣으면 월급이 편한 안전 컷까지 계산해요", bs.v2a_anchor_html(n))
        self.assertEqual(bs.v2a_anchor_html(None), "")

    def test_example_teaser_carries_anchor(self):
        t = bs.v2a_example_teaser([self._row(60000, nm="적격최고")])
        self.assertTrue(t["ok"])
        self.assertEqual(t["anchor"]["bank_max"], 62976)
        html = bs.build_v2a_home_html(12345, t)
        self.assertIn('class="v2a-anchor" role="group" aria-label="은행 최대 한도 6.3억 대비 월급이 편한 안전 컷 4억"', html)
        self.assertIn('<div class="v2a-arow"><span class="v2a-ak">은행 최대 한도</span><b class="v2a-av v2a-av-bank">6.3억</b></div>', html)
        self.assertIn('<div class="v2a-arow v2a-arow-safe"><span class="v2a-ak">월급이 편한 안전 컷</span><b class="v2a-av v2a-av-safe">4억</b></div>', html)
        self.assertIn('<div class="v2a-abar" aria-hidden="true"><i style="width:63%"></i></div>', html)
        self.assertIn("더 비싼 집도 대출은 나옵니다 — 월급 25% 안에서 버티는 컷", html)

    def test_legacy_teaser_without_anchor_still_builds(self):
        t = {"verdict_key": "warn", "verdict_txt": "주의", "sale_short": "6억", "net_man": 520, "pmt": 201,
             "mgmt": 60, "remain": 259, "pct": 39, "note": "각주"}
        html = bs.build_v2a_home_html(10, t)
        self.assertNotIn('class="v2a-anchor" role="group"', html)


class NudgeStaticMarkupTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.index = f.read()
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            cls.app = f.read()
        with open(os.path.join(REPO_ROOT, "build_site.py"), encoding="utf-8-sig") as f:
            cls.source = f.read()
        cls.sec = _v2a_block(cls.index)
        cls.sub = _v2a_sub(cls.index)

    def test_app_js_matches_dist_and_syntax(self):
        self.assertEqual(self.app, bs.APP_JS_CODE)
        if esprima is not None:
            esprima.parseScript(self.app)

    def test_first_visit_hero_has_anchoring_contrast(self):
        sec = self.sec
        first = sec[sec.index("v2a-hero-first"):sec.index("v2a-hero-return")]
        self.assertIn("은행 최대 한도", first)
        self.assertIn("월급이 편한 안전 컷", first)
        self.assertIn("더 비싼 집도 대출은 나옵니다 — 월급 25% 안에서 버티는 컷", first)
        # 앵커 블록은 원장(월급−원리금−관리비) 다음, 각주(note) 앞에 온다
        i_ledger = first.index('<div class="v2a-ledger">')
        i_anchor = first.index('<div class="v2a-anchor" role="group"')
        i_note = first.index('<div class="v2a-pnote">')
        self.assertLess(i_ledger, i_anchor)
        self.assertLess(i_anchor, i_note)
        # 100% 실제 계산값 — 예시 조건의 SSOT 계산과 같다(하드코딩 금지: 템플릿은 t["anchor"]를 쓴다)
        a = bs.v2a_anchor_for({"mode": "LIVE", "cash": bs.V2A_EXAMPLE_CASH, "inc": bs.V2A_EXAMPLE_INC})
        self.assertIn('<b class="v2a-av v2a-av-bank">' + bs.v2a_eok_short(a["bank_max"]) + "</b>", first)
        self.assertIn('<b class="v2a-av v2a-av-safe">' + bs.v2a_eok_short(a["safe_max"]) + "</b>", first)
        fn = self.source[self.source.index("def build_v2a_home_html("):self.source.index("V2A_CSS = r'''")]
        self.assertIn('anchor_html = v2a_anchor_html(t.get("anchor"))', fn)
        # 단정·과장·긴박감 문구 금지
        for banned in ["마감 직전", "마감 3분", "벼락거지", "지금 접속", "실시간 접속자", "지금이 기회"]:
            self.assertNotIn(banned, self.index)

    def test_returning_hero_has_anchor_slot_and_saved_tag(self):
        sec = self.sec
        ret = sec[sec.index("v2a-hero-return"):]
        self.assertIn('<span class="v2a-saved-tag" aria-label="내 조건 저장됨 · 매일 08:30 실거래 변동 반영">저장됨</span>', ret)
        self.assertIn('<div class="v2a-anchor" id="v2aAnchor" role="group" aria-label="은행 최대 한도 대비 월급이 편한 안전 컷" hidden></div>', ret)
        # 원장 다음, 가능 단지(delta) 앞
        self.assertLess(ret.index('id="v2aLedger"'), ret.index('id="v2aAnchor"'))
        self.assertLess(ret.index('id="v2aAnchor"'), ret.index('class="v2a-delta"'))
        self.assertIn(".v2a-anchor[hidden] { display: none !important; }", self.index)
        self.assertIn(".v2a-saved-tag {", self.index)

    def test_input_view_defaults_and_micro_copy(self):
        sub = self.sub
        self.assertIn("<p>가장 흔한 조건으로 미리 채워 뒀어요. 내 숫자 하나만 바꿔도 바로 판정돼요.</p>", sub)
        self.assertNotIn("값을 고르고 저장하면 바뀐 조건으로 바로 다시 계산해요.", sub)
        # 보유 효과 1줄: 저장 CTA 바로 위
        self.assertIn('<div class="v2a-inkeep">저장해 두면 <b>내 조건 저장됨</b> · 매일 08:30 실거래 변동 반영</div>', sub)
        self.assertLess(sub.index('class="v2a-inkeep"'), sub.index('id="v2aInputCta"'))
        self.assertIn(".v2a-inkeep {", self.index)

    def test_default_input_values_are_prefilled(self):
        idx = self.index
        # 현금 2억 미리 선택 · 연봉 6천 미리 선택 · 지역 전국 · 무주택 · 최대 가능
        self.assertIn('<button class="bud-btn active" data-v="20000" onclick="setPresetCash(20000)">2억 이하</button>', idx)
        self.assertNotIn('class="bud-btn active" data-v="30000"', idx)
        self.assertIn('<button class="bud-btn inc-btn active" data-inc="6000" onclick="setIncome(6000)">6천만</button>', idx)
        self.assertNotIn('class="bud-btn inc-btn active" data-inc="10000"', idx)
        self.assertIn('<button class="reg-btn active" data-r="ALL" aria-pressed="true" onclick="toggleRegion(\'ALL\')">전국</button>', idx)
        self.assertIn('<button class="bud-btn house-btn active" data-h="1" onclick="setHouses(1)">무주택·1주택</button>', idx)
        self.assertEqual(idx.count('class="bud-btn inc-btn'), 6)
        for inc in (5000, 6000, 7000, 10000, 15000, 0):
            self.assertIn('data-inc="%d"' % inc, idx)
        self.assertIn('id="cashNum" value="20000" min="0" max="300000" step="1000"', idx)
        self.assertIn('id="cashRange" min="0" max="300000" step="1000" value="20000"', idx)
        self.assertIn('<span class="cc-human" id="customCashLabel">2억 원</span>', idx)
        self.assertIn("<b>기본 조건(현금 2억 · 연봉 6천)</b>", idx)
        # JS 기본값 · URL·저장값 없을 때의 폴백도 같은 디폴트
        self.assertEqual(self.app, bs.APP_JS_CODE)
        for needle in ["var curCash = 20000;", "var curIncome = 6000;",
                       '? String(saved.cash) : "20000";', "? 20000 : pCash;", '? String(saved.inc) : "6000";']:
            self.assertTrue(needle in self.app, needle)

    def test_anchor_css_and_js_contract(self):
        html = self.index
        for needle in [
            ".v2a-anchor { margin-top: 7px; padding-top: 6px; border-top: 1px solid rgba(255, 255, 255, .09); }",
            ".v2a-arow { display: flex; align-items: baseline; justify-content: space-between; gap: 8px; }",
            ".v2a-av-bank { font-size: 14px; color: #B4C2D6; }",
            ".v2a-av-safe { font-size: 18px; color: #EAFBF2; }",
            ".v2a-abar { position: relative; margin-top: 4px; height: 5px; border-radius: 999px; background: rgba(255, 255, 255, .13); overflow: hidden; }",
        ]:
            self.assertTrue(needle in html, needle)
        for needle in [
            "var V2A_ANCHOR_MAX = 600000;",
            "function v2aShortEok(man)",
            "function v2aAnchorFor(cond, netMan)",
            "function v2aAnchorInner(a)",
            "function v2aAnchorAria(a)",
            "var loan = calcDynamicLoan(price, false, houses, cond.inc, first, V2A_ANCHOR_GROUP);",
            "var tax = calcAcqTaxDetail(price, V2A_ANCHOR_AREA, houses, false).total;",
            "var fee = calcBrokerageFeeDetail(price).total;",
            "var pmt = Math.round(calcPMTMan(evalPrice(p).loan, 4.0, 30));",
            'var ancEl = document.getElementById("v2aAnchor");',
            'out.push(\'<div class="v2a-anchor v2a-anchor-sv" role="group" aria-label="\' + v2aEsc(v2aAnchorAria(svAnc))',
        ]:
            self.assertTrue(needle in self.app, needle)


RUNTIME_HEAD = r'''
var __out = {};
var __tracked = [];
function setTimeout(fn, ms) { return 0; }
function __El(id) { this.id = id; this.style = {}; this.attrs = {}; this.textContent = ""; this.innerHTML = ""; this.hidden = false; }
__El.prototype.setAttribute = function (k, v) { this.attrs[k] = String(v); };
__El.prototype.getAttribute = function (k) { return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; };
var __bodyCls = {};
var __ids = {};
function __mk(id) { if (!__ids[id]) __ids[id] = new __El(id); return __ids[id]; }
var __rowNodes = [__mk("rowsNode")];
var document = {
  body: { classList: {
    add: function (c) { __bodyCls[c] = true; },
    remove: function (c) { __bodyCls[c] = false; },
    toggle: function (c, on) { if (on === undefined) on = !__bodyCls[c]; __bodyCls[c] = !!on; },
    contains: function (c) { return !!__bodyCls[c]; }
  } },
  getElementById: function (id) { return __mk(id); },
  querySelectorAll: function (sel) { if (sel === "[data-v2a-rows]") return __rowNodes; return []; }
};
var window = { DATA_DATE: "2026.12.27", radarTrack: function (ev) { __tracked.push(ev); }, scrollTo: function () {} };
var ROWS = [];
var isFullLoaded = false, isLiteLoaded = true;
var hasFilterQuery = false, needsOwnConditionLanding = false, initQ = null;
var __saved = null;
var __log = [];
function sanitizeCond(c) {
  c = c || {};
  return { mode: c.mode === "GAP" ? "GAP" : "LIVE", reg: c.reg || "ALL", cash: Number(c.cash) || 0, houses: c.houses || 1,
           first: c.first ? 1 : 0, inc: Number(c.inc) || 0, goal: c.goal || "MAX", hh300: c.hh300 !== 0, net: Number(c.net) || 0 };
}
function condKey(c) { return [c.mode, c.reg, c.cash, c.houses, c.first, c.inc, c.goal, c.net].join("|"); }
function withCond(cond, fn) {
  var a = curMode, b = curIncome, c = curHouses, d = curFirstHome;
  curMode = cond.mode; curIncome = cond.inc; curHouses = cond.first ? 1 : cond.houses; curFirstHome = cond.first ? 1 : 0;
  try { return fn(); } finally { curMode = a; curIncome = b; curHouses = c; curFirstHome = d; }
}
var curMode = "LIVE", curIncome = 0, curHouses = 1, curFirstHome = 0, curCash = 20000;
function passCoreFilters(d, cond) { return !!(d && d.ok); }
function calcRealBurden(d, mode) { return d.req; }
function calcStressInfo(d) { return { hasLoan: true, m4: d.m4 }; }
function estimateNetMonthlyMan(a) { if (!a || a <= 0) return 0; var r = a <= 4000 ? 0.88 : (a <= 6000 ? 0.84 : (a <= 8000 ? 0.81 : (a <= 10000 ? 0.78 : (a <= 15000 ? 0.73 : 0.68)))); return Math.round(a * r / 12); }
function fmtEok(m) { return Math.round(m / 10000) + "억"; }
function fmtHhCount(n) { return (n || 0) + "세대"; }
function shortCashText(v) { return v >= 10000 ? (Math.round((v / 10000) * 10) / 10) + "억" : v + "만 원"; }
function shortIncomeText(v) { return v >= 10000 ? "연봉 " + (Math.round((v / 10000) * 10) / 10) + "억" : "연봉 " + (Math.round((v / 1000) * 10) / 10) + "천만"; }
function getSavedCondition() { return __saved; }
function compareSavedCondition() { return __cmp; }
var __cmp = null;
function applyCondToCurrent(c) { __log.push("apply"); }
function setFilterCollapsed(v) { __log.push("collapse:" + v); }
function renderAll() { __log.push("render"); }
function showAppToast(m) { __log.push("toast:" + m); }
function setGoal(g) { __log.push("goal:" + g); }
function setView(v) { __log.push("view:" + v); }
function shareOrCopyLink(url, title) { __log.push("share:" + url); return url; }
function buildConditionLinkForCond(c) { return "https://x/?" + condKey(c); }
function buildConditionSummaryBase(c) { return "요약"; }
function clampCashValue(v) { return v; }
'''


def _mk_rows_js():
    return r'''
function R(id, sale, req, m4, score, sig, ok) { var a = new Array(29).fill(0); a[0] = id; a[2] = "해운대구"; a[3] = "우동"; a[4] = "단지" + id; a[5] = 500; a[6] = sale; a[8] = 60; a[13] = score || 0; a[17] = sig || ""; a[25] = 84; a[27] = "2001.01"; a.req = req; a.m4 = m4 || 0; a.ok = ok !== false; return a; }
ROWS = [R("A", 60000, 19000, 201, 80, "DROP"), R("B", 50000, 15000, 160, 40, ""), R("C", 70000, 25000, 230, 90, "DROP"), R("D", 55000, 19000, 180, 50, "KB_LOW")];
'''


def _run_runtime(body_js, setup_js=""):
    if quickjs is None:
        raise unittest.SkipTest("quickjs 패키지가 없어 실행 테스트를 건너뜁니다")
    ctx = quickjs.Context()
    ctx.eval(RUNTIME_HEAD)
    ctx.eval(_extract(bs.APP_JS_CODE, LOAN_START, LOAN_END))
    ctx.eval(_extract(bs.APP_JS_CODE, PMT_START, PMT_END))
    ctx.eval(_extract(bs.APP_JS_CODE, V2A_JS_START, BOOT_START))
    if setup_js:
        ctx.eval(setup_js)
    ctx.eval(body_js)
    return json.loads(ctx.eval("JSON.stringify(__out)"))


@unittest.skipIf(quickjs is None, "quickjs 없음")
class NudgeRuntimeTest(unittest.TestCase):
    def test_anchor_matches_python_ssot(self):
        body = "var __c = " + json.dumps(SAMPLE_CONDS) + ";\n__out.res = __c.map(function(c) { return v2aAnchorFor(c, c.net || 0); });"
        out = _run_runtime(body)["res"]
        for cond, js in zip(SAMPLE_CONDS, out):
            py = bs.v2a_anchor_for(cond)
            if py is None:
                self.assertIsNone(js, cond)
                continue
            self.assertIsNotNone(js, cond)
            self.assertEqual(js["bankMax"], py["bank_max"], cond)
            self.assertEqual(js["bankLoan"], py["bank_loan"], cond)
            self.assertEqual(js["safeMax"], py["safe_max"], cond)
            self.assertEqual(js["safeLoan"], py["safe_loan"], cond)
            self.assertEqual(js["safePmt"], py["safe_pmt"], cond)
            self.assertEqual(js["safePct"], py["safe_pct"], cond)
            self.assertEqual(js["ratioPct"], py["ratio_pct"], cond)
            self.assertEqual(js["hasSafe"], py["has_safe"], cond)
            self.assertEqual(js["netMan"], py["net_man"], cond)

    def test_short_eok_and_inner_html(self):
        out = _run_runtime(r'''
          __out.fmt = [62976, 39648, 100000, 10000, 400].map(v2aShortEok);
          __out.a = v2aAnchorInner(v2aAnchorFor({ mode: "LIVE", cash: 20000, inc: 7700 }, 0));
          __out.n = v2aAnchorInner(v2aAnchorFor({ mode: "LIVE", cash: 20000, inc: 0 }, 0));
          __out.nullHtml = v2aAnchorInner(null);
          __out.aria = v2aAnchorAria(v2aAnchorFor({ mode: "LIVE", cash: 20000, inc: 7700 }, 0));
        ''')
        self.assertEqual(out["fmt"], ["6.3억", "4억", "10억", "1억", "400만"])
        self.assertIn("은행 최대 한도", out["a"])
        self.assertIn('<b class="v2a-av v2a-av-bank">6.3억</b>', out["a"])
        self.assertIn("월급이 편한 안전 컷", out["a"])
        self.assertIn('<b class="v2a-av v2a-av-safe">4억</b>', out["a"])
        self.assertIn('<i style="width:63%"></i>', out["a"])
        self.assertIn("더 비싼 집도 대출은 나옵니다 — 월급 25% 안에서 버티는 컷", out["a"])
        self.assertIn("연봉을 넣으면 월급이 편한 안전 컷까지 계산해요", out["n"])
        self.assertNotIn("월급이 편한 안전 컷</span>", out["n"])
        self.assertEqual(out["nullHtml"], "")
        self.assertEqual(out["aria"], "은행 최대 한도 6.3억 대비 월급이 편한 안전 컷 4억")

    def test_render_home_fills_anchor_with_real_condition(self):
        out = _run_runtime(r'''
          __saved = { cond: { mode: "LIVE", reg: "ALL", cash: 20000, inc: 6000, houses: 1, first: 0, hh300: 1 } };
          __cmp = { newOnes: [] };
          v2aHomeBoot(); v2aRender();
          var el = document.getElementById("v2aAnchor");
          __out.a = { hidden: el.hidden, html: el.innerHTML, aria: el.getAttribute("aria-label"), title: el.getAttribute("title") };
          // 갭투자 저장 조건 → 앵커 숨김
          __v2aCache = { rowsRef: null, key: "", data: null }; __v2aAnchorCache = { key: "", data: null };
          __saved = { cond: { mode: "GAP", reg: "ALL", cash: 20000, inc: 6000, houses: 1, first: 0, hh300: 1 } };
          v2aRender();
          __out.g = { hidden: el.hidden, html: el.innerHTML };
          // 소득 0 → 은행 최대 한도만 + 연봉 안내
          __v2aCache = { rowsRef: null, key: "", data: null }; __v2aAnchorCache = { key: "", data: null };
          __saved = { cond: { mode: "LIVE", reg: "ALL", cash: 20000, inc: 0, houses: 1, first: 0, hh300: 1 } };
          v2aRender();
          __out.n = { hidden: el.hidden, html: el.innerHTML };
        ''', _mk_rows_js())
        a = out["a"]
        self.assertFalse(a["hidden"])
        self.assertIn("은행 최대 한도", a["html"])
        self.assertIn("5.5억", a["html"])
        self.assertIn("3.2억", a["html"])
        self.assertEqual(a["aria"], "은행 최대 한도 5.5억 대비 월급이 편한 안전 컷 3.2억")
        self.assertIn("실거주 · 비규제(무주택/1주택 LTV 70% · 다주택 60%) · DSR 40% · 4.0%·30년", a["title"])
        self.assertTrue(out["g"]["hidden"])
        self.assertEqual(out["g"]["html"], "")
        self.assertFalse(out["n"]["hidden"])
        self.assertIn("6.3억", out["n"]["html"])
        self.assertIn("연봉을 넣으면 월급이 편한 안전 컷까지 계산해요", out["n"]["html"])

    def test_survive_summary_includes_anchor(self):
        out = _run_runtime(r'''
          __saved = { cond: { mode: "LIVE", reg: "ALL", cash: 20000, inc: 6000, houses: 1, first: 0, hh300: 1 } };
          __cmp = { newOnes: [] };
          v2aHomeBoot();
          V2A_VIEW = "survive";
          v2aRenderSurvive();
          __out.html = document.getElementById("v2aSurviveBody").innerHTML;
          __out.anchorCount = (__out.html.match(/v2a-anchor v2a-anchor-sv/g) || []).length;
        ''', _mk_rows_js())
        self.assertEqual(out["anchorCount"], 1)
        self.assertIn("은행 최대 한도", out["html"])
        self.assertIn("5.5억", out["html"])
        self.assertIn("3.2억", out["html"])
        self.assertIn("더 비싼 집도 대출은 나옵니다 — 월급 25% 안에서 버티는 컷", out["html"])


if __name__ == "__main__":
    unittest.main()
