"""내집컷 브랜드 한 줄('대출이 되는 집보다, 매달 마음이 편한 집.') 반영 검증 테스트.

실행: python3 -m unittest tests.test_brand_tagline -v  (저장소 루트에서)

- 정적: dist/index.html · dist/app.js · build_site.py · dist/manifest.webmanifest
  * BRAND_TAGLINE 한 줄이 첫 방문·재방문 히어로 카드 맨 아래(.v2a-tagline, CTA 보조 줄 다음·도크 앞)에 조용히 들어간다
  * 강조 박스·테두리·배경·이모지 없음 · 다크 카드 안 은은한 웜 아이보리 rgba(248,244,236,.72) · 11.5px · 360~390에서 1~2줄 균형
  * meta description · og:description · twitter:description 맨 앞과 manifest description 에 같은 문구
- Canvas: 성적표 카드 푸터 같은 줄 왼쪽에 FLEX_CARD_TAGLINE 이 조용히 그려지고, 주소(FLEX_CARD_FOOTER)는 그대로
- 렌더(Playwright): 390×844 · 375×812 · 360×800 첫 방문/재방문 — 태그라인이 히어로 안에 1줄로 들어오고
  도크 4칸·하단 보조 줄까지 한 화면(스크롤 0)에 들어오며 가로 넘침이 없다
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
        tag_first = '<p class="v2a-tagline" id="v2aTagline">' + TAGLINE + "</p>"
        tag_return = '<p class="v2a-tagline" id="v2aTaglineReturn">' + TAGLINE + "</p>"
        self.assertEqual(self.index.count(tag_first), 1)
        self.assertEqual(self.index.count(tag_return), 1)
        self.assertEqual(self.index.count('class="v2a-tagline"'), 2)  # 히어로 두 벌에 정확히 하나씩
        self.assertEqual(self.index.count('id="v2aTagline"'), 1)      # id 중복 없음
        for hero, tag in ((self.hero_first, tag_first), (self.hero_return, tag_return)):
            # CTA 보조 줄 다음, 히어로 카드 맨 아래
            self.assertLess(hero.index('class="v2a-cta-sub"'), hero.index(tag))
            self.assertLess(hero.index(tag), hero.rindex("</section>"))
            self.assertEqual(hero.count('class="v2a-tagline"'), 1)
            # 강조용 태그·이모지 없이 한 줄 텍스트만
            self.assertRegex(hero[hero.index(tag):hero.index(tag) + len(tag)], r"^<p class=\"v2a-tagline\"[^>]*>"
                             + re.escape(TAGLINE) + r"</p>$")
        # 히어로(태그라인) → 도크 순서 그대로
        self.assertLess(self.index.index(tag_first), self.index.index('<nav class="v2a-dock"'))
        self.assertLess(self.index.index(tag_return), self.index.index('<nav class="v2a-dock"'))

    def test_builder_interpolates_constant_not_hardcoded(self):
        fn = self.source[self.source.index("def build_v2a_home_html("):self.source.index("def build_v2a_views_html(")]
        self.assertIn('<p class="v2a-tagline" id="v2aTagline">{BRAND_TAGLINE}</p>', fn)
        self.assertIn('<p class="v2a-tagline" id="v2aTaglineReturn">{BRAND_TAGLINE}</p>', fn)
        self.assertNotIn(TAGLINE, fn)
        t = {"verdict_key": "risk", "verdict_txt": "위험", "sale_short": "5.8억", "net_man": 520, "pmt": 199,
             "mgmt": 60, "remain": 261, "pct": 38, "note": "테스트 각주"}
        html = bs.build_v2a_home_html(12345, t)
        self.assertEqual(html.count(">" + TAGLINE + "</p>"), 2)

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
        self.assertIn(".v2a-tagline { margin-top: 4px; font-size: 11.5px; }", self.index)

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
        self.assertIn('var FLEX_CARD_FOOTER = "' + FOOTER + '";', self.app)  # 기존 주소 줄은 그대로
        self.assertIn("ctx.fillText(FLEX_CARD_TAGLINE, PAD, H - 52);", self.app)
        self.assertIn("ctx.fillText(FLEX_CARD_FOOTER, X2, H - 52);", self.app)
        self.assertNotIn("__BRAND_TAGLINE_JSON__", self.app)
        # 주소는 오른쪽 정렬 그대로, 브랜드 한 줄만 왼쪽 정렬·약간 더 작은 21px·0.72 알파로 같은 푸터 줄에
        self.assertIn('ctx.textAlign = "left";\n  ctx.globalAlpha = 0.72;\n  ctx.font = flexCanvasFont(600, 21);\n'
                      '  ctx.fillStyle = th.sub;\n  ctx.fillText(FLEX_CARD_TAGLINE, PAD, H - 52);', self.app)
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
    fillText: function (t, x) { cv._texts.push(String(t)); cv._x.push([String(t), Number(x), ctx.textAlign]); },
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
        # 금액 OFF·ON 모두: 마지막 두 줄이 [브랜드 한 줄(왼쪽 정렬), 기존 주소(오른쪽 정렬)]
        for key_x, key_t in (("offX", "offTexts"), ("onX", "onTexts")):
            texts = out[key_t]
            self.assertEqual(texts[-2], TAGLINE)
            self.assertEqual(texts[-1], FOOTER)
            tag_call = out[key_x][-2]
            foot_call = out[key_x][-1]
            self.assertEqual(tag_call[2], "left")
            self.assertEqual(foot_call[2], "right")
            # 왼쪽은 카드 안쪽 여백(68), 오른쪽은 오른쪽 여백(1012=1080-68) 기준 그대로
            self.assertEqual(tag_call[1], 68)
            self.assertEqual(foot_call[1], 1012)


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
  return {
    returning: document.body.classList.contains('v2a-returning'),
    vw: window.innerWidth, vh: window.innerHeight,
    scrollH: document.documentElement.scrollHeight, scrollW: document.documentElement.scrollWidth,
    visCount: vis.length,
    tagText: tag ? tag.innerText : null,
    tag: rect(tag),
    lines: tag ? Math.round(tag.getBoundingClientRect().height / parseFloat(getComputedStyle(tag).lineHeight)) : 0,
    inHero: !!(tag && hero && hero.contains(tag)),
    ctaSub: rect(hero && hero.querySelector('.v2a-cta-sub')),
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
                # 390·375·360 모두 한 줄로 깔끔히 수납
                self.assertEqual(m["lines"], 1, label)
                # 조용한 톤: 11.5px · 웜 아이보리 0.72 · 테두리/배경/그림자 없음 · 가운데 정렬
                self.assertEqual(m["tag"]["fs"], "11.5px", label)
                self.assertEqual(m["tag"]["color"], "rgba(248, 244, 236, 0.72)", label)
                self.assertEqual(m["tag"]["textAlign"], "center", label)
                self.assertEqual(m["tag"]["borderTop"], "0px", label)
                self.assertEqual(m["tag"]["borderTopStyle"], "none", label)
                self.assertEqual(m["tag"]["bg"], "rgba(0, 0, 0, 0)", label)
                self.assertEqual(m["tag"]["shadow"], "none", label)
                # CTA 보조 줄 아래·히어로 카드 안쪽에 여백을 두고 들어간다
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


if __name__ == "__main__":
    unittest.main()
