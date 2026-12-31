# -*- coding: utf-8 -*-
"""내집컷 건의 반영(2026-12-31 14:40) — 평형대·전용면적 구간 필터 + 목록 카드 전용면적 범위 + 신호등 지도 '매수자 기준' 문구.

유저 제보: "시군구 검색 후 단지 상세에 들어가야 전용면적·평형별 정보를 확인할 수 있는데..
           평형대, 전용면적 구간별로 옵션 선택 후 관심 단지 검색도 할 수 있으면 좋을 것 같아요."
직노님 추가 지시: 신호등 지도 — "근데 미분양이 느는데 왜 유리야?" → 상단에 '집 살 사람(매수자) 기준 신호등' 명시 +
           상세 카드 각 지표에 매수자 기준 1줄 근거.

검증:
- 정적: 구간 경계(build AREA_BAND_BOUNDS ↔ app AREA_BANDS) · data-lite am 열 · 칩 마커업·CSS · 옛 세부 필터 전용면적 select 제거
        · 신호등 매수자 기준 문구/CSS
- quickjs: 구간 경계값 · rowAreaMask(타입 전체) · passAreaBandFilter(OR/단일) · toggleAreaBand/parseAreaBands · areaRangeText
           · expandLiteRows 의 __am 비트마스크 · 신호등 why 문구(미분양 유리/관망/주의, 매매 과열/급감, 전세가율 역전세/약함)
- Playwright(360·390·412): 제보 조건에서 칩 클릭 → 목록 감소·해당 구간 단지만 · 카드 전용면적 범위 잘림 0
           · 3.보유현금 변경 시 선택 유지(PR #68 회귀) · 단지 검색·관심 단지·V2A 검색/관심에서도 동일 필터
           · 360·390·412 가로 넘침 0px · 신호등 지도 상단 문구·상세 근거 줄 잘림/겹침/넘침 0
"""
import collections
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
FIXTURE = os.path.join(REPO_ROOT, "tests", "fixtures", "housing_signal_sample.json")
SIGNAL_URL = "https://raw.githubusercontent.com/kwangil7lee-cloud/threads-cards/main/data/housing_signal.json"
CHIP_TEXT = "건의 반영 · 14:40 접수→15:30 개선 · 평형대 필터"


def _fn_block(app_js, name):
    start = app_js.index("function %s(" % name)
    m = re.search(r"\n(?:function |var |// ──)", app_js[start + 10:])
    end = start + 10 + m.start() if m else len(app_js)
    return app_js[start:end]


class AreaFilterStaticTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.html = f.read()
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            cls.app = f.read()
        with open(os.path.join(DIST, "data-lite.js"), encoding="utf-8") as f:
            cls.lite = f.read()

    def test_app_js_matches_source(self):
        self.assertEqual(self.app, bs.APP_JS_CODE)

    def test_band_bounds_match_between_python_and_js(self):
        # build_site.AREA_BAND_BOUNDS 와 app.js AREA_BANDS 가 같은 키·비트·경계를 쓴다
        py = [(k, bit, lo, hi) for k, bit, lo, hi in bs.AREA_BAND_BOUNDS]
        js = re.findall(r'\{ k: "(\w+)",\s+bit: (\d+),\s+lo: ([\d.]+),\s+hi: ([\d.]+|Infinity)', self.app)
        self.assertEqual(len(js), 5)
        self.assertEqual([p[0] for p in py], [j[0] for j in js])
        self.assertEqual([p[1] for p in py], [int(j[1]) for j in js])
        for p, j in zip(py, js):
            self.assertAlmostEqual(p[2], float(j[2]))
            if p[3] != float("inf"):
                self.assertAlmostEqual(p[3], float(j[3]))
        # 같은 평형의 0.1㎡ 차이가 경계를 넘지 않는지
        self.assertEqual(bs.area_band_bit(59.9), bs.area_band_bit(60.0))
        self.assertEqual(bs.area_band_bit(84.9), bs.area_band_bit(85.0))
        self.assertEqual(bs.area_band_bit(114.9), bs.area_band_bit(115.0))
        self.assertEqual(bs.area_band_bit(59.9), 1)
        self.assertEqual(bs.area_band_bit(74.9), 2)
        self.assertEqual(bs.area_band_bit(84.0), 4)
        self.assertEqual(bs.area_band_bit(101.8), 8)
        self.assertEqual(bs.area_band_bit(129.0), 16)
        self.assertEqual(bs.area_band_bit(0), 0)

    def test_area_band_mask_uses_all_types(self):
        row = ["x", "SEOUL", "강남구", "역삼동", "테스트", 500, 80000, 50000, 60, 30000, 0, 0, 0, 70, 0, 0, 0,
               "NORMAL", "", "", "", "", "", "", 0, 84.9, 0, "2015.01",
               [[41.5, 12, 1, 0, "", 0], [59.9, 18, 1, 0, "", 0], [84.9, 26, 1, 0, "", 0], [148.2, 45, 1, 0, "", 0]]]
        # 대표 84.9 만 보면 G 하나지만, 타입 전체로는 S·G·XL = 1|4|16 = 21
        self.assertEqual(bs.area_band_mask(row), 1 | 4 | 16)
        # 타입이 비면 대표 전용면적·없으면 0
        row2 = list(row)
        row2[28] = []
        self.assertEqual(bs.area_band_mask(row2), 4)
        row3 = list(row)
        row3[28] = []
        row3[25] = 0
        self.assertEqual(bs.area_band_mask(row3), 0)

    def test_lite_payload_carries_area_band_mask(self):
        m = re.search(r"window\.LITE_DATA=(\{.*?\});", self.lite, re.S)
        payload = json.loads(m.group(1))
        am = payload["col"]["am"]
        self.assertEqual(len(am), payload["n"])
        # 분포 확인: 모든 단지가 구간 비트 1개 이상, 0~31 범위
        self.assertTrue(all(0 <= v <= 31 for v in am))
        self.assertTrue(all(v > 0 for v in am))
        self.assertTrue(any(v & 4 for v in am))

    def test_expand_lite_rows_attaches_mask_property(self):
        self.assertIn('if (C.am) out[i].__am = C.am[i];', self.app)
        # 29칸 행 모양은 그대로(기존 계약 유지)
        body = self.app[self.app.index("function expandLiteRows() {"):self.app.index("window.onLiteRowsLoaded = function()", self.app.index("function expandLiteRows() {"))]
        row_src = body[body.index("out[i] = ["):body.index("];", body.index("out[i] = ["))]
        slots = [x.strip() for x in row_src[len("out[i] = ["):].split(",")]
        self.assertEqual(len(slots), 29)

    def test_chip_markup_and_css(self):
        # 맞춤 찾기·단지 검색·관심 단지 공용 목록(#listSection) 위에 칩 영역
        ls = self.html[self.html.index('id="listSection"'):self.html.index('id="moreBtn"')]
        self.assertIn('id="areaFilterBar"', ls)
        self.assertLess(ls.index('id="areaFilterBar"'), ls.index('id="cardList"'))
        # V2A 단지 검색·관심 단지 화면에도
        self.assertIn('id="v2aSearchAreaFilter"', self.html)
        self.assertIn('id="v2aWatchAreaFilter"', self.html)
        self.assertLess(self.html.index('id="v2aSearchAreaFilter"'), self.html.index('id="v2aSearchResults"'))
        self.assertLess(self.html.index('id="v2aWatchAreaFilter"'), self.html.index('id="v2aWatchBody"'))
        # 3열 그리드 2줄(전체 + 5구간 = 6칸)
        self.assertIn(".area-filter-chips{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:5px;}", self.html)
        # 옛 세부 필터의 전용면적 select 는 제거(중복·충돌 방지)
        self.assertNotIn('id="areaSelect"', self.html)
        self.assertNotIn("curAreaF = (document.getElementById", self.app)
        # 칩 라벨
        for lbl in ('"~59㎡",    name: "소형"', '"60~83㎡",  name: "중소형"', '"84~85㎡",  name: "국민평형"',
                    '"86~115㎡", name: "중대형"', '"116㎡~",  name: "대형"'):
            self.assertIn(lbl, self.app)

    def test_filters_wired_into_all_list_surfaces(self):
        self.assertIn("if (!passAreaBandFilter(d)) return false; // 평형대·전용면적 구간(칩)", _fn_block(self.app, "passAdvFilters"))
        ra = _fn_block(self.app, "renderAll")
        self.assertIn("favs.indexOf(d[0]) !== -1 && passAreaBandFilter(d)", ra)          # 관심 단지
        self.assertIn(".filter(passAreaBandFilter)", ra)                                  # 검색 인기 TOP30
        self.assertIn("if (!passAreaBandFilter(d)) return false;\n        var guShort", ra)  # 검색 결과
        self.assertIn("areaBandSummaryText()", _fn_block(self.app, "buildFilterSummary"))
        self.assertIn("if (!v2aPassArea(r)) continue;", _fn_block(self.app, "v2aSearchRows"))
        self.assertIn("v2aWatchFiltered", _fn_block(self.app, "v2aRenderWatch"))
        # 카드 한 줄: 전용면적·평형 범위
        self.assertIn('<div class="c-area">', ra)
        self.assertIn("areaRangeParts(d)", ra)
        self.assertIn(".c-area {", self.html)

    def test_input_screen_area_section_static(self):
        # PR #69 후속: '내 정보 입력' 다크 카드 안 03 평형대 섹션 — 02 지역 선택(300세대+) 바로 아래 · 보유 현금(04) 앞
        panel = self.html[self.html.index('id="filterPanel"'):self.html.index('id="viewSearch"')]
        i02 = panel.index('<span class="step-num">02</span>지역 선택')
        i_hh = panel.index('id="hh300Toggle"')
        i_area = panel.index('id="stepAreaBlock"')
        i_cash = panel.index('<span class="step-num">04</span>보유 현금')
        self.assertLess(i02, i_hh)
        self.assertLess(i_hh, i_area)
        self.assertLess(i_area, i_cash)
        self.assertIn('<div class="step-lbl"><span class="step-num">03</span>평형대 (전용면적 구간 · 여러 개 선택)</div>', panel)
        self.assertIn('<div class="area-filter-chips" id="inputAreaChips" role="group" aria-label="평형대·전용면적 구간 선택"></div>', panel)
        # 뒤 문항 번호는 하나씩 밀린다(05 보유 주택 수 · 06 연소득 · 07 우선 볼 기준)
        for lbl in ('<span class="step-num">05</span>보유 주택 수', '<span class="step-num">06</span>연소득 기준',
                    '<span class="step-num">07</span>우선 볼 기준'):
            self.assertIn(lbl, panel)
        # 칩은 결과 화면과 같은 마크업(areaChipsInnerHtml)을 쓰고 .bud-btn 은 쓰지 않는다(PR #68 회귀 방지)
        inner = _fn_block(self.app, "areaChipsInnerHtml")
        self.assertNotIn("bud-btn", inner)
        self.assertIn("area-chip area-chip-all", inner)
        self.assertIn("toggleAreaBand(", inner)
        raf = _fn_block(self.app, "renderAreaFilterUI")
        self.assertIn('document.getElementById("inputAreaChips")', raf)
        self.assertIn("areaChipsInnerHtml()", raf)
        # 다크 카드 안 칩: 비활성 다크 네이비 · 활성 골드(01/02/04 칩과 같은 톤)
        self.assertIn("#filterPanel .step-area .area-filter-chips{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px;}", self.html)
        self.assertIn("#filterPanel .step-area .area-chip{min-height:44px;padding:5px 4px;border-radius:10px;border:1px solid rgba(255,255,255,.13);background:rgba(255,255,255,.045);color:#DCE4EE;}", self.html)
        self.assertIn("#filterPanel .step-area .area-chip.on{background:linear-gradient(135deg, #F0D9A8 0%, #D8B878 55%, #B78D46 100%);border-color:#E9CD96;color:#2A1C07;box-shadow:0 6px 14px -8px rgba(216,184,120,.6);}", self.html)
        self.assertIn("#filterPanel .step-area .area-chip.on i{color:#4A3608;}", self.html)
        # V2A 홈(서브 화면 포함)에서도 평형대 선택은 localStorage(areaB)·주소창(ar)에 남는다
        self.assertIn("function saveV2aAreaBands(curB)", self.app)
        sf = _fn_block(self.app, "saveFilterState")
        self.assertIn("saveV2aAreaBands(", sf)
        self.assertIn('params.set("ar", curB.join(","))', _fn_block(self.app, "saveV2aAreaBands"))
        self.assertIn('st.areaB = curB.slice();', _fn_block(self.app, "saveV2aAreaBands"))

    def test_update_chip_and_log_announce_area_filter(self):
        home = self.html[self.html.index('id="v2aHome"'):self.html.index('id="v2aSub"')]
        self.assertIn(CHIP_TEXT, home)
        self.assertIn('localStorage.getItem("naejipcut_upd_43_v3") === "1"', self.app)
        sub = self.html[self.html.index('id="v2aViewFeedback"'):self.html.index('id="v2aViewChanges"')]
        log = sub[sub.index('aria-label="반영된 건의"'):]
        first_li = log[log.index("<ul"):log.index("</ul>")]
        self.assertIn('<li><time datetime="2026-12-31T15:30+09:00">2026-12-31</time><p>평형대·전용면적 구간 필터 추가<span class="v2a-fb-times">14:40 접수 → 15:30 반영</span></p><span class="v2a-fb-done">반영 완료</span></li>', first_li)
        self.assertIn("보유현금 변경 시 아래 선택 조건 유지", first_li)


# ── quickjs 런타임: 평형대 구간 함수 블록 ────────────────────────────────
BAND_HARNESS = r'''
var __out = {};
var document = { getElementById: function () { return null; } };
var showLimit = 25, V2A_ON = false, V2A_VIEW = "home", V2A_SEARCH_LIMIT = 20;
var __v2aSearchCache = { rowsRef: null, q: null, data: null };
var curAreaB = [];
function renderAll() {}
function toSupplyPyeong(a) { var m = Number(a || 0); return m > 0 ? Math.max(1, Math.round(m * 1.33 / 3.3)) : 0; }
'''


def _band_block(app):
    return app[app.index("/* ── 2026-12-31 14:40 건의 반영: 평형대·전용면적 구간 필터 ──"):app.index("function rebuildMap() {")]


@unittest.skipIf(quickjs is None, "quickjs 없음")
class AreaBandRuntimeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            cls.app = f.read()
        cls.block = _band_block(cls.app)

    def _run(self, body):
        ctx = quickjs.Context()
        ctx.eval(BAND_HARNESS)
        ctx.eval(self.block)
        ctx.eval(body)
        return json.loads(ctx.eval("JSON.stringify(__out)"))

    def test_boundaries(self):
        out = self._run(r'''
          function b(a) { return areaBandOf(a); }
          __out.b = [b(0), b(39.9), b(59.9), b(60.0), b(60.1), b(74.9), b(83.9), b(84.0), b(84.9), b(85.0), b(85.9), b(86.0), b(101.8), b(114.9), b(115.0), b(115.1), b(129.0), b(274.0)];
          __out.bits = AREA_BANDS.map(function (x) { return x.bit; });
          __out.keys = AREA_BANDS.map(function (x) { return x.k; });
        ''')
        self.assertEqual(out["b"], ["", "S", "S", "S", "M", "M", "M", "G", "G", "G", "G", "L", "L", "L", "L", "XL", "XL", "XL"])
        self.assertEqual(out["bits"], [1, 2, 4, 8, 16])
        self.assertEqual(out["keys"], ["S", "M", "G", "L", "XL"])

    def test_mask_from_types_and_lite_and_filter_or_logic(self):
        out = self._run(r'''
          function row(areas, rep) { var a = new Array(29).fill(null); a[0] = "X"; a[25] = rep; a[28] = (areas || []).map(function (x) { return [x, 0, 0, 0, "", 0]; }); return a; }
          var r1 = row([59.9, 84.9], 84.9);        // S|G
          var r2 = row([129.0], 129.0);            // XL
          var r3 = row([], 101.8);                 // 타입 없음 → 대표 면적 L
          var r4 = row([], 0);                     // 면적 정보 없음
          var r5 = row([], 0); r5.__am = 2;        // 경량 행(__am: data-lite) M
          __out.m = [rowAreaMask(r1), rowAreaMask(r2), rowAreaMask(r3), rowAreaMask(r4), rowAreaMask(r5)];
          curAreaB = []; __out.all = [passAreaBandFilter(r1), passAreaBandFilter(r2), passAreaBandFilter(r3), passAreaBandFilter(r4), passAreaBandFilter(r5)];
          curAreaB = ["G"]; __out.g = [passAreaBandFilter(r1), passAreaBandFilter(r2), passAreaBandFilter(r3), passAreaBandFilter(r4), passAreaBandFilter(r5)];
          curAreaB = ["M"]; __out.mm = [passAreaBandFilter(r1), passAreaBandFilter(r2), passAreaBandFilter(r3), passAreaBandFilter(r5)];
          curAreaB = ["S", "XL"]; __out.sxl = [passAreaBandFilter(r1), passAreaBandFilter(r2), passAreaBandFilter(r3), passAreaBandFilter(r5)];
          curAreaB = ["L", "M"]; __out.lm = [passAreaBandFilter(r1), passAreaBandFilter(r2), passAreaBandFilter(r3), passAreaBandFilter(r5)];
        ''')
        self.assertEqual(out["m"], [5, 16, 8, 0, 2])
        self.assertEqual(out["all"], [True, True, True, True, True])
        self.assertEqual(out["g"], [True, False, False, False, False])
        self.assertEqual(out["mm"], [False, False, False, True])
        self.assertEqual(out["sxl"], [True, True, False, False])
        self.assertEqual(out["lm"], [False, False, True, True])

    def test_toggle_parse_summary_and_range_text(self):
        out = self._run(r'''
          toggleAreaBand("G"); __out.a = curAreaB.slice();
          toggleAreaBand("S"); __out.b = curAreaB.slice();
          toggleAreaBand("G"); __out.c = curAreaB.slice();
          toggleAreaBand("ALL"); __out.d = curAreaB.slice();
          toggleAreaBand("XL"); toggleAreaBand("M"); toggleAreaBand("S"); __out.e = curAreaB.slice();
          __out.sum2 = areaBandSummaryText();
          __out.parse = [parseAreaBands("g, S,x"), parseAreaBands(["L", "L", "s"]), parseAreaBands(""), parseAreaBands(null)];
          curAreaB = ["G"];
          __out.sum1 = areaBandSummaryText();
          curAreaB = [];
          __out.sum0 = areaBandSummaryText();
          function row(areas, rep) { var a = new Array(29).fill(null); a[0] = "X"; a[25] = rep; a[28] = (areas || []).map(function (x) { return [x, 0, 0, 0, "", 0]; }); return a; }
          __out.txt = [areaRangeText(row([84.9], 84.9)), areaRangeText(row([59.9, 84.9], 84.9)), areaRangeText(row([41.5, 148.2], 84.9)), areaRangeText(row([], 0))];
          var parts = areaRangeParts(row([59.9, 84.9], 84.9));
          __out.parts = [parts.area, parts.py];
          __out.fmt = [fmtAreaNum(84.9), fmtAreaNum(85.0), fmtAreaNum(60.0), fmtAreaNum(0)];
        ''')
        self.assertEqual(out["a"], ["G"])
        self.assertEqual(out["b"], ["S", "G"])   # 다중 선택(OR)
        self.assertEqual(out["c"], ["S"])
        self.assertEqual(out["d"], [])
        self.assertEqual(out["e"], ["S", "M", "XL"])  # 항상 구간 순서대로
        self.assertEqual(out["sum2"], "평형대 3개 구간")
        self.assertEqual(out["parse"], [["S", "G"], ["S", "L"], [], []])
        self.assertEqual(out["sum1"], "평형대 84~85㎡")
        self.assertEqual(out["sum0"], "")
        self.assertEqual(out["txt"], ["전용 84.9㎡ (약 34평형)", "전용 59.9~84.9㎡ (약 24~34평형)",
                                      "전용 41.5~148.2㎡ (약 17~60평형)", ""])
        self.assertEqual(out["parts"], ["전용 59.9~84.9㎡", "약 24~34평형"])
        self.assertEqual(out["fmt"], ["84.9", "85", "60", ""])

    def test_expand_lite_rows_sets_am_property(self):
        rows_sample = [
            ["101", "SEOUL", "강남구", "역삼동", "테스트1", 500, 85000, 55000, 64.7, 30000,
             25500, 2494, 374, 72, 10, 10, 5, "DROP", "시세 대비 -3.0%", "급매 실거래", "사유",
             "YELLOW", "주의", "2026.12.01", 82000, 84.9, 1, "2015.01", [[59.9, 18, 1, 0, "", 0], [84.9, 26, 1, 0, "", 0]]],
            ["102", "BUSAN", "해운대구", "중동", "테스트2", 0, 50000, 0, 0.0, 0,
             30000, 1500, 220, 10, 0, 0, 0, "RT_ONLY", "KB 시세 없음", "최근 실거래 1건", "실거래 기준",
             "", "", "", 0, 129.0, 0, "신축·실거래", [[129.0, 39, 1, 0, "", 0]]],
        ]
        lite_js = bs.build_lite_data_js(rows_sample)
        ctx = quickjs.Context()
        ctx.eval("var window = {}; window.onLiteRowsLoaded = null;")
        ctx.eval("var document = { getElementById: function () { return null; }, querySelectorAll: function () { return []; } };")
        ctx.eval(lite_js)
        app = self.app
        s = app.index("function expandLiteRows() {")
        e = app.index("window.onLiteRowsLoaded = function() {", s)
        ctx.eval(app[s:e])
        out = ctx.eval("var __r = expandLiteRows(); [__r[0].length, __r[0].__am, __r[1].__am, __r[0][25], __r[1][25]].join(',')")
        self.assertEqual(out, "29,5,16,84.9,129")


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
class _BrowserBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        handler = functools.partial(_DistHandler, directory=DIST)
        cls.httpd = _ThreadingServer(("127.0.0.1", 0), handler)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()
        with open(FIXTURE, encoding="utf-8") as f:
            cls.fixture = json.load(f)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.httpd.shutdown()
        cls.httpd.server_close()

    REPORT_URL = "/index.html?mode=GAP&reg=BUSAN&cash=20000&goal=MAX&inc=7000&houses=1&hh300=1"

    def _click_chip(self, page, bar_id, band):
        """칩을 화면 가운데로 올린 뒤 실제 포인터로 클릭(하단 고정 내비·요약 바에 가리지 않게)."""
        sel = '#%s .area-chip[data-b="%s"]' % (bar_id, band)
        page.locator(sel).scroll_into_view_if_needed()
        page.evaluate("""(sel) => { const el = document.querySelector(sel); if (!el) return; const r = el.getBoundingClientRect(); window.scrollBy(0, r.top - innerHeight / 2 + r.height / 2); }""", sel)
        page.wait_for_timeout(120)
        page.locator(sel).click()
        page.wait_for_timeout(350)

    def _new(self, width=390, url=None, favs=None, signal=False):
        ctx = self.browser.new_context(viewport={"width": width, "height": 844}, is_mobile=True, has_touch=True)
        if favs is not None:
            ctx.add_init_script("try { localStorage.setItem('jikno_favs', %s); } catch (e) {}" % json.dumps(json.dumps(favs)))
        page = ctx.new_page()
        page.route("**/api/event", lambda r: r.fulfill(status=202, content_type="application/json", body='{"stored":true}'))
        page.route("**/api/auth/providers", lambda r: r.fulfill(status=200, content_type="application/json", body='{"configured":false}'))
        page.route("**/api/me/**", lambda r: r.fulfill(status=401, content_type="application/json", body="{}"))
        if signal:
            body = json.dumps(self.fixture, ensure_ascii=False)
            page.route(SIGNAL_URL, lambda r: r.fulfill(status=200, content_type="application/json", body=body))
        else:
            page.route("**/api/housing-signal*", lambda r: r.fulfill(status=404, content_type="application/json", body="{}"))
        page.goto("http://127.0.0.1:%d%s" % (self.port, url or self.REPORT_URL), wait_until="load")
        page.wait_for_timeout(1400)
        return ctx, page

    @staticmethod
    def _overflow_js(sel):
        return """() => {
          const sel = %s;
          const root = document.querySelector(sel);
          const over = [];
          if (!root) return {docW: document.documentElement.scrollWidth, vw: innerWidth, over: ['no-root']};
          root.querySelectorAll('*').forEach(el => {
            const b = el.getBoundingClientRect();
            if (!b.width || !b.height) return;
            if (b.right > innerWidth + 0.5 || b.left < -0.5) over.push({cls: String(el.className).slice(0, 30), r: Math.round(b.right), l: Math.round(b.left)});
            if (el.children.length === 0 && el.scrollWidth > el.clientWidth + 1 && el.clientWidth > 0) over.push({clip: (el.textContent || '').slice(0, 30), sw: el.scrollWidth, cw: el.clientWidth});
          });
          return {docW: document.documentElement.scrollWidth, vw: innerWidth, over};
        }""" % json.dumps(sel)


@unittest.skipIf(sync_playwright is None, "playwright 없음")
class AreaFilterBrowserTest(_BrowserBase):

    def test_reported_condition_filter_chips_and_card_area_lines(self):
        ctx, page = self._new(390)
        try:
            init = page.evaluate("""() => ({
              view: curView, chips: Array.from(document.querySelectorAll('#areaFilterBar .area-chip')).map(c => c.getAttribute('data-b')),
              labels: Array.from(document.querySelectorAll('#areaFilterBar .area-chip')).map(c => c.innerText.replace(/\\n/g, '|')),
              total: Number((document.getElementById('statusLine').innerText.match(/\\((\\d+)개\\)/) || [0, 0])[1]),
              on: Array.from(document.querySelectorAll('#areaFilterBar .area-chip.on')).map(c => c.getAttribute('data-b'))
            })""")
            self.assertEqual(init["view"], "FILTER")
            self.assertEqual(init["chips"], ["ALL", "S", "M", "G", "L", "XL"])
            self.assertEqual(init["labels"], ["전체", "~59㎡|소형", "60~83㎡|중소형", "84~85㎡|국민평형", "86~115㎡|중대형", "116㎡~|대형"])
            self.assertEqual(init["on"], ["ALL"])
            total_all = init["total"]
            self.assertGreater(total_all, 100)

            self._click_chip(page, "areaFilterBar", "G")
            page.wait_for_timeout(350)
            g = page.evaluate("""() => {
              const cards = Array.from(document.querySelectorAll('.apt-card'));
              const bad = [];
              cards.forEach(c => {
                const d = ROW_MAP.get(c.getAttribute('data-cid'));
                if (!(rowAreaMask(d) & 4)) bad.push(d[4]);
                const a = c.querySelector('.c-area');
                const r = a.getBoundingClientRect();
                const cr = c.getBoundingClientRect();
                if (a.scrollWidth > a.clientWidth + 1) bad.push('clip:' + d[4]);
                if (r.right > cr.right + 0.5 || r.left < cr.left - 0.5) bad.push('out:' + d[4]);
              });
              return { curAreaB: curAreaB.slice(), n: cards.length, bad,
                status: document.getElementById('statusLine').innerText,
                summary: document.getElementById('filterSummaryText').innerText,
                on: Array.from(document.querySelectorAll('#areaFilterBar .area-chip.on')).map(c => c.getAttribute('data-b')),
                first: cards.length ? cards[0].querySelector('.c-area').innerText : '',
                cardText: cards.length ? cards[0].innerText : '',
                url: location.search, docW: document.documentElement.scrollWidth, vw: innerWidth };
            }""")
            self.assertEqual(g["curAreaB"], ["G"])
            self.assertEqual(g["on"], ["G"])
            self.assertEqual(g["bad"], [])
            # 목록이 줄고 · 84~85 구간 타입만 남는다
            total_g = page.evaluate("() => Number((document.getElementById('statusLine').innerText.match(/\\((\\d+)개\\)/) || [0, 0])[1])")
            self.assertLess(total_g, total_all)
            self.assertGreater(total_g, 0)
            self.assertIn("평형대 84~85㎡", g["summary"])
            self.assertIn("ar=G", g["url"])
            self.assertRegex(g["first"], r"전용 [\d.~]+㎡ \(약 [\d~]+평형\)")
            self.assertEqual(g["docW"], g["vw"])
            # 카드 한 줄에 전용면적 범위 + 약 평형 + 연식
            self.assertRegex(g["cardText"], r"전용 \d+(\.\d)?~?\d*(\.\d)?㎡ \(약 \d+~?\d*평형\) · \d{4}년식")

            # 다중 선택(OR): ~59㎡ 도 함께 → 목록이 더 많아진다
            self._click_chip(page, "areaFilterBar", "S")
            page.wait_for_timeout(300)
            both = page.evaluate("() => ({curAreaB: curAreaB.slice(), summary: document.getElementById('filterSummaryText').innerText, total: Number((document.getElementById('statusLine').innerText.match(/\\((\\d+)개\\)/) || [0, 0])[1])})")
            self.assertEqual(both["curAreaB"], ["S", "G"])
            self.assertIn("평형대 ~59㎡·84~85㎡", both["summary"])
            self.assertGreater(both["total"], total_g)

            # PR #68 회귀: 3. 보유현금을 바꿔도 평형대 선택·칩이 유지된다 (실제 버튼 클릭)
            page.evaluate("() => { if (typeof expandFilterPanel === 'function') expandFilterPanel(); }")
            page.wait_for_timeout(500)
            bud = page.locator('button.bud-btn[data-v="30000"]')
            bud.scroll_into_view_if_needed()
            page.wait_for_timeout(150)
            bud.click()
            page.wait_for_timeout(300)
            after = page.evaluate("() => ({curAreaB: curAreaB.slice(), cash: curCash, on: Array.from(document.querySelectorAll('#areaFilterBar .area-chip.on')).map(c => c.getAttribute('data-b')), cashOn: Array.from(document.querySelectorAll('.bud-btn[data-v].active')).map(c => c.getAttribute('data-v'))})")
            self.assertEqual(after["curAreaB"], ["S", "G"])
            self.assertEqual(after["cash"], 30000)
            self.assertEqual(after["cashOn"], ["30000"])
            self.assertEqual(after["on"], ["S", "G"])

            # 전체로 되돌리면 원래 개수
            self._click_chip(page, "areaFilterBar", "ALL")
            page.wait_for_timeout(300)
            back = page.evaluate("() => ({curAreaB: curAreaB.slice(), total: Number((document.getElementById('statusLine').innerText.match(/\\((\\d+)개\\)/) || [0, 0])[1]), summary: document.getElementById('filterSummaryText').innerText, url: location.search})")
            self.assertEqual(back["curAreaB"], [])
            self.assertGreater(back["total"], total_all)   # 현금 3억으로 올렸으니 더 많다
            self.assertNotIn("평형대", back["summary"])
            self.assertNotIn("ar=", back["url"])
        finally:
            ctx.close()

    def test_classic_search_and_fav_and_v2a_search_watch_filter(self):
        # 1) 클래식 단지 검색
        ctx, page = self._new(390)
        try:
            page.click("#tab-SEARCH")
            page.wait_for_timeout(150)
            page.fill("#qInput", "수영구")
            page.wait_for_timeout(350)
            before = page.evaluate("() => ({n: document.querySelectorAll('.apt-card').length, status: document.getElementById('statusLine').innerText})")
            self.assertIn("검색 결과", before["status"])
            self._click_chip(page, "areaFilterBar", "S")
            page.wait_for_timeout(350)
            after = page.evaluate("""() => ({status: document.getElementById('statusLine').innerText, curAreaB: curAreaB.slice(),
              bad: Array.from(document.querySelectorAll('.apt-card')).filter(c => !(rowAreaMask(ROW_MAP.get(c.getAttribute('data-cid'))) & 1)).length})""")
            self.assertIn("평형대 ~59㎡", after["status"])
            self.assertEqual(after["bad"], 0)
            self.assertLess(int(re.search(r"(\d[\d,]*)개 단지", after["status"]).group(1).replace(",", "")),
                            int(re.search(r"(\d[\d,]*)개 단지", before["status"]).group(1).replace(",", "")))
        finally:
            ctx.close()

        # 2) 클래식 관심 단지 (저장 2곳: 84.9타입 1곳 + 129타입 1곳)
        picked = {}
        ctx, page = self._new(390)
        try:
            picked = page.evaluate("""() => {
              const g = ROWS.find(d => (rowAreaMask(d) & 4) && !(rowAreaMask(d) & 16));
              const xl = ROWS.find(d => (rowAreaMask(d) & 16) && !(rowAreaMask(d) & 4));
              return {g: String(g[0]), xl: String(xl[0])};
            }""")
        finally:
            ctx.close()
        ctx, page = self._new(390, favs=[picked["g"], picked["xl"]])
        try:
            page.evaluate("() => setView('FAV')")
            page.wait_for_timeout(300)
            before = page.evaluate("() => ({n: document.querySelectorAll('.apt-card').length, status: document.getElementById('statusLine').innerText})")
            self.assertEqual(before["n"], 2)
            self._click_chip(page, "areaFilterBar", "XL")
            page.wait_for_timeout(300)
            after = page.evaluate("() => ({n: document.querySelectorAll('.apt-card').length, status: document.getElementById('statusLine').innerText, name: (document.querySelector('.apt-card .c-name')||{}).innerText})")
            self.assertEqual(after["n"], 1)
            self.assertIn("평형대 116㎡~", after["status"])
            self.assertRegex(after["name"], r".+")
        finally:
            ctx.close()

        # 3) V2A 단지 검색 + 관심 단지
        ctx, page = self._new(390, url="/index.html", favs=[picked["g"], picked["xl"]])
        try:
            self.assertTrue(page.evaluate("() => V2A_ON === true"))
            page.evaluate("() => v2aOpenView('search')")
            page.wait_for_timeout(250)
            page.fill("#v2aSearchInput", "해운대구")
            page.wait_for_timeout(450)
            base = page.evaluate("() => ({meta: document.getElementById('v2aSearchMeta').innerText, rows: document.querySelectorAll('#v2aSearchResults .v2a-row').length})")
            self.assertIn("검색 결과", base["meta"])
            self.assertGreater(base["rows"], 0)
            self._click_chip(page, "v2aSearchAreaFilter", "G")
            page.wait_for_timeout(450)
            g = page.evaluate("""() => ({meta: document.getElementById('v2aSearchMeta').innerText, rows: document.querySelectorAll('#v2aSearchResults .v2a-row').length,
              nth: document.querySelectorAll('#v2aSearchResults .v2a-row').length,
              foot: (document.querySelector('#v2aSearchResults .v2a-row-l3')||{}).innerText,
              on: Array.from(document.querySelectorAll('#v2aSearchAreaFilter .area-chip.on')).map(c => c.getAttribute('data-b')),
              docW: document.documentElement.scrollWidth, vw: innerWidth})""")
            self.assertIn("평형대 84~85㎡", g["meta"])
            self.assertEqual(g["on"], ["G"])
            self.assertEqual(g["docW"], g["vw"])
            self.assertRegex(g["foot"], r"전용 [\d.~]+㎡ \(약 [\d~]+평형\) · \d{4}\.\d{2}")
            total_m = int(re.search(r"검색 결과 ([\d,]+)곳", g["meta"]).group(1).replace(",", ""))
            total_base = int(re.search(r"검색 결과 ([\d,]+)곳", base["meta"]).group(1).replace(",", ""))
            self.assertLess(total_m, total_base)
            # 관심 단지 V2A 화면: 칩으로 거르기
            page.evaluate("() => v2aOpenView('watch')")
            page.wait_for_timeout(350)
            w0 = page.evaluate("() => ({items: document.querySelectorAll('#v2aWatchBody .v2a-witem').length, meta: (document.querySelector('#v2aWatchBody .v2a-detmeta')||{}).innerText})")
            self.assertEqual(w0["items"], 1)   # G 선택 상태 유지 → 84.9 단지만
            self.assertIn("평형대 84~85㎡ 1/2곳", w0["meta"])
            self._click_chip(page, "v2aWatchAreaFilter", "ALL")
            page.wait_for_timeout(350)
            w1 = page.evaluate("() => ({items: document.querySelectorAll('#v2aWatchBody .v2a-witem').length})")
            self.assertEqual(w1["items"], 2)
            # 관심 단지에 없는 구간을 고르면 빈 안내
            self._click_chip(page, "v2aWatchAreaFilter", "M")
            page.wait_for_timeout(350)
            w2 = page.evaluate("() => ({items: document.querySelectorAll('#v2aWatchBody .v2a-witem').length, txt: document.getElementById('v2aWatchBody').innerText})")
            self.assertEqual(w2["items"], 0)
            self.assertIn("선택한 평형대에 맞는 관심 단지가 없어요", w2["txt"])
        finally:
            ctx.close()

    def test_no_overflow_at_360_390_412(self):
        for width in (360, 390, 412):
            ctx, page = self._new(width)
            try:
                m = page.evaluate("""() => {
                  const bar = document.getElementById('areaFilterBar');
                  const br = bar.getBoundingClientRect();
                  const chips = Array.from(bar.querySelectorAll('.area-chip'));
                  const rects = chips.map(c => c.getBoundingClientRect());
                  let overlap = 0;
                  for (let i = 0; i < rects.length; i++) for (let j = i + 1; j < rects.length; j++) {
                    const a = rects[i], b = rects[j];
                    if (a.left < b.right - 0.5 && b.left < a.right - 0.5 && a.top < b.bottom - 0.5 && b.top < a.bottom - 0.5) overlap++;
                  }
                  const rowsY = Array.from(new Set(rects.map(r => Math.round(r.top))));
                  return { docW: document.documentElement.scrollWidth, vw: innerWidth, barL: br.left, barR: br.right,
                    chipsIn: chips.every(c => { const r = c.getBoundingClientRect(); return r.left >= br.left - 0.5 && r.right <= br.right + 0.5; }),
                    clipped: chips.filter(c => c.scrollWidth > c.clientWidth + 1 || c.scrollHeight > c.clientHeight + 1).map(c => c.innerText),
                    overlap, rows: rowsY.length, minW: Math.min.apply(null, rects.map(r => r.width)),
                    cardClip: Array.from(document.querySelectorAll('.apt-card .c-area')).filter(e => e.scrollWidth > e.clientWidth + 1).length };
                }""")
                self.assertEqual(m["docW"], m["vw"], width)
                self.assertTrue(m["chipsIn"], (width, m))
                self.assertEqual(m["clipped"], [], width)
                self.assertEqual(m["overlap"], 0, width)
                self.assertEqual(m["rows"], 2, width)   # 3열 × 2줄
                self.assertGreater(m["minW"], 70, width)
                self.assertEqual(m["cardClip"], 0, width)

                # 칩 적용 후 목록도 가로 넘침 0
                self._click_chip(page, "areaFilterBar", "G")
                page.wait_for_timeout(300)
                ov = page.evaluate(self._overflow_js("#listSection"))
                self.assertEqual(ov["docW"], ov["vw"], width)
                self.assertEqual([o for o in ov["over"] if "clip" not in o], [], width)
            finally:
                ctx.close()

    def test_control_bar_single_row_aligned_360_390_412(self):
        """PR #69 후속(간격 균등): 상단 컨트롤 바(시·군·구 전체 · 세부 필터 · 기본 정렬)가
        360·390·412px에서 줄바꿈 없이 한 줄, 두 간격 모두 정확히 6px(차이 0), 세 버튼이
        전체 너비를 꽉 채우고(양끝 0px 오차), 라벨이 잘리지 않으며, 평형대 박스와 10px 간격."""
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertIn(".sub-filter-bar{display:flex;gap:6px;align-items:center;margin-top:8px;flex-wrap:nowrap;}", html)
        self.assertIn("#areaFilterBar{margin-top:10px;}", html)
        self.assertIn(".sub-filter-bar #sggSelect{flex:1.42 1 0;min-width:0;}", html)
        self.assertIn(".sub-filter-bar .adv-toggle-btn{flex:0.95 1 0;min-width:0;white-space:nowrap;text-align:center;}", html)
        self.assertIn(".sub-filter-bar #sortSelect{flex:0.9 1 0;min-width:0;}", html)
        # 우측 정렬용 margin-left:auto 제거됨(간격 불균형 원인)
        bar_css = html[html.index(".sub-filter-bar{display:flex"):html.index("@media (max-width: 380px)", html.index(".sub-filter-bar{display:flex"))]
        self.assertNotIn("margin-left:auto", bar_css)
        for width in (360, 390, 412):
            ctx, page = self._new(width)
            try:
                def measure():
                    return page.evaluate("""() => {
                      const bar = document.querySelector('.sub-filter-bar');
                      const sgg = document.getElementById('sggSelect');
                      const adv = document.getElementById('advToggleBtn');
                      const sort = document.getElementById('sortSelect');
                      const af = document.getElementById('areaFilterBar');
                      const br = bar.getBoundingClientRect(), sr = sort.getBoundingClientRect(), gr = sgg.getBoundingClientRect(), ar = adv.getBoundingClientRect();
                      function nat(el, labelOnly) {
                        const cl = el.cloneNode(true);
                        cl.style.cssText = 'position:absolute;visibility:hidden;flex:none;width:auto;min-width:0;';
                        if (labelOnly && el.tagName === 'SELECT') { const t = el.options[el.selectedIndex].text; cl.innerHTML = '<option>' + t + '</option>'; }
                        bar.appendChild(cl); const w = cl.getBoundingClientRect().width; cl.remove(); return w;
                      }
                      return { docW: document.documentElement.scrollWidth, vw: innerWidth,
                        barL: br.left, barR: br.right, barH: br.height,
                        sggTop: gr.top, advTop: ar.top, sortTop: sr.top,
                        sggL: gr.left, sortR: sr.right, sortW: sr.width, sortLabelNat: nat(sort, true),
                        sggW: gr.width, sggNat: nat(sgg), advW: ar.width, advNat: nat(adv),
                        advText: adv.innerText, advScrollW: adv.scrollWidth, advClientW: adv.clientWidth,
                        gap1: ar.left - gr.right, gap2: sr.left - ar.right,
                        gapAF: af.getBoundingClientRect().top - br.bottom };
                    }""")
                m = measure()
                self.assertEqual(m["docW"], m["vw"], width)
                # 한 줄: 세 컨트롤 윗선이 같다(줄바꿈 없음)
                self.assertLessEqual(abs(m["sggTop"] - m["advTop"]), 2, (width, m))
                self.assertLessEqual(abs(m["sortTop"] - m["sggTop"]), 2, (width, m))
                self.assertLessEqual(m["barH"], 40, (width, m))
                # 두 간격 완전히 동일(0px 차이) + 각 6px
                self.assertAlmostEqual(m["gap1"], m["gap2"], delta=0.5, msg=str((width, m)))
                self.assertAlmostEqual(m["gap1"], 6, delta=0.5, msg=str((width, m)))
                self.assertAlmostEqual(m["gap2"], 6, delta=0.5, msg=str((width, m)))
                # 양끝 칼각: 시·군·구는 왼쪽 끝, 기본 정렬은 오른쪽 끝(전체 너비 채움)
                self.assertAlmostEqual(m["sggL"], m["barL"], delta=0.5, msg=str((width, m)))
                self.assertAlmostEqual(m["sortR"], m["barR"], delta=0.5, msg=str((width, m)))
                # 라벨 잘림 없음: 시·군·구 전체 (16) 는 자연 너비 이상, 세부 필터는 내용 넘침 0
                self.assertGreaterEqual(m["sggW"], m["sggNat"] - 1, (width, m))
                self.assertGreaterEqual(m["advW"], m["advNat"] - 1, (width, m))
                self.assertLessEqual(m["advScrollW"], m["advClientW"] + 1, (width, m))
                # 기본 정렬은 선택된 라벨("기본 정렬")이 잘리지 않을 너비
                self.assertGreaterEqual(m["sortW"], m["sortLabelNat"] - 1, (width, m))
                # 평형대 박스와 10px 간격
                self.assertTrue(9 <= m["gapAF"] <= 11, (width, m))

                # 세부 필터를 펼쳐 개수 라벨("세부 필터 (1) ▾")이 붙어도 한 줄·균등 간격·라벨 유지
                page.evaluate("() => toggleAdvPanel()")
                page.wait_for_timeout(150)
                page.select_option("#ageSelect", "10")
                page.wait_for_timeout(300)
                m2 = measure()
                self.assertEqual(m2["docW"], m2["vw"], width)
                self.assertIn("(1)", m2["advText"])
                self.assertLessEqual(abs(m2["sortTop"] - m2["sggTop"]), 2, (width, m2))
                self.assertAlmostEqual(m2["gap1"], m2["gap2"], delta=0.5, msg=str((width, m2)))
                self.assertAlmostEqual(m2["gap1"], 6, delta=0.5, msg=str((width, m2)))
                self.assertAlmostEqual(m2["sortR"], m2["barR"], delta=0.5, msg=str((width, m2)))
                self.assertAlmostEqual(m2["sggL"], m2["barL"], delta=0.5, msg=str((width, m2)))
                self.assertGreaterEqual(m2["advW"], m2["advNat"] - 1, (width, m2))
                self.assertLessEqual(m2["advScrollW"], m2["advClientW"] + 1, (width, m2))
                self.assertLessEqual(m2["barH"], 40, (width, m2))
            finally:
                ctx.close()

    def test_input_screen_area_chips_sync_and_persist_in_v2a(self):
        """PR #69 후속: '내 정보 입력' 다크 카드의 03 평형대 칩 — 결과·검색·관심 필터와 양방향 동기화,
        현금 변경에도 유지(PR #68 회귀), V2A 홈에서도 localStorage·주소창 ?ar= 에 남아 새로고침 후 복원."""
        ctx, page = self._new(390, url="/index.html")
        try:
            self.assertTrue(page.evaluate("() => V2A_ON === true"))
            self.assertIsNone(page.evaluate("() => localStorage.getItem('jikno_filter_state')"))   # 첫 방문 V2A 홈에 빈 저장 상태를 만들지 않는다
            page.evaluate("() => v2aOpenView('input')")
            page.wait_for_timeout(450)
            init = page.evaluate("""() => ({
              inHost: !!document.querySelector('#v2aInputHost #inputAreaChips'),
              buds: document.querySelectorAll('#inputAreaChips .bud-btn').length,
              chips: Array.from(document.querySelectorAll('#inputAreaChips .area-chip')).map(c => c.getAttribute('data-b')),
              labels: Array.from(document.querySelectorAll('#inputAreaChips .area-chip')).map(c => c.innerText.replace(/\\n/g, '|')),
              on: Array.from(document.querySelectorAll('#inputAreaChips .area-chip.on')).map(c => c.getAttribute('data-b')),
              steps: Array.from(document.querySelectorAll('#v2aInputHost .step-lbl')).map(e => e.innerText.replace(/\\n/g, ' ')),
              docW: document.documentElement.scrollWidth, vw: innerWidth }) """)
            self.assertTrue(init["inHost"])
            self.assertEqual(init["buds"], 0)
            self.assertEqual(init["chips"], ["ALL", "S", "M", "G", "L", "XL"])
            self.assertEqual(init["labels"], ["전체", "~59㎡|소형", "60~83㎡|중소형", "84~85㎡|국민평형", "86~115㎡|중대형", "116㎡~|대형"])
            self.assertEqual(init["on"], ["ALL"])
            self.assertEqual([s for s in init["steps"] if s.startswith("03")], ["03 평형대 (전용면적 구간 · 여러 개 선택)"])
            self.assertEqual(init["docW"], init["vw"])

            # 1) 내 정보 입력에서 고르면 결과 화면 필터·저장 상태(localStorage)·주소창(?ar=)에 그대로
            chip = page.locator('#inputAreaChips .area-chip[data-b="G"]')
            chip.scroll_into_view_if_needed()
            page.wait_for_timeout(120)
            chip.click()
            page.wait_for_timeout(400)
            g = page.evaluate("""() => ({curAreaB: curAreaB.slice(),
              on: Array.from(document.querySelectorAll('#inputAreaChips .area-chip.on')).map(c => c.getAttribute('data-b')),
              stored: JSON.parse(localStorage.getItem('jikno_filter_state') || 'null'), url: location.search,
              barOn: Array.from(document.querySelectorAll('#areaFilterBar .area-chip.on')).map(c => c.getAttribute('data-b'))}) """)
            self.assertEqual(g["curAreaB"], ["G"])
            self.assertEqual(g["on"], ["G"])
            self.assertEqual(g["barOn"], ["G"])
            self.assertEqual(g["stored"]["areaB"], ["G"])
            self.assertIn("ar=G", g["url"])

            # 2) 04 보유 현금을 바꿔도 평형대 선택이 유지된다 (PR #68 회귀)
            bud = page.locator('button.bud-btn[data-v="30000"]')
            bud.scroll_into_view_if_needed()
            page.wait_for_timeout(120)
            bud.click()
            page.wait_for_timeout(350)
            after = page.evaluate("""() => ({curAreaB: curAreaB.slice(), cash: curCash,
              on: Array.from(document.querySelectorAll('#inputAreaChips .area-chip.on')).map(c => c.getAttribute('data-b')),
              cashOn: Array.from(document.querySelectorAll('.bud-btn[data-v].active')).map(c => c.getAttribute('data-v'))}) """)
            self.assertEqual(after["curAreaB"], ["G"])
            self.assertEqual(after["cash"], 30000)
            self.assertEqual(after["on"], ["G"])
            self.assertEqual(after["cashOn"], ["30000"])

            # 3) 여러 구간 선택(OR) → V2A 단지 검색 필터·요약에도 그대로
            page.locator('#inputAreaChips .area-chip[data-b="S"]').click()
            page.wait_for_timeout(300)
            self.assertEqual(page.evaluate("() => curAreaB.slice()"), ["S", "G"])
            page.evaluate("() => v2aOpenView('search')")
            page.wait_for_timeout(400)
            s1 = page.evaluate("() => ({on: Array.from(document.querySelectorAll('#v2aSearchAreaFilter .area-chip.on')).map(c => c.getAttribute('data-b')), meta: document.getElementById('v2aSearchMeta').innerText})")
            self.assertEqual(s1["on"], ["S", "G"])
            self.assertIn("평형대 ~59㎡·84~85㎡", s1["meta"])

            # 4) 검색 화면에서 바꾼 평형대도 내 정보 입력을 다시 열면 그대로 체크돼 있다(양방향)
            self._click_chip(page, "v2aSearchAreaFilter", "S")
            page.wait_for_timeout(350)
            page.evaluate("() => v2aOpenView('input')")
            page.wait_for_timeout(400)
            self.assertEqual(page.evaluate("() => Array.from(document.querySelectorAll('#inputAreaChips .area-chip.on')).map(c => c.getAttribute('data-b'))"), ["G"])

            # 5) 새로고침해도 V2A 첫 화면 유지 + 주소창 ?ar= 로 평형대 선택 복원
            page.reload(wait_until="load")
            page.wait_for_timeout(1400)
            r = page.evaluate("() => ({v2a: V2A_ON, view: V2A_VIEW, curAreaB: curAreaB.slice(), url: location.search})")
            self.assertTrue(r["v2a"])
            self.assertEqual(r["view"], "home")
            self.assertEqual(r["curAreaB"], ["G"])
            self.assertIn("ar=G", r["url"])
            page.evaluate("() => v2aOpenView('input')")
            page.wait_for_timeout(400)
            self.assertEqual(page.evaluate("() => Array.from(document.querySelectorAll('#inputAreaChips .area-chip.on')).map(c => c.getAttribute('data-b'))"), ["G"])
        finally:
            ctx.close()

    def test_input_screen_area_chips_layout_360_390_412(self):
        for width in (360, 390, 412):
            ctx, page = self._new(width, url="/index.html")
            try:
                page.evaluate("() => v2aOpenView('input')")
                page.wait_for_timeout(450)
                chip = page.locator('#inputAreaChips .area-chip[data-b="XL"]')
                chip.scroll_into_view_if_needed()
                page.wait_for_timeout(120)
                chip.click()
                page.wait_for_timeout(300)
                m = page.evaluate("""() => {
                  const c = document.getElementById('inputAreaChips');
                  const r = c.getBoundingClientRect();
                  const chips = Array.from(c.querySelectorAll('.area-chip'));
                  const rects = chips.map(x => x.getBoundingClientRect());
                  let overlap = 0;
                  for (let i = 0; i < rects.length; i++) for (let j = i + 1; j < rects.length; j++) {
                    const a = rects[i], b = rects[j];
                    if (a.left < b.right - 0.5 && b.left < a.right - 0.5 && a.top < b.bottom - 0.5 && b.top < a.bottom - 0.5) overlap++;
                  }
                  const lbl = c.previousElementSibling;
                  const cs = getComputedStyle(lbl);
                  return { docW: document.documentElement.scrollWidth, vw: innerWidth,
                    rows: Array.from(new Set(rects.map(r => Math.round(r.top)))).length, overlap,
                    clipped: chips.filter(x => x.scrollWidth > x.clientWidth + 1 || x.scrollHeight > x.clientHeight + 1).map(x => x.innerText),
                    minW: Math.min.apply(null, rects.map(r => r.width)), h: rects[0].height,
                    inPanel: chips.every(x => { const b = x.getBoundingClientRect(); return b.left >= r.left - 0.5 && b.right <= r.right + 0.5; }),
                    lblH: lbl.getBoundingClientRect().height, lblLH: parseFloat(cs.lineHeight) || 16,
                    panelW: document.getElementById('filterPanel').getBoundingClientRect().right };
                }""")
                self.assertEqual(m["docW"], m["vw"], width)
                self.assertTrue(m["inPanel"], width)
                self.assertEqual(m["rows"], 2, width)   # 3열 × 2줄
                self.assertEqual(m["overlap"], 0, width)
                self.assertEqual(m["clipped"], [], width)
                self.assertGreater(m["minW"], 80, width)
                self.assertLessEqual(m["lblH"], m["lblLH"] * 1.6, (width, m))   # 제목이 한 줄
            finally:
                ctx.close()


# ── 신호등 지도: 집 살 사람(매수자) 기준 문구 ─────────────────────────────
class SignalBuyerWordingStaticTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.html = f.read()
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            cls.app = f.read()

    def test_buyer_basis_line_and_why_copy_exist(self):
        self.assertIn("집 살 사람(매수자) 기준 신호등", self.app)
        self.assertIn("초록 유리 = 매수에 유리 · 빨강 주의 = 매수 부담·위험", self.app)
        for txt in ("매수자 기준 · 물량 늘어 할인·선택지 확대", "매수자 기준 · 미분양 변동 보통",
                    "매수자 기준 · 물량 줄어 매수 경쟁·가격 상승 압력", "매수자 기준 · 거래 과열, 가격 상승·경쟁 부담",
                    "매수자 기준 · 거래 급감, 시세 파악 주의", "매수자 기준 · 전세 수요 탄탄해 하방 지지",
                    "매수자 기준 · 전세가율 높아 역전세 위험", "매수자 기준 · 전세 수요 약해 하방 불안"):
            self.assertIn(txt, self.app, txt)
        self.assertIn(".v2a-sig-for {", self.html)
        self.assertIn(".v2a-sig-dwhy {", self.html)
        # 상단 문구가 지도·범례보다 먼저, 리드 문장에 매수자 관점 명시
        v = _fn_block(self.app, "v2aSignalViewHtml")
        self.assertIn("v2a-sig-for-k", v)
        self.assertLess(v.index("v2a-sig-for"), v.index("v2a-sig-basisrow"))
        self.assertIn("집 사는 사람 입장", v)


@unittest.skipIf(quickjs is None, "quickjs 없음")
class SignalBuyerWordingRuntimeTest(unittest.TestCase):
    def _detail(self, prov):
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            app = f.read()
        ctx = quickjs.Context()
        ctx.eval("var __d = " + json.dumps({"provinces": {"X": prov}, "rules": {"unsold": {"up_pct": 2.0, "down_pct": -2.0},
                                                                       "txn": {"mom_up_pct": 5.0, "mom_down_pct": -5.0, "yoy_hot_pct": 20.0},
                                                                       "ratio": {"watch_min_pct": 55.0, "ok_min_pct": 60.0, "high_pct": 80.0}}}, ensure_ascii=False) + ";")
        ctx.eval("function v2aEsc(s){ return String(s); }")
        ctx.eval("var V2A_SIGNAL_GRADE = { g: '유리', y: '관망', r: '주의' };")
        ctx.eval("function v2aSignalInt(n){ return String(Math.round(Number(n)||0)); }")
        ctx.eval("function v2aSignalSigned(v, d, suf){ v = Number(v)||0; return (v>0?'+':(v<0?'−':'')) + Math.abs(v).toFixed(d) + suf; }")
        s = app.index("/* 2026-12-31 직노님 지적")
        e = app.index("function v2aSignalDetailHtml(d, name) {", s)
        ctx.eval(app[s:e])
        ctx.eval(app[app.index("function v2aSignalDetailHtml(d, name) {"):app.index("function v2aSignalRowHtml(d, name, sel) {")])
        return ctx.eval("v2aSignalDetailHtml(__d, 'X')")

    def _prov(self, ulev, tlev, rlev, upct=0.0, tmom=0.0, tyoy=0.0, rcur=70.0):
        return {"unsold": {"cur": 1000, "prev": 1000, "chg": 0, "pct": upct, "level": ulev, "grade": {"g": "유리", "y": "관망", "r": "주의"}[ulev]},
                "txn": {"cur": 100, "prev": 100, "prev_year": 100, "mom_pct": tmom, "yoy_pct": tyoy, "level": tlev, "grade": {"g": "유리", "y": "관망", "r": "주의"}[tlev]},
                "ratio": {"cur": rcur, "prev": rcur, "chg": 0.0, "level": rlev, "grade": {"g": "유리", "y": "관망", "r": "주의"}[rlev]},
                "score": 0, "final_level": "y", "final_grade": "관망"}

    def test_unsold_why_per_level(self):
        # 유리: 미분양이 늘면(전월비 +) 매수자에게 유리 — 물량·할인·선택지
        g = self._detail(self._prov("g", "y", "g", upct=4.1, tmom=6.2, tyoy=1.7, rcur=70.9))
        self.assertIn("매수자 기준 · 물량 늘어 할인·선택지 확대", g)
        y = self._detail(self._prov("y", "y", "g", upct=0.0, tmom=6.2, tyoy=1.7, rcur=70.9))
        self.assertIn("매수자 기준 · 미분양 변동 보통", y)
        r = self._detail(self._prov("r", "g", "g", upct=-20.1, tmom=3.8, tyoy=-51.1, rcur=70.0))
        self.assertIn("매수자 기준 · 물량 줄어 매수 경쟁·가격 상승 압력", r)
        # 미분양 3줄 모두 '매수자 기준' 문구
        self.assertEqual(g.count("v2a-sig-dwhy"), 3)
        self.assertEqual(r.count("v2a-sig-dwhy"), 3)

    def test_txn_and_ratio_why_direction(self):
        hot = self._detail(self._prov("r", "r", "g", upct=-3.0, tmom=8.0, tyoy=25.0, rcur=70.0))
        self.assertIn("매수자 기준 · 거래 과열, 가격 상승·경쟁 부담", hot)
        cold = self._detail(self._prov("r", "r", "g", upct=-3.0, tmom=-5.3, tyoy=-34.6, rcur=70.0))
        self.assertIn("매수자 기준 · 거래 급감, 시세 파악 주의", cold)
        good = self._detail(self._prov("r", "g", "g", upct=-3.0, tmom=15.6, tyoy=-19.9, rcur=70.1))
        self.assertIn("매수자 기준 · 거래 회복 초입, 가격 부담 덜함", good)
        self.assertIn("매수자 기준 · 전세 수요 탄탄해 하방 지지", good)
        over = self._detail(self._prov("r", "g", "r", upct=-3.0, tmom=10.0, tyoy=-10.0, rcur=82.5))
        self.assertIn("매수자 기준 · 전세가율 높아 역전세 위험", over)
        weak = self._detail(self._prov("r", "g", "r", upct=-3.0, tmom=10.0, tyoy=-10.0, rcur=52.6))
        self.assertIn("매수자 기준 · 전세 수요 약해 하방 불안", weak)


@unittest.skipIf(sync_playwright is None, "playwright 없음")
class SignalBuyerWordingBrowserTest(_BrowserBase):
    def test_signal_view_buyer_basis_and_detail_why_lines(self):
        for width in (360, 390, 412):
            ctx, page = self._new(width, url="/index.html", signal=True)
            try:
                page.wait_for_function("window.__v2aSignal && window.__v2aSignal.done === true", timeout=15000)
                page.click("#v2aSigBar")
                page.wait_for_function("document.body.getAttribute('data-v2a-view') === 'signal'", timeout=8000)
                page.wait_for_timeout(300)
                m = page.evaluate("""() => {
                  const f = document.querySelector('.v2a-sig-for');
                  const fr = f ? f.getBoundingClientRect() : null;
                  const k = document.querySelector('.v2a-sig-for-k');
                  const h = document.querySelector('.v2a-sig-for-h');
                  const basis = document.querySelector('.v2a-sig-basisrow');
                  const legend = document.querySelector('.v2a-sig-maplegend');
                  const br = basis ? basis.getBoundingClientRect() : null;
                  const lr = legend ? legend.getBoundingClientRect() : null;
                  const whys = Array.from(document.querySelectorAll('#v2aSigDetail .v2a-sig-dwhy')).map(e => e.innerText.trim());
                  const wrect = Array.from(document.querySelectorAll('#v2aSigDetail .v2a-sig-dwhy')).map(e => { const r = e.getBoundingClientRect(); const card = document.getElementById('v2aSigDetail').getBoundingClientRect(); return {in: r.left >= card.left - 0.5 && r.right <= card.right + 0.5 && r.bottom <= card.bottom + 0.5, clip: e.scrollWidth > e.clientWidth + 1}; });
                  const over = document.documentElement.scrollWidth > innerWidth + 0.5;
                  return { k: k ? k.innerText.trim() : '', h: h ? h.innerText.trim() : '', whys, wrect,
                    beforeBasis: fr && br ? fr.top <= br.top + 0.5 : false,
                    beforeLegend: fr && lr ? fr.top < lr.top : false,
                    docW: document.documentElement.scrollWidth, vw: innerWidth,
                    lead: document.querySelector('.v2a-sig-lead').innerText, over };
                }""")
                self.assertEqual(m["k"], "집 살 사람(매수자) 기준 신호등", width)
                self.assertEqual(m["h"], "초록 유리 = 매수에 유리 · 빨강 주의 = 매수 부담·위험", width)
                self.assertTrue(m["beforeBasis"] and m["beforeLegend"], width)
                self.assertIn("집 사는 사람 입장", m["lead"], width)
                self.assertEqual(len(m["whys"]), 3, width)   # 미분양·매매거래량·전세가율 각 1줄
                self.assertTrue(all(w.startswith("매수자 기준 · ") for w in m["whys"]), (width, m["whys"]))
                self.assertTrue(all(w["in"] and not w["clip"] for w in m["wrect"]), (width, m["wrect"]))
                self.assertEqual(m["docW"], m["vw"], width)
                self.assertFalse(m["over"], width)
                # 지도 화면 전체에도 넘침·말줄임 없음(기존 신호등 테스트와 같은 기준)
                over = page.evaluate(self._overflow_js("#v2aSub"))
                self.assertEqual(over["docW"], over["vw"], width)
                # 상세 카드: 서울(미분양 주의) → 물량 줄어 매수 경쟁 문구 / 인천(미분양 유리) → 할인·선택지
                self.assertIn("매수자 기준 · 물량 줄어 매수 경쟁·가격 상승 압력", m["whys"][0], width)
                page.click('.v2a-sig-mc[data-sig-region="인천"]')
                page.wait_for_timeout(200)
                why_in = page.evaluate("() => document.querySelector('#v2aSigDetail .v2a-sig-dwhy').innerText.trim()")
                self.assertEqual(why_in, "매수자 기준 · 물량 늘어 할인·선택지 확대", width)
            finally:
                ctx.close()


if __name__ == "__main__":
    unittest.main()
