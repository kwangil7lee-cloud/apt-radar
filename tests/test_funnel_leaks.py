"""2027-01-01 내집컷 전환 누수 4곳 개선 검증.

- share_click 이벤트: /api/event 허용 목록·문서·공유 버튼마다 slot/kind만 전송(단지명·금액 없음)
- utm_source=share 유입: 첫 화면 안내 1줄 훅(`방금 본 단지·성적표와 내 조건 3초 비교하기`)과 CTA 문구 교체
- utm_source=youtube 프리셋 딥링크: `?preset=` 값을 URL cash·inc처럼 우선 적용, 안내 1줄(`영상에서 본 조건이 미리 채워져 있어요` + `내 숫자로 바꿔보기`)
- 모두이사 CPA 배너: 결과 시트 하단은 slot=imjang_below, 내집 분석 갈아타기 아래는 slot=myhome_tradeup_below

실행: python3 -m unittest tests.test_funnel_leaks -v  (저장소 루트에서)
"""
import json
import os
import re
import sys
import unittest
from datetime import datetime, timedelta, timezone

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

try:
    from playwright.sync_api import sync_playwright  # type: ignore
except Exception:  # pragma: no cover
    sync_playwright = None

DIST = os.path.join(REPO_ROOT, "dist")
EVENT_JS = os.path.join(REPO_ROOT, "functions", "api", "event.js")
DOC = os.path.join(REPO_ROOT, "docs", "analytics-events.md")
KST = timezone(timedelta(hours=9))


def _slice(js, start, end):
    s = js.index(start)
    e = js.index(end, s)
    return js[s:e]


def _preset_code(js):
    return _slice(js, "var QUICK_PRESETS = {", "function syncQuickPresets() {")


class FunnelLeaksStaticTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.index = f.read()
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            cls.app = f.read()
        with open(os.path.join(REPO_ROOT, "build_site.py"), encoding="utf-8-sig") as f:
            cls.src = f.read()
        with open(EVENT_JS, encoding="utf-8") as f:
            cls.event_js = f.read()
        with open(DOC, encoding="utf-8") as f:
            cls.doc = f.read()

    def test_app_js_matches_build_and_parses(self):
        self.assertEqual(self.app, bs.APP_JS_CODE)
        if esprima is not None:
            esprima.parseScript(self.app)
            esprima.parseScript(self.event_js.replace("export async function", "async function"))

    def test_share_click_allowlisted_and_documented(self):
        m = re.search(r"const EVENTS = new Set\(\[(.*?)\]\);", self.event_js, re.S)
        events = re.findall(r'"([a-z0-9_]+)"', m.group(1))
        self.assertIn("share_click", events)
        self.assertEqual(len(events), len(set(events)))
        self.assertIn("이벤트 31개", self.doc)
        self.assertIn("| `share_click` |", self.doc)
        self.assertIn("`slot`", self.doc)
        self.assertIn("`kind`", self.doc)

    def test_track_share_click_sends_slot_and_kind_only(self):
        start = self.app.index("function trackShareClick(slot, kind) {")
        block = self.app[start:self.app.index("\n}\n", start) + 3]
        self.assertIn('window.radarTrack("share_click", { slot: slot, kind: kind })', block)
        for banned in ("cash", "inc", "name", "price", "amount", "grade", "sgg"):
            self.assertNotIn(banned, block.lower())

    def test_every_share_button_calls_share_click(self):
        js = self.app
        checks = [
            ("function copyConditionLink()", 'trackShareClick("condition", "copy_link")'),
            ("function shareSheetLink()", 'trackShareClick("sheet", "copy_link")'),
            ("function saveFlexReportImage()", 'trackShareClick("flex_report", "save_image")'),
            ("function shareFlexReport()", 'trackShareClick("flex_report", "share_image")'),
            ("function copyFlexReportText(withLink)", 'trackShareClick("flex_report", withLink ? "copy_link" : "copy_text")'),
            ("function copyFlexCompareLink()", 'trackShareClick("flex_compare", "copy_link")'),
            ("function copyConditionSummary()", 'trackShareClick("summary", "copy_link")'),
            ("function v2aRankSaveImage()", 'trackShareClick("rank_card", "save_image")'),
            ("function v2aRankShareLink()", 'trackShareClick("rank_card", "share_link")'),
        ]
        for fn, needle in checks:
            start = js.index(fn)
            nxt = js.find("\nfunction ", start + 10)
            block = js[start:nxt if nxt != -1 else len(js)]
            self.assertIn(needle, block, fn)
        # v2aLink('copycond') 조건 링크 복사도 같은 슬롯으로 집계
        start = js.index('if (kind === "copycond") {')
        self.assertIn('trackShareClick("condition", "copy_link")', js[start:start + 400])
        # 슬롯·종류 값은 서버 허용 형식(영소문자·숫자·_)만 쓴다
        for slot, kind in re.findall(r'trackShareClick\("([a-z_]+)",\s*([^)]+)\)', js):
            self.assertRegex(slot, r"^[a-z0-9_]{1,32}$")
            for k in re.findall(r'"([a-z_]+)"', kind):
                self.assertRegex(k, r"^[a-z0-9_]{1,32}$")

    def test_landing_guide_hooks_for_share_and_youtube(self):
        self.assertIn('<p class="lg-desc" id="landingGuideDesc">', self.index)
        self.assertIn('<p class="lg-desc" id="landingGuideDesc">', self.src)
        self.assertIn('<span class="lg-title">내 조건 10초 비교하기</span>', self.index)
        block = _slice(self.app, "// ── share·tax 유입 랜딩 보강 ──", "function onSubFilterChange() {")
        for needle in (
            "방금 본 단지·성적표와 내 조건 3초 비교하기",
            "내 조건으로 비교하기",
            "영상에서 본 조건이 미리 채워져 있어요",
            "내 숫자로 바꿔보기",
            "내 현금·연봉만 바꾸면 바로 내 등급 성적표가 나와요.",
            "landingGuideDesc",
        ):
            self.assertIn(needle, block, needle)
        # 유입별 안내는 표시만 바꾸고 집계 이벤트를 만들지 않는다
        self.assertNotIn("radarTrack", "\n".join(re.sub(r"//.*$", "", ln) for ln in block.splitlines()))
        # 유튜브 프리셋 안내도 첫 화면 안내로 포커스·스크롤 없이 유지
        focus = _slice(self.app, "function focusLandingResult() {", "function onSubFilterChange() {")
        self.assertIn('typeof ytPresetLanding !== "undefined" && ytPresetLanding', focus)

    def test_preset_param_resolver_aliases(self):
        code = _preset_code(self.app)
        self.assertIn("var PRESET_PARAM_ALIASES = {", code)
        self.assertIn("cash3_inc9: { cash: 30000, inc: 9000 }", code)
        self.assertIn("cash3_inc10: { cash: 30000, inc: 10000 }", code)
        self.assertIn("function resolvePresetParam(key)", code)
        self.assertIn("Object.prototype.hasOwnProperty.call(QUICK_CASH_STRIP, key)", code)
        boot = self.app[self.app.index('var initQ = new URLSearchParams(location.search).get("q");'):]
        for needle in (
            'var initPresetKey = String(initParams.get("preset") || "").trim().toLowerCase();',
            'var hasPresetQuery = !!(initPresetKey && typeof resolvePresetParam === "function" && resolvePresetParam(initPresetKey));',
            'var ytPresetLanding = initUtmSource === "youtube" && (hasPresetQuery || hasBudgetQuery);',
            "if (ytPresetLanding) showLandingGuide();",
        ):
            self.assertIn(needle, boot)
        # 무입력 랜딩(share·tax)의 기존 조건은 그대로
        self.assertIn("needsOwnConditionLanding = (isShareLanding || isTaxLanding) && !hasBudgetQuery;", self.app)

    def test_docs_describe_youtube_preset_and_share_hook(self):
        for needle in (
            "`preset`",
            "cash3_inc9",
            "영상에서 본 조건 미리 채움",
            "방금 본 단지·성적표와 내 조건 3초 비교하기",
            "myhome_tradeup_below",
            "#v2aLandingBand",
        ):
            self.assertIn(needle, self.doc, needle)

    def test_v2a_latest_home_landing_band_markup_and_css(self):
        # 2027-01-01 후속: 유튜브 프리셋·공유 유입도 구버전('2027, 내 현금 컷부터 다시')이 아니라 최신 V2-A 홈 + 상단 1줄 안내 띠로 연다
        for html in (self.index, self.src):
            self.assertIn('<button type="button" class="v2a-lband" id="v2aLandingBand" onclick="v2aBandGo()" hidden>', html)
            self.assertIn('<span id="v2aLandingBandTxt"></span>', html)
            self.assertIn('<span class="v2a-lband-act" id="v2aLandingBandAct" hidden></span>', html)
            self.assertIn('<span class="v2a-lband-go" aria-hidden="true">→</span>', html)
        # 띠는 V2-A 홈 헤더 바로 아래·신호등 바 위
        home = self.index[self.index.index('id="v2aHome"'):self.index.index('<div class="dark-hero">')]
        self.assertLess(home.index('</header>'), home.index('id="v2aLandingBand"'))
        self.assertLess(home.index('id="v2aLandingBand"'), home.index('id="v2aSigBar"'))
        for needle in (
            ".v2a-lband { flex: 0 0 auto; display: flex; align-items: center; gap: 8px; width: 100%;",
            "background: linear-gradient(180deg, #FFF8EF 0%, #FBEADB 100%);",
            ".v2a-lband[hidden] { display: none !important; }",
            ".v2a-lband-txt { flex: 1 1 auto; min-width: 0; font-size: 12.5px; font-weight: 800;",
            ".v2a-lband-act { display: inline-block; white-space: nowrap; }",
            "body.v2a-preset .v2a-hero-first { display: none; }",
            "body.v2a-preset .v2a-hero-return { display: flex; }",
        ):
            self.assertIn(needle, self.index, needle)
        app = self.app
        for needle in (
            'var isSalaryLanding = initUtmSource === "salary";',
            "var v2aSoftLanding = isShareLanding || isTaxLanding || isSalaryLanding || ytPresetLanding;",
            'if (typeof v2aSoftLanding !== "undefined" && v2aSoftLanding) return !(typeof initQ !== "undefined" && initQ);',
            "function v2aLandingCond()",
            "function v2aLandingConsume()",
            "function v2aRenderLandingBand()",
            "function v2aBandGo()",
            'document.body.classList.toggle("v2a-preset", isPreset);',
            'if (!(typeof v2aHomeActive === "function" && v2aHomeActive())) {',
            'try { if (typeof landingFocusPending !== "undefined") landingFocusPending = false; } catch (eLF) {}',
        ):
            self.assertIn(needle, app, needle)


EVENT_SHIM_JS = r'''
function Response(body, init) {
  this._body = typeof body === "string" ? body : String(body);
  this.status = (init && init.status) || 200;
  this.headers = (init && init.headers) || {};
}
function URL(u) { this.host = ""; this.searchParams = { get: function () { return null; } }; }
function TextEncoder() {}
TextEncoder.prototype.encode = function (str) {
  var out = [];
  for (var i = 0; i < str.length; i++) { out.push(str.charCodeAt(i) & 0x7f); }
  return new Uint8Array(out);
};
var crypto = { subtle: { digest: function () { return Promise.resolve(new Uint8Array(12).fill(7)); } } };
function makeKV() {
  var store = {};
  return {
    get: function (k) { return Promise.resolve(Object.prototype.hasOwnProperty.call(store, k) ? store[k] : null); },
    put: function (k, v) { store[k] = String(v); return Promise.resolve(); },
    _store: store
  };
}
var __env = { RADAR_EVENTS: makeKV() };
var __out = null;
'''


@unittest.skipIf(quickjs is None, "quickjs 없음")
class ShareClickEventApiTest(unittest.TestCase):
    def _post(self, payload):
        with open(EVENT_JS, encoding="utf-8") as f:
            src = re.sub(r"^\s*export\s+", "", f.read(), flags=re.M)
        ctx = quickjs.Context()
        ctx.eval(EVENT_SHIM_JS)
        ctx.eval(src)
        ctx.eval("var __payload = " + json.dumps(payload, ensure_ascii=False) + ";")
        ctx.eval(
            r'''
            var __req = {
              url: "https://apt-radar-5gh.pages.dev/api/event",
              headers: { get: function (k) { return k === "origin" ? "https://apt-radar-5gh.pages.dev" : null; } },
              text: function () { return Promise.resolve(JSON.stringify(__payload)); }
            };
            onRequestPost({ request: __req, env: __env }).then(function (res) {
              __out = JSON.stringify({ status: res.status, body: JSON.parse(res._body), store: __env.RADAR_EVENTS._store });
            }).catch(function (e) { __out = JSON.stringify({ error: String(e) }); });
            '''
        )
        for _ in range(200):
            if ctx.eval("__out !== null"):
                break
            if not ctx.execute_pending_job():
                break
        out = ctx.eval("__out")
        self.assertTrue(out, "event.js 핸들러가 끝나지 않았습니다")
        return json.loads(out)

    def test_share_click_stored_with_slot_and_kind(self):
        today = datetime.now(KST).strftime("%Y-%m-%d")
        res = self._post({
            "event": "share_click", "source": "share", "device": "mobile", "anon": "anon-share-1",
            "props": {"slot": "flex_report", "kind": "share_image"},
        })
        self.assertEqual(res["status"], 202, res)
        self.assertTrue(res["body"]["stored"])
        store = res["store"]
        self.assertEqual(store["cnt:%s:share_click" % today], "1")
        self.assertEqual(store["ucnt:%s:share_click" % today], "1")
        self.assertEqual(store["cnt:%s:share_click:slot:flex_report" % today], "1")
        self.assertEqual(store["cnt:%s:share_click:kind:share_image" % today], "1")
        self.assertEqual(store["cnt:%s:share_click:src:share" % today], "1")

    def test_share_click_drops_amount_and_name_props(self):
        today = datetime.now(KST).strftime("%Y-%m-%d")
        res = self._post({
            "event": "share_click", "source": "direct", "device": "mobile", "anon": "anon-share-2",
            "props": {"slot": "condition", "kind": "copy_link", "cash": "50000", "name": "헬리오시티"},
        })
        self.assertEqual(res["status"], 202)
        for key in res["store"]:
            low = key.lower()
            for banned in (":cash", ":name", "50000", "헬리오"):
                self.assertNotIn(banned, low, key)


BOOT_SHIM_HEAD = None


def _boot_shim():
    from test_landing_funnel import BOOT_SHIM_HEAD as SHIM  # type: ignore
    return SHIM


def _run_boot(search):
    ctx = quickjs.Context()
    ctx.eval('var location = { search: ' + json.dumps(search, ensure_ascii=False) + ' };')
    ctx.eval(_boot_shim())
    ctx.eval(_preset_code(bs.APP_JS_CODE))
    ctx.eval(bs.APP_JS_CODE[bs.APP_JS_CODE.index('var initQ = new URLSearchParams(location.search).get("q");'):])
    return json.loads(ctx.eval(
        "JSON.stringify({"
        "collapsed: curFilterCollapsed, pending: landingFocusPending, needsOwn: needsOwnConditionLanding,"
        " pristine: pristineLanding, yt: (typeof ytPresetLanding !== 'undefined') ? ytPresetLanding : null,"
        " hasPreset: (typeof hasPresetQuery !== 'undefined') ? hasPresetQuery : null,"
        " hasFilter: (typeof hasFilterQuery !== 'undefined') ? hasFilterQuery : null,"
        " auto: (typeof autoResultLanding !== 'undefined') ? autoResultLanding : null,"
        " guideShown: __ids.landingGuide ? !!__ids.landingGuide.classes.show : false,"
        " boot: __boot })"
    ))


@unittest.skipIf(quickjs is None, "quickjs 없음")
class YoutubePresetBootTest(unittest.TestCase):
    def test_youtube_preset_opens_result_with_preset_notice(self):
        res = _run_boot("?utm_source=youtube&utm_campaign=yt_daily_20261231&preset=cash3_inc9")
        self.assertTrue(res["hasPreset"])
        self.assertTrue(res["hasFilter"])
        self.assertTrue(res["yt"])
        self.assertFalse(res["needsOwn"])
        self.assertFalse(res["pristine"])
        self.assertTrue(res["auto"])
        self.assertTrue(res["collapsed"])
        self.assertTrue(res["guideShown"])
        # 자동 랜딩은 입력 이벤트를 만들지 않는다
        self.assertEqual(res["boot"]["tracked"], 0)

    def test_youtube_alias_and_cash_strip_presets_are_accepted(self):
        for key in ("cash3_inc9", "cash3_inc10", "cash1_inc5_first", "cash2_inc6", "cash20"):
            res = _run_boot("?utm_source=youtube&preset=" + key)
            self.assertTrue(res["hasPreset"], key)
            self.assertTrue(res["yt"], key)
            self.assertTrue(res["guideShown"], key)
        # 없는 프리셋 키는 무시 — 일반 유튜브 유입(안내·자동 펼침 없음) 그대로
        res = _run_boot("?utm_source=youtube&preset=no_such_preset")
        self.assertFalse(res["hasPreset"])
        self.assertFalse(res["hasFilter"])
        self.assertFalse(res["yt"])
        self.assertFalse(res["guideShown"])
        self.assertFalse(res["collapsed"])

    def test_youtube_cash_inc_link_also_shows_preset_notice(self):
        res = _run_boot("?utm_source=youtube&cash=30000&inc=9000")
        self.assertTrue(res["yt"])
        self.assertTrue(res["guideShown"])
        self.assertTrue(res["collapsed"])

    def test_plain_youtube_visit_unchanged_and_share_landing_unchanged(self):
        res = _run_boot("?utm_source=youtube&utm_campaign=yt_daily_20261231")
        self.assertFalse(res["yt"])
        self.assertFalse(res["collapsed"])
        self.assertFalse(res["guideShown"])
        share = _run_boot("?utm_source=share&utm_campaign=max_card")
        self.assertTrue(share["needsOwn"])
        self.assertTrue(share["pristine"])
        self.assertTrue(share["guideShown"])
        self.assertFalse(share["yt"])


@unittest.skipIf(quickjs is None, "quickjs 없음")
class PresetParamRestoreTest(unittest.TestCase):
    def _run(self, search, body, saved=None):
        from test_first_home_ltv import _run_filter  # type: ignore
        setup = (
            'var location = { search: ' + json.dumps(search) + ', origin: "x", pathname: "/" };'
            'var history = { replaceState: function (a, b, url) { __out.lastUrl = url; } };'
        )
        if saved is not None:
            setup += 'localStorage.setItem("jikno_filter_state", ' + json.dumps(json.dumps(saved)) + ');'
        setup += "\n" + _preset_code(bs.APP_JS_CODE) + "\n"
        return _run_filter(setup, body)

    BODY = r'''
        restoreFilterState();
        __out.parsed = { cash: curCash, inc: curIncome, first: curFirstHome, houses: curHouses };
    '''

    def test_preset_alias_overrides_saved_condition(self):
        saved = {"mode": "LIVE", "reg": "ALL", "cash": 50000, "goal": "MAX", "inc": 10000, "net": 0, "houses": 2, "first": 0, "hh300": 1}
        res = self._run("?utm_source=youtube&preset=cash3_inc9", self.BODY, saved)
        self.assertEqual(res["parsed"]["cash"], 30000)
        self.assertEqual(res["parsed"]["inc"], 9000)
        self.assertEqual(res["parsed"]["houses"], 2)

    def test_first_home_preset_sets_mujutak(self):
        res = self._run("?utm_source=youtube&preset=cash1_inc5_first", self.BODY, None)
        self.assertEqual(res["parsed"]["cash"], 10000)
        self.assertEqual(res["parsed"]["inc"], 5000)
        self.assertEqual(res["parsed"]["first"], 1)
        self.assertEqual(res["parsed"]["houses"], 1)

    def test_explicit_cash_inc_wins_over_preset(self):
        res = self._run("?preset=cash3_inc8&cash=12345", self.BODY, None)
        self.assertEqual(res["parsed"]["cash"], 12345)
        self.assertEqual(res["parsed"]["inc"], 8000)

    def test_cash_strip_preset_keeps_saved_income(self):
        saved = {"mode": "LIVE", "reg": "ALL", "cash": 30000, "goal": "MAX", "inc": 7000, "net": 0, "houses": 1, "first": 0, "hh300": 1}
        res = self._run("?utm_source=youtube&preset=cash20", self.BODY, saved)
        self.assertEqual(res["parsed"]["cash"], 200000)
        self.assertEqual(res["parsed"]["inc"], 7000)

    def test_unknown_preset_is_ignored(self):
        saved = {"mode": "LIVE", "reg": "ALL", "cash": 42000, "goal": "MAX", "inc": 8000, "net": 0, "houses": 1, "first": 0, "hh300": 1}
        res = self._run("?utm_source=youtube&preset=unknown_key", self.BODY, saved)
        self.assertEqual(res["parsed"]["cash"], 42000)
        self.assertEqual(res["parsed"]["inc"], 8000)


@unittest.skipIf(quickjs is None, "quickjs 없음")
class LandingGuideTextAndCpaSlotRuntimeTest(unittest.TestCase):
    def _landing_ctx(self):
        from test_landing_funnel import FOCUS_SHIM, _extract_landing_block  # type: ignore
        ctx = quickjs.Context()
        ctx.eval(FOCUS_SHIM)
        ctx.eval(_extract_landing_block(bs.APP_JS_CODE))
        # 쿼리 선택자 대신 제목 노드를 따로 둔 최소 DOM 흉내
        ctx.eval(
            'document.getElementById("landingGuide").querySelector = function (sel) {'
            ' return sel === ".lg-title" ? document.getElementById("__lgTitle") : null; };'
            'function shortCashText(v) { return v === 30000 ? "3억" : String(v); }'
            'function shortIncomeText(v) { return v === 9000 ? "연봉 9천만" : String(v); }'
            'var curCash = 30000, curIncome = 9000;'
        )
        return ctx

    def test_youtube_preset_guide_swaps_hook_and_cta(self):
        ctx = self._landing_ctx()
        ctx.eval("ytPresetLanding = true; isShareLanding = false; showLandingGuide();")
        self.assertEqual(ctx.eval('document.getElementById("__lgTitle").textContent'), "영상에서 본 조건이 미리 채워져 있어요")
        self.assertEqual(ctx.eval('document.getElementById("landingGuideCta").textContent'), "내 숫자로 바꿔보기")
        desc = ctx.eval('document.getElementById("landingGuideDesc").textContent')
        self.assertIn("현금 3억 · 연봉 9천만으로", desc)
        self.assertIn("연봉 9천만으로 미리 채웠어요", desc)
        self.assertIn("내 현금·연봉만 바꾸면 바로 내 등급 성적표가 나와요.", desc)
        self.assertEqual(ctx.eval('document.getElementById("landingGuideExample").style.display'), "none")
        self.assertTrue(ctx.eval('document.getElementById("landingGuide").classList.contains("show")'))

    def test_share_landing_guide_swaps_hook_keeps_cta(self):
        ctx = self._landing_ctx()
        ctx.eval("ytPresetLanding = false; isShareLanding = true; showLandingGuide();")
        self.assertEqual(ctx.eval('document.getElementById("__lgTitle").textContent'), "방금 본 단지·성적표와 내 조건 3초 비교하기")
        self.assertEqual(ctx.eval('document.getElementById("landingGuideCta").textContent'), "내 조건으로 비교하기")
        desc = ctx.eval('document.getElementById("landingGuideDesc").textContent')
        self.assertIn("3초 만에", desc)
        self.assertTrue(ctx.eval('document.getElementById("landingGuide").classList.contains("show")'))

    def test_tax_and_default_landing_keep_original_copy(self):
        ctx = self._landing_ctx()
        ctx.eval("ytPresetLanding = false; isShareLanding = false; showLandingGuide();")
        # 문구 교체를 하지 않으므로 제목 노드는 비어 있고 원래 마크업 문구가 그대로 보인다
        self.assertFalse(ctx.eval('!!document.getElementById("__lgTitle").textContent'))
        self.assertTrue(ctx.eval('document.getElementById("landingGuide").classList.contains("show")'))

    def test_track_cpa_click_slot(self):
        ctx = quickjs.Context()
        ctx.eval('var __sent = []; var window = { radarTrack: function (ev, props) { __sent.push([ev, props]); } };')
        js = bs.APP_JS_CODE
        start = js.index("function trackCpaClick(slot) {")
        ctx.eval(js[start:js.index("\n}\n", start) + 3])
        ctx.eval("trackCpaClick(); trackCpaClick('myhome_tradeup_below');")
        sent = json.loads(ctx.eval("JSON.stringify(__sent)"))
        self.assertEqual(sent[0], ["cpa_click", {"partner": "modooisa", "slot": "imjang_below", "campaign": "naejipcut_cpa_2wk"}])
        self.assertEqual(sent[1], ["cpa_click", {"partner": "modooisa", "slot": "myhome_tradeup_below", "campaign": "naejipcut_cpa_2wk"}])


# 유튜브 프리셋·공유·세금/월급 유입은 최신 V2-A 홈으로 열고, 구버전 랜딩 안내(#landingGuide)는 V2-A 홈이 안 뜰 때만 쓴다
V2A_BOOT_STUB = r'''
var __v2aHome = false;
function v2aHomeActive() { return __v2aHome; }
function v2aHomeBoot() {
  if (typeof initQ !== "undefined" && initQ) return;
  if (typeof v2aSoftLanding !== "undefined" && v2aSoftLanding) { __v2aHome = true; return; }
  if (typeof hasFilterQuery !== "undefined" && hasFilterQuery) return;
  if (typeof needsOwnConditionLanding !== "undefined" && needsOwnConditionLanding) return;
  __v2aHome = true;
}
'''


def _run_boot_v2a(search):
    ctx = quickjs.Context()
    ctx.eval('var location = { search: ' + json.dumps(search, ensure_ascii=False) + ' };')
    ctx.eval(_boot_shim())
    ctx.eval(V2A_BOOT_STUB)
    ctx.eval(_preset_code(bs.APP_JS_CODE))
    ctx.eval(bs.APP_JS_CODE[bs.APP_JS_CODE.index('var initQ = new URLSearchParams(location.search).get("q");'):])
    return json.loads(ctx.eval(
        "JSON.stringify({ v2a: __v2aHome, soft: (typeof v2aSoftLanding !== 'undefined') ? v2aSoftLanding : null,"
        " guideShown: __ids.landingGuide ? !!__ids.landingGuide.classes.show : false,"
        " tracked: __boot.tracked, renders: __boot.renders, collapsedCalls: __boot.collapsedCalls })"
    ))


@unittest.skipIf(quickjs is None, "quickjs 없음")
class V2ASoftLandingBootTest(unittest.TestCase):
    def test_youtube_share_tax_salary_open_v2a_home_without_legacy_guide(self):
        for qs in (
            "?utm_source=youtube&utm_campaign=yt_daily_20261231&preset=cash3_inc9",
            "?utm_source=youtube&cash=30000&inc=9000",
            "?utm_source=share&utm_campaign=max_card",
            "?utm_source=share",
            "?mode=LIVE&reg=SEOUL&goal=MAX&hh300=1&utm_source=share&utm_campaign=compare_link",
            "?mode=LIVE&reg=ALL&cash=20000&goal=MAX&houses=1&hh300=1&inc=6000&utm_source=tax&utm_campaign=salary_to_tier",
            "?utm_source=tax",
            "?utm_source=salary&cash=20000&inc=6000",
        ):
            res = _run_boot_v2a(qs)
            self.assertTrue(res["v2a"], qs)
            self.assertTrue(res["soft"], qs)
            self.assertFalse(res["guideShown"], qs)
            self.assertEqual(res["renders"], 1, qs)
            self.assertEqual(res["tracked"], 0, qs)
            self.assertEqual(res["collapsedCalls"], 0, qs)

    def test_result_links_search_and_plain_visits_keep_existing_flow(self):
        for qs in (
            "?mode=LIVE&reg=SEOUL&cash=276400&goal=MAX&hh300=1&utm_source=apt_detail&utm_campaign=detail_to_tier",
            "?mode=LIVE&reg=SEOUL&cash=30000&goal=MAX&houses=1&hh300=1&inc=0&first=1&utm_source=seo_list&utm_campaign=budget_region_landing",
            "?cash=20000&inc=6000",
        ):
            res = _run_boot_v2a(qs)
            self.assertFalse(res["v2a"], qs)
            self.assertFalse(res["soft"], qs)
            self.assertFalse(res["guideShown"], qs)
        # ?q= 검색과 겹치면 V2-A 홈 대신 기존 검색 흐름
        res = _run_boot_v2a("?q=%EB%9E%98%EB%AF%B8%EC%95%88&utm_source=share")
        self.assertFalse(res["v2a"])
        # 프리셋 없는 일반 유튜브 유입은 원래 V2-A 홈(안내 띠 없음)
        res = _run_boot_v2a("?utm_source=youtube&utm_campaign=yt_daily_20261231")
        self.assertTrue(res["v2a"])
        self.assertFalse(res["soft"])


@unittest.skipIf(quickjs is None, "quickjs 없음")
class V2APresetLandingRuntimeTest(unittest.TestCase):
    SETUP = r'''
        v2aSoftLanding = true; hasBudgetQuery = true; hasPresetQuery = true; ytPresetLanding = true; isShareLanding = false;
        curCash = 30000; curIncome = 9000; curHouses = 1; curFirstHome = 0;
        function currentCond() { return sanitizeCond({ mode: curMode, reg: "ALL", cash: curCash, houses: curHouses, first: curFirstHome, inc: curIncome, goal: "MAX", hh300: 1, net: 0 }); }
    '''

    def test_preset_landing_shows_preset_verdict_and_band(self):
        from test_home_v2a import _run_v2a, _mk_rows_js  # type: ignore
        out = _run_v2a(r'''
          v2aHomeBoot(); v2aRender();
          __out.a = { on: !!__bodyCls["v2a-on"], preset: !!__bodyCls["v2a-preset"], ret: !!__bodyCls["v2a-returning"],
            rc: document.getElementById("v2aDockRc").getAttribute("aria-disabled"),
            bandHidden: document.getElementById("v2aLandingBand").hidden,
            bandTxt: document.getElementById("v2aLandingBandTxt").textContent,
            bandAct: document.getElementById("v2aLandingBandAct").textContent,
            bandActHidden: document.getElementById("v2aLandingBandAct").hidden,
            cond: document.getElementById("v2aCondLine").textContent,
            top: document.getElementById("v2aTopSale").textContent,
            upd: document.getElementById("v2aUpdTxt").textContent,
            elig: document.getElementById("v2aElig").textContent,
            tracked: __tracked.slice() };
          curIncome = 7000; v2aRender();
          __out.b = { preset: !!__bodyCls["v2a-preset"], ret: !!__bodyCls["v2a-returning"], bandHidden: document.getElementById("v2aLandingBand").hidden };
          curIncome = 9000; __saved = { cond: { mode: "LIVE", reg: "ALL", cash: 30000, inc: 9000, houses: 1, first: 0, hh300: 1 } }; v2aRender();
          __out.c = { preset: !!__bodyCls["v2a-preset"], bandHidden: document.getElementById("v2aLandingBand").hidden };
          v2aLandingConsume(); v2aRender();
          __out.d = { preset: !!__bodyCls["v2a-preset"], ret: !!__bodyCls["v2a-returning"], bandHidden: document.getElementById("v2aLandingBand").hidden };
          V2A_VIEW = "home"; v2aBandGo();
          __out.e = { view: V2A_VIEW };
        ''', self.SETUP + _mk_rows_js())
        a = out["a"]
        self.assertTrue(a["on"])
        self.assertTrue(a["preset"])
        self.assertFalse(a["ret"])
        self.assertEqual(a["rc"], "true")
        self.assertFalse(a["bandHidden"])
        self.assertEqual(a["bandTxt"], "영상에서 본 조건 미리 채움 (현금 3억·연봉 9천만)")
        self.assertEqual(a["bandAct"], " · 내 숫자로 바꿔보기")
        self.assertFalse(a["bandActHidden"])
        # 30000·9000 조건으로 바로 계산한 값(예시 카드가 아니다)
        self.assertEqual(a["cond"], "현금 3억 · 월 585만")
        self.assertEqual(a["top"], "최고 7억")
        self.assertEqual(a["upd"], "미리 채운 조건 기준 · 12/26 08:30 갱신")
        self.assertEqual(a["elig"], "4곳")
        self.assertEqual(a["tracked"], [])
        # 사용자가 숫자를 바꾸면 미리 채운 판정·띠를 걷어낸다
        self.assertEqual(out["b"], {"preset": False, "ret": False, "bandHidden": True})
        # 저장 조건이 생기면 띠는 바로 숨고, 저장을 마치면 재방문 대시보드로 돌아간다
        self.assertEqual(out["c"], {"preset": True, "bandHidden": True})
        self.assertEqual(out["d"], {"preset": False, "ret": True, "bandHidden": True})
        self.assertEqual(out["e"], {"view": "input"})


@unittest.skipIf(quickjs is None, "quickjs 없음")
class V2AShareLandingRuntimeTest(unittest.TestCase):
    SETUP = r'''
        v2aSoftLanding = true; hasBudgetQuery = false; hasPresetQuery = false; ytPresetLanding = false; isShareLanding = true;
        curCash = 20000; curIncome = 6000; curHouses = 1; curFirstHome = 0;
    '''

    def test_share_landing_keeps_first_visit_hero_and_shows_band(self):
        from test_home_v2a import _run_v2a, _mk_rows_js  # type: ignore
        out = _run_v2a(r'''
          v2aHomeBoot(); v2aRender();
          __out.a = { on: !!__bodyCls["v2a-on"], preset: !!__bodyCls["v2a-preset"], ret: !!__bodyCls["v2a-returning"],
            bandHidden: document.getElementById("v2aLandingBand").hidden,
            bandTxt: document.getElementById("v2aLandingBandTxt").textContent,
            bandActHidden: document.getElementById("v2aLandingBandAct").hidden };
        ''', self.SETUP + _mk_rows_js())
        a = out["a"]
        self.assertTrue(a["on"])
        self.assertFalse(a["preset"])
        self.assertFalse(a["ret"])
        self.assertFalse(a["bandHidden"])
        self.assertEqual(a["bandTxt"], "방금 본 단지·성적표와 내 조건 3초 비교하기")
        self.assertTrue(a["bandActHidden"])


@unittest.skipIf(quickjs is None, "quickjs 없음")
class V2ATaxLandingRuntimeTest(unittest.TestCase):
    SETUP = r'''
        v2aSoftLanding = true; hasBudgetQuery = true; hasPresetQuery = false; ytPresetLanding = false; isShareLanding = false; isTaxLanding = true;
        curCash = 20000; curIncome = 6000; curHouses = 1; curFirstHome = 0;
        function currentCond() { return sanitizeCond({ mode: curMode, reg: "ALL", cash: curCash, houses: curHouses, first: curFirstHome, inc: curIncome, goal: "MAX", hh300: 1, net: 0 }); }
    '''

    def test_tax_landing_shows_prefilled_verdict_without_band(self):
        from test_home_v2a import _run_v2a, _mk_rows_js  # type: ignore
        out = _run_v2a(r'''
          v2aHomeBoot(); v2aRender();
          __out.a = { preset: !!__bodyCls["v2a-preset"], bandHidden: document.getElementById("v2aLandingBand").hidden,
            cond: document.getElementById("v2aCondLine").textContent, top: document.getElementById("v2aTopSale").textContent };
        ''', self.SETUP + _mk_rows_js())
        a = out["a"]
        self.assertTrue(a["preset"])
        self.assertTrue(a["bandHidden"])
        self.assertEqual(a["cond"], "현금 2억 · 월 420만")
        self.assertEqual(a["top"], "최고 6억")


@unittest.skipIf(quickjs is None, "quickjs 없음")
class V2ABandInputNoticeRuntimeTest(unittest.TestCase):
    def test_prepare_input_shows_prefilled_condition_notice(self):
        from test_home_v2a import _run_v2a  # type: ignore
        out = _run_v2a(r'''
          v2aHomeBoot();
          v2aBandGo();
          __out.notice = { text: document.getElementById("v2aInputNotice").textContent, hidden: document.getElementById("v2aInputNotice").hidden, view: V2A_VIEW };
        ''', V2APresetLandingRuntimeTest.SETUP)
        self.assertEqual(out["notice"]["view"], "input")
        self.assertFalse(out["notice"]["hidden"])
        self.assertEqual(out["notice"]["text"], "현금 3억 · 연봉 9천만 적용됨 — 아래에서 숫자를 바꾸면 바로 다시 계산돼요")

    def test_first_visit_input_keeps_no_notice(self):
        from test_home_v2a import _run_v2a  # type: ignore
        out = _run_v2a(r'''
          v2aHomeBoot();
          v2aDock("info");
          __out.notice = { hidden: document.getElementById("v2aInputNotice").hidden, view: V2A_VIEW };
        ''')
        self.assertEqual(out["notice"], {"hidden": True, "view": "input"})


# 실브라우저 390px: 세 유입 모두 최신 V2-A 홈만 보이고(구버전 랜딩 숨김), 상단 1줄 안내 띠가 1~2줄로 깔끔하게 나온다
_DOM_PROBE = r"""() => {
  function linesOf(el) {
    if (!el || el.hidden || !el.offsetWidth) return [];
    var walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT, null, false);
    var out = [], cur = null, n;
    while ((n = walker.nextNode())) {
      var t = n.nodeValue || "";
      for (var i = 0; i < t.length; i++) {
        var r = document.createRange(); r.setStart(n, i); r.setEnd(n, i + 1);
        var rect = r.getBoundingClientRect();
        if (!rect.width) continue;
        if (!cur || Math.abs(rect.top - cur.top) > 3) { cur = { top: rect.top, text: "" }; out.push(cur); }
        cur.text += t[i];
      }
    }
    return out.map(function(l) { return l.text.trim(); }).filter(function(s) { return !!s; });
  }
  var band = document.getElementById("v2aLandingBand");
  var de = document.documentElement;
  var dh = document.querySelector(".dark-hero");
  var lg = document.getElementById("landingGuide");
  var hf = document.querySelector("#v2aHome .v2a-hero-first");
  var hr = document.querySelector("#v2aHome .v2a-hero-return");
  return {
    v2aOn: document.body.classList.contains("v2a-on"),
    preset: document.body.classList.contains("v2a-preset"),
    view: document.body.getAttribute("data-v2a-view"),
    legacyVisible: dh ? getComputedStyle(dh).display !== "none" : false,
    guideShown: lg ? lg.classList.contains("show") : false,
    bandHidden: band ? band.hidden : true,
    bandText: band ? band.textContent.replace(/\\s+/g, " ").trim() : "",
    bandTxt: (document.getElementById("v2aLandingBandTxt") || {}).textContent || "",
    bandAct: (document.getElementById("v2aLandingBandAct") || {}).textContent || "",
    bandLines: linesOf(document.querySelector("#v2aLandingBand .v2a-lband-txt")),
    bandW: band ? band.getBoundingClientRect().width : 0,
    heroFirst: hf ? getComputedStyle(hf).display : null,
    heroRet: hr ? getComputedStyle(hr).display : null,
    topSale: (document.getElementById("v2aTopSale") || {}).textContent || "",
    cond: (document.getElementById("v2aCondLine") || {}).textContent || "",
    tag: ((document.querySelector("#v2aHome .v2a-saved-tag") || {}).textContent || ""),
    mine: ((document.querySelector("#v2aProof .v2a-mine") || {}).textContent || ""),
    docW: de.scrollWidth, vw: window.innerWidth,
    sigbar: !!document.getElementById("v2aSigBar"),
    rankEntry: !!document.getElementById("v2aRankEntry"),
    tagline: ((document.getElementById("v2aTagline") || {}).textContent || "") + ((document.getElementById("v2aTaglineReturn") || {}).textContent || "")
  };
}"""


@unittest.skipIf(sync_playwright is None, "playwright 없음")
class LatestHomeLandingDomTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import functools
        import threading
        from test_cpa_slot import _DistHandler, _ThreadingServer  # type: ignore
        handler = functools.partial(_DistHandler, directory=DIST)
        cls.httpd = _ThreadingServer(("127.0.0.1", 0), handler)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def _open(self, search):
        ctx = self.browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True,
                                       user_agent="Mozilla/5.0 (Linux; Android 14; SM-S911N) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Mobile Safari/537.36")
        page = ctx.new_page()
        errs = []
        page.on("pageerror", lambda e: errs.append(str(e)))
        page.route("**/api/event", lambda r: r.fulfill(status=202, content_type="application/json", body='{"stored":true}'))
        page.route("**/api/auth/providers", lambda r: r.fulfill(status=200, content_type="application/json", body='{"configured":false}'))
        page.goto("http://127.0.0.1:%d/%s" % (self.port, search), wait_until="load")
        page.wait_for_timeout(1600)
        return ctx, page, errs

    def _check_band_lines(self, info):
        lines = info["bandLines"]
        self.assertTrue(1 <= len(lines) <= 2, info)
        for ln in lines:
            self.assertGreater(len(ln.replace(" ", "")), 1, lines)  # 한 글자만 떨어지는 줄 없음

    def test_default_home_is_latest_v2a_without_band(self):
        ctx, page, errs = self._open("")
        info = page.evaluate(_DOM_PROBE)
        self.assertTrue(info["v2aOn"])
        self.assertFalse(info["preset"])
        self.assertTrue(info["bandHidden"])
        self.assertTrue(info["sigbar"] and info["rankEntry"])
        self.assertIn("대출이 되는 집보다", info["tagline"])
        self.assertLessEqual(info["docW"], info["vw"])
        self.assertEqual(errs, [])
        ctx.close()

    def test_youtube_preset_landing_is_latest_v2a_with_band_and_prefilled_verdict(self):
        ctx, page, errs = self._open("?utm_source=youtube&preset=cash3_inc9")
        info = page.evaluate(_DOM_PROBE)
        self.assertTrue(info["v2aOn"])
        self.assertTrue(info["preset"])
        self.assertFalse(info["legacyVisible"])
        self.assertFalse(info["guideShown"])
        self.assertTrue(info["sigbar"] and info["rankEntry"])
        self.assertIn("대출이 되는 집보다", info["tagline"])
        self.assertEqual(info["bandTxt"], "영상에서 본 조건 미리 채움 (현금 3억·연봉 9천만)")
        self.assertEqual(info["bandAct"], " · 내 숫자로 바꿔보기")
        self.assertFalse(info["bandHidden"])
        self._check_band_lines(info)
        self.assertEqual(info["heroRet"], "flex")
        self.assertEqual(info["heroFirst"], "none")
        self.assertTrue(info["topSale"].startswith("최고 "), info["topSale"])
        self.assertIn("현금 3억", info["cond"])
        self.assertEqual(info["tag"], "미리 채움")
        self.assertEqual(info["mine"], "영상 조건")
        self.assertLessEqual(info["docW"], info["vw"])
        self.assertLessEqual(info["bandW"], info["vw"] - 40 + 0.5)
        # 띠 클릭 → 조건이 채워진 '내 정보 입력' 화면
        page.click("#v2aLandingBand")
        page.wait_for_timeout(600)
        after = page.evaluate("() => ({ view: document.body.getAttribute('data-v2a-view'), cash: document.getElementById('cashNum').value, notice: document.getElementById('v2aInputNotice').textContent, noticeHidden: document.getElementById('v2aInputNotice').hidden, docW: document.documentElement.scrollWidth, vw: innerWidth })")
        self.assertEqual(after["view"], "input")
        self.assertEqual(after["cash"], "30000")
        self.assertFalse(after["noticeHidden"])
        self.assertIn("현금 3억 · 연봉 9천만", after["notice"])
        self.assertLessEqual(after["docW"], after["vw"])
        self.assertEqual(errs, [])
        ctx.close()

    def test_share_landing_is_latest_v2a_with_band(self):
        ctx, page, errs = self._open("?utm_source=share")
        info = page.evaluate(_DOM_PROBE)
        self.assertTrue(info["v2aOn"])
        self.assertFalse(info["preset"])
        self.assertFalse(info["legacyVisible"])
        self.assertFalse(info["guideShown"])
        self.assertTrue(info["sigbar"] and info["rankEntry"])
        self.assertFalse(info["bandHidden"])
        self.assertEqual(info["bandTxt"], "방금 본 단지·성적표와 내 조건 3초 비교하기")
        self.assertEqual(info["bandAct"], "")
        self._check_band_lines(info)
        self.assertEqual(len(info["bandLines"]), 1)
        self.assertEqual(info["heroFirst"], "flex")
        self.assertLessEqual(info["docW"], info["vw"])
        page.click("#v2aLandingBand")
        page.wait_for_timeout(600)
        self.assertEqual(page.evaluate("() => document.body.getAttribute('data-v2a-view')"), "input")
        self.assertEqual(errs, [])
        ctx.close()

    def test_tax_landing_is_latest_v2a_with_prefilled_verdict(self):
        ctx, page, errs = self._open("?utm_source=tax&cash=20000&inc=6000")
        info = page.evaluate(_DOM_PROBE)
        self.assertTrue(info["v2aOn"])
        self.assertTrue(info["preset"])
        self.assertFalse(info["legacyVisible"])
        self.assertTrue(info["bandHidden"])
        self.assertTrue(info["topSale"].startswith("최고 "))
        self.assertIn("현금 2억", info["cond"])
        self.assertEqual(info["mine"], "성적표 조건")
        self.assertLessEqual(info["docW"], info["vw"])
        self.assertEqual(errs, [])
        ctx.close()


if __name__ == "__main__":
    unittest.main()
