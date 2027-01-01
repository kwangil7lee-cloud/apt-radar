"""share·tax 유입 랜딩 퍼널 검증 — 자동 결과 펼침 + "내 조건 10초 비교하기" 안내 + URL 쿼리 우선.

실행: python3 -m unittest discover -s tests -v  (저장소 루트에서)

- `cash`·`inc`·`mode`/`reg` 등 조건 쿼리로 들어오면 `data-lite.js` 로딩 후 첫 렌더에서
  필터 패널을 접고 결과 목록·등급 성적표 카드를 자동으로 펼치며, 한 번만 스크롤/포커스한다.
  (이 자동 표시는 `collapseFilterPanel()`을 부르지 않으므로 `input_complete`/`result_view`를 집계하지 않는다)
- `cash`·`inc`가 없는 `compare_link`·`max_card`·단순 `share`·`tax` 유입에는
  첫 화면 대표 프리셋 영역에 `내 조건 10초 비교하기` 안내와 4개 프리셋(1억·생애최초 / 2억·6천 …)이 먼저 보인다.
- `localStorage`에 저장 조건이 있어도 URL 쿼리로 명시된 값이 우선 적용된다.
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
BOOT_START = 'var initQ = new URLSearchParams(location.search).get("q");'
LANDING_BLOCK_START = "// ── share·tax 유입 랜딩 보강 ──"
LANDING_BLOCK_END = "function onSubFilterChange() {"


def _extract_boot(app_js):
    s = app_js.index(BOOT_START)
    return app_js[s:].rstrip()


def _extract_landing_block(app_js):
    s = app_js.index(LANDING_BLOCK_START)
    e = app_js.index(LANDING_BLOCK_END, s)
    return app_js[s:e]


class LandingFunnelStaticTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.index = f.read()
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            cls.app = f.read()
        with open(os.path.join(REPO_ROOT, "build_site.py"), encoding="utf-8-sig") as f:
            cls.source = f.read()
        with open(os.path.join(REPO_ROOT, "docs", "analytics-events.md"), encoding="utf-8") as f:
            cls.doc = f.read()

    def test_landing_guide_markup_lives_inside_preset_box(self):
        for html in (self.index, self.source):
            self.assertIn('id="landingGuide"', html)
            self.assertIn('id="landingGuideCta"', html)
            self.assertIn('onclick="openConditionFromGuide()"', html)
            self.assertIn('<span class="lg-title">내 조건 10초 비교하기</span>', html)
            self.assertIn("내 현금·연봉 넣기", html)
            self.assertIn("<b>현금 1억 · 생애최초</b>", html)
            self.assertIn("<b>현금 2억 · 연봉 6천</b>", html)
            # 저장 조건이 없는 첫 방문에는 지금 아래 등급표가 기본 조건 예시임을 안내 안에 밝힌다
            self.assertIn('id="landingGuideExample"', html)
            self.assertIn("입력한 적 없는", html)
            self.assertIn("<b>기본 조건(현금 2억 · 연봉 6천)</b>", html)
        # 안내는 대표 프리셋 박스 안, 프리셋 칩 위에 있다 (첫 화면 상단)
        box_idx = self.index.index('id="presetBox"')
        guide_idx = self.index.index('id="landingGuide"')
        head_idx = self.index.index('<span class="preset-title">대표 조건 바로 보기</span>')
        self.assertTrue(box_idx < guide_idx < head_idx)
        # 첫 줄에 1억·생애최초 / 2억·6천이 나란히 오는 2×2 순서
        self.assertLess(self.index.index('data-preset="cash1_inc5_first"'), self.index.index('data-preset="cash2_inc6"'))

    def test_landing_guide_css_hidden_by_default_and_scroll_margin(self):
        for needle in [
            ".landing-guide {{ display: none;",
            ".landing-guide.show {{ display: block; }}",
            ".landing-guide:focus {{ outline: none; }}",
            ".lg-title {{ min-width: 0; font-size: 13px; font-weight: 900; color: #FFE9B0;",
            ".lg-cta {{ flex: 0 0 auto; min-height: 36px;",
            ".lg-desc b {{ color: #F6DFA0; font-weight: 800; }}",
            ".lg-example {{ margin-top: 4px; color: #F6DFA0; }}",
            "body.xmas-season .landing-guide {{ border-color: rgba(246,223,160,0.60); }}",
            "#listSection, #filterPanel, #filterSummaryBar {{ scroll-margin-top: 56px; }}",
            ".flex-card:focus {{ outline: none; }}",
        ]:
            self.assertIn(needle, self.source)

    def test_app_js_matches_dist_and_boot_landing_contract(self):
        self.assertEqual(self.app, bs.APP_JS_CODE)
        for needle in [
            'var hasBudgetQuery = initParams.has("cash") || initParams.has("inc");',
            'var isShareLanding = initUtmSource === "share" || initUtmCampaign === "max_card" || initUtmCampaign === "compare_link";',
            'var isTaxLanding = initUtmSource === "tax" || initUtmCampaign === "salary_to_tier";',
            "needsOwnConditionLanding = (isShareLanding || isTaxLanding) && !hasBudgetQuery;",
            "pristineLanding = needsOwnConditionLanding;",
            "if (typeof pristineLanding !== \"undefined\" && pristineLanding) return;",
            "if (bar && bar.classList && bar.classList.contains(\"show\")) sec = bar;",
            "var autoResultLanding = hasFilterQuery || needsOwnConditionLanding;",
            "landingFocusPending = autoResultLanding;",
            "if (needsOwnConditionLanding) showLandingGuide();",
            "curFilterCollapsed = autoResultLanding;",
            'if (autoResultLanding && __fw && __fw.style) __fw.style.transition = "none";',
            "if (landingFocusPending && (isFullLoaded || (typeof isLiteLoaded !== \"undefined\" && isLiteLoaded))) {",
            "setTimeout(focusLandingResult, 80);",
            "sec.scrollIntoView({ behavior: \"smooth\", block: \"start\" });",
            "guide.focus({ preventScroll: true });",
            "function showLandingGuide()",
            "function openConditionFromGuide()",
            "function focusLandingResult()",
        ]:
            self.assertIn(needle, self.app)
        if esprima is not None:
            esprima.parseScript(self.app)

    def test_auto_landing_never_fakes_input_complete(self):
        # 자동 랜딩 표시 경로(부트 블록·포커스 함수)는 collapseFilterPanel()/radarTrack()을 부르지 않는다
        def strip_comments(js):
            return "\n".join(re.sub(r"//.*$", "", ln) for ln in js.splitlines())

        boot = strip_comments(_extract_boot(bs.APP_JS_CODE))
        block = strip_comments(_extract_landing_block(bs.APP_JS_CODE))
        self.assertNotIn("collapseFilterPanel", boot)
        self.assertNotIn("radarTrack", boot)
        self.assertNotIn("collapseFilterPanel", block)
        self.assertNotIn("radarTrack", block)
        # renderAll의 첫 렌더 트리거는 포커스/스크롤만 예약한다
        m = re.search(r"if \(landingFocusPending && \(isFullLoaded.*?\n  \}", bs.APP_JS_CODE, re.S)
        self.assertIsNotNone(m)
        self.assertIn("focusLandingResult", m.group(0))
        self.assertNotIn("collapseFilterPanel", m.group(0))
        self.assertNotIn("radarTrack", m.group(0))

    def test_docs_describe_landing_honesty_and_presets(self):
        for needle in [
            "조건 쿼리(`cash`·`inc`·`mode`·`reg` 등)로 들어오는 결과 직행 링크",
            "이 자동 표시는 `input_start`·`input_complete`·`result_view`로 집계하지 않는다",
            "내 조건 10초 비교하기",
            "`compare_link`·`max_card`·단순 `utm_source=share`·`tax` 유입",
            "cash1_inc5_first",
            "기본 조건 예시",
            "주소창",
        ]:
            self.assertIn(needle, self.doc)


BOOT_SHIM_HEAD = r'''
function __El(id) {
  this.id = id; this.style = {}; this.value = ""; this.innerText = "";
  this.attrs = {}; this.classes = {};
  var self = this;
  this.classList = {
    toggle: function (c, on) { self.classes[c] = !!on; },
    add: function (c) { self.classes[c] = true; },
    remove: function (c) { self.classes[c] = false; },
    contains: function (c) { return !!self.classes[c]; }
  };
}
__El.prototype.setAttribute = function (k, v) { this.attrs[k] = String(v); };
__El.prototype.getAttribute = function (k) { return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; };
var __ids = {};
var document = { getElementById: function (id) { if (!__ids[id]) __ids[id] = new __El(id); return __ids[id]; } };
function URLSearchParams(q) {
  this._m = {};
  var s = String(q || "").replace(/^\?/, "");
  if (s) s.split("&").forEach(function (kv) {
    if (!kv) return;
    var i = kv.indexOf("=");
    var k = i === -1 ? kv : kv.slice(0, i);
    var v = i === -1 ? "" : kv.slice(i + 1);
    this._m[decodeURIComponent(k)] = decodeURIComponent(v);
  }, this);
}
URLSearchParams.prototype.get = function (k) { return Object.prototype.hasOwnProperty.call(this._m, k) ? this._m[k] : null; };
URLSearchParams.prototype.has = function (k) { return Object.prototype.hasOwnProperty.call(this._m, k); };
var __boot = { restored: 0, collapsedCalls: 0, tracked: 0, searchView: 0, summaryUpdates: 0, renders: 0 };
function restoreFilterState() { __boot.restored++; }
function loadCompareList() { return []; }
function rebuildMap() {}
function updateSggOptions() {}
function updateFavBadge() {}
function updateCompareBar() {}
function setView(v) { __boot.searchView++; }
function updateFilterSummary() { __boot.summaryUpdates++; }
function renderAll() { __boot.renders++; }
function collapseFilterPanel() { __boot.collapsedCalls++; }
function setTimeout(fn, ms) { return 0; }
var window = { radarTrack: function () { __boot.tracked++; } };
var curFilterCollapsed = false;
var landingFocusPending = false;
var needsOwnConditionLanding = false;
var pristineLanding = false;
function showLandingGuide() {
  var g = document.getElementById("landingGuide");
  if (g) g.classList.add("show");
}
'''


def _run_boot(search):
    ctx = quickjs.Context()
    ctx.eval('var location = { search: ' + json.dumps(search, ensure_ascii=False) + ' };')
    ctx.eval(BOOT_SHIM_HEAD)
    ctx.eval(_extract_boot(bs.APP_JS_CODE))
    return json.loads(ctx.eval(
        "JSON.stringify({"
        "collapsed: curFilterCollapsed, pending: landingFocusPending, needsOwn: needsOwnConditionLanding,"
        " pristine: pristineLanding,"
        " auto: (typeof autoResultLanding !== 'undefined') ? autoResultLanding : null,"
        " guideShown: __ids.landingGuide ? !!__ids.landingGuide.classes.show : false,"
        " boot: __boot })"
    ))


@unittest.skipIf(quickjs is None, "quickjs 없음")
class LandingBootClassificationTest(unittest.TestCase):
    def test_tax_cta_with_cash_inc_auto_opens_result(self):
        for qs in (
            "?mode=LIVE&reg=ALL&cash=20000&goal=MAX&houses=1&hh300=1&inc=6000&utm_source=tax&utm_campaign=salary_to_tier",
            "?mode=LIVE&reg=ALL&cash=20000&goal=MAX&houses=1&hh300=1&inc=0&utm_source=tax&utm_campaign=salary_to_tier",
            "?cash=20000&inc=6000&utm_source=tax&utm_campaign=salary_to_tier",
            "?inc=5000&cash=10000&first=1&utm_source=tax&utm_campaign=salary_to_tier",
        ):
            res = _run_boot(qs)
            self.assertTrue(res["collapsed"], qs)
            self.assertTrue(res["pending"], qs)
            self.assertFalse(res["needsOwn"], qs)
            self.assertFalse(res["guideShown"], qs)
            self.assertEqual(res["boot"]["restored"], 1)
            self.assertEqual(res["boot"]["renders"], 1)
            # 자동 랜딩은 input_complete(input_complete는 collapseFilterPanel 래퍼에서 기록)를 부르지 않는다
            self.assertEqual(res["boot"]["collapsedCalls"], 0, qs)
            self.assertEqual(res["boot"]["tracked"], 0, qs)
            # 조건이 URL에 있는 자동 결과 랜딩은 무입력 랜딩(pristine)이 아니다 — 주소·저장 조건을 평소처럼 유지한다
            self.assertFalse(res["pristine"], qs)

    def test_compare_link_without_cash_shows_guide_and_collapses_result(self):
        qs = "?mode=LIVE&reg=SEOUL&goal=MAX&hh300=1&utm_source=share&utm_campaign=compare_link"
        res = _run_boot(qs)
        self.assertTrue(res["collapsed"])
        self.assertTrue(res["pending"])
        self.assertTrue(res["needsOwn"])
        self.assertTrue(res["guideShown"])
        self.assertEqual(res["boot"]["collapsedCalls"], 0)
        self.assertEqual(res["boot"]["tracked"], 0)

    def test_max_card_and_simple_share_show_guide_without_expanded_form(self):
        for qs in (
            "?utm_source=share&utm_campaign=max_card",
            "?utm_source=share",
            "?utm_source=tax",
            "?utm_campaign=salary_to_tier",
        ):
            res = _run_boot(qs)
            self.assertTrue(res["collapsed"], qs)
            self.assertTrue(res["pending"], qs)
            self.assertTrue(res["needsOwn"], qs)
            self.assertTrue(res["guideShown"], qs)
            self.assertEqual(res["boot"]["collapsedCalls"], 0, qs)
            self.assertEqual(res["boot"]["tracked"], 0, qs)
            # 무입력 share·tax 랜딩은 사용자가 조건을 건드리기 전까지 주소창·저장 조건을 기본값으로 덮지 않는다
            self.assertTrue(res["pristine"], qs)

    def test_detail_and_seo_list_cta_auto_open_result_without_guide(self):
        for qs in (
            "?mode=LIVE&reg=SEOUL&cash=276400&goal=MAX&hh300=1&utm_source=apt_detail&utm_campaign=detail_to_tier",
            "?mode=LIVE&reg=SEOUL&cash=30000&goal=MAX&houses=1&hh300=1&inc=0&first=1&utm_source=seo_list&utm_campaign=budget_region_landing",
        ):
            res = _run_boot(qs)
            self.assertTrue(res["collapsed"], qs)
            self.assertTrue(res["pending"], qs)
            self.assertFalse(res["needsOwn"], qs)
            self.assertFalse(res["guideShown"], qs)

    def test_direct_and_threads_keep_existing_expanded_form(self):
        for qs in ("", "?radar_self=1", "?utm_source=threads"):
            res = _run_boot(qs)
            self.assertFalse(res["collapsed"], qs)
            self.assertFalse(res["pending"], qs)
            self.assertFalse(res["needsOwn"], qs)
            self.assertFalse(res["guideShown"], qs)
            self.assertEqual(res["boot"]["renders"], 1, qs)
            self.assertFalse(res["pristine"], qs)

    def test_search_query_still_opens_search_view(self):
        res = _run_boot("?q=%EB%9E%98%EB%AF%B8%EC%95%88&vt=1")
        self.assertEqual(res["boot"]["searchView"], 1)
        self.assertFalse(res["pending"])
        self.assertFalse(res["collapsed"])


FOCUS_SHIM = r'''
var __calls = { focus: [], scroll: [], filterCollapsed: [] };
function __El(id) {
  this.id = id; this.style = {}; this.value = ""; this.innerText = "";
  this.attrs = {}; this.classes = {};
  var self = this;
  this.classList = {
    toggle: function (c, on) { self.classes[c] = !!on; },
    add: function (c) { self.classes[c] = true; },
    remove: function (c) { self.classes[c] = false; },
    contains: function (c) { return !!self.classes[c]; }
  };
  this.focus = function (opts) { __calls.focus.push([id, !!(opts && opts.preventScroll)]); };
  this.scrollIntoView = function (arg) { __calls.scroll.push([id, (arg && arg.behavior) ? arg.behavior : String(arg)]); };
}
__El.prototype.setAttribute = function (k, v) { this.attrs[k] = String(v); };
__El.prototype.getAttribute = function (k) { return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; };
var __ids = {};
var document = { getElementById: function (id) { if (!__ids[id]) __ids[id] = new __El(id); return __ids[id]; } };
var curFilterCollapsed = true;
var needsOwnConditionLanding = false;
function setFilterCollapsed(c) { curFilterCollapsed = !!c; __calls.filterCollapsed.push(!!c); }
'''


@unittest.skipIf(quickjs is None, "quickjs 없음")
class LandingFocusBehaviorTest(unittest.TestCase):
    def test_focus_landing_result_scrolls_to_grade_card_for_budget_landing(self):
        ctx = quickjs.Context()
        ctx.eval(FOCUS_SHIM)
        ctx.eval(_extract_landing_block(bs.APP_JS_CODE))
        ctx.eval("needsOwnConditionLanding = false; focusLandingResult();")
        calls = json.loads(ctx.eval("JSON.stringify(__calls)"))
        self.assertEqual(calls["focus"], [["flexCard", True]])
        self.assertEqual(calls["scroll"], [["listSection", "smooth"]])
        self.assertEqual(ctx.eval('document.getElementById("flexCard").getAttribute("tabindex")'), "-1")

    def test_focus_landing_result_keeps_presets_in_view_for_no_cash_share_landing(self):
        ctx = quickjs.Context()
        ctx.eval(FOCUS_SHIM)
        ctx.eval(_extract_landing_block(bs.APP_JS_CODE))
        ctx.eval("needsOwnConditionLanding = true; focusLandingResult();")
        calls = json.loads(ctx.eval("JSON.stringify(__calls)"))
        # 스크롤하지 않고(첫 화면의 프리셋·안내 유지) 안내로 포커스만 이동
        self.assertEqual(calls["scroll"], [])
        self.assertEqual(calls["focus"], [["landingGuide", True]])
        self.assertEqual(ctx.eval('document.getElementById("landingGuide").getAttribute("tabindex")'), "-1")

    def test_focus_landing_result_starts_at_summary_bar_when_it_is_shown(self):
        ctx = quickjs.Context()
        ctx.eval(FOCUS_SHIM)
        ctx.eval(_extract_landing_block(bs.APP_JS_CODE))
        # 조건 요약 바(조건 변경 버튼)가 보이면 거기부터 — 요약 + 등급 카드가 첫 화면에 함께 온다
        ctx.eval('document.getElementById("filterSummaryBar").classList.add("show"); needsOwnConditionLanding = false; focusLandingResult();')
        calls = json.loads(ctx.eval("JSON.stringify(__calls)"))
        self.assertEqual(calls["focus"], [["flexCard", True]])
        self.assertEqual(calls["scroll"], [["filterSummaryBar", "smooth"]])

    def test_show_guide_and_open_condition_from_guide(self):
        ctx = quickjs.Context()
        ctx.eval(FOCUS_SHIM)
        ctx.eval(_extract_landing_block(bs.APP_JS_CODE))
        ctx.eval("showLandingGuide();")
        self.assertTrue(ctx.eval('document.getElementById("landingGuide").classList.contains("show")'))
        # 저장 조건이 없는 첫 방문이면 기본 조건 예시 문구를 보여 준다
        self.assertEqual(ctx.eval('document.getElementById("landingGuideExample").style.display'), "")
        ctx.eval("openConditionFromGuide();")
        calls = json.loads(ctx.eval("JSON.stringify(__calls)"))
        self.assertEqual(calls["filterCollapsed"], [False])
        self.assertEqual(ctx.eval("curFilterCollapsed"), False)
        self.assertEqual(calls["scroll"], [["filterPanel", "smooth"]])

    def test_guide_example_note_hidden_when_saved_condition_exists(self):
        ctx = quickjs.Context()
        ctx.eval(FOCUS_SHIM)
        ctx.eval(_extract_landing_block(bs.APP_JS_CODE))
        # 저장 조건이 있으면 아래 카드는 방문자 자신의 저장 조건 기준이므로 예시 문구를 숨긴다
        ctx.eval('var localStorage = { getItem: function (k) { return k === "jikno_filter_state" ? "{}" : null; } }; showLandingGuide();')
        self.assertEqual(ctx.eval('document.getElementById("landingGuideExample").style.display'), "none")
        self.assertTrue(ctx.eval('document.getElementById("landingGuide").classList.contains("show")'))


@unittest.skipIf(quickjs is None, "quickjs 없음")
class PristineLandingUrlTest(unittest.TestCase):
    """무입력 share·tax 랜딩 첫 화면은 사용자가 조건을 건드리기 전까지 주소·저장 조건을 기본값으로 덮지 않는다."""

    def _run(self, search, body):
        from test_first_home_ltv import _run_filter  # type: ignore

        setup = (
            'var location = { search: ' + json.dumps(search) + ', origin: "x", pathname: "/" };'
            'var history = { replaceState: function (a, b, url) { __out.lastUrl = url; } };'
        )
        return _run_filter(setup, body)

    def test_pristine_share_landing_keeps_url_and_storage_clean_until_engaged(self):
        body = r'''
        restoreFilterState();
        pristineLanding = true;
        __out.cond = { cash: curCash, inc: curIncome };
        saveFilterState();
        __out.cleanSaved = localStorage.getItem("jikno_filter_state");
        __out.cleanUrl = __out.lastUrl || null;
        pristineLanding = false;
        saveFilterState();
        __out.afterUrl = __out.lastUrl;
        __out.savedAfter = JSON.parse(localStorage.getItem("jikno_filter_state"));
        '''
        res = self._run("?utm_source=share&utm_campaign=max_card", body)
        # 디폴트 효과: 기본 조건은 현금 2억 · 연봉 6천(가장 흔한 조건) — 빈칸이 아니라 미리 채워진 상태
        self.assertEqual(res["cond"]["cash"], 20000)
        # 사용자가 조건을 건드리기 전: 저장 조건도 주소창도 그대로다 (새로고침해도 안내·프리셋 랜딩 유지)
        self.assertIsNone(res["cleanSaved"])
        self.assertIsNone(res["cleanUrl"])
        # 조건을 건드린 뒤에는 평소처럼 현재 조건이 주소에 쓰인다
        self.assertIn("utm_source=share", res["afterUrl"])
        self.assertIn("cash=20000", res["afterUrl"])
        self.assertIn("inc=6000", res["afterUrl"])
        self.assertEqual(res["savedAfter"]["cash"], 20000)

    def test_pristine_flag_off_keeps_old_behaviour(self):
        body = r'''
        restoreFilterState();
        saveFilterState();
        __out.lastUrl = __out.lastUrl || null;
        '''
        res = self._run("?utm_source=share&utm_campaign=max_card", body)
        # 기본값(pristineLanding 없음/false)에서는 기존과 같이 주소·저장 조건을 갱신한다
        self.assertIn("cash=20000", res["lastUrl"])


@unittest.skipIf(quickjs is None, "quickjs 없음")
class UrlQueryOverridesLocalStorageTest(unittest.TestCase):
    def _run(self, search, saved):
        from test_first_home_ltv import _run_filter  # type: ignore

        setup = (
            'var location = { search: ' + json.dumps(search) + ', origin: "x", pathname: "/" };'
            'var history = { replaceState: function (a, b, url) { __out.lastUrl = url; } };'
        )
        if saved is not None:
            setup += 'localStorage.setItem("jikno_filter_state", ' + json.dumps(json.dumps(saved)) + ');'
        body = r'''
        restoreFilterState();
        __out.parsed = { mode: curMode, reg: curRegion, cash: curCash, inc: curIncome, houses: curHouses, first: curFirstHome, hh300: !!curHh300 };
        '''
        return _run_filter(setup, body)["parsed"]

    def test_url_values_override_saved_condition(self):
        saved = {"mode": "GAP", "reg": "SEOUL", "cash": 50000, "goal": "MAX", "inc": 10000, "net": 0, "houses": 3, "first": 0, "hh300": 1}
        p = self._run("?mode=LIVE&reg=BUSAN&cash=10000&inc=5000&first=1&hh300=0", saved)
        self.assertEqual(p["mode"], "LIVE")
        self.assertEqual(p["reg"], "BUSAN")
        self.assertEqual(p["cash"], 10000)
        self.assertEqual(p["inc"], 5000)
        self.assertEqual(p["first"], 1)
        self.assertEqual(p["houses"], 1)  # 생애최초는 무주택 기준
        self.assertFalse(p["hh300"])

    def test_url_first_zero_and_tax_brief_override_saved_first_home(self):
        saved = {"mode": "LIVE", "reg": "ALL", "cash": 50000, "goal": "MAX", "inc": 10000, "net": 0, "houses": 1, "first": 1, "hh300": 1}
        p = self._run("?cash=20000&inc=6000&first=0", saved)
        self.assertEqual(p["cash"], 20000)
        self.assertEqual(p["inc"], 6000)
        self.assertEqual(p["first"], 0)
        self.assertEqual(p["houses"], 1)
        # 첫 파라미터가 없는 tax CTA 는 URL의 cash·inc를 쓰고 나머지는 저장 조건을 이어받는다
        p2 = self._run("?cash=10000&inc=5000&utm_source=tax&utm_campaign=salary_to_tier", saved)
        self.assertEqual(p2["cash"], 10000)
        self.assertEqual(p2["inc"], 5000)
        self.assertEqual(p2["first"], 1)

    def test_saved_condition_used_when_url_has_no_condition(self):
        saved = {"mode": "GAP", "reg": "BUSAN", "cash": 42000, "goal": "MAX", "inc": 8000, "net": 0, "houses": 2, "first": 0, "hh300": 0}
        p = self._run("?utm_source=share&utm_campaign=max_card", saved)
        self.assertEqual(p["mode"], "GAP")
        self.assertEqual(p["reg"], "BUSAN")
        self.assertEqual(p["cash"], 42000)
        self.assertEqual(p["inc"], 8000)
        self.assertEqual(p["houses"], 2)
        self.assertFalse(p["hh300"])

    def test_cash_zero_in_url_is_kept(self):
        saved = {"mode": "LIVE", "reg": "ALL", "cash": 30000, "goal": "MAX", "inc": 10000, "net": 0, "houses": 1, "first": 0, "hh300": 1}
        p = self._run("?cash=0&inc=0", saved)
        self.assertEqual(p["cash"], 0)
        self.assertEqual(p["inc"], 0)

    def test_first_home_preset_query_with_houses_zero_is_mujutak_first_home(self):
        # 앱의 주택 수 버튼은 1=무주택·1주택이라, houses=0 무주택 생애최초 쿼리도 first=1·houses=1(무주택 기준)로 정리된다
        saved = {"mode": "LIVE", "reg": "ALL", "cash": 30000, "goal": "MAX", "inc": 10000, "net": 0, "houses": 2, "first": 0, "hh300": 1}
        p = self._run("?cash=10000&inc=5000&first=1&houses=0", saved)
        self.assertEqual(p["cash"], 10000)
        self.assertEqual(p["inc"], 5000)
        self.assertEqual(p["first"], 1)
        self.assertEqual(p["houses"], 1)


if __name__ == "__main__":
    unittest.main()
