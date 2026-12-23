"""첫 화면 대표 조건 프리셋 4종(현금 1억·연봉 5천·생애최초 무주택 / 2억·6천 / 3억·8천 / 5억·1억) + preset_click 이벤트 검증.

실행: python3 -m unittest discover -s tests -v  (저장소 루트에서)

- build_site.py·dist/index.html·dist/app.js에 프리셋 칩 4개(2×2 그리드)·함수·이벤트 호출이 들어갔는지
- quickjs로 applyQuickPreset을 실행해 입력값(현금·연소득·생애최초·주택 수) 세팅·활성 칩 강조·트래킹·결과 접기 호출을 확인
- functions/api/event.js가 preset_click을 받아 프리셋별로 집계하는지 quickjs로 확인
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

import build_site as bs  # noqa: E402

try:
    import quickjs  # type: ignore
except Exception:  # pragma: no cover - 환경에 따라 없을 수 있음
    quickjs = None

try:
    import esprima  # type: ignore
except Exception:  # pragma: no cover
    esprima = None

DIST = os.path.join(REPO_ROOT, "dist")
EVENT_JS = os.path.join(REPO_ROOT, "functions", "api", "event.js")
KST = timezone(timedelta(hours=9))

PRESETS = [
    ("cash1_inc5_first", 10000, 5000, "현금 1억", "연봉 5천", "생애최초 · 무주택"),
    ("cash2_inc6", 20000, 6000, "현금 2억", "연봉 6천", "사회초년 · 1인"),
    ("cash3_inc8", 30000, 8000, "현금 3억", "연봉 8천", "맞벌이 · 30대"),
    ("cash5_inc10", 50000, 10000, "현금 5억", "연봉 1억", "상급지 갈아타기"),
]

CASH_STRIP = [
    ("cash6", 60000, "6억"), ("cash8", 80000, "8억"),
    ("cash10", 100000, "10억"), ("cash12", 120000, "12억"),
    ("cash14", 140000, "14억"), ("cash16", 160000, "16억"),
    ("cash18", 180000, "18억"), ("cash20", 200000, "20억"),
]


def _extract_preset_block(app_js):
    start = app_js.index("// ── 첫 화면 대표 조건 프리셋 ──")
    end = app_js.index("// 진짜 필요 현금", start)
    return app_js[start:end]


class QuickPresetStaticTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.index = f.read()
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            cls.app = f.read()
        with open(os.path.join(REPO_ROOT, "build_site.py"), encoding="utf-8-sig") as f:
            cls.source = f.read()
        with open(EVENT_JS, encoding="utf-8") as f:
            cls.event_js = f.read()
        with open(os.path.join(REPO_ROOT, "docs", "analytics-events.md"), encoding="utf-8") as f:
            cls.doc = f.read()

    def test_four_preset_chips_live_in_source_and_built_html(self):
        for html in (self.index, self.source):
            for pid, cash, inc, main, sub, tag in PRESETS:
                self.assertIn('class="preset-chip" data-preset="%s" onclick="applyQuickPreset(\'%s\')"' % (pid, pid), html)
                self.assertIn('<span class="pc-tag">%s</span><span class="pc-main">%s</span><span class="pc-sub">%s</span>' % (tag, main, sub), html)
            self.assertIn('id="presetBox"', html)
            self.assertIn('class="preset-chips" role="group"', html)
            self.assertIn('<span class="preset-title">대표 조건 바로 보기</span><span class="preset-hint">탭하면 바로 계산</span>', html)
            self.assertNotIn("원클릭 프리셋", html)
            self.assertEqual(html.count('class="preset-chip" data-preset='), 4)

    def test_preset_order_starts_with_cash1_first_home(self):
        # 1~3억 1위·생애최초 구간이 첫 번째 칸(첫 줄 왼쪽)이고 2억·6천이 바로 옆(첫 줄 오른쪽)
        idx = [self.index.index('data-preset="%s"' % pid) for pid, *_ in PRESETS]
        self.assertEqual(idx, sorted(idx))
        self.assertLess(self.index.index('data-preset="cash1_inc5_first"'), self.index.index('data-preset="cash2_inc6"'))
        self.assertLess(self.index.index('data-preset="cash2_inc6"'), self.index.index('data-preset="cash3_inc8"'))
        self.assertLess(self.index.index('data-preset="cash3_inc8"'), self.index.index('data-preset="cash5_inc10"'))

    def test_presets_sit_above_form_and_summary_on_first_screen(self):
        # 헤드라인 아래, 접히는 필터 패널(filterPanelWrap) 바깥에 있어야 조건 패널이 접혀도 보인다
        sub_idx = self.index.index('class="sub-line">내 현금·월급 컷에 딱 드는 집')
        preset_idx = self.index.index('id="presetBox"')
        summary_idx = self.index.index('id="filterSummaryBar"')
        panel_idx = self.index.index('id="filterPanelWrap"')
        self.assertTrue(sub_idx < preset_idx < summary_idx < panel_idx)

    def test_app_js_matches_dist_and_preset_logic_present(self):
        self.assertEqual(self.app, bs.APP_JS_CODE)
        for needle in [
            "var QUICK_PRESETS = {",
            "function syncQuickPresets()",
            "function applyQuickPreset(id)",
            "cash1_inc5_first: { cash: 10000, inc: 5000, first: 1 },",
            "cash2_inc6: { cash: 20000, inc: 6000 },",
            "cash3_inc8: { cash: 30000, inc: 8000 },",
            "cash5_inc10: { cash: 50000, inc: 10000 }",
            "curFirstHome = p.first ? 1 : 0;",
            "if (curFirstHome) curHouses = 1;",
            "(curFirstHome ? 1 : 0) === (p.first ? 1 : 0)",
            'window.radarTrack("preset_click", { preset: id });',
            'window.radarTrack("input_start", {}, true);',
            "syncQuickPresets();",
        ]:
            self.assertIn(needle, self.app)
        if esprima is not None:
            esprima.parseScript(self.app)

    def test_cash_strip_6_to_20_lives_below_preset_chips_in_source_and_built_html(self):
        for html in (self.index, self.source):
            self.assertIn('class="preset-more-row" role="group" aria-label="더 큰 현금 6억~20억 바로 보기"', html)
            self.assertIn('<span class="pm-label" aria-hidden="true">더 큰 현금</span>', html)
            self.assertIn('class="preset-more-scroll"', html)
            for pid, cash, label in CASH_STRIP:
                self.assertIn(
                    'class="preset-more-chip" data-more-preset="%s" onclick="applyCashStripPreset(\'%s\')" aria-pressed="false">%s</button>' % (pid, pid, label),
                    html,
                )
            self.assertEqual(html.count('class="preset-more-chip" data-more-preset='), 8)
            # 기존 2×2 프리셋 4개는 그대로
            self.assertEqual(html.count('class="preset-chip" data-preset='), 4)
            # 가로 칩은 2×2 그리드 바로 아래, 요약 바·필터 패널 위
            strip_idx = html.index('class="preset-more-row"')
            self.assertGreater(strip_idx, html.index('data-preset="cash5_inc10"'))
            self.assertLess(strip_idx, html.index('id="filterSummaryBar"'))
            # 6억~20억 순서
            idx = [html.index('data-more-preset="%s"' % pid) for pid, _, _ in CASH_STRIP]
            self.assertEqual(idx, sorted(idx))

    def test_cash_strip_css_scroll_quiet_and_active_states(self):
        for needle in [
            ".preset-more-row {{ position: relative; z-index: 1; display: flex; align-items: center; gap: 7px; margin-top: 7px; min-width: 0; }}",
            ".preset-more-scroll {{ flex: 1 1 auto; min-width: 0; display: flex; flex-wrap: nowrap; align-items: center; gap: 5px; overflow-x: auto; -webkit-overflow-scrolling: touch; scrollbar-width: none; -ms-overflow-style: none;",
            ".preset-more-scroll::-webkit-scrollbar {{ display: none; }}",
            "border: 1px solid rgba(148,163,184,0.26); background: rgba(11,16,30,0.62);",
            ".preset-more-chip.active {{ border-color: rgba(255,240,205,0.82); background: linear-gradient(135deg, #F8E8BC 0%, #E8CA7C 48%, #D0A651 100%);",
            ".preset-more-chip {{ min-height:32px; padding:0 9px; font-size:11px; }}",
        ]:
            self.assertIn(needle, self.source)
        for needle in [
            "var QUICK_CASH_STRIP = {",
            "cash6: 60000, cash8: 80000, cash10: 100000, cash12: 120000,",
            "cash14: 140000, cash16: 160000, cash18: 180000, cash20: 200000",
            "function applyCashStripPreset(id)",
            'document.querySelectorAll(".preset-more-chip").forEach(function(el) {',
            'var v = QUICK_CASH_STRIP[el.getAttribute("data-more-preset")];',
            "if (!curIncome || Number(curIncome) <= 0) curIncome = 10000;",
            'window.radarTrack("preset_click", { preset: id });',
        ]:
            self.assertIn(needle, self.app)
        # preset_click 은 두 함수(2×2·가로 칩) 모두에서 같은 이벤트 이름을 쓴다
        self.assertEqual(self.app.count('window.radarTrack("preset_click", { preset: id });'), 2)
        if esprima is not None:
            esprima.parseScript(self.app)

    def test_event_api_and_docs_allow_preset_click(self):
        self.assertIn('"preset_click"', self.event_js)
        self.assertIn("`preset_click`", self.doc)
        self.assertIn("이벤트 21개", self.doc)
        for pid, *_ in PRESETS:
            self.assertIn(pid, self.doc)
        for pid, _, _ in CASH_STRIP:
            self.assertIn(pid, self.doc)
        self.assertIn("고정된 4개 조합", self.doc)
        self.assertIn("6억~20억 가로 스크롤 칩", self.doc)

    def test_preset_css_2x2_grid_and_mobile_touch_target(self):
        for needle in [
            ".preset-chips {{ position: relative; z-index: 1; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 7px; }}",
            "border: 1px solid rgba(212,175,55,0.28);",
            "inset 0 1px 0 rgba(255,244,214,0.16)",
            ".preset-chip.active {{ border-color: rgba(255,240,205,0.85); background: linear-gradient(135deg, #F8E8BC 0%, #E8CA7C 48%, #D0A651 100%);",
            ".preset-chip.active .pc-main {{ color: #101A2E; }}",
            "@media (max-width:360px)",
        ]:
            self.assertIn(needle, self.source)
        # 3열 그리드는 더 이상 쓰지 않는다 (4개 프리셋 2×2)
        self.assertNotIn("grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; }}", self.source)
        # 360px 이하 보정 규칙 안에 프리셋 크기 조정이 들어 있다 (터치 타깃 44px 이상 유지)
        m = re.search(r"@media \(max-width:360px\) \{\{(.*?)\}\}\s*</style>", self.source, re.S)
        self.assertIsNotNone(m)
        self.assertIn(".preset-chip {{ min-height:56px;", m.group(1))


@unittest.skipIf(quickjs is None, "quickjs 없음")
class QuickPresetBehaviorTest(unittest.TestCase):
    HARNESS = r'''
var __renders = 0, __collapses = 0, __tracked = [];
function __El(attrs) {
  this.attrs = attrs || {};
  this.style = {};
  this.value = "";
  this.innerText = "";
  this.classes = {};
  var self = this;
  this.classList = {
    toggle: function (c, on) { self.classes[c] = !!on; },
    add: function (c) { self.classes[c] = true; },
    remove: function (c) { self.classes[c] = false; },
    contains: function (c) { return !!self.classes[c]; }
  };
}
__El.prototype.getAttribute = function (k) { return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; };
__El.prototype.setAttribute = function (k, v) { this.attrs[k] = String(v); };

var __chips = [
  new __El({ "data-preset": "cash1_inc5_first" }),
  new __El({ "data-preset": "cash2_inc6" }),
  new __El({ "data-preset": "cash3_inc8" }),
  new __El({ "data-preset": "cash5_inc10" })
];
var __moreChips = ["cash6", "cash8", "cash10", "cash12", "cash14", "cash16", "cash18", "cash20"].map(function (id) {
  return new __El({ "data-more-preset": id });
});
var __budBtns = [10000, 20000, 30000, 50000, 100000].map(function (v) { return new __El({ "data-v": String(v) }); });
var __customBtn = new __El({});
__budBtns.push(__customBtn);
var __houseBtns = [1, 2, 3, 4].map(function (h) { return new __El({ "data-h": String(h) }); });
var __incBtns = [5000, 7000, 10000, 15000, 0].map(function (v) { return new __El({ "data-inc": String(v) }); });
var __ids = {};
["btnCustomCash", "customCashWrap", "cashNum", "cashRange", "customCashLabel", "firstHomeBtn"].forEach(function (id) { __ids[id] = new __El({}); });

var document = {
  querySelectorAll: function (sel) {
    if (sel === ".preset-chip") return __chips;
    if (sel === ".preset-more-chip") return __moreChips;
    if (sel === ".bud-btn") return __budBtns;
    if (sel === ".house-btn") return __houseBtns;
    if (sel === ".inc-btn") return __incBtns;
    return [];
  },
  getElementById: function (id) { return __ids[id] || null; }
};
var window = { radarTrack: function (ev, props, once) { __tracked.push([ev, props, once === true]); } };
var curCash = 30000, curIncome = 10000, curHouses = 1, curFirstHome = 0, showLimit = 25;
function fmtEok(m) { return String(m); }
var CASH_INPUT_MIN = 0, CASH_INPUT_MAX = 300000;
function clampCashValue(v) {
  v = Math.round(Number(v));
  if (!isFinite(v)) v = 0;
  return Math.min(CASH_INPUT_MAX, Math.max(CASH_INPUT_MIN, v));
}
function syncFirstHomeBtn() {
  var fb = __ids.firstHomeBtn;
  fb.classList.toggle("active", !!curFirstHome);
  fb.setAttribute("aria-pressed", curFirstHome ? "true" : "false");
}
// 실제 renderAll()도 updateFilterSummary() 다음에 syncQuickPresets()를 호출한다
function renderAll() { __renders++; syncQuickPresets(); }
function collapseFilterPanel() { __collapses++; }
''' + _extract_preset_block(bs.APP_JS_CODE) + r'''
var __out = {};
function __snapshot() {
  return {
    cash: curCash, inc: curIncome, houses: curHouses, first: curFirstHome,
    renders: __renders, collapses: __collapses, showLimit: showLimit,
    tracked: __tracked.slice(),
    chips: __chips.map(function (c) { return { cls: !!c.classes.active, pressed: c.getAttribute("aria-pressed") }; }),
    moreChips: __moreChips.map(function (c) { return { cls: !!c.classes.active, pressed: c.getAttribute("aria-pressed") }; }),
    cashNum: __ids.cashNum.value, cashRange: __ids.cashRange.value, cashLabel: __ids.customCashLabel.innerText,
    customWrap: __ids.customCashWrap.style.display, customActive: !!__customBtn.classes.active, customBtnActive: !!__ids.btnCustomCash.classes.active,
    budActive: __budBtns.slice(0, 5).map(function (b) { return !!b.classes.active; }),
    houseActive: __houseBtns.map(function (b) { return !!b.classes.active; }),
    incActive: __incBtns.map(function (b) { return !!b.classes.active; }),
    firstBtn: { cls: !!__ids.firstHomeBtn.classes.active, pressed: __ids.firstHomeBtn.getAttribute("aria-pressed") }
  };
}
__out.initial = __snapshot();
applyQuickPreset("cash1_inc5_first");
__out.cash1 = __snapshot();
applyQuickPreset("cash2_inc6");
__out.cash2 = __snapshot();
applyQuickPreset("cash3_inc8");
__out.cash3 = __snapshot();
applyQuickPreset("cash5_inc10");
__out.cash5 = __snapshot();
applyQuickPreset("unknown_id");
__out.unknown = __snapshot();
// 생애최초 토글만 바뀌면 cash1·inc5 상태에서도 프리셋 강조가 풀리고, first=1이면 다시 켜진다
curCash = 10000; curIncome = 5000; curFirstHome = 0; syncQuickPresets();
__out.sameNoFirst = __snapshot();
curCash = 10000; curIncome = 5000; curFirstHome = 1; syncQuickPresets();
__out.sameFirst = __snapshot();
// 프리셋이 아닌 값(직접 입력)으로 바꾸면 강조가 풀린다
curCash = 42000; curIncome = 6000; curFirstHome = 0; syncQuickPresets();
__out.custom = __snapshot();
// 6~20억 가로 칩: 현재 연소득(7000)·주택 수(2주택) 유지는 그대로, 현금만 10억으로 바뀐다
curCash = 42000; curIncome = 7000; curHouses = 2; curFirstHome = 0; syncQuickPresets();
__out.beforeStrip = __snapshot();
applyCashStripPreset("cash10");
__out.strip10 = __snapshot();
// 연소득 0(제한없음)이면 1억으로 보정하고, 6억은 직접 입력 상태(커스텀)로 표시된다
curIncome = 0; curCash = 42000; curHouses = 1; curFirstHome = 0; syncQuickPresets();
applyCashStripPreset("cash6");
__out.strip6Fallback = __snapshot();
// 생애최초·1주택·연소득 1.5억을 유지한 채 20억 선택
curIncome = 15000; curHouses = 1; curFirstHome = 1; applyCashStripPreset("cash20");
__out.strip20Preserve = __snapshot();
// 알 수 없는 id는 아무것도 바꾸지 않는다
applyCashStripPreset("cash99");
__out.stripUnknown = __snapshot();
// 현금을 직접 바꾸면 스트립 강조도 풀린다
curCash = 70000; syncQuickPresets();
__out.customAfterStrip = __snapshot();
JSON.stringify(__out);
'''


    def test_apply_preset_sets_values_syncs_ui_tracks_and_collapses(self):
        ctx = quickjs.Context()
        ctx.eval(self.HARNESS)
        res = json.loads(ctx.eval("JSON.stringify(__out)"))

        # 처음에는 어느 칩도 활성 아님 (기본값 3억·1억은 프리셋과 다름)
        self.assertEqual([c["cls"] for c in res["initial"]["chips"]], [False, False, False, False])
        self.assertEqual([res["initial"]["budActive"][i] for i in range(5)], [False, False, False, False, False])
        self.assertEqual(res["initial"]["houseActive"], [False, False, False, False])
        self.assertEqual(res["initial"]["firstBtn"]["cls"], False)

        expect = {
            "cash1": (10000, 5000, 1, 1, 0, 0, "cash1_inc5_first"),
            "cash2": (20000, 6000, 0, 1, 1, 1, "cash2_inc6"),
            "cash3": (30000, 8000, 0, 1, 2, 2, "cash3_inc8"),
            "cash5": (50000, 10000, 0, 1, 3, 3, "cash5_inc10"),
        }
        for n, (key, (cash, inc, first, houses, chip_idx, bud_idx, pid)) in enumerate(expect.items(), start=1):
            s = res[key]
            self.assertEqual(s["cash"], cash)
            self.assertEqual(s["inc"], inc)
            self.assertEqual(s["first"], first)
            self.assertEqual(s["houses"], houses)
            self.assertEqual(s["cashNum"], cash)
            self.assertEqual(s["cashLabel"], str(cash))
            self.assertEqual(s["customWrap"], "none")
            self.assertFalse(s["customActive"])
            self.assertEqual([i == bud_idx for i in range(5)], s["budActive"])
            self.assertEqual(s["houseActive"], [True, False, False, False])
            self.assertEqual([c["cls"] for c in s["chips"]], [i == chip_idx for i in range(4)])
            self.assertEqual(s["chips"][chip_idx]["pressed"], "true")
            self.assertEqual(s["firstBtn"]["cls"], first == 1)
            self.assertEqual(s["firstBtn"]["pressed"], "true" if first else "false")
            self.assertEqual(s["renders"], n)
            self.assertEqual(s["collapses"], n)
            self.assertEqual(s["tracked"][-1], ["preset_click", {"preset": pid}, False])
            self.assertEqual(s["tracked"][-2], ["input_start", {}, True])

        # 생애최초 프리셋은 연소득 5천 버튼·무주택(1) 주택 버튼이 켜진다
        self.assertEqual(res["cash1"]["incActive"], [True, False, False, False, False])
        # 5억·1억은 기존 연소득 '1억' 버튼과도 일치한다
        self.assertEqual(res["cash5"]["incActive"], [False, False, True, False, False])
        # 6천·8천은 기존 버튼(5천/7천/1억/1.5억/제한없음)에 없어 아무 버튼도 켜지지 않는다
        self.assertEqual(res["cash2"]["incActive"], [False, False, False, False, False])
        self.assertEqual(res["cash3"]["incActive"], [False, False, False, False, False])
        # 생애최초 프리셋 뒤 일반 프리셋을 누르면 생애최초 토글은 꺼진다
        self.assertEqual(res["cash2"]["first"], 0)

        # 알 수 없는 id는 아무것도 바꾸지 않는다
        self.assertEqual(res["unknown"]["cash"], 50000)
        self.assertEqual(res["unknown"]["first"], 0)
        self.assertEqual(res["unknown"]["renders"], 4)
        self.assertEqual(res["unknown"]["collapses"], 4)

        # 같은 현금·연소득이라도 생애최초 여부가 다르면 다른 프리셋으로 강조한다
        self.assertEqual([c["cls"] for c in res["sameNoFirst"]["chips"]], [False, False, False, False])
        self.assertEqual([c["cls"] for c in res["sameFirst"]["chips"]], [True, False, False, False])

        # 직접 입력한 현금이면 프리셋 강조 해제
        self.assertEqual([c["cls"] for c in res["custom"]["chips"]], [False, False, False, False])

        # 6~20억 가로 칩: 초기에는 모두 비활성
        self.assertEqual([c["cls"] for c in res["beforeStrip"]["moreChips"]], [False] * 8)

        # 10억 탭: 현금 100000·현재 연소득 7000·2주택 유지, 10억 이하 버튼 활성·커스텀 닫힘
        s10 = res["strip10"]
        self.assertEqual(s10["cash"], 100000)
        self.assertEqual(s10["inc"], 7000)
        self.assertEqual(s10["houses"], 2)
        self.assertEqual(s10["first"], 0)
        self.assertEqual(s10["cashNum"], 100000)
        self.assertEqual(s10["cashLabel"], "100000")
        self.assertEqual(s10["customWrap"], "none")
        self.assertFalse(s10["customActive"])
        self.assertEqual(s10["budActive"], [False, False, False, False, True])
        self.assertEqual(s10["incActive"], [False, True, False, False, False])
        self.assertEqual([c["cls"] for c in s10["chips"]], [False, False, False, False])
        self.assertEqual([c["cls"] for c in s10["moreChips"]], [i == 2 for i in range(8)])
        self.assertEqual(s10["moreChips"][2]["pressed"], "true")
        self.assertEqual(s10["moreChips"][0]["pressed"], "false")
        self.assertEqual(s10["renders"], res["beforeStrip"]["renders"] + 1)
        self.assertEqual(s10["collapses"], res["beforeStrip"]["collapses"] + 1)
        self.assertEqual(s10["tracked"][-1], ["preset_click", {"preset": "cash10"}, False])
        self.assertEqual(s10["tracked"][-2], ["input_start", {}, True])

        # 연소득 0이면 1억(10000)으로 보정, 6억은 직접 입력 상태
        s6 = res["strip6Fallback"]
        self.assertEqual(s6["cash"], 60000)
        self.assertEqual(s6["inc"], 10000)
        self.assertEqual(s6["incActive"], [False, False, True, False, False])
        self.assertEqual(s6["customWrap"], "block")
        self.assertTrue(s6["customBtnActive"])
        self.assertEqual(s6["budActive"], [False, False, False, False, False])
        self.assertEqual([c["cls"] for c in s6["moreChips"]], [i == 0 for i in range(8)])
        self.assertEqual(s6["moreChips"][0]["pressed"], "true")
        self.assertEqual(s6["tracked"][-1], ["preset_click", {"preset": "cash6"}, False])

        # 20억: 생애최초·1주택·연소득 1.5억 유지, 슬라이더 범위(0~300000) 안이라 그대로 200000
        s20 = res["strip20Preserve"]
        self.assertEqual(s20["cash"], 200000)
        self.assertEqual(s20["inc"], 15000)
        self.assertEqual(s20["houses"], 1)
        self.assertEqual(s20["first"], 1)
        self.assertEqual(s20["cashNum"], 200000)
        self.assertEqual(s20["cashRange"], 200000)
        self.assertEqual(s20["incActive"], [False, False, False, True, False])
        self.assertEqual([c["cls"] for c in s20["moreChips"]], [i == 7 for i in range(8)])
        self.assertEqual(s20["tracked"][-1], ["preset_click", {"preset": "cash20"}, False])

        # 알 수 없는 id는 무시
        self.assertEqual(res["stripUnknown"]["cash"], 200000)
        self.assertEqual(res["stripUnknown"]["renders"], s20["renders"])
        self.assertEqual(res["stripUnknown"]["collapses"], s20["collapses"])

        # 현금을 직접 바꾸면 가로 칩 강조 해제
        self.assertEqual([c["cls"] for c in res["customAfterStrip"]["moreChips"]], [False] * 8)
        self.assertEqual([c["cls"] for c in res["customAfterStrip"]["chips"]], [False] * 4)


EVENT_SHIM_JS = r'''
function Response(body, init) {
  this._body = typeof body === "string" ? body : String(body);
  this.status = (init && init.status) || 200;
  this.headers = (init && init.headers) || {};
}
function TextEncoder() {}
TextEncoder.prototype.encode = function (str) {
  var out = [];
  for (var i = 0; i < str.length; i++) {
    var c = str.charCodeAt(i);
    if (c < 0x80) out.push(c);
    else if (c < 0x800) out.push(0xC0 | (c >> 6), 0x80 | (c & 63));
    else out.push(0xE0 | (c >> 12), 0x80 | ((c >> 6) & 63), 0x80 | (c & 63));
  }
  return new Uint8Array(out);
};
var crypto = {
  subtle: { digest: function () { return Promise.resolve(new Uint8Array(12).fill(7)); } }
};
function makeKV() {
  var store = {};
  return {
    get: function (k) { return Promise.resolve(Object.prototype.hasOwnProperty.call(store, k) ? store[k] : null); },
    put: function (k, v) { store[k] = String(v); return Promise.resolve(); },
    _store: store
  };
}
var __env = { RADAR_EVENTS: makeKV() };
var __req = null;
var __out = null;
'''


@unittest.skipIf(quickjs is None, "quickjs 없음")
class EventApiPresetClickTest(unittest.TestCase):
    def _run_post(self, payload):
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
              headers: { get: function () { return null; } },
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

    def test_preset_click_is_stored_with_preset_counter(self):
        for pid in ("cash2_inc6", "cash1_inc5_first", "cash10"):
            res = self._run_post({
                "event": "preset_click", "source": "threads", "device": "mobile", "anon": "anon-1",
                "props": {"preset": pid},
            })
            self.assertEqual(res["status"], 202)
            self.assertTrue(res["body"]["stored"])
            today = datetime.now(KST).strftime("%Y-%m-%d")
            store = res["store"]
            self.assertEqual(store[f"cnt:{today}:preset_click"], "1")
            self.assertEqual(store[f"cnt:{today}:preset_click:preset:{pid}"], "1")
            self.assertEqual(store[f"cnt:{today}:preset_click:src:threads"], "1")
            self.assertEqual(store[f"cnt:{today}:preset_click:device:mobile"], "1")
            self.assertEqual(store[f"ucnt:{today}:preset_click"], "1")

    def test_unknown_event_still_rejected(self):
        res = self._run_post({"event": "not_an_event", "source": "direct", "device": "mobile", "anon": "anon-1", "props": {}})
        self.assertEqual(res["status"], 400)
        self.assertEqual(res["body"]["reason"], "bad_event")


if __name__ == "__main__":
    unittest.main()
