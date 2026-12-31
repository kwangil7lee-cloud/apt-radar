"""내집컷 브랜드 한 줄('대출이 되는 집보다, 매달 마음이 편한 집.') 반영 검증 테스트.

실행: python3 -m unittest tests.test_brand_tagline -v  (저장소 루트에서)

- 정적: dist/index.html · dist/app.js · build_site.py · dist/manifest.webmanifest
  * BRAND_TAGLINE 한 줄이 첫 방문·재방문 히어로 카드 맨 아래(.v2a-tagline, CTA 보조 줄 다음·도크 앞)에 조용히 들어간다
  * 앞구절('대출이 되는 집보다, ')은 은은한 웜 아이보리 rgba(248,244,236,.72), 뒷구절('매달 마음이 편한 집.')만
    .v2a-tagline-gold — 히어로 강조색(.v2a-hl em)과 같은 CSS 변수(--v2a-gold: #EBCB93)로 색만 포인트(굵기·크기 그대로)
  * 강조 박스·테두리·배경·이모지 없음 · 11.5px · 360~390에서 1~2줄 균형
  * meta description · og:description · twitter:description 맨 앞과 manifest description 에 같은 문구
- Canvas: 성적표 카드 푸터 같은 줄 왼쪽에 FLEX_CARD_TAGLINE 이 앞구절(th.sub·alpha .72) + 뒷구절(샴페인 골드 #E2C799·alpha .72)로
  나뉘어 그려지고, 주소(FLEX_CARD_FOOTER)는 그대로
- 렌더(Playwright): 390×844 · 375×812 · 360×800 첫 방문/재방문 — 태그라인이 히어로 안에 1줄로 들어오고
  도크 4칸·하단 보조 줄까지 한 화면(스크롤 0)에 들어오며 가로 넘침이 없다
  · 골드 구절의 실제 계산 색 = 히어로 em 색(rgb(235, 203, 147)) · 11.5px·600 유지
  · 재방문 홈에 PWA 설치 배너(45px)를 실제로 띄웠을 때 높이 변화(스크롤·도크 위치)를 실측한다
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
TAGLINE = "대출이 되는 집보다, 매달 마음이 편한 집."
TAGLINE_LEAD = "대출이 되는 집보다, "
TAGLINE_GOLD = "매달 마음이 편한 집."
TAGLINE_HTML = TAGLINE_LEAD + '<span class="v2a-tagline-gold">' + TAGLINE_GOLD + "</span>"
GOLD_HEX = "#EBCB93"          # 히어로 강조색(.v2a-hl em) = CSS 변수 --v2a-gold
GOLD_RGB = "rgb(235, 203, 147)"
CARD_GOLD_HEX = "#E2C799"     # 공유 성적표 Canvas 푸터 뒷구절
OLD_TAGLINE_FRAGMENT = "숨 쉬고 버티는"
FOOTER = "내집컷 apt-radar-5gh.pages.dev · 매일 08:30 업데이트"
SAVED = {
    "v": 2,
    "cond": {"mode": "LIVE", "reg": "ALL", "cash": 20000, "inc": 10000, "houses": 1, "first": 0, "hh300": 1, "goal": "MAX"},
    "savedAt": "2026-12-26T09:00:00.000Z",
    "items": {},
}


def _between(text, start, end):
    i = text.index(start)
    return text[i:text.index(end, i)]


class BrandTaglineStaticTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.index = f.read()
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            cls.app = f.read()
        with open(os.path.join(DIST, "manifest.webmanifest"), encoding="utf-8") as f:
            cls.manifest = f.read()
        with open(os.path.join(REPO_ROOT, "build_site.py"), encoding="utf-8-sig") as f:
            cls.source = f.read()
        cls.hero_first = _between(cls.index, '<section class="v2a-hero v2a-hero-first"', "</section>") + "</section>"
        cls.hero_return = _between(cls.index, '<section class="v2a-hero v2a-hero-return"', "</section>") + "</section>"

    def test_tagline_constant_is_the_confirmed_line(self):
        self.assertEqual(bs.BRAND_TAGLINE, TAGLINE)
        # 폐기된 초안 표현은 남지 않는다
        for text in (self.index, self.app, self.source):
            self.assertNotIn(OLD_TAGLINE_FRAGMENT, text)

    def test_both_heroes_carry_tagline_at_bottom(self):
        tag_first = '<p class="v2a-tagline" id="v2aTagline">' + TAGLINE_HTML + "</p>"
        tag_return = '<p class="v2a-tagline" id="v2aTaglineReturn">' + TAGLINE_HTML + "</p>"
        self.assertEqual(self.index.count(tag_first), 1)
        self.assertEqual(self.index.count(tag_return), 1)
        self.assertEqual(self.index.count('class="v2a-tagline"'), 2)  # 히어로 두 벌에 정확히 하나씩
        self.assertEqual(self.index.count('id="v2aTagline"'), 1)      # id 중복 없음
        self.assertEqual(self.index.count('class="v2a-tagline-gold"'), 2)  # 골드 span 도 두 벌에 정확히 하나씩
        # 첫 방문 히어로: CTA 보조 줄(무료·로그인 없음) 다음 — 재방문 히어로: 안내 줄 없이 CTA 다음, 둘 다 히어로 카드 맨 아래
        self.assertLess(self.hero_first.index('class="v2a-cta-sub"'), self.hero_first.index(tag_first))
        self.assertNotIn("v2a-cta-sub", self.hero_return)   # 하단 도크 '내 정보 수정'과 중복되는 안내 줄은 두지 않는다
        self.assertLess(self.hero_return.index('id="v2aCtaReturn"'), self.hero_return.index(tag_return))
        for hero, tag in ((self.hero_first, tag_first), (self.hero_return, tag_return)):
            self.assertLess(hero.index(tag), hero.rindex("</section>"))
            self.assertEqual(hero.count('class="v2a-tagline"'), 1)
            # 앞구절은 그대로 텍스트, 뒷구절만 샴페인 골드 span — 다른 강조 태그·이모지 없음
            seg = hero[hero.index(tag):hero.index(tag) + len(tag)]
            self.assertEqual(seg, tag)
            self.assertEqual(re.sub(r"<[^>]+>", "", seg), TAGLINE)  # 태그를 걷어낸 글자는 확정 문구 그대로
            self.assertEqual(seg.count("<span"), 1)                 # span 은 골드 구절 하나뿐
        # 히어로(태그라인) → 도크 순서 그대로
        self.assertLess(self.index.index(tag_first), self.index.index('<nav class="v2a-dock"'))
        self.assertLess(self.index.index(tag_return), self.index.index('<nav class="v2a-dock"'))

    def test_builder_interpolates_constant_not_hardcoded(self):
        fn = self.source[self.source.index("def build_v2a_home_html("):self.source.index("def build_v2a_views_html(")]
        self.assertIn('<p class="v2a-tagline" id="v2aTagline">{BRAND_TAGLINE_HTML}</p>', fn)
        self.assertIn('<p class="v2a-tagline" id="v2aTaglineReturn">{BRAND_TAGLINE_HTML}</p>', fn)
        self.assertNotIn(TAGLINE, fn)
        # 단일 상수 조합: 앞구절 + 뒷구절 = 확정 한 줄, HTML은 뒷구절만 골드 span으로 감싼다
        self.assertEqual(bs.BRAND_TAGLINE_LEAD + bs.BRAND_TAGLINE_GOLD, TAGLINE)
        self.assertEqual(bs.BRAND_TAGLINE, TAGLINE)
        self.assertEqual(bs.BRAND_TAGLINE_LEAD, TAGLINE_LEAD)
        self.assertEqual(bs.BRAND_TAGLINE_GOLD, TAGLINE_GOLD)
        self.assertEqual(bs.BRAND_TAGLINE_HTML, TAGLINE_HTML)
        t = {"verdict_key": "risk", "verdict_txt": "위험", "sale_short": "5.8억", "net_man": 520, "pmt": 199,
             "mgmt": 60, "remain": 261, "pct": 38, "note": "테스트 각주"}
        html = bs.build_v2a_home_html(12345, t)
        self.assertEqual(html.count(">" + TAGLINE_HTML + "</p>"), 2)

    def test_tagline_css_is_quiet_and_legible(self):
        # 기본 규칙
        m = re.search(r"\.v2a-tagline \{([^}]*)\}", self.index)
        self.assertIsNotNone(m)
        rule = m.group(1)
        self.assertIn("font-size: 11.5px;", rule)
        self.assertIn("color: rgba(248, 244, 236, .72);", rule)
        self.assertIn("word-break: keep-all;", rule)
        self.assertIn("text-wrap: balance;", rule)
        self.assertIn("text-align: center;", rule)
        # 과한 강조 박스/테두리/배경/그림자/이모지 없음
        for forbidden in ("border", "background", "box-shadow", "outline", "padding", "linear-gradient"):
            self.assertNotIn(forbidden, rule, forbidden)
        # 모바일(≤380)에서 폭을 조금 더 절약하고 11.5px 유지
        self.assertIn(".v2a-tagline { margin-top: 3px; font-size: 11.5px; }", self.index)
        # 뒷구절 샴페인 골드 포인트 — 히어로 강조색(.v2a-hl em)과 같은 CSS 변수 --v2a-gold 를 그대로 재사용(색 대칭)
        self.assertEqual(bs.BRAND_TAGLINE_GOLD_HEX, GOLD_HEX)
        self.assertIn("#v2aHome { --v2a-gold: " + GOLD_HEX + "; }", self.index)
        self.assertIn("#v2aHome { display: none; }", self.index)  # 기존 숨김 규칙은 그대로
        self.assertIn(".v2a-hl em { font-style: normal; color: var(--v2a-gold); }", self.index)
        g = re.search(r"\.v2a-tagline-gold \{([^}]*)\}", self.index)
        self.assertIsNotNone(g)
        self.assertEqual(g.group(1).strip(), "color: var(--v2a-gold);")
        # 과한 포인트 금지: 굵기·크기·자간·행간·여백·테두리·배경·그림자·투명도 변화 없이 색만 바꾼다
        for unchanged in ("font-size", "font-weight", "letter-spacing", "line-height", "margin", "padding", "border",
                          "background", "box-shadow", "outline", "opacity", "text-shadow"):
            self.assertNotIn(unchanged, g.group(1), unchanged)

    def test_meta_and_manifest_description_start_with_tagline(self):
        self.assertEqual(bs.BRAND_TAGLINE, TAGLINE)
        self.assertTrue(bs.SITE_DESC.startswith(TAGLINE + " "))
        for pattern in (
            r'<meta name="description" content="([^"]*)">',
            r'<meta property="og:description" content="([^"]*)">',
            r'<meta name="twitter:description" content="([^"]*)">',
        ):
            val = re.search(pattern, self.index).group(1)
            self.assertTrue(val.startswith(TAGLINE + " "), pattern)
            # 기존 설명 문구는 그대로 남는다
            self.assertIn("내집컷 — 내 예산·월급 컷에 딱 들어오는 집.", val)
        self.assertIn('"description": "' + TAGLINE + " ", self.manifest)

    def test_canvas_footer_tagline_constant_and_draw_call(self):
        self.assertEqual(self.app, bs.APP_JS_CODE)
        self.assertIn('var FLEX_CARD_TAGLINE = "' + TAGLINE + '";', self.app)
        self.assertIn('var FLEX_CARD_TAGLINE_LEAD = "' + TAGLINE_LEAD + '";', self.app)
        self.assertIn('var FLEX_CARD_TAGLINE_GOLD = "' + TAGLINE_GOLD + '";', self.app)
        self.assertIn('var FLEX_CARD_TAGLINE_GOLD_COLOR = "' + CARD_GOLD_HEX + '";', self.app)
        self.assertEqual(bs.FLEX_CARD_TAGLINE_GOLD_HEX, CARD_GOLD_HEX)
        self.assertIn('var FLEX_CARD_FOOTER = "' + FOOTER + '";', self.app)  # 기존 주소 줄은 그대로
        self.assertIn("ctx.fillText(FLEX_CARD_FOOTER, X2, H - 52);", self.app)
        for ph in ("__BRAND_TAGLINE_JSON__", "__BRAND_TAGLINE_LEAD_JSON__", "__BRAND_TAGLINE_GOLD_JSON__", "__BRAND_TAGLINE_GOLD_HEX_JSON__"):
            self.assertNotIn(ph, self.app)
        # 주소는 오른쪽 정렬 그대로, 브랜드 한 줄은 왼쪽 정렬·21px·0.72 알파로 같은 푸터 줄에 —
        # 앞구절(th.sub) 뒤, 앞구절 실폭(measureText)만큼 오른쪽에서 시작하는 뒷구절(샴페인 골드)만 색 포인트
        self.assertIn('ctx.textAlign = "left";\n  ctx.globalAlpha = 0.72;\n  ctx.font = flexCanvasFont(600, 21);\n'
                      '  ctx.fillStyle = th.sub;\n  ctx.fillText(FLEX_CARD_TAGLINE_LEAD, PAD, H - 52);\n'
                      '  ctx.fillStyle = FLEX_CARD_TAGLINE_GOLD_COLOR;\n'
                      '  ctx.fillText(FLEX_CARD_TAGLINE_GOLD, PAD + ctx.measureText(FLEX_CARD_TAGLINE_LEAD).width, H - 52);', self.app)
        self.assertIn('ctx.textAlign = "right";\n  ctx.globalAlpha = 0.82;\n  ctx.font = flexCanvasFont(600, 22);\n'
                      '  ctx.fillStyle = th.sub;\n  ctx.fillText(FLEX_CARD_FOOTER, X2, H - 52);', self.app)


def _extract_flex_block(app_js):
    start = app_js.index("// ── 1단계 내 조건 등급표 카드 ──")
    end = app_js.index("function applyTypeToRow", start)
    return app_js[start:end]


FLEX_HARNESS = r'''
var __out = {};
var __ids = {};
function __El(id) {
  this.id = id; this.style = {}; this.innerHTML = ""; this.innerText = "";
  this.attrs = {}; this.classes = {};
  var self = this;
  this.classList = { toggle: function (c, on) { self.classes[c] = !!on; }, add: function (c) { self.classes[c] = true; },
    remove: function (c) { self.classes[c] = false; }, contains: function (c) { return !!self.classes[c]; } };
}
__El.prototype.setAttribute = function (k, v) { this.attrs[k] = String(v); };
__El.prototype.getAttribute = function (k) { return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; };
__ids.flexCard = new __El("flexCard");
__ids.flexShareBar = new __El("flexShareBar");
function __makeCanvas() {
  var cv = { width: 0, height: 0, _texts: [], _x: [] };
  var ctx = {
    fillStyle: "", strokeStyle: "", lineWidth: 1, font: "", textAlign: "left", textBaseline: "alphabetic",
    globalAlpha: 1, shadowColor: "", shadowBlur: 0, shadowOffsetY: 0,
    createLinearGradient: function () { return { addColorStop: function () {} }; },
    createRadialGradient: function () { return { addColorStop: function () {} }; },
    fillRect: function () {}, strokeRect: function () {},
    fillText: function (t, x) { cv._texts.push(String(t)); cv._x.push([String(t), Number(x), ctx.textAlign, ctx.fillStyle, ctx.globalAlpha]); },
    strokeText: function (t) { cv._texts.push(String(t)); },
    measureText: function (t) { return { width: String(t).length * 18 }; },
    beginPath: function () {}, closePath: function () {}, moveTo: function () {}, lineTo: function () {},
    quadraticCurveTo: function () {}, fill: function () {}, stroke: function () {}, save: function () {}, restore: function () {},
    translate: function () {}, rotate: function () {}, clip: function () {}
  };
  cv.getContext = function () { return ctx; };
  cv.toDataURL = function () { return "data:image/png;base64,QUJDRA=="; };
  return cv;
}
document = {
  getElementById: function (id) { return __ids[id] || null; },
  querySelectorAll: function () { return []; },
  createElement: function (tag) {
    if (tag === "canvas") return __makeCanvas();
    if (tag === "a") { var a = { download: "", href: "" }; a.click = function () {}; return a; }
    if (tag === "textarea") return { value: "", style: {}, setAttribute: function () {}, focus: function () {}, select: function () {}, setSelectionRange: function () {} };
    return new __El(tag);
  },
  body: { appendChild: function () {}, removeChild: function () {} },
  execCommand: function () { return true; }
};
var window = { radarTrack: function () {} };
var navigator = {};
function roundRectPath(ctx, x, y, w, h, r) {
  ctx.beginPath(); ctx.moveTo(x + r, y); ctx.lineTo(x + w - r, y);
  ctx.quadraticCurveTo(x + w, y, x + w, y + r); ctx.lineTo(x + w, y + h - r);
  ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h); ctx.lineTo(x + r, y + h);
  ctx.quadraticCurveTo(x, y + h, x, y + h - r); ctx.lineTo(x, y + r);
  ctx.quadraticCurveTo(x, y, x + r, y); ctx.closePath();
}
var ROWS = [], __stress = {}, isFullLoaded = true, curView = "FILTER";
var curMode = "LIVE", curRegion = "ALL", curCash = 30000, curHouses = 1, curIncome = 10000, curGoal = "MAX", curHh300 = true, curNetMonthly = 0;
function sanitizeCond(c) {
  c = c || {};
  return { mode: c.mode === "GAP" ? "GAP" : "LIVE", reg: c.reg || "ALL", cash: Number(c.cash) || 0,
    houses: parseInt(c.houses, 10) || 1, inc: Number(c.inc) || 0, goal: c.goal || "MAX",
    hh300: (c.hh300 === undefined || c.hh300 === null) ? true : !!c.hh300, net: Number(c.net) || 0 };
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
  try { return fn(); } finally { curMode = keepMode; curHouses = keepHouses; curIncome = keepIncome; }
}
function matchRegion(d, reg) { return reg === "ALL" || d[1] === reg; }
function passCoreFilters(d, cond) {
  if (!d) return false;
  if (!matchRegion(d, cond.reg)) return false;
  if (cond.hh300 && Number(d[5] || 0) < 300) return false;
  if (cond.mode === "GAP" && Number(d[8] || 0) <= 0) return false;
  return true;
}
function calcRealBurden(d) { return Number(d[10]); }
function calcStressInfo(d) { return __stress[String(d[0])] || null; }
function fmtEok(m) {
  m = Math.round(Number(m) || 0);
  if (m <= 0) return "데이터 없음";
  var e = Math.floor(m / 10000), r = m % 10000;
  if (e > 0 && r > 0) return e + "억 " + r + "만";
  if (e > 0) return e + "억 원";
  return r + "만 원";
}
function shortIncomeText(v) { v = Number(v) || 0; return v >= 10000 ? "연봉 " + (v / 10000) + "억" : "연봉 " + (v / 1000) + "천만"; }
function filterRegionLabel(r) { return r === "ALL" ? "전국" : (r === "METRO" ? "경기·인천" : r); }
function escHtml(s) { return String(s); }
'''


@unittest.skipIf(quickjs is None, "quickjs 없음")
class BrandTaglineCanvasTest(unittest.TestCase):
    def test_report_card_footer_draws_tagline_beside_address(self):
        rows = [
            ["A1", "METRO", "부천시 원미구", "중동", "테스트단지", 500, 89000, 0, 0.0, 0, 29000, 0, 0, 50, 0, 0, 0, "", "", "", "", "", "", "", 0, 84.9, 0, "2015.01", []],
            ["X1", "METRO", "부천시 원미구", "중동", "다른단지", 500, 120000, 0, 0.0, 0, 100000, 0, 0, 40, 0, 0, 0, "", "", "", "", "", "", "", 0, 84.9, 0, "2015.01", []],
        ]
        ctx = quickjs.Context()
        ctx.eval(FLEX_HARNESS)
        ctx.eval(_extract_flex_block(bs.APP_JS_CODE))
        ctx.eval("var __rows = %s;" % json.dumps(rows, ensure_ascii=False))
        body = r'''
        ROWS = __rows;
        curMode = "LIVE"; curRegion = "ALL"; curCash = 30000; curIncome = 10000; curHouses = 1; curHh300 = true; curView = "FILTER";
        var r = computeFlexReport(currentCond());
        var cvOff = drawFlexReportCanvas(r, false);
        __out.offTexts = cvOff._texts; __out.offX = cvOff._x;
        var cvOn = drawFlexReportCanvas(r, true);
        __out.onTexts = cvOn._texts; __out.onX = cvOn._x;
        '''
        ctx.eval(body)
        out = json.loads(ctx.eval("JSON.stringify(__out)"))
        # 금액 OFF·ON 모두: 마지막 세 번이 [앞구절(왼쪽 정렬), 골드 뒷구절(앞구절 바로 뒤·왼쪽 정렬), 기존 주소(오른쪽 정렬)]
        for key_x, key_t in (("offX", "offTexts"), ("onX", "onTexts")):
            texts = out[key_t]
            self.assertEqual(texts[-3], TAGLINE_LEAD)
            self.assertEqual(texts[-2], TAGLINE_GOLD)
            self.assertEqual(texts[-1], FOOTER)
            self.assertEqual(texts[-3] + texts[-2], TAGLINE)  # 나눠 그려도 글자는 확정 한 줄 그대로
            lead_call = out[key_x][-3]
            gold_call = out[key_x][-2]
            foot_call = out[key_x][-1]
            self.assertEqual(lead_call[2], "left")
            self.assertEqual(gold_call[2], "left")
            self.assertEqual(foot_call[2], "right")
            # 왼쪽은 카드 안쪽 여백(68), 오른쪽은 오른쪽 여백(1012=1080-68) 기준 그대로
            self.assertEqual(lead_call[1], 68)
            # 골드 구절은 앞구절 실폭(하네스 measureText = 글자수×18)만큼 오른쪽에서 시작 — 겹침도 틈도 없이 이어 붙는다
            self.assertEqual(gold_call[1], 68 + len(TAGLINE_LEAD) * 18)
            self.assertEqual(foot_call[1], 1012)
            # 앞구절은 기존 th.sub·alpha .72 그대로, 뒷구절만 샴페인 골드(#E2C799)·같은 alpha .72
            self.assertEqual(gold_call[3], CARD_GOLD_HEX)
            self.assertNotEqual(lead_call[3], CARD_GOLD_HEX)
            self.assertEqual(lead_call[4], 0.72)
            self.assertEqual(gold_call[4], 0.72)
            self.assertEqual(foot_call[4], 0.82)


class _DistHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        k.pop("directory", None)
        super().__init__(*a, directory=DIST, **k)

    def log_message(self, *a):
        pass

    def _json(self, code, obj):
        b = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        p = self.path.split("?")[0]
        if p == "/api/auth/providers":
            return self._json(200, {"kakao": True, "google": True, "configured": True})
        if p == "/api/auth/me":
            return self._json(200, {"loggedIn": False})
        if p == "/api/me/sync":
            return self._json(200, {"hasData": False})
        if p.startswith("/api/"):
            return self._json(200, {"ok": True, "items": []})
        return super().do_GET()

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n:
            self.rfile.read(n)
        self.send_response(204)
        self.end_headers()


class _ThreadingServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    allow_reuse_address = True
    daemon_threads = True


MEASURE_JS = """() => {
  const q = (s) => document.querySelector(s);
  const rect = (el) => { if (!el) return null; const b = el.getBoundingClientRect(); const cs = getComputedStyle(el);
    return { top: b.top, bottom: b.bottom, left: b.left, right: b.right, w: b.width, h: b.height, fs: cs.fontSize,
             lh: cs.lineHeight, color: cs.color, borderTop: cs.borderTopWidth, borderTopStyle: cs.borderTopStyle,
             bg: cs.backgroundColor, shadow: cs.boxShadow, textAlign: cs.textAlign }; };
  const vis = Array.from(document.querySelectorAll('.v2a-tagline')).filter((el) => el.getClientRects().length > 0);
  const tag = vis[0] || null;
  const hero = document.body.classList.contains('v2a-returning') ? q('.v2a-hero-return') : q('.v2a-hero-first');
  const dock = q('.v2a-dock');
  const links = q('.v2a-links');
  const gold = tag ? tag.querySelector('.v2a-tagline-gold') : null;
  const em = hero ? hero.querySelector('.v2a-hl em') : null;
  const banner = q('#pwaInstallBanner');
  const rangeRects = [];
  if (tag) { const r = document.createRange(); r.selectNodeContents(tag); Array.from(r.getClientRects()).forEach((x) => rangeRects.push(x.top)); }
  return {
    returning: document.body.classList.contains('v2a-returning'),
    vw: window.innerWidth, vh: window.innerHeight,
    scrollH: document.documentElement.scrollHeight, scrollW: document.documentElement.scrollWidth,
    visCount: vis.length,
    tagText: tag ? tag.innerText : null,
    tag: rect(tag),
    lines: tag ? Math.round(tag.getBoundingClientRect().height / parseFloat(getComputedStyle(tag).lineHeight)) : 0,
    lineTops: rangeRects.map((t) => Math.round(t)),
    inHero: !!(tag && hero && hero.contains(tag)),
    gold: gold ? Object.assign(rect(gold), { fs: getComputedStyle(gold).fontSize, fw: getComputedStyle(gold).fontWeight, text: gold.innerText }) : null,
    emColor: em ? getComputedStyle(em).color : null,
    banner: banner ? { display: getComputedStyle(banner).display, h: banner.getBoundingClientRect().height,
                       top: banner.getBoundingClientRect().top, bottom: banner.getBoundingClientRect().bottom } : null,
    ctaSub: rect(hero && hero.querySelector('.v2a-cta-sub')),
    cta: rect(hero && hero.querySelector('.v2a-cta')),
    hero: rect(hero),
    dock: dock ? { top: dock.getBoundingClientRect().top, bottom: dock.getBoundingClientRect().bottom } : null,
    links: links ? { top: links.getBoundingClientRect().top, bottom: links.getBoundingClientRect().bottom } : null,
  };
}"""


@unittest.skipIf(sync_playwright is None, "playwright 없음")
class BrandTaglineRenderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = _ThreadingServer(("127.0.0.1", 0), functools.partial(_DistHandler, directory=DIST))
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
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

    def _measure(self, width, height, saved):
        ctx = self.browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=1,
                                       is_mobile=True, locale="ko-KR", service_workers="block")
        try:
            if saved:
                ctx.add_init_script("try { localStorage.setItem('jikno_saved_condition', %s); } catch (e) {}"
                                    % json.dumps(json.dumps(SAVED, ensure_ascii=False)))
            page = ctx.new_page()
            page.goto(self.base + "/", wait_until="networkidle")
            page.wait_for_function("document.body.classList.contains('v2a-on') && document.body.classList.contains('v2a-auth-ready')")
            page.wait_for_timeout(250)
            return page.evaluate(MEASURE_JS)
        finally:
            ctx.close()

    def test_first_and_return_fit_one_screen_with_one_line_tagline(self):
        for width, height in ((390, 844), (375, 812), (360, 800)):
            for saved, want_returning in ((False, False), (True, True)):
                m = self._measure(width, height, saved)
                label = (width, height, "return" if saved else "first")
                self.assertEqual(m["returning"], want_returning, label)
                # 보이는 태그라인은 정확히 한 개, 히어로 카드 안에, 확인된 문구 그대로
                self.assertEqual(m["visCount"], 1, label)
                self.assertEqual(m["tagText"], TAGLINE, label)
                self.assertTrue(m["inHero"], label)
                # 390·375·360 모두 한 줄로 깔끔히 수납 (글자 조각·골드 span 모두 같은 줄 위)
                self.assertEqual(m["lines"], 1, label)
                self.assertEqual(len(set(m["lineTops"])), 1, label)
                # 조용한 톤: 11.5px · 웜 아이보리 0.72 · 테두리/배경/그림자 없음 · 가운데 정렬
                self.assertEqual(m["tag"]["fs"], "11.5px", label)
                self.assertEqual(m["tag"]["color"], "rgba(248, 244, 236, 0.72)", label)
                # 뒷구절만 히어로 강조색과 같은 샴페인 골드 — 굵기·크기는 그대로, 색만
                self.assertEqual(m["gold"]["text"], TAGLINE_GOLD, label)
                self.assertEqual(m["gold"]["color"], GOLD_RGB, label)
                self.assertEqual(m["gold"]["color"], m["emColor"], label)  # '버틸 수 있는 집' 강조색과 색 대칭
                self.assertEqual(m["gold"]["fs"], "11.5px", label)
                self.assertEqual(m["gold"]["fw"], "600", label)
                self.assertGreaterEqual(m["gold"]["left"], m["tag"]["left"] - 0.5, label)
                self.assertLessEqual(m["gold"]["right"], m["tag"]["right"] + 0.5, label)
                self.assertGreaterEqual(m["gold"]["top"], m["tag"]["top"] - 0.5, label)
                self.assertLessEqual(m["gold"]["bottom"], m["tag"]["bottom"] + 0.5, label)
                self.assertEqual(m["tag"]["textAlign"], "center", label)
                self.assertEqual(m["tag"]["borderTop"], "0px", label)
                self.assertEqual(m["tag"]["borderTopStyle"], "none", label)
                self.assertEqual(m["tag"]["bg"], "rgba(0, 0, 0, 0)", label)
                self.assertEqual(m["tag"]["shadow"], "none", label)
                # CTA(첫 방문은 보조 줄) 아래·히어로 카드 안쪽에 여백을 두고 들어간다 — 재방문 히어로는 보조 줄 없이 CTA 바로 아래
                if m["returning"]:
                    self.assertIsNone(m["ctaSub"], label)
                    self.assertGreater(m["tag"]["top"], m["cta"]["bottom"], label)
                else:
                    self.assertGreater(m["tag"]["top"], m["ctaSub"]["bottom"], label)
                self.assertLessEqual(m["tag"]["bottom"], m["hero"]["bottom"], label)
                self.assertLessEqual(m["tag"]["left"], m["tag"]["right"], label)
                self.assertGreaterEqual(m["tag"]["left"], m["hero"]["left"], label)
                self.assertLessEqual(m["tag"]["right"], m["hero"]["right"], label)
                # 도크 4칸과 하단 보조 줄까지 한 화면 안(스크롤 0) · 가로 넘침 없음
                self.assertLessEqual(m["dock"]["bottom"], height, label)
                self.assertLessEqual(m["links"]["bottom"], height, label)
                self.assertLessEqual(m["scrollH"], height, label)
                self.assertLessEqual(m["scrollW"], width, label)
                self.assertEqual(m["banner"]["display"], "none", label)  # 배너 없을 때 기준

    def _measure_with_banner(self, width, height):
        """재방문 홈에서 PWA 설치 배너(45px)를 실제로 띄운 뒤의 높이 변화를 잰다."""
        ctx = self.browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=1,
                                       is_mobile=True, locale="ko-KR", service_workers="block")
        try:
            ctx.add_init_script("try { localStorage.setItem('jikno_saved_condition', %s); } catch (e) {}"
                                % json.dumps(json.dumps(SAVED, ensure_ascii=False)))
            page = ctx.new_page()
            page.goto(self.base + "/", wait_until="networkidle")
            page.wait_for_function("document.body.classList.contains('v2a-on') && document.body.classList.contains('v2a-auth-ready')")
            page.wait_for_timeout(250)
            before = page.evaluate(MEASURE_JS)
            # showPwaBanner() 가 재방문 사용자에게 붙이는 것과 같은 클래스
            page.evaluate("document.getElementById('pwaInstallBanner').classList.add('show')")
            page.wait_for_timeout(150)
            after = page.evaluate(MEASURE_JS)
            return before, after
        finally:
            ctx.close()

    def test_return_home_with_pwa_banner_measures_height_shift(self):
        # 배너는 문서 흐름 맨 위에 45px 로 끼어든다 — 실제 수치를 확인한다
        for width, height in ((390, 844), (375, 812), (360, 800)):
            before, after = self._measure_with_banner(width, height)
            label = (width, height)
            self.assertEqual(before["banner"]["display"], "none", label)
            self.assertEqual(after["banner"]["display"], "block", label)
            self.assertAlmostEqual(after["banner"]["h"], 45.0, delta=0.5, msg=str(label))
            # 배너가 화면 맨 위를 차지하고 내용은 그 아래로 밀린다 — 세로 여백 균등 배분(auto 여백)이라 남는 높이가 45px 줄어든 만큼
            # 히어로 위 여백도 조금 줄어 이동량은 45px 보다 작다(그래도 30px 안팎은 내려간다)
            shift = after["hero"]["top"] - before["hero"]["top"]
            self.assertGreaterEqual(shift, after["banner"]["h"] - 16.0, label)
            self.assertLessEqual(shift, after["banner"]["h"] + 0.5, label)
            # 한 줄·골드 포인트는 배너가 떠도 그대로
            self.assertEqual(after["lines"], 1, label)
            self.assertEqual(after["gold"]["color"], GOLD_RGB, label)
            self.assertEqual(after["tagText"], TAGLINE, label)
            self.assertEqual(after["scrollW"], width, label)
            # 배너가 뜨면 배너 높이(45px)만큼 내용이 아래로 밀리고 문서가 그만큼 길어진다(스크롤 발생).
            # 도크는 화면 안에 걸쳐 보인다(배너 없는 첫 화면은 도크·하단 줄까지 한 화면에 들어간다)
            self.assertGreaterEqual(after["scrollH"], height, label)
            self.assertGreaterEqual(after["scrollH"] - before["scrollH"], 35.0, label)
            self.assertLess(after["dock"]["top"], height, label)  # 도크는 화면 안에 걸쳐 보인다

    def test_card_footer_tagline_split_fits_without_overlap_with_address(self):
        # 실제 Canvas 글자 폭으로 앞구절 + 골드 뒷구절이 주소(오른쪽 정렬)와 겹치지 않는지 확인
        ctx = self.browser.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR", service_workers="block")
        try:
            page = ctx.new_page()
            page.goto(self.base + "/", wait_until="domcontentloaded")
            page.wait_for_timeout(800)
            w = page.evaluate("""() => {
              const c = document.createElement('canvas').getContext('2d');
              c.font = flexCanvasFont(600, 21);
              const leadW = c.measureText(FLEX_CARD_TAGLINE_LEAD).width;
              const goldW = c.measureText(FLEX_CARD_TAGLINE_GOLD).width;
              const wholeW = c.measureText(FLEX_CARD_TAGLINE).width;
              c.font = flexCanvasFont(600, 22);
              const footW = c.measureText(FLEX_CARD_FOOTER).width;
              return { leadW: leadW, goldW: goldW, wholeW: wholeW, footW: footW, gold: FLEX_CARD_TAGLINE_GOLD_COLOR };
            }""")
            self.assertEqual(w["gold"].upper(), CARD_GOLD_HEX)
            # 나눠 그린 두 조각의 폭 합 = 한 줄 전체 폭 (겹침·틈 없음)
            self.assertAlmostEqual(w["leadW"] + w["goldW"], w["wholeW"], delta=1.0)
            # 왼쪽 시작 68 + 태그라인 폭 + 주소 폭 526 ≤ 오른쪽 기준 1012 (여유 있게 안 겹침)
            self.assertLessEqual(68 + w["leadW"] + w["goldW"], 1012 - w["footW"] - 20)
        finally:
            ctx.close()


if __name__ == "__main__":
    unittest.main()
