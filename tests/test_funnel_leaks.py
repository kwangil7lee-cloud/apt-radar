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
            "영상에서 본 조건이 미리 채워져 있어요",
            "방금 본 단지·성적표와 내 조건 3초 비교하기",
            "myhome_tradeup_below",
        ):
            self.assertIn(needle, self.doc, needle)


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


if __name__ == "__main__":
    unittest.main()
