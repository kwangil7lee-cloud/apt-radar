"""2·3단계 내 조건 등급표 성적표 이미지 저장·공유 + 공유 이벤트 측정 검증 테스트.

실행: python3 -m unittest discover -s tests -v  (저장소 루트에서)

- build_site.py·dist/index.html·dist/app.js에 #flexCard 바로 아래 공유 액션 영역(주 버튼 골드·보조 저장·
  공유 문구 복사·링크 포함 복사)이 들어갔는지, 외부 CDN 없이 순수 Canvas API로 그리는지
- quickjs로 실제 로직 실행: 공유 문구(D·C 긍정 타이틀 중심 / S·A·B 담백) · 링크 포함 옵션(utm_source=share&utm_campaign=max_card)
- Canvas 카드 그리기: 1080×1350, 등급·칭호·상위 %·선택 가능 %·긍정 타이틀·지역·구석 주소 포함,
  금액은 '금액 보여주기' 토글 ON일 때만, 구체 단지명은 절대 미포함
- 공유: navigator.share({files:[file]}) 우선 → 미지원/실패 시 즉시 PNG 다운로드 폴백, 취소(AbortError)는 다운로드 안 함
- 측정: flex_save / flex_share / flex_copy 이벤트 전송, event.js가 202로 저장하고 400으로 오류 거부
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
FLEX_MARK = "// ── 1단계 내 조건 등급표 카드 ──"
FLEX_END_MARK = "function applyTypeToRow"
SHARE_URL = "https://apt-radar-5gh.pages.dev/?utm_source=share&utm_campaign=max_card"
FOOTER = "내집컷 apt-radar-5gh.pages.dev · 매일 08:30 업데이트"
KST = timezone(timedelta(hours=9))


def _extract_flex_block(app_js):
    start = app_js.index(FLEX_MARK)
    end = app_js.index(FLEX_END_MARK, start)
    return app_js[start:end]


def mk_row(cid, group, sgg, sale, hh=500, req=10000, jr=60, gap=10000, score=50,
           sig="", warn="", toheo=0, nm=None, emd="중동"):
    return [
        cid, group, sgg, emd, nm or ("테스트단지" + str(cid)), hh, sale, 0, jr, gap, req,
        0, 0, score, 0, 0, 0, sig, "", "", "", warn, "", "", 0, 84.9, toheo, "2015.01", [],
    ]


HARNESS_JS = r'''
var __out = {};
var __tracked = [];
var __toasts = [];
var __downloads = [];
var __copied = [];
var __ids = {};

function __El(id) {
  this.id = id; this.style = {}; this.innerHTML = ""; this.innerText = "";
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
__ids.flexCard = new __El("flexCard");
__ids.flexShareBar = new __El("flexShareBar");

function __makeCanvas() {
  var cv = { width: 0, height: 0, _texts: [] };
  var ctx = {
    fillStyle: "", strokeStyle: "", lineWidth: 1, font: "", textAlign: "left",
    textBaseline: "alphabetic", globalAlpha: 1, shadowColor: "", shadowBlur: 0, shadowOffsetY: 0,
    createLinearGradient: function () { return { addColorStop: function () {} }; },
    createRadialGradient: function () { return { addColorStop: function () {} }; },
    fillRect: function () {}, strokeRect: function () {},
    fillText: function (t) { cv._texts.push(String(t)); },
    strokeText: function (t) { cv._texts.push(String(t)); },
    measureText: function (t) { return { width: String(t).length * 20 }; },
    beginPath: function () {}, closePath: function () {}, moveTo: function () {},
    lineTo: function () {}, quadraticCurveTo: function () {},
    fill: function () {}, stroke: function () {}, save: function () {}, restore: function () {},
    translate: function () {}, rotate: function () {}, clip: function () {}
  };
  cv.getContext = function () { return ctx; };
  cv.toDataURL = function () { return "data:image/png;base64,QUJDRA=="; };
  cv._texts = cv._texts;
  return cv;
}
var __failCanvas = false;
document = {
  getElementById: function (id) { return __ids[id] || null; },
  querySelectorAll: function () { return []; },
  createElement: function (tag) {
    if (tag === "canvas") { if (__failCanvas) throw new Error("canvas fail"); return __makeCanvas(); }
    if (tag === "a") {
      var a = { tag: "a", download: "", href: "" };
      a.click = function () { __downloads.push({ download: a.download, href: a.href }); };
      return a;
    }
    if (tag === "textarea") {
      return { value: "", style: {}, setAttribute: function () {}, focus: function () {}, select: function () {}, setSelectionRange: function () {} };
    }
    return new __El(tag);
  },
  body: { appendChild: function () {}, removeChild: function () {} },
  execCommand: function () { return true; }
};
var window = { radarTrack: function (ev, props, once) { __tracked.push([ev, props || {}]); } };
var navigator = {};
function roundRectPath(ctx, x, y, w, h, r) {
  ctx.beginPath(); ctx.moveTo(x + r, y); ctx.lineTo(x + w - r, y);
  ctx.quadraticCurveTo(x + w, y, x + w, y + r); ctx.lineTo(x + w, y + h - r);
  ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h); ctx.lineTo(x + r, y + h);
  ctx.quadraticCurveTo(x, y + h, x, y + h - r); ctx.lineTo(x, y + r);
  ctx.quadraticCurveTo(x, y, x + r, y); ctx.closePath();
}
function Blob(parts, opts) { this.parts = parts; this.type = opts && opts.type; }
function File(parts, name, opts) { this.parts = parts; this.name = name; this.type = opts && opts.type; }
function atob(s) { return "PNGDATA"; }
function showAppToast(msg) { __toasts.push(String(msg)); }
function copyTextToClipboard(text) { __copied.push(String(text)); return Promise.resolve(true); }
function copyTextFallback(text) { __copied.push(String(text)); return true; }

var ROWS = [];
var __stress = {};
var isFullLoaded = true;
var curView = "FILTER";
var curMode = "LIVE", curRegion = "ALL", curCash = 30000, curHouses = 1, curIncome = 10000;
var curGoal = "MAX", curHh300 = true, curNetMonthly = 0;

function sanitizeCond(c) {
  c = c || {};
  return {
    mode: c.mode === "GAP" ? "GAP" : "LIVE",
    reg: c.reg || "ALL",
    cash: Number(c.cash) || 0,
    houses: parseInt(c.houses, 10) || 1,
    inc: Number(c.inc) || 0,
    goal: c.goal || "MAX",
    hh300: (c.hh300 === undefined || c.hh300 === null) ? true : !!c.hh300,
    net: Number(c.net) || 0
  };
}
function currentCond() {
  return sanitizeCond({ mode: curMode, reg: curRegion, cash: curCash, houses: curHouses, inc: curIncome, goal: curGoal, hh300: curHh300, net: curNetMonthly });
}
function condKey(c) {
  c = sanitizeCond(c);
  return [c.mode, c.reg, c.cash, c.houses, c.inc, c.goal, c.hh300 ? 1 : 0, c.net].join("|");
}
function withCond(cond, fn) {
  var keepMode = curMode, keepHouses = curHouses, keepIncome = curIncome;
  curMode = cond.mode; curHouses = cond.houses; curIncome = cond.inc;
  try { return fn(); }
  finally { curMode = keepMode; curHouses = keepHouses; curIncome = keepIncome; }
}
function matchRegion(d, reg) {
  if (reg === "ALL") return true;
  return d[1] === reg;
}
function passCoreFilters(d, cond) {
  if (!d) return false;
  if (!matchRegion(d, cond.reg)) return false;
  if (cond.hh300 && Number(d[5] || 0) < 300) return false;
  if (cond.mode === "GAP" && Number(d[8] || 0) <= 0) return false;
  return true;
}
function calcRealBurden(d, mode) { return Number(d[10]); }
function calcStressInfo(d) { return __stress[String(d[0])] || null; }
function fmtEok(m) {
  m = Math.round(Number(m) || 0);
  if (m <= 0) return "데이터 없음";
  var e = Math.floor(m / 10000), r = m % 10000;
  function comma(n) { return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ","); }
  if (e > 0 && r > 0) return e + "억 " + comma(r) + "만";
  if (e > 0) return e + "억 원";
  return comma(r) + "만 원";
}
function shortIncomeText(v) {
  v = Number(v) || 0;
  if (v <= 0) return "소득 제한 없음";
  if (v >= 10000) return "연봉 " + (Math.round((v / 10000) * 10) / 10) + "억";
  return "연봉 " + (Math.round((v / 1000) * 10) / 10) + "천만";
}
function filterRegionLabel(r) {
  var m = { ALL: "전국", SEOUL: "서울", METRO: "경기·인천", BUSAN: "부산", DAEGU: "대구", DAEJEON: "대전", GWANGJU: "광주", ULSAN: "울산", LOCAL: "기타 지방", GYEONGGI: "경기" };
  return m[r] || r;
}
function escHtml(s) {
  return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}
function __resetFx(rows, stress) {
  ROWS = rows || [];
  __stress = stress || {};
  __flexCache = { rowsRef: null, key: "", report: null };
  flexShowAmounts = false;
  curView = "FILTER";
  isFullLoaded = true;
  __ids.flexCard.innerHTML = "";
  __ids.flexCard.style = {};
  __ids.flexShareBar.classes = {};
  __tracked = []; __toasts = []; __downloads = []; __copied = [];
}
'''


def _run_js(body):
    ctx = quickjs.Context()
    ctx.eval(HARNESS_JS)
    ctx.eval(_extract_flex_block(bs.APP_JS_CODE))
    ctx.eval(body)
    for _ in range(200):
        if not ctx.execute_pending_job():
            break
    return json.loads(ctx.eval("JSON.stringify(__out)"))


class FlexShareStaticTest(unittest.TestCase):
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

    def test_share_bar_sits_right_under_flex_card(self):
        for html in (self.index, self.source):
            self.assertIn('<div id="flexShareBar" class="fc-share-bar" role="group" aria-label="성적표 공유">', html)
            flex = html.index('id="flexCard"')
            bar = html.index('id="flexShareBar"')
            rule = html.index('id="ruleBanner"')
            self.assertTrue(flex < bar < rule, "공유 액션 영역은 #flexCard 바로 아래에 있어야 합니다")
            for needle in [
                'id="flexShareBtn" onclick="shareFlexReport()"',
                "<span>성적표 이미지 공유</span>",
                'id="flexSaveBtn" onclick="saveFlexReportImage()"',
                "<span>성적표 이미지 저장</span>",
                'id="flexCopyBtn" onclick="copyFlexReportText(false)"',
                "<span>공유 문구 복사</span>",
                'id="flexCopyLinkBtn" onclick="copyFlexReportText(true)"',
                "링크 포함해 복사 (Threads · 카톡용)",
            ]:
                self.assertIn(needle, html)

    def test_app_js_matches_dist_and_share_logic_present(self):
        self.assertEqual(self.app, bs.APP_JS_CODE)
        for needle in [
            "var FLEX_SHARE_URL = \"https://apt-radar-5gh.pages.dev/?utm_source=share&utm_campaign=max_card\";",
            "var FLEX_NEXT_TARGET = { D: 60, C: 35, B: 15, A: 5 };",
            "var FLEX_CANVAS_W = 1080;",
            "var FLEX_CANVAS_H = 1350;",
            "var FLEX_CARD_FOOTER = \"" + FOOTER + "\";",
            "function buildFlexShareText(r)",
            "function buildFlexSharePayload(r, withLink)",
            "function drawFlexReportCanvas(r, showAmounts)",
            "function saveFlexReportImage()",
            "function shareFlexReport()",
            "function copyFlexReportText(withLink)",
            "function flexTrack(ev, props)",
            "function flexSyncShareBar(show)",
            "flexTrack(\"flex_save\", { grade: r.grade, amounts: flexShowAmounts ? \"on\" : \"off\" });",
            "flexTrack(\"flex_copy\", { grade: r.grade, mode: withLink ? \"link\" : \"text\" });",
            "flexTrack(\"flex_share\", { grade: grade, mode: \"download\" });",
            "flexTrack(\"flex_share\", { grade: grade, mode: \"native\" });",
            "navigator.share({ files: [file], title: \"내집컷 · 내 조건 등급표\", text: buildFlexSharePayload(r, true) })",
            "cv.toDataURL(\"image/png\")",
            "flexSyncShareBar(true);",
            "flexSyncShareBar(false);",
            "radius",  # noop guard
        ]:
            if needle == "radius":
                continue
            self.assertIn(needle, self.app)
        # 순수 Canvas API만 사용: 외부 CDN/캡처 라이브러리 의존 금지
        for forbidden in ["html2canvas", "html-to-image", "cdn.jsdelivr.net", "unpkg.com", "cdnjs.cloudflare.com"]:
            self.assertNotIn(forbidden, self.app)
        if esprima is not None:
            esprima.parseScript(self.app)

    def test_share_bar_css_gold_primary_and_mobile_rules(self):
        for needle in [
            "/* 2단계 성적표 공유 액션 — 카드 바로 아래 · 골드 주 버튼 */",
            ".fc-share-bar {{ display: none; margin: 0 0 14px;",
            ".fc-share-bar.show {{ display: block; }}",
            ".fc-share-primary {{ width: 100%; height: 50px;",
            "background: linear-gradient(135deg, #F8E8BC 0%, #E8CA7C 48%, #D0A651 100%);",
            "color: #101A2E;",
            ".fc-share-row {{ display: flex; gap: 8px; margin-top: 8px; }}",
            ".fc-share-secondary {{ flex: 1 1 0; min-width: 0; height: 42px;",
            ".fc-share-link {{ border: none; background: transparent;",
        ]:
            self.assertIn(needle, self.source)
        m = re.search(r"@media \(max-width:360px\) \{\{(.*?)\}\}\s*</style>", self.source, re.S)
        self.assertIsNotNone(m)
        self.assertIn(".fc-share-primary {{ height: 48px; font-size: 14px; }}", m.group(1))
        self.assertIn(".fc-share-secondary {{ height: 40px; font-size: 12px; gap: 5px; }}", m.group(1))

    def test_event_api_and_docs_cover_flex_events(self):
        for ev in ["flex_save", "flex_share", "flex_copy"]:
            self.assertIn('"%s"' % ev, self.event_js)
            self.assertIn("`%s`" % ev, self.doc)
        self.assertIn("이벤트 31개", self.doc)
        self.assertIn("utm_source=share&utm_campaign=max_card", self.doc)
        self.assertIn("src:share", self.doc)
        # utm_source=share가 기존 유입 출처 정규식(소문자·영숫자·_/- 24자 이내)을 통과하는지
        self.assertRegex("share", r"^[a-z0-9_-]{1,24}$")


@unittest.skipIf(quickjs is None, "quickjs 없음")
class FlexShareTextTest(unittest.TestCase):
    def _report(self, rows, cash, reg="ALL"):
        body = "var __rows = " + json.dumps(rows, ensure_ascii=False) + ";\n" + r'''
        __resetFx(__rows, {});
        curMode = "LIVE"; curRegion = %s; curCash = %d; curIncome = 10000; curHouses = 1; curHh300 = true; curView = "FILTER";
        __out.r = computeFlexReport(currentCond());
        __out.text = buildFlexShareText(__out.r);
        __out.withLink = buildFlexSharePayload(__out.r, true);
        __out.fileName = flexReportFileName(__out.r);
        ''' % (json.dumps(reg), cash)
        return _run_js(body)

    def test_d_and_c_use_next_target_positive_message(self):
        # D: 20곳 중 1곳만 선택 가능(5%) → 다음 목표는 상위 35% 가격대
        rows_d = [mk_row("LOW", "LOCAL", "중구", 20000, req=10000, jr=60)]
        for i in range(19):
            rows_d.append(mk_row("HI%02d" % i, "LOCAL", "중구", 100000 + i * 1000, req=90000, jr=60))
        res_d = self._report(rows_d, 10000)
        self.assertEqual(res_d["r"]["grade"], "D")
        self.assertEqual(res_d["text"], "지금 내 컷은 전국 단지 중 5% 선택 가능.\n다음 목표는 상위 60% 가격대.\n대출이 되는 집보다, 매달 마음이 편한 집.")

        # C: 서울 10곳 + 경기 10곳, 현금 3억 → 전국 60% 선택 가능, 도달 40% → C
        rows_c = []
        for i in range(1, 11):
            rows_c.append(mk_row("S%02d" % i, "SEOUL", "구로구", i * 5000, req=i * 2500, jr=60))
        for i in range(1, 11):
            rows_c.append(mk_row("M%02d" % i, "METRO", "부천시 원미구", 50000 + i * 5000, req=(50000 + i * 5000) // 2, jr=60))
        res_c = self._report(rows_c, 30000)
        self.assertEqual(res_c["r"]["grade"], "C")
        self.assertEqual(res_c["text"], "지금 내 컷은 전국 단지 중 60% 선택 가능.\n다음 목표는 상위 35% 가격대.\n대출이 되는 집보다, 매달 마음이 편한 집.")

    def test_regional_scope_uses_region_selection_rate(self):
        rows = []
        for i in range(1, 11):
            rows.append(mk_row("S%02d" % i, "SEOUL", "구로구", i * 5000, req=i * 2500, jr=60))
        for i in range(1, 11):
            rows.append(mk_row("M%02d" % i, "METRO", "부천시 원미구", 50000 + i * 5000, req=(50000 + i * 5000) // 2, jr=60))
        res = self._report(rows, 30000, reg="METRO")
        self.assertEqual(res["r"]["grade"], "C")
        self.assertEqual(res["r"]["scopePct"], 20)
        self.assertEqual(res["text"], "지금 내 컷은 경기·인천 단지 중 20% 선택 가능.\n다음 목표는 상위 35% 가격대.\n대출이 되는 집보다, 매달 마음이 편한 집.")

    def test_s_a_b_use_plain_message_and_link_option(self):
        rows = [mk_row("R%03d" % i, "SEOUL", "구로구", i * 1000, req=i * 1000) for i in range(1, 101)]
        res_s = self._report(rows, 100000)
        self.assertEqual(res_s["r"]["grade"], "S")
        self.assertEqual(res_s["text"], "내집컷 등급 S · 최상위 컷\n상위 1% 이내 가격대까지 도달 · 전국 단지 중 100% 선택 가능.\n대출이 되는 집보다, 매달 마음이 편한 집.")
        res_a = self._report(rows, 94000)
        self.assertEqual(res_a["r"]["grade"], "A")
        self.assertEqual(res_a["text"], "내집컷 등급 A · 상위 티어\n상위 6% 가격대까지 도달 · 전국 단지 중 94% 선택 가능.\n대출이 되는 집보다, 매달 마음이 편한 집.")
        res_b = self._report(rows, 84000)
        self.assertEqual(res_b["r"]["grade"], "B")
        self.assertEqual(res_b["text"], "내집컷 등급 B · 탄탄한 선택권\n상위 16% 가격대까지 도달 · 전국 단지 중 84% 선택 가능.\n대출이 되는 집보다, 매달 마음이 편한 집.")
        # 링크 포함 옵션은 utm_source=share&utm_campaign=max_card 주소를 그대로 붙인다
        self.assertEqual(res_a["withLink"], res_a["text"] + "\n" + SHARE_URL)
        self.assertIn("?utm_source=share&utm_campaign=max_card", res_a["withLink"])
        self.assertEqual(res_a["fileName"], "내집컷_등급표_A.png")

    def test_share_text_never_leaks_amounts_or_complex_name(self):
        rows = [mk_row("A1", "METRO", "부천시 원미구", 89000, req=29000, jr=62, nm="테스트플렉스아파트")]
        for i in range(3):
            rows.append(mk_row("X%d" % i, "METRO", "부천시 원미구", 130000 + i * 1000, req=100000, jr=55, nm="비밀단지%d" % i))
        res = self._report(rows, 30000)
        texts = [res["text"], res["withLink"]]
        for forbidden in ["테스트플렉스아파트", "비밀단지", "3억", "8억 9,000만", "2억 9,000만", "연봉 1억", "월 132만", "현금", "연소득", "실부담"]:
            for t in texts:
                self.assertNotIn(forbidden, t)
        # 금액·단지명 없이도 등급과 선택권 문구가 들어간다
        self.assertTrue(any(k in res["text"] for k in ["상위 ", "선택 가능"]))


@unittest.skipIf(quickjs is None, "quickjs 없음")
class FlexCanvasAndShareBehaviorTest(unittest.TestCase):
    ROWS = [
        mk_row("A1", "METRO", "부천시 원미구", 89000, req=29000, jr=62, score=50, nm="테스트플렉스아파트"),
        mk_row("X1", "METRO", "부천시 원미구", 120000, req=100000, jr=55),
        mk_row("X2", "METRO", "부천시 원미구", 130000, req=100000, jr=55),
        mk_row("X3", "METRO", "부천시 원미구", 140000, req=100000, jr=55),
        mk_row("C1", "METRO", "수원시 영통구", 20000, req=12000, jr=50),
        mk_row("C2", "METRO", "수원시 영통구", 21000, req=12000, jr=50),
        mk_row("C3", "METRO", "수원시 영통구", 22000, req=12000, jr=50),
        mk_row("C4", "METRO", "수원시 영통구", 23000, req=12000, jr=50),
        mk_row("C5", "METRO", "수원시 영통구", 24000, req=12000, jr=50),
        mk_row("C6", "METRO", "수원시 영통구", 25000, req=12000, jr=50),
    ]
    STRESS = {"A1": {"hasLoan": True, "hasNet": True, "m4": 132, "pct": 18, "cls": "pay-safe", "shortTxt": "월 상환 여유", "fullTxt": ""}}

    def _prefix(self):
        return "var __rows = " + json.dumps(self.ROWS, ensure_ascii=False) + ";\nvar __stress = " + json.dumps(self.STRESS, ensure_ascii=False) + ";\n"

    def _setup(self):
        return r'''
        __resetFx(__rows, __stress);
        curMode = "LIVE"; curRegion = "METRO"; curCash = 30000; curIncome = 10000; curHouses = 1; curHh300 = true; curView = "FILTER";
        '''

    def test_canvas_card_content_privacy_and_amounts_toggle(self):
        body = self._prefix() + self._setup() + r'''
        renderFlexCard();
        __out.barShown = !!__ids.flexShareBar.classes.show;
        __out.html = __ids.flexCard.innerHTML;
        var r = computeFlexReport(currentCond());
        var cvOff = drawFlexReportCanvas(r, false);
        __out.w = cvOff.width; __out.h = cvOff.height;
        __out.textsOff = cvOff._texts;
        var cvOn = drawFlexReportCanvas(r, true);
        __out.textsOn = cvOn._texts;
        curView = "SEARCH"; renderFlexCard();
        __out.barInSearch = !!__ids.flexShareBar.classes.show;
        '''
        res = _run_js(body)
        self.assertTrue(res["barShown"])
        self.assertFalse(res["barInSearch"])
        self.assertEqual(res["w"], 1080)
        self.assertEqual(res["h"], 1350)
        joined = "\n".join(res["textsOff"])
        flat = "".join(res["textsOff"])
        # 등급·칭호·상위 % 게이지·선택 가능 %·긍정 타이틀·지역·구석 주소
        for needle in [
            "NAEJIPCUT · MY TIER REPORT", "TIER", "탄탄한 선택권",
            "내 현금·월급 컷 기준, 실부담 닿는 최고가 단지 가격 위치",
            "상위 ", "30%", " 가격대까지 도달",
            "전국 가격 스펙트럼 · 내 도달 위치", "TOP", "최상위 0%", "하위 100%",
            "전국 10단지 중 ", "70%", " 선택 가능",
            "경기·인천 단지 중 70% 선택 가능", "월급으로 버티는 집", "전세가율 62% · 하방 지지",
            "경기 부천시", FOOTER,
        ]:
            self.assertTrue(needle in joined or needle in flat, needle)
        self.assertIn("B", res["textsOff"])
        # 토글 OFF: 금액·구체 단지명 미포함
        for forbidden in ["테스트플렉스아파트", "보유 현금", "3억 원", "연봉 1억", "8억 9,000만", "2억 9,000만", "월 132만 원", "도달 최고가", "선택 가능 단지", "월 원리금"]:
            self.assertNotIn(forbidden, joined)
        # 토글 ON: 금액 요약 6칸 포함, 구체 단지명은 여전히 없음
        joined_on = "\n".join(res["textsOn"])
        for needle in ["보유 현금", "3억 원", "연소득", "연봉 1억", "도달 최고가", "8억 9,000만", "실부담", "2억 9,000만", "월 원리금", "월 132만 원", "선택 가능 단지", "7곳"]:
            self.assertIn(needle, joined_on)
        self.assertNotIn("테스트플렉스아파트", joined_on)

    def test_save_button_downloads_png_and_tracks_flex_save(self):
        body = self._prefix() + self._setup() + r'''
        renderFlexCard();
        saveFlexReportImage();
        __out.dlFirst = __downloads.slice();
        __out.trackedFirst = __tracked.slice();
        __out.toastsFirst = __toasts.slice();
        toggleFlexAmounts();
        saveFlexReportImage();
        __out.trackedAll = __tracked;
        __out.downloads = __downloads;
        '''
        res = _run_js(body)
        self.assertEqual(len(res["dlFirst"]), 1)
        self.assertEqual(res["dlFirst"][0]["download"], "내집컷_등급표_B.png")
        self.assertTrue(res["dlFirst"][0]["href"].startswith("data:image/png;base64,"))
        self.assertEqual(res["trackedFirst"], [["share_click", {"slot": "flex_report", "kind": "save_image"}], ["flex_save", {"grade": "B", "amounts": "off"}]])
        self.assertEqual(res["trackedAll"][-1], ["flex_save", {"grade": "B", "amounts": "on"}])
        self.assertEqual(len(res["downloads"]), 2)
        self.assertIn("성적표 이미지를 저장했어요", res["toastsFirst"][0])

    def test_share_uses_native_files_then_falls_back_to_download(self):
        # 1) 파일 공유 지원: navigator.share({files:[File]}) 호출 + flex_share mode=native
        body_native = self._prefix() + self._setup() + r'''
        var __shared = null;
        navigator.canShare = function (d) { return !!(d && d.files && d.files.length); };
        navigator.share = function (d) {
          __shared = { files: d.files.length, name: d.files[0].name, type: d.files[0].type, text: d.text, title: d.title };
          return Promise.resolve();
        };
        renderFlexCard();
        shareFlexReport();
        __out.shared = __shared;
        __out.tracked = __tracked;
        __out.downloads = __downloads;
        '''
        res = _run_js(body_native)
        self.assertEqual(res["shared"]["files"], 1)
        self.assertEqual(res["shared"]["name"], "내집컷_등급표_B.png")
        self.assertEqual(res["shared"]["type"], "image/png")
        self.assertEqual(res["shared"]["title"], "내집컷 · 내 조건 등급표")
        self.assertIn("경기·인천 단지 중 70% 선택 가능", res["shared"]["text"])
        self.assertEqual(res["tracked"], [["share_click", {"slot": "flex_report", "kind": "share_image"}], ["flex_share", {"grade": "B", "mode": "native"}]])
        self.assertEqual(res["downloads"], [])

        # 2) 공유 API 미지원: 즉시 PNG 다운로드 폴백 + flex_share mode=download
        body_fallback = self._prefix() + self._setup() + r'''
        navigator.share = undefined;
        renderFlexCard();
        shareFlexReport();
        __out.downloads = __downloads;
        __out.tracked = __tracked;
        '''
        res2 = _run_js(body_fallback)
        self.assertEqual(len(res2["downloads"]), 1)
        self.assertEqual(res2["downloads"][0]["download"], "내집컷_등급표_B.png")
        self.assertEqual(res2["tracked"], [["share_click", {"slot": "flex_report", "kind": "share_image"}], ["flex_share", {"grade": "B", "mode": "download"}]])

        # 3) canShare가 파일 공유를 거부: 폴백 다운로드
        body_cant = self._prefix() + self._setup() + r'''
        var __shareCalls = 0;
        navigator.canShare = function () { return false; };
        navigator.share = function () { __shareCalls++; return Promise.resolve(); };
        renderFlexCard();
        shareFlexReport();
        __out.shareCalls = __shareCalls;
        __out.downloads = __downloads;
        __out.tracked = __tracked;
        '''
        res3 = _run_js(body_cant)
        self.assertEqual(res3["shareCalls"], 0)
        self.assertEqual(len(res3["downloads"]), 1)
        self.assertEqual(res3["tracked"], [["share_click", {"slot": "flex_report", "kind": "share_image"}], ["flex_share", {"grade": "B", "mode": "download"}]])

    def test_share_cancel_does_not_download_and_other_error_falls_back(self):
        body_cancel = self._prefix() + self._setup() + r'''
        navigator.canShare = function () { return true; };
        navigator.share = function () { var e = new Error("cancel"); e.name = "AbortError"; return Promise.reject(e); };
        renderFlexCard();
        shareFlexReport();
        __out.downloads = __downloads;
        __out.tracked = __tracked;
        '''
        res = _run_js(body_cancel)
        self.assertEqual(res["downloads"], [])
        self.assertEqual(res["tracked"], [["share_click", {"slot": "flex_report", "kind": "share_image"}]])

        body_fail = self._prefix() + self._setup() + r'''
        navigator.canShare = function () { return true; };
        navigator.share = function () { var e = new Error("unsupported"); e.name = "NotSupportedError"; return Promise.reject(e); };
        renderFlexCard();
        shareFlexReport();
        __out.downloads = __downloads;
        __out.tracked = __tracked;
        '''
        res2 = _run_js(body_fail)
        self.assertEqual(len(res2["downloads"]), 1)
        self.assertEqual(res2["tracked"], [["share_click", {"slot": "flex_report", "kind": "share_image"}], ["flex_share", {"grade": "B", "mode": "download"}]])

    def test_copy_buttons_copy_text_or_link_and_track_flex_copy(self):
        body = self._prefix() + self._setup() + r'''
        renderFlexCard();
        copyFlexReportText(false);
        __out.textCopied = __copied.slice();
        __out.trackedText = __tracked.slice();
        copyFlexReportText(true);
        __out.linkCopied = __copied.slice();
        __out.trackedLink = __tracked.slice();
        __out.toasts = __toasts;
        '''
        res = _run_js(body)
        self.assertEqual(len(res["textCopied"]), 1)
        self.assertEqual(res["textCopied"][0], "내집컷 등급 B · 탄탄한 선택권\n상위 30% 가격대까지 도달 · 경기·인천 단지 중 70% 선택 가능.\n대출이 되는 집보다, 매달 마음이 편한 집.")
        self.assertEqual(res["trackedText"], [["share_click", {"slot": "flex_report", "kind": "copy_text"}], ["flex_copy", {"grade": "B", "mode": "text"}]])
        self.assertEqual(res["linkCopied"][1], res["textCopied"][0] + "\n" + SHARE_URL)
        self.assertEqual(res["trackedLink"][-1], ["flex_copy", {"grade": "B", "mode": "link"}])
        self.assertIn("공유 문구를 복사했어요", res["toasts"][0])
        self.assertIn("공유 문구와 링크를 복사했어요", res["toasts"][1])

    def test_share_failure_never_breaks_card_or_page(self):
        body = self._prefix() + self._setup() + r'''
        renderFlexCard();
        var before = __ids.flexCard.innerHTML;
        __failCanvas = true;
        saveFlexReportImage();
        shareFlexReport();
        copyFlexReportText(true);
        renderFlexCard();
        __out.before = before;
        __out.after = __ids.flexCard.innerHTML;
        __out.toasts = __toasts;
        __out.downloads = __downloads;
        __out.copied = __copied;
        '''
        res = _run_js(body)
        self.assertEqual(res["before"], res["after"])
        self.assertIn("탄탄한 선택권", res["after"])
        self.assertEqual(res["downloads"], [])
        self.assertEqual(len(res["toasts"]), 3)
        self.assertIn("이미지를 저장하지 못했어요", res["toasts"][0])
        self.assertIn("성적표 이미지를 만들지 못했어요", res["toasts"][1])
        self.assertIn("공유 문구와 링크를 복사했어요", res["toasts"][2])
        self.assertTrue(res["copied"][0].startswith("내집컷 등급 B"))


EVENT_SHIM_JS = r'''
function Response(body, init) {
  this._body = typeof body === "string" ? body : String(body);
  this.status = (init && init.status) || 200;
  this.headers = (init && init.headers) || {};
}
function URL(u) {
  var m = String(u).match(/^https?:\/\/([^\/]+)/);
  this.host = m ? m[1] : "";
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
var __out = null;
'''


@unittest.skipIf(quickjs is None, "quickjs 없음")
class FlexEventApiTest(unittest.TestCase):
    def _post(self, payload, origin="https://apt-radar-5gh.pages.dev"):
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
              headers: { get: function (k) { return k === "origin" ? %s : null; } },
              text: function () { return Promise.resolve(JSON.stringify(__payload)); }
            };
            onRequestPost({ request: __req, env: __env }).then(function (res) {
              __out = JSON.stringify({ status: res.status, body: JSON.parse(res._body), store: __env.RADAR_EVENTS._store });
            }).catch(function (e) { __out = JSON.stringify({ error: String(e) }); });
            '''
            % json.dumps(origin)
        )
        for _ in range(200):
            if ctx.eval("__out !== null"):
                break
            if not ctx.execute_pending_job():
                break
        out = ctx.eval("__out")
        self.assertTrue(out, "event.js 핸들러가 끝나지 않았습니다")
        return json.loads(out)

    def test_flex_events_stored_with_grade_and_mode_counters(self):
        today = datetime.now(KST).strftime("%Y-%m-%d")
        cases = [
            ("flex_save", {"grade": "b", "amounts": "on"}, {"grade": "b", "amounts": "on"}),
            ("flex_share", {"grade": "b", "mode": "native"}, {"grade": "b", "mode": "native"}),
            ("flex_copy", {"grade": "b", "mode": "link"}, {"grade": "b", "mode": "link"}),
        ]
        for ev, props, expect_props in cases:
            res = self._post({"event": ev, "source": "share", "device": "mobile", "anon": "anon-1", "props": props})
            self.assertEqual(res["status"], 202, res)
            self.assertTrue(res["body"]["stored"])
            store = res["store"]
            self.assertEqual(store[f"cnt:{today}:{ev}"], "1")
            self.assertEqual(store[f"ucnt:{today}:{ev}"], "1")
            self.assertEqual(store[f"cnt:{today}:{ev}:src:share"], "1")
            self.assertEqual(store[f"cnt:{today}:{ev}:device:mobile"], "1")
            for k, v in expect_props.items():
                self.assertEqual(store[f"cnt:{today}:{ev}:{k}:{v}"], "1")
            # 금액·단지명 같은 식별 정보는 키에 남지 않는다
            for key in store:
                self.assertNotIn("cash", key)
                self.assertNotIn("income", key)
                self.assertNotIn("nm", key)

    def test_share_source_visit_is_counted(self):
        today = datetime.now(KST).strftime("%Y-%m-%d")
        res = self._post({"event": "visit", "source": "share", "device": "mobile", "anon": "anon-2", "props": {}})
        self.assertEqual(res["status"], 202)
        self.assertEqual(res["store"][f"cnt:{today}:visit:src:share"], "1")

    def test_numeric_amounts_in_props_are_dropped(self):
        today = datetime.now(KST).strftime("%Y-%m-%d")
        res = self._post({
            "event": "flex_share", "source": "direct", "device": "mobile", "anon": "anon-3",
            "props": {"grade": "a", "cash": "30000", "income": "1234", "nm": "테스트단지"},
        })
        self.assertEqual(res["status"], 202)
        store = res["store"]
        self.assertEqual(store[f"cnt:{today}:flex_share:grade:a"], "1")
        self.assertNotIn(f"cnt:{today}:flex_share:cash:30000", store)
        self.assertNotIn(f"cnt:{today}:flex_share:income:1234", store)
        self.assertNotIn(f"cnt:{today}:flex_share:nm:테스트단지", store)

    def test_bad_requests_still_rejected_with_400(self):
        r1 = self._post({"event": "flex_unknown", "source": "direct", "device": "mobile", "anon": "a", "props": {}})
        self.assertEqual(r1["status"], 400)
        self.assertEqual(r1["body"]["reason"], "bad_event")
        r2 = self._post({"event": "flex_share", "source": "direct", "device": "mobile", "props": {}})
        self.assertEqual(r2["status"], 400)
        self.assertEqual(r2["body"]["reason"], "bad_anon")
        r3 = self._post({"event": "flex_share", "source": "share", "device": "mobile", "anon": "a", "props": {}}, origin="https://evil.example")
        self.assertEqual(r3["status"], 403)


if __name__ == "__main__":
    unittest.main()
