"""내집컷 건의 반영(2026-12-31) — 3. 보유현금을 바꿔도 아래 문항(주택 수·연소득·생애최초·우선 기준·지역·300세대+) 선택이 유지된다.

유저 제보: "내정보에서 3.보유현금 재설정 시 아래 문항들 체크해 둔 것들도 같이 리셋되어요ㅠ"

원인: 현금 프리셋·직접 입력·추천 버튼이 모두 `.bud-btn` 클래스를 공유하는데(현금 프리셋 버튼,
04 주택 수(.house-btn)·생애최초(.first-home-btn), 05 연소득(.inc-btn) 버튼이 같은 클래스),
현금 핸들러가 `document.querySelectorAll(".bud-btn")` 전체의 active 를 지우거나 토글해
아래 문항의 체크 표시가 함께 사라졌다.

검증:
- 정적: 현금 핸들러(setPresetCash·toggleCustomCash·addExtraCash)가 `.bud-btn[data-v]`(현금 프리셋 전용)만 건드리는지
  · 홈 상단 업데이트 공지 칩이 이번 건의 반영 문구로 갱신되고(닫기 키 v2) · 반영된 건의 로그 첫 줄에 추가됐는지
- 런타임(quickjs): 제보 조건(전세 낀 갭 · 부산 수영구 외 1곳 · 2억 이하 · 무주택·1주택 · 연 7천만 · 300세대+)을
  체크해 둔 상태에서 현금을 프리셋·직접 입력·슬라이더·추천 버튼으로 여러 번 바꿔도
  아래 문항의 active 표시와 상태값이 그대로이고 현금 값만 바뀌는지
- 브라우저(Playwright): 같은 시나리오를 실제 DOM 클릭·입력으로 실행해 체크 표시·요약 문구·상태를 확인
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

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import build_site as bs  # noqa: E402

try:
    import quickjs  # type: ignore
except Exception:  # pragma: no cover
    quickjs = None

try:
    from playwright.sync_api import sync_playwright  # type: ignore
except Exception:  # pragma: no cover
    sync_playwright = None

DIST = os.path.join(REPO_ROOT, "dist")
CASH_HANDLERS = ("setPresetCash", "toggleCustomCash", "onCustomCashInput", "onCustomRangeInput", "addExtraCash")


def _fn_block(app_js, name):
    """`function {name}(...)` 부터 다음 최상위 `function ` / `var ` / 주석 구분선 전까지."""
    start = app_js.index("function %s(" % name)
    m = re.search(r"\n(?:function |var |// ──)", app_js[start + 10:])
    end = start + 10 + m.start() if m else len(app_js)
    return app_js[start:end]


class CashChangeStaticTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.html = f.read()
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            cls.app = f.read()
        with open(os.path.join(REPO_ROOT, "build_site.py"), encoding="utf-8-sig") as f:
            cls.source = f.read()

    def test_app_js_matches_source(self):
        self.assertEqual(self.app, bs.APP_JS_CODE)

    def test_house_income_firsthome_buttons_share_bud_btn_class_with_cash_buttons(self):
        panel = self.html[self.html.index('id="filterPanel"'):self.html.index('id="viewSearch"')]
        # 원인 구조 확인: 현금 프리셋(data-v)·직접 입력·주택 수·생애최초·연소득 버튼이 모두 .bud-btn 을 쓴다
        self.assertRegex(panel, r'<button class="bud-btn(?: active)?" data-v="20000" onclick="setPresetCash\(20000\)">2억 이하</button>')
        self.assertIn('<button class="bud-btn" id="btnCustomCash" onclick="toggleCustomCash()">직접 입력</button>', panel)
        self.assertIn('class="bud-btn house-btn active" data-h="1" onclick="setHouses(1)"', panel)
        self.assertIn('class="bud-btn first-home-btn" id="firstHomeBtn" onclick="toggleFirstHome()"', panel)
        self.assertIn('class="bud-btn inc-btn" data-inc="7000" onclick="setIncome(7000)"', panel)

    def test_cash_handlers_only_touch_cash_preset_buttons(self):
        for name in CASH_HANDLERS:
            block = _fn_block(self.app, name)
            self.assertNotRegex(block, r'querySelectorAll\("\.bud-btn"\)',
                                "%s 가 .bud-btn 전체를 건드리면 아래 문항(.house-btn·.inc-btn·.first-home-btn) 체크가 지워진다" % name)
        for name in ("setPresetCash", "toggleCustomCash", "addExtraCash"):
            block = _fn_block(self.app, name)
            self.assertIn('querySelectorAll(".bud-btn[data-v]")', block, name)
        # 현금 프리셋이 아닌 다른 곳의 .bud-btn 선택자도 현금 버튼으로 한정돼 있다
        self.assertGreaterEqual(self.app.count('querySelectorAll(".bud-btn[data-v]")'), 3)
        # 남은 `.bud-btn` 전체 조회는 restoreFilterState(2)·applyQuickPreset·applyCashStripPreset·applyCondToCurrent — 모두 콜백 안에서 data-v 를 확인한다
        self.assertEqual(self.app.count('querySelectorAll(".bud-btn")'), 5)
        self.assertNotIn('querySelectorAll(".bud-btn").forEach(function(el) { el.classList.remove("active"); });', self.app)

    def test_update_chip_and_reflected_log_announce_this_fix(self):
        # 홈 상단 업데이트 공지 칩 — 이번 건의 반영 소식으로 갱신(구조·링크·닫기 동작 유지)
        home = self.html[self.html.index('id="v2aHome"'):self.html.index('id="v2aSub"')]
        chip = home[home.index('id="v2aUpdChip"'):home.index('id="v2aChgChip"')]
        self.assertIn("건의 반영 · 14:40 접수→15:30 개선 · 평형대 필터", chip)
        self.assertIn("14:40 접수→15:30 개선", chip)
        self.assertNotIn("경기·인천 분리 &amp; 시·구 저장 반영", chip)
        self.assertIn('onclick="v2aOpenView(\'feedback\')"', chip)
        self.assertIn('onclick="v2aDismissUpdateChip()" aria-label="업데이트 안내 닫기"', chip)
        # 닫기 키를 올려(v3) 이전 공지를 닫아 둔 사용자에게도 다시 보이게 한다
        self.assertIn('localStorage.getItem("naejipcut_upd_43_v3") === "1"', self.app)
        self.assertIn('localStorage.setItem("naejipcut_upd_43_v3", "1")', self.app)
        self.assertNotIn('"naejipcut_upd_43"', self.app)
        self.assertNotIn('"naejipcut_upd_43_v2"', self.app)
        # 건의하기 화면 '반영된 건의' 로그 첫 줄 = 이번 건의(평형대 필터), 바로 아래에 14:30 보유현금 건의가 그대로
        sub = self.html[self.html.index('id="v2aViewFeedback"'):self.html.index('id="v2aViewChanges"')]
        log = sub[sub.index('aria-label="반영된 건의"'):]
        first_li = log[log.index("<ul"):log.index("</ul>")]
        self.assertIn('<li><time datetime="2026-12-31T15:30+09:00">2026-12-31</time><p>평형대·전용면적 구간 필터 추가<span class="v2a-fb-times">14:40 접수 → 15:30 반영</span></p><span class="v2a-fb-done">반영 완료</span></li>', first_li)
        self.assertIn('<li><time datetime="2026-12-31T14:41+09:00">2026-12-31</time><p>보유현금 변경 시 아래 선택 조건 유지<span class="v2a-fb-times">14:30 접수 → 14:41 반영</span></p><span class="v2a-fb-done">반영 완료</span></li>', first_li)
        self.assertLess(first_li.index("평형대·전용면적 구간 필터 추가"), first_li.index("보유현금 변경 시 아래 선택 조건 유지"))
        self.assertLess(first_li.index("2026-12-31"), first_li.index("2026-12-26"))
        for bad in ["010-", "@", "🔗", "⭐"]:
            self.assertNotIn(bad, log)


# ── quickjs 런타임 하네스: 실제 app.js 현금 핸들러 블록을 그대로 실행 ──────────────
HARNESS = r'''
var __renders = 0, __toasts = [], __out = {};
function __Btn(attrs) {
  this.attrs = attrs || {};
  this.classes = {};
  var self = this;
  this.classList = {
    toggle: function (c, on) { self.classes[c] = !!on; },
    add: function (c) { self.classes[c] = true; },
    remove: function (c) { self.classes[c] = false; },
    contains: function (c) { return !!self.classes[c]; }
  };
}
__Btn.prototype.getAttribute = function (k) { return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; };
__Btn.prototype.setAttribute = function (k, v) { this.attrs[k] = String(v); };

var __cashPresets = [10000, 20000, 30000, 50000, 100000].map(function (v) { return new __Btn({ "data-v": String(v) }); });
var __customBtn = new __Btn({});
var __houseBtns = [1, 2, 3, 4].map(function (h) { return new __Btn({ "data-h": String(h) }); });
var __incBtns = [5000, 6000, 7000, 10000, 15000, 0].map(function (v) { return new __Btn({ "data-inc": String(v) }); });
var __firstBtn = new __Btn({});
var __goalBtns = ["MAX", "REBOUND", "BARGAIN", "SURGE", "SAFE", "NEWBIG"].map(function (g) { return new __Btn({ "data-g": g }); });
var __mLive = new __Btn({}), __mGap = new __Btn({});
var __allBud = __cashPresets.concat([__customBtn], __houseBtns, __incBtns, [__firstBtn]);
var __chips = [];
var __ids = {};
["btnCustomCash", "customCashWrap", "cashNum", "cashRange", "customCashLabel", "firstHomeBtn",
 "m-LIVE", "m-GAP", "loanRuleHint", "filterSummaryText", "filterSummaryBar", "filterPanelWrap", "qInput"].forEach(function (id) {
  __ids[id] = { id: id, style: {}, value: "", innerText: "", textContent: "", hidden: false, attrs: {},
    classList: { toggle: function () {}, add: function () {}, remove: function () {}, contains: function () { return false; } },
    getAttribute: function () { return null; }, setAttribute: function () {} };
});
__ids.btnCustomCash = __customBtn;
__ids.firstHomeBtn = __firstBtn;
__ids["m-LIVE"] = __mLive;
__ids["m-GAP"] = __mGap;

var document = {
  getElementById: function (id) { return __ids[id] || null; },
  querySelectorAll: function (sel) {
    if (sel === ".bud-btn[data-v]") return __cashPresets;
    if (sel === ".bud-btn") return __allBud;
    if (sel === ".house-btn") return __houseBtns;
    if (sel === ".inc-btn") return __incBtns;
    if (sel === ".goal-btn") return __goalBtns;
    if (sel === ".preset-chip" || sel === ".preset-more-chip" || sel === ".reg-btn") return __chips;
    return [];
  }
};
var window = {};
function setTimeout() { return 0; }
function syncHh300Btn() {}
function fmtEok(v) { return (v >= 10000 ? (Math.round(v / 1000) / 10) + "억 원" : v + "만 원"); }
function showAppToast(msg) { __toasts.push(msg); }
function saveFilterState() {}
function updateFilterSummary() {}
function renderNewOpenBanner() {}
function renderThresholdCard() {}
function renderFlexCard() {}
function updateCompareBar() {}
function renderAll() { __renders++; syncLoanRuleHint(); syncQuickPresets(); }
function updateSggOptions() {}
function renderRegionPicker() {}
function syncRegionButtons() {}
function withCond(c, fn) { return fn(); }
function passGoalFilter() { return true; }
function thresholdForCurrent() { return []; }
function matchRegion() { return true; }
var curView = "FILTER";
var curMode = "LIVE", curRegion = "ALL", curCash = 20000, curHouses = 1, curFirstHome = 0, curIncome = 6000;
var curNetMonthly = 0, curGoal = "MAX", curHh300 = true, curSgg = "ALL", curSggs = [];
var curAreaF = "ALL", curAgeF = "ALL", curHhF = 0, curPriceF = "ALL", curSortF = "DEFAULT";
var showLimit = 25, pristineLanding = false;
var ROWS = [], ROW_MAP = {};
'''


def _cash_block(app_js):
    start = app_js.index("function filterRegionLabel(r)")
    end = app_js.index("// ── 내 조건 저장 · 새로 열린 집", start)
    return app_js[start:end]


@unittest.skipIf(quickjs is None, "quickjs 없음")
class CashChangeRuntimeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            cls.app = f.read()
        block = _cash_block(cls.app)
        for name in CASH_HANDLERS:
            assert ("function %s(" % name) in block, name
        cls.block = block

    def _run(self, body, app_js_block=None):
        ctx = quickjs.Context()
        ctx.eval(HARNESS)
        ctx.eval(app_js_block if app_js_block is not None else self.block)
        ctx.eval(r'''
function __snap() {
  return {
    cash: curCash, mode: curMode, region: curRegion, sggs: curSggs.slice(), houses: curHouses,
    first: curFirstHome, income: curIncome, goal: curGoal, hh300: curHh300,
    renders: __renders,
    cashActive: __cashPresets.map(function (b) { return !!b.classes.active; }),
    customActive: !!__customBtn.classes.active,
    houseActive: __houseBtns.map(function (b) { return !!b.classes.active; }),
    incActive: __incBtns.map(function (b) { return !!b.classes.active; }),
    firstActive: !!__firstBtn.classes.active,
    goalActive: __goalBtns.map(function (b) { return !!b.classes.active; }),
    modeLive: !!__mLive.classes.active, modeGap: !!__mGap.classes.active,
    customOpen: __ids.customCashWrap.style.display, cashNum: __ids.cashNum.value,
    cashRange: __ids.cashRange.value, cashLabel: __ids.customCashLabel.innerText,
    summary: (typeof buildFilterSummary === "function" ? buildFilterSummary() : ""),
    toasts: __toasts.slice()
  };
}
''')
        ctx.eval(body)
        return json.loads(ctx.eval("JSON.stringify(__out)"))

    def _setup_reported_condition(self):
        return r'''
          // 제보 조건: 전세 낀 갭 · 부산 수영구 외 1곳 · 2억 이하 · 무주택·1주택 · 연 7천만 · 300세대+
          setMode("GAP");
          curRegion = "BUSAN"; curSggs = ["수영구", "해운대구"]; curSgg = "ALL";
          curHh300 = true; syncHh300Btn();
          setHouses(1);
          setIncome(7000);
          setGoal("MAX");
          setPresetCash(20000);
          __out.before = __snap();
        '''

    def test_changing_cash_keeps_lower_answers_and_state(self):
        out = self._run(self._setup_reported_condition() + r'''
          setPresetCash(30000);
          __out.cash3 = __snap();
          setPresetCash(50000);
          __out.cash5 = __snap();
          setPresetCash(10000);
          __out.cash1 = __snap();
          setPresetCash(20000);
          __out.cash2 = __snap();
        ''')
        before = out["before"]
        # 초기 체크 상태: 아래 문항(04 주택 수·05 연소득·06 우선 기준)과 01/02/03 체크가 모두 켜져 있다
        self.assertEqual(before["modeGap"], True)
        self.assertEqual(before["houseActive"], [True, False, False, False])
        self.assertEqual(before["incActive"], [False, False, True, False, False, False])
        self.assertEqual(before["goalActive"], [True, False, False, False, False, False])
        self.assertEqual(before["cashActive"], [False, True, False, False, False])
        self.assertIn("전세 낀 갭 · 부산 수영구 외 1곳 · 2억 이하 · 무주택·1주택 · 연 7천만 · 300세대+", before["summary"])
        for key, cash, idx in (("cash3", 30000, 2), ("cash5", 50000, 3), ("cash1", 10000, 0), ("cash2", 20000, 1)):
            s = out[key]
            self.assertEqual(s["cash"], cash, key)
            # 현금만 바뀌고 아래 문항 체크 표시는 그대로
            self.assertEqual(s["houseActive"], [True, False, False, False], key + " 주택 수 체크 유지")
            self.assertEqual(s["incActive"], [False, False, True, False, False, False], key + " 연소득 체크 유지")
            self.assertEqual(s["goalActive"], [True, False, False, False, False, False], key + " 우선 기준 체크 유지")
            self.assertEqual(s["modeGap"], True, key)
            self.assertEqual(s["modeLive"], False, key)
            self.assertEqual(s["houses"], 1, key)
            self.assertEqual(s["income"], 7000, key)
            self.assertEqual(s["first"], 0, key)
            self.assertEqual(s["goal"], "MAX", key)
            self.assertEqual(s["hh300"], True, key)
            self.assertEqual(s["mode"], "GAP", key)
            self.assertEqual(s["region"], "BUSAN", key)
            self.assertEqual(s["sggs"], ["수영구", "해운대구"], key)
            self.assertEqual(s["cashActive"], [i == idx for i in range(5)], key + " 현금 프리셋만 이동")
            self.assertFalse(s["customActive"], key)
            expected_cash_txt = {30000: "3억 이하", 50000: "5억 이하", 10000: "1억 이하", 20000: "2억 이하"}[cash]
            self.assertIn(expected_cash_txt, s["summary"], key)
            self.assertIn("무주택·1주택", s["summary"], key)
            self.assertIn("연 7천만", s["summary"], key)
            self.assertIn("300세대+", s["summary"], key)

    def test_custom_cash_input_and_slider_keep_lower_answers(self):
        out = self._run(self._setup_reported_condition() + r'''
          toggleCustomCash();                 // '직접 입력' 열기
          __out.opened = __snap();
          __ids.cashNum.value = "42000";      // 숫자 직접 입력
          onCustomCashInput();
          __out.typed = __snap();
          __ids.cashRange.value = "35000";    // 슬라이더
          onCustomRangeInput();
          __out.slid = __snap();
          __ids.cashNum.value = "0";
          onCustomCashInput();
          __out.zero = __snap();
          __ids.cashNum.value = "-500";       // 음수는 0으로 보정 + 안내
          onCustomCashInput();
          __out.negative = __snap();
          toggleCustomCash();                 // 닫기
          __out.closed = __snap();
          addExtraCash(5000);                 // 결과 없음 카드의 '+5천 높여서 보기'
          __out.extra = __snap();
          setPresetCash(30000);               // 다시 프리셋으로
          __out.back = __snap();
        ''')
        for key, cash in (("opened", 20000), ("typed", 42000), ("slid", 35000), ("zero", 0),
                          ("negative", 0), ("closed", 0), ("extra", 5000), ("back", 30000)):
            s = out[key]
            self.assertEqual(s["cash"], cash, key)
            self.assertEqual(s["houseActive"], [True, False, False, False], key + " 주택 수 체크 유지")
            self.assertEqual(s["incActive"], [False, False, True, False, False, False], key + " 연소득 체크 유지")
            self.assertEqual(s["goalActive"], [True, False, False, False, False, False], key + " 우선 기준 체크 유지")
            self.assertEqual(s["modeGap"], True, key)
            self.assertEqual(s["houses"], 1, key)
            self.assertEqual(s["income"], 7000, key)
            self.assertEqual(s["goal"], "MAX", key)
            self.assertEqual(s["hh300"], True, key)
            self.assertEqual(s["sggs"], ["수영구", "해운대구"], key)
            self.assertEqual(s["region"], "BUSAN", key)
            self.assertIn("무주택·1주택", s["summary"], key)
            self.assertIn("연 7천만", s["summary"], key)
        # 직접 입력을 열고 닫을 때 현금 버튼 강조만 움직인다
        self.assertEqual(out["opened"]["customActive"], True)
        self.assertEqual(out["opened"]["cashActive"], [False] * 5)
        self.assertEqual(out["closed"]["customActive"], True)
        self.assertEqual(out["closed"]["cashActive"], [False] * 5)
        self.assertEqual(out["typed"]["cashLabel"], "4억 2000만")
        self.assertEqual(out["slid"]["cashLabel"], "3억 5000만")
        self.assertEqual(out["zero"]["cashLabel"], "0원")
        self.assertEqual(out["negative"]["cashLabel"], "0원")
        self.assertIn("0원", out["negative"]["toasts"][0])
        self.assertEqual(out["extra"]["customActive"], True)
        self.assertEqual(out["back"]["cashActive"], [False, False, True, False, False])
        self.assertEqual(out["back"]["customActive"], False)

    def test_first_home_and_house_count_selection_survive_cash_changes(self):
        out = self._run(r'''
          setHouses(2);
          toggleFirstHome();                  // 생애최초 → 무주택·1주택·생애최초 체크
          setIncome(10000);
          setPresetCash(30000);
          __out.after_preset = __snap();
          toggleCustomCash();
          __ids.cashNum.value = "25000";
          onCustomCashInput();
          __out.after_typed = __snap();
          addExtraCash(5000);
          __out.after_extra = __snap();
          toggleFirstHome();                  // 생애최초 해제
          setHouses(3);
          setPresetCash(50000);
          __out.after_house3 = __snap();
        ''')
        a = out["after_preset"]
        self.assertEqual(a["firstActive"], True)
        self.assertEqual(a["houseActive"], [True, False, False, False])
        self.assertEqual(a["incActive"], [False, False, False, True, False, False])
        self.assertEqual(a["first"], 1)
        self.assertEqual(a["houses"], 1)
        self.assertEqual(a["income"], 10000)
        for key in ("after_typed", "after_extra"):
            s = out[key]
            self.assertEqual(s["firstActive"], True, key)
            self.assertEqual(s["houseActive"], [True, False, False, False], key)
            self.assertEqual(s["incActive"], [False, False, False, True, False, False], key)
            self.assertEqual(s["first"], 1, key)
            self.assertEqual(s["income"], 10000, key)
        b = out["after_house3"]
        self.assertEqual(b["firstActive"], False)
        self.assertEqual(b["houseActive"], [False, False, True, False])
        self.assertEqual(b["houses"], 3)
        self.assertEqual(b["income"], 10000)
        self.assertEqual(b["cash"], 50000)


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
        length = int(self.headers.get("Content-Length") or 0)
        if length:
            self.rfile.read(length)
        self.send_response(202)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"stored":true}')


class _ThreadingServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    allow_reuse_address = True
    daemon_threads = True


@unittest.skipIf(sync_playwright is None, "playwright 없음")
class CashChangeBrowserTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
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

    def _open_input(self, width=390):
        ctx = self.browser.new_context(viewport={"width": width, "height": 844}, is_mobile=True, has_touch=True)
        page = ctx.new_page()
        page.route("**/api/event", lambda route: route.fulfill(status=202, content_type="application/json", body='{"stored":true}'))
        page.route("**/api/auth/providers", lambda route: route.fulfill(status=200, content_type="application/json", body='{"configured":false}'))
        page.route("**/api/housing-signal*", lambda route: route.fulfill(status=404, content_type="application/json", body="{}"))
        page.route("**/api/me/**", lambda route: route.fulfill(status=401, content_type="application/json", body="{}"))
        page.goto("http://127.0.0.1:%d/index.html" % self.port, wait_until="load")
        page.wait_for_timeout(900)
        if page.evaluate("() => (typeof V2A_ON !== 'undefined') && V2A_ON === true"):
            page.evaluate("() => v2aOpenView('input')")
        else:
            page.evaluate("() => { if (typeof expandFilterPanel === 'function') expandFilterPanel(); }")
        page.wait_for_timeout(400)
        return ctx, page

    def test_reported_scenario_lower_checks_survive_cash_reset_in_browser(self):
        ctx, page = self._open_input()
        try:
            # 제보 조건 그대로 선택: 전세 낀 갭 · 부산 + 수영구/남구 · 2억 이하 · 무주택·1주택 · 연 7천만 · 300세대+
            page.click("#m-GAP")
            page.click('button.reg-btn[data-r="ALL"]') if False else None
            page.click('button.reg-btn[data-r="BUSAN"]')
            page.wait_for_timeout(150)
            page.click('button.sgg-chip[data-sgg="수영구"]')
            page.click('button.sgg-chip[data-sgg="해운대구"]')
            page.click('button.bud-btn[data-v="20000"]')
            page.click('button.house-btn[data-h="1"]')
            page.click('button.inc-btn[data-inc="7000"]')
            page.wait_for_timeout(150)

            def snap():
                return page.evaluate("""() => {
                  const q = (s) => document.querySelector(s);
                  const on = (s) => { const el = q(s); return !!(el && el.classList.contains('active')); };
                  const sggs = Array.from(document.querySelectorAll('#regSggChips .sgg-chip.on')).map(e => e.getAttribute('data-sgg')).sort();
                  return {
                    mode: curMode, region: curRegion, sggs: curSggs.slice().sort(), cash: curCash,
                    houses: curHouses, income: curIncome, goal: curGoal, hh300: curHh300,
                    modeGapOn: on('#m-GAP'), modeLiveOn: on('#m-LIVE'),
                    busanOn: on('button.reg-btn[data-r="BUSAN"]'), allOn: on('button.reg-btn[data-r="ALL"]'),
                    sggOn: sggs,
                    hh300On: on('#hh300Toggle'),
                    houseOn: Array.from(document.querySelectorAll('.house-btn')).filter(e => e.classList.contains('active')).map(e => e.getAttribute('data-h')),
                    incOn: Array.from(document.querySelectorAll('.inc-btn')).filter(e => e.classList.contains('active')).map(e => e.getAttribute('data-inc')),
                    firstOn: on('#firstHomeBtn'),
                    goalOn: Array.from(document.querySelectorAll('.goal-btn')).filter(e => e.classList.contains('active')).map(e => e.getAttribute('data-g')),
                    cashOn: Array.from(document.querySelectorAll('.bud-btn[data-v]')).filter(e => e.classList.contains('active')).map(e => e.getAttribute('data-v')),
                    customOn: on('#btnCustomCash'),
                    customOpen: getComputedStyle(document.getElementById('customCashWrap')).display,
                    summary: document.getElementById('filterSummaryText').innerText,
                    panel: !!document.getElementById('filterPanel') && !!document.getElementById('filterPanel').closest('#v2aInputHost, #viewFilter'),
                    label: document.getElementById('customCashLabel').innerText
                  };
                }""")

            base = snap()
            self.assertEqual(base["mode"], "GAP")
            self.assertEqual(base["region"], "BUSAN")
            self.assertEqual(base["sggs"], ["수영구", "해운대구"])
            self.assertEqual(sorted(base["sggOn"]), ["수영구", "해운대구"])
            self.assertTrue(base["busanOn"])
            self.assertFalse(base["allOn"])
            self.assertEqual(base["houseOn"], ["1"])
            self.assertEqual(base["incOn"], ["7000"])
            self.assertEqual(base["goalOn"], ["MAX"])
            self.assertTrue(base["hh300On"])
            self.assertEqual(base["cashOn"], ["20000"])
            self.assertIn("전세 낀 갭 · 부산 수영구 외 1곳 · 2억 이하 · 무주택·1주택 · 연 7천만 · 300세대+", base["summary"])

            steps = []
            # 3. 보유현금 재설정 — 프리셋 버튼 → 프리셋 → 직접 입력(열기·숫자·슬라이더) → 다시 프리셋
            page.click('button.bud-btn[data-v="30000"]')
            steps.append(("3억", snap(), 30000))
            page.click('button.bud-btn[data-v="50000"]')
            steps.append(("5억", snap(), 50000))
            page.click('button.bud-btn[data-v="10000"]')
            steps.append(("1억", snap(), 10000))
            page.click("#btnCustomCash")
            steps.append(("직접 입력 열기", snap(), 10000))
            page.fill("#cashNum", "42000")
            steps.append(("숫자 42000", snap(), 42000))
            page.evaluate("""() => { const r = document.getElementById('cashRange'); r.value = '35000'; r.dispatchEvent(new Event('input', {bubbles:true})); }""")
            steps.append(("슬라이더 35000", snap(), 35000))
            page.click('button.bud-btn[data-v="20000"]')
            steps.append(("다시 2억", snap(), 20000))

            for name, s, cash in steps:
                self.assertEqual(s["cash"], cash, name)
                self.assertEqual(s["mode"], "GAP", name)
                self.assertTrue(s["modeGapOn"], name)
                self.assertEqual(s["region"], "BUSAN", name)
                self.assertTrue(s["busanOn"], name)
                self.assertEqual(s["sggs"], ["수영구", "해운대구"], name)
                self.assertEqual(sorted(s["sggOn"]), ["수영구", "해운대구"], name)
                self.assertTrue(s["hh300On"], name)
                self.assertEqual(s["houseOn"], ["1"], name + " 무주택·1주택 체크 유지")
                self.assertEqual(s["incOn"], ["7000"], name + " 연 7천만 체크 유지")
                self.assertEqual(s["goalOn"], ["MAX"], name + " 우선 기준 체크 유지")
                self.assertIn("무주택·1주택", s["summary"], name)
                self.assertIn("연 7천만", s["summary"], name)
                self.assertIn("300세대+", s["summary"], name)
                self.assertIn("전세 낀 갭 · 부산 수영구 외 1곳", s["summary"], name)
            # 직접 입력 열기 → 현금 버튼만 꺼지고 아래 문항은 그대로
            opened = steps[3][1]
            self.assertEqual(opened["cashOn"], [])
            self.assertTrue(opened["customOn"])
            self.assertNotEqual(opened["customOpen"], "none")
            self.assertEqual(opened["houseOn"], ["1"])
            self.assertEqual(opened["incOn"], ["7000"])
        finally:
            ctx.close()

    def test_home_update_chip_shows_reflected_fix_and_can_be_dismissed(self):
        ctx = self.browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        page = ctx.new_page()
        try:
            page.route("**/api/event", lambda route: route.fulfill(status=202, content_type="application/json", body='{"stored":true}'))
            page.route("**/api/auth/providers", lambda route: route.fulfill(status=200, content_type="application/json", body='{"configured":false}'))
            page.route("**/api/housing-signal*", lambda route: route.fulfill(status=404, content_type="application/json", body="{}"))
            page.route("**/api/me/**", lambda route: route.fulfill(status=401, content_type="application/json", body="{}"))
            page.goto("http://127.0.0.1:%d/index.html" % self.port, wait_until="load")
            page.wait_for_timeout(800)
            chip = page.evaluate("""() => {
              const el = document.getElementById('v2aUpdChip');
              if (!el) return null;
              const txt = el.querySelector('.v2a-upd-txt');
              const r = el.getBoundingClientRect();
              return { hidden: !!el.hidden, text: txt ? txt.innerText.trim() : '', w: r.width, h: r.height,
                       clipped: txt ? (txt.scrollWidth > txt.clientWidth + 1) : true,
                       txtW: txt ? txt.getBoundingClientRect().width : 0,
                       docW: document.documentElement.scrollWidth, vw: window.innerWidth };
            }""")
            self.assertIsNotNone(chip)
            self.assertFalse(chip["hidden"])
            self.assertEqual(chip["text"], "건의 반영 · 14:40 접수→15:30 개선 · 평형대 필터")
            self.assertGreater(chip["w"], 0)
            self.assertFalse(chip["clipped"], "업데이트 공지 문구가 말줄임으로 잘리면 안 된다")
            self.assertEqual(chip["docW"], chip["vw"])
            page.click("#v2aUpdChip .v2a-upd-x")
            page.wait_for_timeout(100)
            after = page.evaluate("""() => ({ hidden: !!document.getElementById('v2aUpdChip').hidden, flag: localStorage.getItem('naejipcut_upd_43_v3'), old: localStorage.getItem('naejipcut_upd_43'), prev: localStorage.getItem('naejipcut_upd_43_v2') })""")
            self.assertTrue(after["hidden"])
            self.assertEqual(after["flag"], "1")
            self.assertIsNone(after["old"])
            self.assertIsNone(after["prev"])
            # 다시 들어와도 닫힌 상태 유지
            page.reload(wait_until="load")
            page.wait_for_timeout(700)
            again = page.evaluate("() => !!document.getElementById('v2aUpdChip').hidden")
            self.assertTrue(again)
        finally:
            ctx.close()

    def test_update_chip_stays_one_line_at_390_and_360(self):
        for width in (390, 360):
            ctx = self.browser.new_context(viewport={"width": width, "height": 844}, is_mobile=True, has_touch=True)
            page = ctx.new_page()
            try:
                page.route("**/api/event", lambda route: route.fulfill(status=202, content_type="application/json", body='{"stored":true}'))
                page.route("**/api/auth/providers", lambda route: route.fulfill(status=200, content_type="application/json", body='{"configured":false}'))
                page.route("**/api/housing-signal*", lambda route: route.fulfill(status=404, content_type="application/json", body="{}"))
                page.route("**/api/me/**", lambda route: route.fulfill(status=401, content_type="application/json", body="{}"))
                page.goto("http://127.0.0.1:%d/index.html" % self.port, wait_until="load")
                page.wait_for_timeout(700)
                info = page.evaluate("""() => {
                  const t = document.querySelector('#v2aUpdChip .v2a-upd-txt');
                  const row = document.getElementById('v2aUpdChip').getBoundingClientRect();
                  return { text: t.innerText.trim(), clipped: t.scrollWidth > t.clientWidth + 1, sw: t.scrollWidth, cw: t.clientWidth,
                           h: row.height, docW: document.documentElement.scrollWidth, vw: window.innerWidth };
                }""")
                self.assertEqual(info["text"], "건의 반영 · 14:40 접수→15:30 개선 · 평형대 필터", width)
                self.assertFalse(info["clipped"], "width=%d sw=%s cw=%s" % (width, info["sw"], info["cw"]))
                self.assertLessEqual(info["h"], 32, width)
                self.assertEqual(info["docW"], info["vw"], width)
            finally:
                ctx.close()

    def test_feedback_reflected_log_shows_received_and_reflected_times(self):
        ctx, page = self._open_input()
        try:
            page.evaluate("() => v2aOpenView('feedback')")
            page.wait_for_timeout(300)
            log = page.evaluate("""() => {
              const lis = document.querySelectorAll('.v2a-fb-log-list li');
              const li = lis[0], li2 = lis[1];
              if (!li || !li2) return null;
              const pick = (el) => {
                const times = el.querySelector('.v2a-fb-times');
                const r = el.getBoundingClientRect();
                return { text: el.innerText.replace(/\\s+/g, ' ').trim(), hasTimes: !!times, timesText: times ? times.innerText.trim() : '',
                         dt: el.querySelector('time') ? el.querySelector('time').getAttribute('datetime') : '',
                         inBox: r.right <= window.innerWidth + 0.5 && r.left >= -0.5 };
              };
              return { first: pick(li), second: pick(li2), docW: document.documentElement.scrollWidth, vw: window.innerWidth };
            }""")
            self.assertIsNotNone(log)
            # 첫 줄 = 14:40 접수 평형대 필터 건의
            first = log["first"]
            self.assertIn("평형대·전용면적 구간 필터 추가", first["text"])
            self.assertTrue(first["hasTimes"])
            self.assertEqual(first["timesText"], "14:40 접수 → 15:30 반영")
            self.assertEqual(first["dt"], "2026-12-31T15:30+09:00")
            self.assertIn("14:40 접수 → 15:30 반영", first["text"])
            self.assertTrue(first["inBox"])
            # 바로 아래 줄 = 14:30 접수 보유현금 건의(그대로 유지)
            second = log["second"]
            self.assertIn("보유현금 변경 시 아래 선택 조건 유지", second["text"])
            self.assertTrue(second["hasTimes"])
            self.assertEqual(second["timesText"], "14:30 접수 → 14:41 반영")
            self.assertEqual(second["dt"], "2026-12-31T14:41+09:00")
            self.assertTrue(second["inBox"])
            self.assertEqual(log["docW"], log["vw"])
        finally:
            ctx.close()


if __name__ == "__main__":
    unittest.main()
