"""2027 정미년 새해 스킨(혼합안: 1안 배지·카피·테라코타 CTA + 2안 성적표 카드 2027 에디션) 검증 테스트.

실행: python3 -m unittest discover -s tests -v  (저장소 루트에서)

- 날짜 판별(isNY2027Season): KST 2026-12-26 00:00(시작일 앞당김) ~ 2027-01-07 23:59:59까지만 켜지고 2027-01-08 00:00부터 꺼지는지 quickjs로 확인
- ?ny2027=1 미리보기 쿼리 판별(isNY2027Preview)
- index.html: 히어로 2027 배지(램 헤드 SVG + "2027, 내 현금 컷부터 다시" + "정미년"),
  시즌 서브 카피("첫 집 컷"), 시즌 한정 테라코타 CTA·안내 박스 CSS, 상단 sticky 배너 없음
- 성적표 카드 2027 에디션: 시즌 활성 시에만 DOM(스탬프 배지·브랜드·포일·그레인·램 워터마크)과
  1080×1350 공유 Canvas(스탬프·브랜드)에 반영되고 비시즌에는 기존 그대로인지 quickjs로 확인
"""
import datetime
import json
import os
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
KST = datetime.timezone(datetime.timedelta(hours=9))
FLEX_MARK = "// ── 1단계 내 조건 등급표 카드 ──"
FLEX_END_MARK = "function applyTypeToRow"


def kst_ms(year, month, day, hour=0, minute=0, second=0):
    dt = datetime.datetime(year, month, day, hour, minute, second, tzinfo=KST)
    return int(dt.timestamp() * 1000)


def _extract_flex_block(app_js):
    start = app_js.index(FLEX_MARK)
    end = app_js.index(FLEX_END_MARK, start)
    return app_js[start:end]


SAMPLE_REPORT = {
    "grade": "A", "title": "상위 티어", "topPct": 13.9, "reachEm": "14%",
    "reachText": "상위 14% 가격대까지 도달", "nationalPct": 27.6,
    "nationalText": "전국 35,152단지 중 27.6% 선택 가능", "regionPct": 0, "regionText": "",
    "scopeLabel": "전국", "scopePct": 27.6,
    "positives": ["전세가율 57.8% · 하방 지지", "급매 1,747곳 발견"],
    "location": "인천 연수구", "eligibleCount": 9685, "total": 35152, "regionTotal": 35152,
    "amounts": {"cash": "3억 원", "income": "연봉 1억", "maxSale": "8억 6,500만", "burden": "2억 9,686만",
                "monthly": "월 286만 원", "eligible": "9,685곳"},
}

HARNESS_HEAD = r'''
var __out = {};
function escHtml(s) { return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;"); }
function roundRectPath(ctx, x, y, w, h, r) {
  ctx.beginPath(); ctx.moveTo(x + r, y); ctx.lineTo(x + w - r, y);
  ctx.quadraticCurveTo(x + w, y, x + w, y + r); ctx.lineTo(x + w, y + h - r);
  ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h); ctx.lineTo(x + r, y + h);
  ctx.quadraticCurveTo(x, y + h, x, y + h - r); ctx.lineTo(x, y + r);
  ctx.quadraticCurveTo(x, y, x + r, y); ctx.closePath();
}
function Path2D(d) { this.d = d; }
'''

HARNESS_DOC_TMPL = r'''
var __seasonOn = __SEASON_ON__;
var document = {
  body: { classList: { contains: function (c) { return __seasonOn && c === "ny2027-season"; } } },
  getElementById: function () { return null; },
  querySelectorAll: function () { return []; },
  createElement: function (tag) {
    if (tag !== "canvas") return { style: {}, setAttribute: function () {} };
    var cv = { width: 0, height: 0, _texts: [] };
    var ctx = {
      fillStyle: "", strokeStyle: "", lineWidth: 1, font: "", textAlign: "left",
      textBaseline: "alphabetic", globalAlpha: 1, globalCompositeOperation: "source-over",
      shadowColor: "", shadowBlur: 0, shadowOffsetY: 0,
      createLinearGradient: function () { return { addColorStop: function () {} }; },
      createRadialGradient: function () { return { addColorStop: function () {} }; },
      createPattern: function () { return {}; },
      createImageData: function (w, h) { return { data: new Uint8ClampedArray(w * h * 4) }; },
      putImageData: function () {},
      fillRect: function () {}, strokeRect: function () {},
      fillText: function (t) { cv._texts.push(String(t)); },
      strokeText: function (t) { cv._texts.push(String(t)); },
      measureText: function (t) { return { width: String(t).length * 20 }; },
      beginPath: function () {}, closePath: function () {}, moveTo: function () {},
      lineTo: function () {}, quadraticCurveTo: function () {}, arc: function () {},
      fill: function () {}, stroke: function () {}, save: function () {}, restore: function () {},
      translate: function () {}, rotate: function () {}, scale: function () {}, clip: function () {}
    };
    cv.getContext = function () { return ctx; };
    cv._texts = cv._texts;
    return cv;
  }
};
var window = {};
'''


def _run_flex(season_on, body_js):
    if quickjs is None:
        raise unittest.SkipTest("quickjs 패키지가 없어 실행 테스트를 건너뜁니다")
    ctx = quickjs.Context()
    ctx.eval(HARNESS_HEAD)
    ctx.eval(HARNESS_DOC_TMPL.replace("__SEASON_ON__", "true" if season_on else "false"))
    ctx.eval(_extract_flex_block(bs.APP_JS_CODE))
    ctx.eval("var __r = " + json.dumps(SAMPLE_REPORT, ensure_ascii=False) + ";")
    ctx.eval(body_js)
    return json.loads(ctx.eval("JSON.stringify(__out)"))


class NY2027DateGateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if quickjs is None:
            raise unittest.SkipTest("quickjs 패키지가 없어 날짜 판별 실행 테스트를 건너뜁니다")
        app = bs.APP_JS_CODE
        # kstYmd 는 크리스마스 게이트 블록에 있다 → 먼저 평가해 두고, 정미년 게이트 함수만 이어서 평가한다
        x_start = app.index("var XMAS_SEASON_START_YMD")
        x_end = app.index("(function() {", x_start)
        n_start = app.index("var NY2027_SEASON_START_YMD")
        n_end = app.index("(function() {", n_start)
        cls.ctx = quickjs.Context()
        cls.ctx.eval(app[x_start:x_end])
        cls.ctx.eval(app[n_start:n_end])
        cls.n_start = n_start
        cls.n_end = n_end

    def is_ny2027(self, ms):
        return bool(self.ctx.eval("isNY2027Season(%d)" % ms))

    def test_kst_boundaries(self):
        # 2026-12-26(오늘)부터 바로 켜진다 — 12/25 23:59:59은 OFF, 12/26 00:00:00 ON
        self.assertFalse(self.is_ny2027(kst_ms(2026, 12, 25, 23, 59, 59)))
        self.assertTrue(self.is_ny2027(kst_ms(2026, 12, 26, 0, 0, 0)))
        self.assertTrue(self.is_ny2027(kst_ms(2026, 12, 26, 10, 0, 0)))
        self.assertTrue(self.is_ny2027(kst_ms(2026, 12, 31, 0, 0, 0)))
        self.assertTrue(self.is_ny2027(kst_ms(2027, 1, 1, 0, 0, 0)))
        self.assertTrue(self.is_ny2027(kst_ms(2027, 1, 7, 23, 59, 59)))
        self.assertFalse(self.is_ny2027(kst_ms(2027, 1, 8, 0, 0, 0)))
        self.assertFalse(self.is_ny2027(kst_ms(2027, 12, 31, 0, 0, 0)))

    def test_utc_crossing_midnight_kst(self):
        def utc_ms(y, m, d, hh, mm, ss):
            return int(datetime.datetime(y, m, d, hh, mm, ss, tzinfo=datetime.timezone.utc).timestamp() * 1000)
        # 2026-12-25 15:00 UTC == 2026-12-26 00:00 KST → 켜짐, 1초 전 → 꺼짐
        self.assertFalse(self.is_ny2027(utc_ms(2026, 12, 25, 14, 59, 59)))
        self.assertTrue(self.is_ny2027(utc_ms(2026, 12, 25, 15, 0, 0)))
        # 2027-01-07 15:00 UTC == 2027-01-08 00:00 KST → 꺼짐, 1초 전 → 켜짐
        self.assertTrue(self.is_ny2027(utc_ms(2027, 1, 7, 14, 59, 59)))
        self.assertFalse(self.is_ny2027(utc_ms(2027, 1, 7, 15, 0, 0)))

    def test_preview_query(self):
        ok = ["?ny2027=1", "?ny2027=1&utm_source=share", "?utm_source=share&utm_campaign=max_card&ny2027=1",
              "?a=1&ny2027=1&b=2"]
        no = ["", "?ny2027=0", "?ny2027=10", "?xny2027=1", "?ny2027=1x", "?utm_source=ny2027"]
        for s in ok:
            self.assertTrue(bool(self.ctx.eval("isNY2027Preview(%s)" % json.dumps(s))), s)
        for s in no:
            self.assertFalse(bool(self.ctx.eval("isNY2027Preview(%s)" % json.dumps(s))), s)


class NY2027StaticMarkupTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.index = f.read()
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            cls.app = f.read()

    def test_index_matches_app_js_and_syntax(self):
        self.assertEqual(self.app, bs.APP_JS_CODE)
        self.assertNotIn("__NY2027_RAM_PATHS_JSON__", self.app)
        if esprima is not None:
            esprima.parseScript(self.app)

    def test_gate_and_preview_in_app_js(self):
        app = self.app
        self.assertIn("var NY2027_SEASON_START_YMD = 20261226;", app)
        self.assertIn("var NY2027_SEASON_END_YMD = 20270107;", app)
        self.assertIn("function isNY2027Season(nowMs)", app)
        self.assertIn("function isNY2027Preview(search)", app)
        # 시즌 클래스는 applySeasonClasses가 현재 시각·미리보기 쿼리로 매번 다시 판정해 켜고 끈다
        self.assertIn('body.classList.toggle("ny2027-season", !!(isNY2027Preview(s) || isNY2027Season(ms)));', app)
        self.assertIn('document.addEventListener("visibilitychange"', app)
        self.assertIn("function ny2027SeasonOn()", app)

    def test_hero_badge_and_seasonal_copy_in_markup(self):
        html = self.index
        # 1안: 아이브로우 아래 램 헤드 배지 + "2027, 내 현금 컷부터 다시" + "정미년", 기본은 숨김
        self.assertIn('class="ny2027-badge-row"', html)
        self.assertIn('class="ny2027-badge"', html)
        self.assertIn('<span class="ny2027-badge-txt"><b>2027</b>, 내 현금 컷부터 다시</span>', html)
        self.assertIn('<span class="ny-kicker">정미년</span>', html)
        self.assertRegex(html, r'<div class="ny2027-badge-row"><span class="ny2027-badge"><svg class="ny-ram" viewBox="0 0 64 64"')
        # 시즌 서브 카피: 기본 문구는 그대로 두고 시즌용 줄을 CSS로 토글
        self.assertIn('class="sub-line">내 현금·월급 컷에 딱 드는 집 · 전국 ', html)
        self.assertIn('<div class="sub-line ny2027-sub-line">2027년, 내 월급으로 버티는 <span class="ny-em">첫 집 컷</span> · 전국 ', html)
        self.assertIn(".ny2027-badge-row, .ny2027-sub-line { display: none; }", html)
        self.assertIn("body.ny2027-season .ny2027-badge-row { display: flex;", html)
        self.assertIn("body.ny2027-season #viewFilter > .sub-line { display: none; }", html)
        self.assertIn("body.ny2027-season #viewFilter > .ny2027-sub-line { display: block;", html)
        # 첫 화면에서는 배지가 아이브로우와 성적표 카드 사이(히어로)에 있다
        self.assertLess(html.index('class="ny2027-badge-row"'), html.index('class="hero-title-wrap"'))
        self.assertLess(html.index('class="hero-title-wrap"'), html.index('class="sub-line ny2027-sub-line"'))

    def test_hero_terra_cta_and_warm_guide_css(self):
        html = self.index
        self.assertIn("body.ny2027-season .lg-cta { border-color: rgba(255,226,212,0.78); background: linear-gradient(135deg, #B85137 0%, #A3422A 52%, #8A331E 100%); color: #FFF7F0;", html)
        self.assertIn("body.ny2027-season .landing-guide { border-color: rgba(226,150,120,0.46);", html)
        self.assertIn("body.ny2027-season .landing-guide .lg-desc b { color: #F7D6B4; }", html)
        self.assertIn("body.ny2027-season .landing-guide .lg-example { color: #F2C3A6; }", html)
        # 프리셋·칩은 시즌에도 손대지 않는다
        self.assertNotIn("body.ny2027-season .preset-chip", html)

    def test_card_2027_edition_css_and_no_sticky_banner(self):
        html = self.index
        self.assertIn(".fc-ny-badge { display: inline-flex;", html)
        self.assertIn(".fc-ny-foil { position: absolute; top: 0; left: 0; right: 0; height: 3px;", html)
        self.assertIn(".fc-ny-grain { position: absolute; inset: 0;", html)
        self.assertIn(".fc-ny-ram { position: absolute; right: -16px; bottom: -14px; width: 140px; height: 140px;", html)
        self.assertIn("body.ny2027-season .fc-title { font-size: 36px; letter-spacing: -1.4px; }", html)
        # 혼합안은 상단 sticky 배너를 넣지 않는다 (overflow-x: clip / scroll-margin-top 보정 없음)
        self.assertNotIn("ny-banner", html)
        self.assertNotIn("overflow-x: clip", html)


@unittest.skipIf(quickjs is None, "quickjs 없음")
class NY2027CardDomRenderTest(unittest.TestCase):
    def test_season_on_card_html_has_2027_edition(self):
        res = _run_flex(True, "__out.html = buildFlexCardHtml(__r); __out.skel = buildFlexSkeletonHtml(); __out.on = ny2027SeasonOn();")
        html = res["html"]
        self.assertTrue(res["on"])
        self.assertIn('<span class="fc-ny-foil" aria-hidden="true"></span>', html)
        self.assertIn('<div class="fc-ny-grain" aria-hidden="true"></div>', html)
        self.assertIn('<div class="fc-ny-ram" aria-hidden="true"><svg viewBox="0 0 64 64"', html)
        self.assertIn('<div class="fc-ny-top"><span class="fc-ny-badge">2027 · NEW YEAR CUT</span></div>', html)
        self.assertIn('<span class="fc-brand">2027 내집컷 성적표</span>', html)
        self.assertNotIn("NAEJIPCUT · MY TIER REPORT", html)
        # 장식 노드는 .fc-inner 바깥(카드 최상단), 스탬프 배지는 .fc-inner 안 맨 위
        self.assertLess(html.index("fc-ny-foil"), html.index('<div class="fc-inner">'))
        self.assertLess(html.index('<div class="fc-inner">'), html.index("fc-ny-top"))
        # 금액 비공개 기본값·토글·기존 지표 그대로
        self.assertIn('id="flexToggleBtn"', html)
        self.assertIn('aria-checked="false"', html)
        self.assertNotIn("보유 현금", html)
        self.assertNotIn("flexAmounts", html)
        self.assertIn("상위 <span class=\"fc-em\">14%</span> 가격대까지 도달", html)
        self.assertIn('<div class="fc-loc">인천 연수구</div>', html)
        # 로딩 스켈레톤도 시즌 문구·장식을 쓴다
        self.assertIn("2027 내집컷 성적표", res["skel"])
        self.assertIn("fc-ny-ram", res["skel"])
        self.assertIn("fc-skel", res["skel"])

    def test_season_off_card_html_is_unchanged(self):
        res = _run_flex(False, "__out.html = buildFlexCardHtml(__r); __out.skel = buildFlexSkeletonHtml(); __out.on = ny2027SeasonOn();")
        html = res["html"]
        self.assertFalse(res["on"])
        self.assertIn('<span class="fc-brand">NAEJIPCUT · MY TIER REPORT</span>', html)
        for absent in ["fc-ny-foil", "fc-ny-grain", "fc-ny-ram", "fc-ny-top", "fc-ny-badge", "2027"]:
            self.assertNotIn(absent, html)
        self.assertTrue(html.startswith('<div class="fc-inner">'))
        self.assertEqual(res["skel"], res["skel"])
        self.assertNotIn("fc-ny-ram", res["skel"])
        self.assertIn("NAEJIPCUT · MY TIER REPORT", res["skel"])

    def test_season_on_canvas_2027_edition(self):
        res = _run_flex(True, "__out.cv = drawFlexReportCanvas(__r, false); __out.texts = __out.cv._texts; __out.w = __out.cv.width; __out.h = __out.cv.height;")
        flat = "".join(res["texts"])
        self.assertEqual((res["w"], res["h"]), (1080, 1350))
        self.assertIn("2027 · NEW YEAR CUT", flat)
        self.assertIn("2027 내집컷 성적표", flat)
        self.assertNotIn("NAEJIPCUT · MY TIER REPORT", flat)
        # 기존 성적표 내용·금액 비공개는 그대로
        for needle in ["상위 티어", "상위 ", "14%", " 가격대까지 도달", "인천 연수구", "내집컷 apt-radar-5gh.pages.dev · 매일 08:30 업데이트"]:
            self.assertIn(needle, flat)
        self.assertNotIn("보유 현금", flat)

    def test_season_off_canvas_is_unchanged(self):
        res = _run_flex(False, "__out.cv = drawFlexReportCanvas(__r, false); __out.texts = __out.cv._texts;")
        flat = "".join(res["texts"])
        self.assertIn("NAEJIPCUT · MY TIER REPORT", flat)
        for absent in ["2027", "NEW YEAR CUT", "2027 내집컷 성적표"]:
            self.assertNotIn(absent, flat)


if __name__ == "__main__":
    unittest.main()
