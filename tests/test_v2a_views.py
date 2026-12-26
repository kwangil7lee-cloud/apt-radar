"""내집컷 V2A 전용 화면 4개(살 수 있는 집 · 버틸 수 있는 집 · 내 정보 입력 · 성적표 카드) + ← 홈 복귀 검증 테스트.

실행: python3 -m unittest discover -s tests -v  (저장소 루트에서)

- 정적: dist/index.html · dist/app.js · build_site.py
  * #v2aSub(서브 화면 껍데기)가 #v2aHome 바로 뒤·다크 히어로 앞에 있고, 모든 서브 화면 공통 상단 바 #v2aSubBar(← 홈 · 제목 · 조건 수정)를 가진다
  * 패널 4개(#v2aViewBuy/#v2aViewSurvive/#v2aViewInput/#v2aViewCard)와 body[data-v2a-view] 단일 뷰 상태 머신 CSS
  * input 화면 CTA '저장하고 결과 보기 →' → v2aSaveInput() · 기존 입력 폼 ID(#filterPanel·cashNum·cashRange·reg-btn…) 보존
  * 새 마크업에는 이모지·네온 없음(V2A 팔레트 #0C1626·#D8B878·#C65D3B·#F4EFE6)
- 런타임(quickjs): v2aDock/v2aStart/v2aOpenResults → 전용 화면 전환(홈 유지, body data-v2a-view)
  * buy: 요약(개수·최고 도달가·급매·지역별)에는 단지 리스트가 없고, 지역/전체 클릭 → 세부 목록 → ← 요약으로 복귀
  * survive: 진짜 남는 돈·부담률·안정/주의/위험 3단 개수(실제 계산) + 3단 칩 필터
  * input: #filterPanel 을 input 화면으로 옮기고, 저장 CTA → saveMyCondition + collapseFilterPanel(input_complete) → 홈 재방문 대시보드
  * card: #flexCard·#flexShareBar 를 card 화면으로 옮기고 ← 홈 시 원래 자리(#listSection)로 되돌림
  * history.pushState/replaceState/popstate: 폰 물리 뒤로가기(popstate)로도 홈 복귀
"""
import json
import os
import re
import sys
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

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
V2A_JS_START = "/* ── V2A 홈(첫 화면 A안)"
BOOT_START = 'var initQ = new URLSearchParams(location.search).get("q");'


def _sub_block(html):
    i = html.index('<!-- ── V2A 전용 서브 화면')
    j = html.index('<!-- 상단 딥 네이비 리서치 콘솔 -->')
    return html[i:j]


def _v2a_js(app_js):
    s = app_js.index(V2A_JS_START)
    e = app_js.index(BOOT_START, s)
    return app_js[s:e]


class V2AViewsStaticTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.index = f.read()
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            cls.app = f.read()
        with open(os.path.join(REPO_ROOT, "build_site.py"), encoding="utf-8-sig") as f:
            cls.source = f.read()
        cls.sub = _sub_block(cls.index)
        cls.js = _v2a_js(cls.app)

    def test_app_js_matches_dist_and_syntax(self):
        self.assertEqual(self.app, bs.APP_JS_CODE)
        if esprima is not None:
            esprima.parseScript(self.app)

    def test_sub_bar_sits_after_home_and_before_dark_hero(self):
        html = self.index
        self.assertEqual(html.count('id="v2aSub"'), 1)
        self.assertEqual(html.count('id="v2aSubBar"'), 1)
        self.assertLess(html.index('id="v2aHome"'), html.index('id="v2aSub"'))
        self.assertLess(html.index('id="v2aSub"'), html.index('<div class="dark-hero">'))
        bar = self.sub[self.sub.index('id="v2aSubBar"'):self.sub.index('</header>', self.sub.index('id="v2aSubBar"'))]
        # ← 홈 버튼(맨 왼쪽) · 가운데 제목 · 오른쪽 보조 액션
        self.assertIn('id="v2aBackBtn" onclick="v2aGoHome()" aria-label="홈으로 돌아가기"', bar)
        self.assertIn('<span>홈</span>', bar)
        self.assertIn('id="v2aSubTitle"', bar)
        self.assertIn('id="v2aSubAct" onclick="v2aSubAction()" hidden>조건 수정</button>', bar)
        self.assertLess(bar.index("v2aBackBtn"), bar.index("v2aSubTitle"))
        self.assertLess(bar.index("v2aSubTitle"), bar.index("v2aSubAct"))
        # 4개 전용 화면 패널
        for pid, label in [("v2aViewBuy", "살 수 있는 집"), ("v2aViewSurvive", "버틸 수 있는 집"),
                           ("v2aViewInput", "내 정보 입력"), ("v2aViewCard", "성적표 카드")]:
            self.assertEqual(self.sub.count('id="%s"' % pid), 1, pid)
            self.assertIn('aria-label="%s"' % label, self.sub)
        self.assertIn('id="v2aBuySummary"', self.sub)
        self.assertIn('id="v2aBuyDetail" class="v2a-buydet" hidden', self.sub)
        self.assertIn('id="v2aSurviveBody"', self.sub)
        self.assertIn('id="v2aInputHost"', self.sub)
        self.assertIn('id="v2aCardHost"', self.sub)
        # 내 정보 입력 CTA
        self.assertIn('class="v2a-cta" id="v2aInputCta" onclick="v2aSaveInput()">저장하고 결과 보기 →</button>', self.sub)

    def test_view_state_machine_css(self):
        html = self.index
        for view in ["buy", "survive", "input", "card"]:
            self.assertIn('body.v2a-on[data-v2a-view="%s"] #v2aSub' % view, html)
            self.assertIn('body.v2a-on[data-v2a-view="%s"] #v2aHome' % view, html)
            self.assertIn('body[data-v2a-view="%s"] #v2aView%s' % (view, view.capitalize()), html)
        self.assertIn("#v2aSub { display: none; }", html)
        self.assertIn("#v2aSub[hidden] { display: none !important; }", html)
        # 공통 상단 바: sticky 고정
        self.assertIn(".v2a-subbar { position: sticky; top: 0; z-index: 20;", html)
        self.assertIn(".v2a-back { justify-self: start;", html)
        # V2A 톤(딥 네이비·샴페인 골드·테라코타·웜 오프화이트) + 단일 선 SVG
        self.assertIn(".v2a-sumcard { position: relative; overflow: hidden; border-radius: 26px;", html)
        self.assertIn("linear-gradient(158deg, #17283F 0%, #0F1B2D 52%, #0A1220 100%)", html)
        self.assertIn("linear-gradient(135deg, #F0D9A8 0%, #D8B878 55%, #B78D46 100%)", html)
        # 입력 화면: 기존 입력 카드는 V2A 톤으로 입히고, 중복 적용 버튼 줄만 숨긴다(기존 ID 는 그대로 유지)
        self.assertIn("#v2aViewInput #filterPanel { background: linear-gradient(160deg, #17283F 0%, #0F1B2D 55%, #0A1220 100%);", html)
        self.assertIn("#v2aViewInput #filterPanel .filter-apply-row { display: none; }", html)
        for keep_id in ['id="filterPanel"', 'id="cashNum"', 'id="cashRange"', 'id="m-LIVE"', 'id="m-GAP"',
                        'id="btnCustomCash"', 'id="hh300Toggle"', 'id="firstHomeBtn"', 'id="filterApplyBtn"', 'id="saveCondBtn"']:
            self.assertEqual(html.count(keep_id), 1, keep_id)

    def test_new_markup_has_no_emoji_or_neon(self):
        for bad in ["🔗", "⭐", "⚖️", "🔥", "✨", "💡", "🚀", "⚡"]:
            self.assertNotIn(bad, self.sub)
        self.assertNotIn("neon", self.sub.lower())

    def test_new_css_classes_do_not_collide_with_existing_styles(self):
        # 42행 새 화면 클래스는 기존 클래스와 충돌하면 안 된다(공통 재사용만 허용: CTA 버튼·원장 줄·판정 칩·v2a-on).
        marker = "/* ══ V2A 전용 서브 화면(42행)"
        html = self.index
        i = html.find(marker)
        j = html.find("</style>", i)
        new_css = html[i:j]
        old_css = html[:i] + html[j:]
        new_cls = set(re.findall(r"\.(v2a-[a-z0-9-]+)", new_css))
        old_cls = set(re.findall(r"\.(v2a-[a-z0-9-]+)", old_css))
        allowed = {"v2a-cta", "v2a-ledger", "v2a-on", "v2a-verdict"}
        self.assertEqual(sorted((new_cls & old_cls) - allowed), [])
        self.assertIn('id="v2aSub" class="v2a-views"', self.sub)
        self.assertIn(".v2a-views, .v2a-views * { box-sizing: border-box; }", self.index)

    def test_js_contract_strings(self):
        js = self.js
        for needle in [
            "function v2aOpenView(view, opts)",
            "function v2aSetView(view, opts)",
            "function v2aViewCond()",
            "function v2aEligible(cond)",
            "function v2aBuyData(cond)",
            "function v2aSurviveData(cond)",
            "function v2aBuyDetailHtml(data)",
            "function v2aRenderBuy()",
            "function v2aRenderSurvive()",
            "function v2aRenderView(view)",
            "function v2aGoHome()",
            "function v2aBuyRegion(key)",
            "function v2aBuyBack()",
            "function v2aSurviveBand(band)",
            "function v2aSaveInput()",
            "function v2aOnPopState(e)",
            "function v2aRelocate(el, host)",
            "function v2aRestoreRelocated(prev)",
            'document.body.setAttribute("data-v2a-view", view)',
            "h.pushState({ v2aView: view }",
            "h.replaceState({ v2aView: view }",
            'window.addEventListener("popstate", v2aOnPopState)',
            "window.scrollTo(0, 0)",
            "전체 세부 목록 보기 →",
            "← 요약으로",
            "진짜 남는 돈",
            "월급 부담률",
            "내 조건으로 살 수 있는 집",
            "v2aOpenView(\"survive\")",
            "v2aOpenView(\"buy\")",
            "v2aOpenView(\"card\")",
            "v2aOpenView(\"input\")",
        ]:
            self.assertIn(needle, js, needle)
        # 저장 조건이 없으면 예시 조건으로 계산한다
        self.assertIn("sanitizeCond(sv ? sv.cond : currentCond())", js)
        # 저장 CTA 는 기존 저장 + 기존 입력 완료(input_complete 래퍼) 로직을 그대로 실행
        save_src = js[js.index("function v2aSaveInput()"):js.index("function v2aScrollTo(el)")]
        self.assertIn("saveMyCondition()", save_src)
        self.assertIn("collapseFilterPanel()", save_src)
        # 버틸 수 있는 집 3단 기준: 25% 이하 안정 · 42% 이하 주의 · 초과 위험 (v2aVerdictFor 단일 기준)
        surv_src = js[js.index("function v2aSurviveData(cond)"):js.index("function v2aRowFoot(d)")]
        self.assertIn("v2aVerdictFor(it.pct)", surv_src)
        self.assertIn("calcStressInfo(it.d)", surv_src)
        # 새 코드에 이모지 없음
        for bad in ["🔗", "⭐", "⚖️", "🔥", "✨"]:
            self.assertNotIn(bad, js)

    def test_build_html_contains_views(self):
        t = {"verdict_key": "risk", "verdict_txt": "위험", "sale_short": "5.8억", "net_man": 520, "pmt": 199,
             "mgmt": 60, "remain": 261, "pct": 38, "note": "x"}
        html = bs.build_v2a_home_html(12345, t)
        self.assertIn('id="v2aSub"', html)
        self.assertIn('id="v2aSubBar"', html)
        self.assertIn('onclick="v2aGoHome()"', html)
        self.assertIn('id="v2aInputCta" onclick="v2aSaveInput()"', html)


V2A_VIEWS_HEAD = r'''
var __out = {};
var __tracked = [];
var __log = [];
var __histBacks = 0, __histPushes = 0, __histReplaces = 0;
var __winListeners = [];
function setTimeout(fn, ms) { return 0; }
function El(id) {
  this.id = id || ""; this.style = {}; this.attrs = {}; this.textContent = ""; this.innerHTML = "";
  this.hidden = false; this.children = []; this.parentNode = null; this.className = ""; this.handlers = {};
  var cls = {};
  this.classList = {
    add: function (c) { cls[c] = true; },
    remove: function (c) { cls[c] = false; },
    toggle: function (c, on) { if (on === undefined) on = !cls[c]; cls[c] = !!on; return !!on; },
    contains: function (c) { return !!cls[c]; }
  };
}
El.prototype.setAttribute = function (k, v) { this.attrs[k] = String(v); };
El.prototype.getAttribute = function (k) { return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; };
El.prototype.addEventListener = function (ev, fn) { this.handlers[ev] = fn; };
El.prototype.appendChild = function (c) {
  if (c.parentNode) c.parentNode.removeChild(c);
  this.children.push(c); c.parentNode = this; return c;
};
El.prototype.removeChild = function (c) {
  var i = this.children.indexOf(c);
  if (i !== -1) this.children.splice(i, 1);
  c.parentNode = null; return c;
};
El.prototype.insertBefore = function (c, ref) {
  if (c.parentNode) c.parentNode.removeChild(c);
  var i = this.children.indexOf(ref);
  if (i === -1) { this.children.push(c); } else { this.children.splice(i, 0, c); }
  c.parentNode = this; return c;
};
Object.defineProperty(El.prototype, "nextSibling", {
  get: function () {
    if (!this.parentNode) return null;
    var i = this.parentNode.children.indexOf(this);
    return this.parentNode.children[i + 1] || null;
  }
});
var __els = {};
var __rowNodes = [];
function __mk(id) { if (!__els[id]) __els[id] = new El(id); return __els[id]; }
var __bodyAttr = {};
var document = {
  body: {
    classList: (function () { var c = {}; return { add: function (x) { c[x] = true; }, remove: function (x) { c[x] = false; }, toggle: function (x, on) { if (on === undefined) on = !c[x]; c[x] = !!on; return !!c[x]; }, contains: function (x) { return !!c[x]; } }; })(),
    setAttribute: function (k, v) { __bodyAttr[k] = String(v); },
    getAttribute: function (k) { return Object.prototype.hasOwnProperty.call(__bodyAttr, k) ? __bodyAttr[k] : null; }
  },
  getElementById: function (id) { return __mk(id); },
  querySelectorAll: function (sel) { if (sel === "[data-v2a-rows]") return __rowNodes; return []; },
  createElement: function (tag) { return new El(tag); }
};
var __hist = {
  state: null, stack: [null],
  pushState: function (st) { __histPushes++; this.stack.push(st); this.state = st; },
  replaceState: function (st) { __histReplaces++; this.stack[this.stack.length - 1] = st; this.state = st; },
  back: function () {
    __histBacks++;
    if (this.stack.length > 1) this.stack.pop();
    this.state = this.stack[this.stack.length - 1] || null;
    __firePop(this.state);
  }
};
function __firePop(st) {
  for (var i = 0; i < __winListeners.length; i++) __winListeners[i]({ state: st });
}
var __scrollY = [];
var window = {
  DATA_DATE: "2026.12.26", history: __hist, location: { href: "https://x/" },
  radarTrack: function (ev) { __tracked.push(ev); },
  scrollTo: function (x, y) { __scrollY.push(y); },
  addEventListener: function (ev, fn) { if (ev === "popstate") __winListeners.push(fn); }
};
var ROWS = [];
var isFullLoaded = false, isLiteLoaded = true;
var hasFilterQuery = false, needsOwnConditionLanding = false, initQ = null;
var __saved = null;
var __flexRenders = 0, __saveOk = true;
function sanitizeCond(c) {
  c = c || {};
  return { mode: c.mode === "GAP" ? "GAP" : "LIVE", reg: c.reg || "ALL", cash: Number(c.cash) || 0, houses: c.houses || 1,
           first: c.first ? 1 : 0, inc: Number(c.inc) || 0, goal: c.goal || "MAX", hh300: c.hh300 !== 0, net: Number(c.net) || 0 };
}
function condKey(c) { return [c.mode, c.reg, c.cash, c.houses, c.first, c.inc, c.goal, c.hh300 ? 1 : 0, c.net].join("|"); }
var curMode = "LIVE", curRegion = "ALL", curCash = 30000, curIncome = 10000, curHouses = 1, curFirstHome = 0, curNetMonthly = 0;
function currentCond() {
  return sanitizeCond({ mode: curMode, reg: curRegion, cash: curCash, houses: curHouses, first: curFirstHome, inc: curIncome, goal: "MAX", hh300: true, net: curNetMonthly });
}
function withCond(cond, fn) {
  var a = curMode, b = curIncome, c = curHouses, d = curFirstHome;
  curMode = cond.mode; curIncome = cond.inc; curHouses = cond.first ? 1 : cond.houses; curFirstHome = cond.first ? 1 : 0;
  try { return fn(); } finally { curMode = a; curIncome = b; curHouses = c; curFirstHome = d; }
}
function matchRegion(d, reg) { if (reg === "ALL") return true; return d[1] === reg; }
function regionHasPrefix(sgg, prefixes) {
  var s = String(sgg || "");
  for (var i = 0; i < prefixes.length; i++) { var p = prefixes[i]; if (s.indexOf(p) === 0 || s.indexOf(" " + p) !== -1) return true; }
  return false;
}
var REGION_GYEONGGI_PREFIXES = ["성남시", "수원시", "고양시"];
var REGION_INCHEON_PREFIXES = ["연수구", "남동구", "서구"];
function passCoreFilters(d, cond) { return !!(d && d.ok); }
function calcRealBurden(d, mode) { return d.req; }
function calcStressInfo(d) { if (curMode !== "LIVE") return null; return { hasLoan: true, m4: d.m4 }; }
function estimateNetMonthlyMan(a) { if (!a || a <= 0) return 0; var r = a <= 4000 ? 0.88 : (a <= 6000 ? 0.84 : (a <= 8000 ? 0.81 : (a <= 10000 ? 0.78 : (a <= 15000 ? 0.73 : 0.68)))); return Math.round(a * r / 12); }
function fmtEok(m) { m = Math.round(m || 0); if (m <= 0) return "데이터 없음"; var e = Math.floor(m / 10000), r = m % 10000; if (e > 0 && r > 0) return e + "억 " + r.toLocaleString() + "만"; if (e > 0) return e + "억 원"; return r.toLocaleString() + "만 원"; }
function fmtHhCount(hh) { hh = Number(hh || 0); return hh > 0 ? hh.toLocaleString() + "세대" : "세대수 확인중"; }
function shortCashText(v) { v = Math.round(Number(v) || 0); if (v >= 10000) return (Math.round((v / 10000) * 10) / 10) + "억"; return v.toLocaleString() + "만 원"; }
function shortIncomeText(v) { v = Number(v) || 0; if (v <= 0) return "소득 제한 없음"; if (v >= 10000) return "연봉 " + (Math.round((v / 10000) * 10) / 10) + "억"; return "연봉 " + (Math.round((v / 1000) * 10) / 10) + "천만"; }
function getSavedCondition() { return __saved; }
function compareSavedCondition() { return null; }
function applyCondToCurrent(c) {
  __log.push("apply");
  c = sanitizeCond(c);
  curMode = c.mode; curRegion = c.reg; curCash = c.cash; curIncome = c.inc; curHouses = c.houses; curFirstHome = c.first ? 1 : 0; curNetMonthly = c.net;
  renderAll();
}
function setFilterCollapsed(v) { __log.push("collapse:" + v); }
function renderAll() { __log.push("render"); }
function renderFlexCard() { __flexRenders++; }
function saveMyCondition() { __log.push("save"); return __saveOk; }
function collapseFilterPanel() { __log.push("collapse:true"); return true; }
function openSheet(cid) { __log.push("sheet:" + cid); }
function showAppToast(m) { __log.push("toast:" + m); }
function shareOrCopyLink(url, title) { __log.push("share:" + url); return url; }
function buildConditionLinkForCond(c) { return "https://x/?" + condKey(c); }
function buildConditionSummaryBase(c) { return "요약"; }
function clampCashValue(v) { return v; }
'''


def _run_views(body_js, setup_js="", saved_js=""):
    if quickjs is None:
        raise unittest.SkipTest("quickjs 패키지가 없어 실행 테스트를 건너뜁니다")
    ctx = quickjs.Context()
    ctx.eval(V2A_VIEWS_HEAD)
    # relocate 대상 노드 트리: 원래 자리(#filterPanelWrap · #listSection)를 만들어 둔다
    ctx.eval("""
      __mk("filterPanelWrap").appendChild(__mk("filterPanel"));
      var __ls = __mk("listSection");
      __ls.appendChild(__mk("flexCard"));
      __ls.appendChild(__mk("flexShareBar"));
      __ls.appendChild(__mk("ruleBanner"));
    """)
    ctx.eval(_v2a_js(bs.APP_JS_CODE))
    if setup_js:
        ctx.eval(setup_js)
    if saved_js:
        ctx.eval(saved_js)
    ctx.eval(body_js)
    return json.loads(ctx.eval("JSON.stringify(__out)"))


ROWS_JS = r'''
function R(id, grp, sgg, sale, req, m4, score, sig, hh, area, ym) {
  var a = new Array(29).fill(0);
  a[0] = id; a[1] = grp; a[2] = sgg; a[3] = "동"; a[4] = "단지" + id; a[5] = hh || 500; a[6] = sale;
  a[8] = 60; a[13] = score || 0; a[17] = sig || ""; a[25] = area || 84.9; a[27] = ym || "2019.06";
  a.req = req; a.m4 = m4 || 0; a.ok = true;
  return a;
}
ROWS = [
  R("A", "SEOUL", "강남구", 60000, 19000, 201, 80, "DROP", 1200, 84.9, "2019.06"),
  R("B", "METRO", "성남시 분당구", 50000, 15000, 160, 40, "", 800, 75.0, "2008.03"),
  R("C", "BUSAN", "해운대구", 70000, 25000, 230, 90, "DROP", 900, 84.9, "2015.02"),
  R("D", "METRO", "연수구", 55000, 19000, 180, 50, "KB_LOW", 600, 84.9, "2012.11"),
  R("E", "LOCAL", "유성구", 40000, 10000, 300, 30, "", 700, 84.9, "2001.05")
];
'''

SAVED_JS = r'''
__saved = { cond: { mode: "LIVE", reg: "ALL", cash: 20000, goal: "MAX", inc: 10000, net: 0, houses: 1, first: 0, hh300: 1 } };
'''


@unittest.skipIf(quickjs is None, "quickjs 없음")
class V2AViewsRuntimeTest(unittest.TestCase):
    def test_dock_opens_dedicated_views_with_home_button(self):
        out = _run_views("""
          v2aHomeBoot();
          __out.boot = { view: V2A_VIEW, attr: __bodyAttr["data-v2a-view"], subHidden: __mk("v2aSub").hidden, on: document.body.classList.contains("v2a-on") };
          v2aDock("buy");
          __out.buy = { view: V2A_VIEW, attr: __bodyAttr["data-v2a-view"], subHidden: __mk("v2aSub").hidden, on: document.body.classList.contains("v2a-on"),
                        title: __mk("v2aSubTitle").textContent, actHidden: __mk("v2aSubAct").hidden, act: __mk("v2aSubAct").textContent,
                        pushes: __histPushes, state: __hist.state };
          v2aGoHome();
          __out.home = { view: V2A_VIEW, attr: __bodyAttr["data-v2a-view"], subHidden: __mk("v2aSub").hidden, backs: __histBacks, state: __hist.state };
        """, ROWS_JS, SAVED_JS)
        self.assertEqual(out["boot"], {"view": "home", "attr": "home", "subHidden": True, "on": True})
        self.assertEqual(out["buy"]["view"], "buy")
        self.assertEqual(out["buy"]["attr"], "buy")
        self.assertFalse(out["buy"]["subHidden"])
        self.assertTrue(out["buy"]["on"])  # 홈을 끄지 않고 전용 화면 안에서 바뀐다
        self.assertEqual(out["buy"]["title"], "살 수 있는 집")
        self.assertFalse(out["buy"]["actHidden"])
        self.assertEqual(out["buy"]["act"], "조건 수정")
        self.assertEqual(out["buy"]["pushes"], 1)
        self.assertEqual(out["buy"]["state"], {"v2aView": "buy"})
        # ← 홈 → history.back → popstate → home
        self.assertEqual(out["home"]["view"], "home")
        self.assertEqual(out["home"]["attr"], "home")
        self.assertTrue(out["home"]["subHidden"])
        self.assertEqual(out["home"]["backs"], 1)

    def test_buy_summary_then_detail_then_back_to_summary(self):
        out = _run_views("""
          v2aHomeBoot();
          v2aDock("buy");
          var sum = __mk("v2aBuySummary").innerHTML;
          __out.sum = { html: sum, detailHidden: __mk("v2aBuyDetail").hidden, sumHidden: __mk("v2aBuySummary").hidden,
                        hasRow: sum.indexOf("v2a-row") !== -1, hasListBtn: sum.indexOf("전체 세부 목록 보기 →") !== -1 };
          v2aBuyRegion("SEOUL");
          var det = __mk("v2aBuyDetail").innerHTML;
          __out.seoul = { detail: V2A_BUY_DETAIL, region: V2A_BUY_REGION, html: det, sumHidden: __mk("v2aBuySummary").hidden, detHidden: __mk("v2aBuyDetail").hidden,
                          rows: (det.match(/class="v2a-row"/g) || []).length, openA: det.indexOf('data-v2a-open="A"') !== -1,
                          openB: det.indexOf('data-v2a-open="B"') !== -1, backBtn: det.indexOf("← 요약으로") !== -1 };
          v2aBuyRegion("ALL");
          var all = __mk("v2aBuyDetail").innerHTML;
          __out.all = { rows: (all.match(/class="v2a-row"/g) || []).length, order: all.indexOf('"A"') < all.indexOf('"D"') && all.indexOf('"D"') < all.indexOf('"B"') && all.indexOf('"B"') < all.indexOf('"E"') };
          v2aBuyBack();
          __out.back = { detail: V2A_BUY_DETAIL, sumHidden: __mk("v2aBuySummary").hidden, detHidden: __mk("v2aBuyDetail").hidden, detHtml: __mk("v2aBuyDetail").innerHTML };
        """, ROWS_JS, SAVED_JS)
        s = out["sum"]
        # 첫 뷰(요약): 큰 숫자 개수·최고 도달가·급매·지역별만 — 긴 단지 리스트가 바로 쏟아지지 않는다
        self.assertIn("내 조건으로 살 수 있는 집", s["html"])
        self.assertIn("<b>4</b><span>곳</span>", s["html"])
        self.assertIn("최고 도달가", s["html"])
        self.assertIn("6억 원", s["html"])
        self.assertIn("급매</span><b>2곳</b>", s["html"])
        for label, cnt in [("서울", 1), ("경기", 1), ("인천", 1), ("기타", 1)]:
            self.assertIn('<span class="v2a-regname">%s</span><span class="v2a-regcnt">%d곳</span>' % (label, cnt), s["html"])
        self.assertNotIn("부산", s["html"])  # 살 수 있는 단지가 없는 지역은 요약에서 빠진다
        self.assertFalse(s["hasRow"])
        self.assertTrue(s["hasListBtn"])
        self.assertTrue(s["detailHidden"])
        self.assertFalse(s["sumHidden"])
        # 지역 클릭 → 그 지역 세부 목록만
        se = out["seoul"]
        self.assertTrue(se["detail"])
        self.assertEqual(se["region"], "SEOUL")
        self.assertEqual(se["rows"], 1)
        self.assertTrue(se["openA"])
        self.assertFalse(se["openB"])
        self.assertTrue(se["backBtn"])
        self.assertTrue(se["sumHidden"])
        self.assertFalse(se["detHidden"])
        # 전체 → 매매가 높은순 4곳
        self.assertEqual(out["all"]["rows"], 4)
        self.assertTrue(out["all"]["order"])
        # ← 요약으로 → 요약으로 복귀
        self.assertFalse(out["back"]["detail"])
        self.assertFalse(out["back"]["sumHidden"])
        self.assertTrue(out["back"]["detHidden"])
        self.assertEqual(out["back"]["detHtml"], "")

    def test_buy_without_saved_condition_uses_example(self):
        out = _run_views("""
          v2aHomeBoot();
          v2aDock("buy");
          __out = { view: V2A_VIEW, html: __mk("v2aBuySummary").innerHTML };
        """, ROWS_JS)
        self.assertEqual(out["view"], "buy")
        self.assertIn('<span class="v2a-demo">예시</span>', out["html"])
        self.assertIn("현금 3억", out["html"])
        # 현금 3억이면 C(2.5억)까지 포함 5곳
        self.assertIn("<b>5</b><span>곳</span>", out["html"])
        self.assertIn('<span class="v2a-regname">부산</span><span class="v2a-regcnt">1곳</span>', out["html"])

    def test_survive_summary_counts_and_band_filter(self):
        out = _run_views("""
          v2aHomeBoot();
          v2aDock("survive");
          __out.first = { view: V2A_VIEW, title: __mk("v2aSubTitle").textContent, html: __mk("v2aSurviveBody").innerHTML,
                          verdict: __mk("v2aSvVerdict") ? "" : "" };
          v2aSurviveBand("risk");
          var risk = __mk("v2aSurviveBody").innerHTML;
          __out.risk = { band: V2A_SURVIVE_BAND, html: risk, rows: (risk.match(/class="v2a-row"/g) || []).length };
          v2aSurviveBand("safe");
          var safe = __mk("v2aSurviveBody").innerHTML;
          __out.safe = { rows: (safe.match(/class="v2a-row"/g) || []).length, hasB: safe.indexOf('data-v2a-open="B"') !== -1 };
          v2aSurviveBand("ALL");
          var all = __mk("v2aSurviveBody").innerHTML;
          __out.all = { rows: (all.match(/class="v2a-row"/g) || []).length,
                        order: all.indexOf('data-v2a-open="B"') < all.indexOf('data-v2a-open="A"') && all.indexOf('data-v2a-open="A"') < all.indexOf('data-v2a-open="D"') && all.indexOf('data-v2a-open="D"') < all.indexOf('data-v2a-open="E"') };
        """, ROWS_JS, SAVED_JS)
        h = out["first"]["html"]
        self.assertEqual(out["first"]["view"], "survive")
        self.assertEqual(out["first"]["title"], "버틸 수 있는 집")
        # 상단 요약: 진짜 남는 돈 389(=650−201−60) · 부담률 31% · 주의
        self.assertIn("진짜 남는 돈", h)
        self.assertIn('<b id="v2aSvRemain">389</b>', h)
        self.assertIn('<b id="v2aSvPct">31%</b>', h)
        self.assertIn("v2a-v-warn", h)
        self.assertIn("주의", h)
        # 3단 개수는 각 단지의 월 원리금 ÷ 세후 월급으로 실제 계산: 안정 1(B 25%) · 주의 2(A 31%·D 28%) · 위험 1(E 46%)
        self.assertIn('<span>안정</span><b>1곳</b>', h)
        self.assertIn('<span>주의</span><b>2곳</b>', h)
        self.assertIn('<span>위험</span><b>1곳</b>', h)
        self.assertIn('id="v2aSvChips"', h)
        self.assertIn("전체 <b>4</b>", h)
        self.assertIn('class="v2a-vchip v2a-vc-safe">안정</span>', h)
        self.assertIn('class="v2a-vchip v2a-vc-warn">주의</span>', h)
        self.assertIn('class="v2a-vchip v2a-vc-risk">위험</span>', h)
        self.assertIn("월 원리금 201만 · 부담률 31%", h)
        self.assertIn("월 원리금 160만 · 부담률 25%", h)
        self.assertEqual(out["risk"]["rows"], 1)
        self.assertIn('data-v2a-open="E"', out["risk"]["html"])
        self.assertIn("월 원리금 300만 · 부담률 46%", out["risk"]["html"])
        self.assertNotIn('data-v2a-open="A"', out["risk"]["html"])
        self.assertEqual(out["safe"]["rows"], 1)
        self.assertTrue(out["safe"]["hasB"])
        self.assertEqual(out["all"]["rows"], 4)
        self.assertTrue(out["all"]["order"])

    def test_survive_gap_mode_and_no_income(self):
        out = _run_views("""
          __saved = { cond: { mode: "GAP", reg: "ALL", cash: 20000, goal: "MAX", inc: 10000, net: 0, houses: 1, first: 0, hh300: 1 } };
          v2aHomeBoot();
          v2aDock("survive");
          __out.gap = __mk("v2aSurviveBody").innerHTML;
          __saved = { cond: { mode: "LIVE", reg: "ALL", cash: 20000, goal: "MAX", inc: 0, net: 0, houses: 1, first: 0, hh300: 1 } };
          v2aDock("survive");
          __out.nonet = __mk("v2aSurviveBody").innerHTML;
        """, ROWS_JS)
        # 갭투자는 월 원리금 0 → 전부 안정, 판정 칩은 '갭투자'
        self.assertIn("갭투자", out["gap"])
        self.assertIn('<span>안정</span><b>4곳</b>', out["gap"])
        self.assertIn("월 원리금 없음 · 부담률 0%", out["gap"])
        # 소득 미입력이면 3단 판정 대신 연봉을 넣으라고 안내한다
        self.assertIn("연봉(또는 월 실수령)을 넣으면", out["nonet"])
        self.assertIn("연봉 넣고 판정하기 →", out["nonet"])
        self.assertNotIn('id="v2aSvChips"', out["nonet"])

    def test_input_view_relocates_filter_panel_and_save_cta(self):
        out = _run_views("""
          v2aHomeBoot();
          v2aDock("info");
          __out.open = { view: V2A_VIEW, title: __mk("v2aSubTitle").textContent, actHidden: __mk("v2aSubAct").hidden,
                         host: __mk("filterPanel").parentNode ? __mk("filterPanel").parentNode.id : null,
                         log: __log.slice(), tracked: __tracked.slice(), applied: curCash };
          __log = [];
          v2aSaveInput();
          __out.saved = { view: V2A_VIEW, attr: __bodyAttr["data-v2a-view"], log: __log.slice(),
                          panelParent: __mk("filterPanel").parentNode ? __mk("filterPanel").parentNode.id : null,
                          backs: __histBacks, on: document.body.classList.contains("v2a-on") };
          // 저장 실패(데이터 로딩 전)면 결과 화면(survive)으로
          v2aDock("buy");
          v2aOpenView("input");
          __saveOk = false;
          __log = [];
          v2aSaveInput();
          __out.fail = { view: V2A_VIEW, saved: __log.indexOf("save") !== -1, collapse: __log.indexOf("collapse:true") !== -1 };
        """, ROWS_JS, SAVED_JS)
        o = out["open"]
        self.assertEqual(o["view"], "input")
        self.assertEqual(o["title"], "내 정보 입력")
        self.assertTrue(o["actHidden"])
        self.assertEqual(o["host"], "v2aInputHost")  # 기존 조건 입력 카드를 통째로 옮겨 와 ID·로직 보존
        self.assertIn("apply", o["log"])
        self.assertIn("collapse:false", o["log"])
        self.assertEqual(o["tracked"], [])
        self.assertEqual(o["applied"], 20000)  # 저장 조건(현금 2억)이 폼에 채워진다
        s = out["saved"]
        self.assertIn("save", s["log"])
        self.assertIn("collapse:true", s["log"])  # 기존 input_complete 추적 래퍼가 걸린 collapseFilterPanel
        self.assertEqual(s["view"], "home")
        self.assertEqual(s["attr"], "home")
        self.assertEqual(s["panelParent"], "filterPanelWrap")  # ← 홈·저장 후 원래 자리로 복귀
        self.assertEqual(s["backs"], 1)
        self.assertTrue(s["on"])
        self.assertEqual(out["fail"]["view"], "survive")
        self.assertTrue(out["fail"]["saved"])
        self.assertTrue(out["fail"]["collapse"])

    def test_card_view_relocates_flex_card_and_restores(self):
        out = _run_views("""
          v2aHomeBoot();
          v2aDock("rc");   // 저장 조건 있음 → card
          __out.card = { view: V2A_VIEW, title: __mk("v2aSubTitle").textContent, actHidden: __mk("v2aSubAct").hidden,
                         cardParent: __mk("flexCard").parentNode ? __mk("flexCard").parentNode.id : null,
                         barParent: __mk("flexShareBar").parentNode ? __mk("flexShareBar").parentNode.id : null,
                         renders: __flexRenders };
          v2aGoHome();
          var ls = __mk("listSection").children.map(function (c) { return c.id; }).join(",");
          __out.home = { view: V2A_VIEW, cardParent: __mk("flexCard").parentNode.id, barParent: __mk("flexShareBar").parentNode.id, order: ls };
        """, ROWS_JS, SAVED_JS)
        c = out["card"]
        self.assertEqual(c["view"], "card")
        self.assertEqual(c["title"], "성적표 카드")
        self.assertTrue(c["actHidden"])
        self.assertEqual(c["cardParent"], "v2aCardHost")
        self.assertEqual(c["barParent"], "v2aCardHost")
        self.assertGreaterEqual(c["renders"], 1)
        h = out["home"]
        self.assertEqual(h["view"], "home")
        self.assertEqual(h["cardParent"], "listSection")
        self.assertEqual(h["barParent"], "listSection")
        # 원래 순서(카드 → 공유 바 → 안내 배너) 그대로 복원
        self.assertEqual(h["order"], "flexCard,flexShareBar,ruleBanner")

    def test_dock_rc_locked_without_saved_goes_to_input(self):
        out = _run_views("""
          v2aHomeBoot();
          v2aDock("rc");
          __out = { view: V2A_VIEW, log: __log.slice() };
        """, ROWS_JS)
        self.assertEqual(out["view"], "input")
        self.assertTrue(any(x.startswith("toast:") for x in out["log"]))

    def test_physical_back_via_popstate_returns_home_and_no_duplicate_entries(self):
        out = _run_views("""
          v2aHomeBoot();
          v2aDock("buy");            // push 1
          v2aOpenView("input");      // 서브→서브는 replaceState(뒤로가기 한 번이면 홈)
          __out.mid = { pushes: __histPushes, replaces: __histReplaces, state: __hist.state, view: V2A_VIEW };
          __hist.back();             // 폰 물리 뒤로가기 = popstate(state null)
          __out.afterBack = { view: V2A_VIEW, attr: __bodyAttr["data-v2a-view"], pushes: __histPushes, backs: __histBacks, state: __hist.state,
                              panelParent: __mk("filterPanel").parentNode ? __mk("filterPanel").parentNode.id : null };
          __hist.pushState({ v2aView: "survive" });
          __firePop({ v2aView: "survive" });   // 앞으로가기
          __out.forward = { view: V2A_VIEW, attr: __bodyAttr["data-v2a-view"], title: __mk("v2aSubTitle").textContent };
          __hist.stack.pop(); __hist.state = null;   // 홈 엔트리로 돌아간 popstate
          __firePop(null);
          __out.popHome = { view: V2A_VIEW, attr: __bodyAttr["data-v2a-view"] };
        """, ROWS_JS, SAVED_JS)
        self.assertEqual(out["mid"]["pushes"], 1)
        self.assertEqual(out["mid"]["replaces"], 1)
        self.assertEqual(out["mid"]["state"], {"v2aView": "input"})
        self.assertEqual(out["mid"]["view"], "input")
        self.assertEqual(out["afterBack"]["view"], "home")
        self.assertEqual(out["afterBack"]["attr"], "home")
        self.assertEqual(out["afterBack"]["backs"], 1)
        self.assertEqual(out["afterBack"]["panelParent"], "filterPanelWrap")
        self.assertEqual(out["forward"]["view"], "survive")
        self.assertEqual(out["forward"]["attr"], "survive")
        self.assertEqual(out["forward"]["title"], "버틸 수 있는 집")
        self.assertEqual(out["popHome"], {"view": "home", "attr": "home"})

    def test_start_and_returning_cta_open_dedicated_views(self):
        out = _run_views("""
          v2aHomeBoot();
          v2aStart();
          __out.start = { view: V2A_VIEW, tracked: __tracked.slice() };
          v2aGoHome();
          __saved = { cond: { mode: "LIVE", reg: "ALL", cash: 20000, goal: "MAX", inc: 10000, net: 0, houses: 1, first: 0, hh300: 1 } };
          v2aHomeBoot();
          v2aOpenResults("list");
          __out.ret = { view: V2A_VIEW };
          v2aGoHome();
          v2aOpenResults("card");
          __out.retCard = { view: V2A_VIEW };
        """, ROWS_JS)
        self.assertEqual(out["start"]["view"], "input")
        self.assertEqual(out["start"]["tracked"], ["input_start"])
        self.assertEqual(out["ret"]["view"], "survive")
        self.assertEqual(out["retCard"]["view"], "card")

    def test_data_loading_shows_loading_then_renders(self):
        out = _run_views("""
          isLiteLoaded = false; isFullLoaded = false;
          v2aHomeBoot();
          v2aDock("buy");
          __out.loading = { html: __mk("v2aBuySummary").innerHTML, detailHidden: __mk("v2aBuyDetail").hidden, detailHtml: __mk("v2aBuyDetail").innerHTML };
          isFullLoaded = true;
          v2aRender();
          __out.ready = { html: __mk("v2aBuySummary").innerHTML };
        """, ROWS_JS, SAVED_JS)
        self.assertIn("불러오는 중…", out["loading"]["html"])
        self.assertTrue(out["loading"]["detailHidden"])
        self.assertEqual(out["loading"]["detailHtml"], "")
        self.assertIn("<b>4</b><span>곳</span>", out["ready"]["html"])

    def test_too_many_rows_paginate_with_more_button(self):
        rows = ROWS_JS + r'''
          var __x = [];
          for (var i = 0; i < 45; i++) __x.push(R("X" + i, "SEOUL", "강남구", 40000 + i, 10000, 100, 0, "", 500, 84.9, "2020.01"));
          ROWS = __x;
        '''
        out = _run_views("""
          v2aHomeBoot();
          v2aDock("buy");
          v2aBuyRegion("ALL");
          var det = __mk("v2aBuyDetail").innerHTML;
          __out.first = { rows: (det.match(/class="v2a-row"/g) || []).length, more: det.indexOf("더 보기 (25곳 남음)") !== -1 };
          v2aMore("buy");
          det = __mk("v2aBuyDetail").innerHTML;
          __out.second = { rows: (det.match(/class="v2a-row"/g) || []).length, more: det.indexOf("더 보기 (5곳 남음)") !== -1 };
        """, rows, SAVED_JS)
        self.assertEqual(out["first"]["rows"], 20)
        self.assertTrue(out["first"]["more"])
        self.assertEqual(out["second"]["rows"], 40)
        self.assertTrue(out["second"]["more"])


if __name__ == "__main__":
    unittest.main()
