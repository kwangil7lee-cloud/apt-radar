"""크리스마스 시즌 테마(2026-12-01 ~ 12-25 KST 한정) 검증 테스트.

실행: python3 -m unittest discover -s tests -v  (저장소 루트에서)

- 날짜 판별 함수(isXmasSeason)가 KST 기준 12/25 23:59:59까지만 켜지고 12/26 00:00부터 꺼지는지 quickjs 로 실행해 확인
- index.html: 루비 그라데이션+샴페인 골드 테두리 홀리데이 배지, 상단 코너 골드 오너먼트,
  낙하 눈송이 10~12개(6~10초, pointer-events none, prefers-reduced-motion 존중),
  히어로 오로라·리서치 콘솔 골드 상단 라인 글로우 (※ 시즌이 끝난 빌드는 이 마크업·CSS를 아예 싣지 않는다 — 템플릿 원문으로 검증)
- 2026-12-26 이후 빌드: 크리스마스 배지·장식 마크업/CSS 잔존 0건, 시즌 중 빌드에는 그대로 유지
- 런타임(applySeasonClasses): 12/25에 열어 둔 탭·PWA라도 다음 날 다시 보면 크리스마스 클래스가 즉시 꺼지고 새 시즌이 켜짐
- 기존 🎄 이모지·빨강/초록 배경·밋밋한 HOLIDAY 글래스 필이 남아 있지 않은지 확인
"""
import datetime
import json
import os
import re
import sys
import unittest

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
except Exception:  # pragma: no cover - 환경에 따라 없을 수 있음
    esprima = None

DIST = os.path.join(REPO_ROOT, "dist")
KST = datetime.timezone(datetime.timedelta(hours=9))


def kst_ms(year, month, day, hour=0, minute=0, second=0):
    dt = datetime.datetime(year, month, day, hour, minute, second, tzinfo=KST)
    return int(dt.timestamp() * 1000)


class XmasDateGateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if quickjs is None:
            raise unittest.SkipTest("quickjs 패키지가 없어 날짜 판별 실행 테스트를 건너뜁니다")
        app = bs.APP_JS_CODE
        start = app.index("var XMAS_SEASON_START_YMD")
        end = app.index("(function() {", start)
        cls.ctx = quickjs.Context()
        cls.ctx.eval(app[start:end])

    def is_xmas(self, ms):
        return bool(self.ctx.eval(f"isXmasSeason({ms})"))

    def test_kst_boundaries(self):
        self.assertTrue(self.is_xmas(kst_ms(2026, 12, 20, 12, 0, 0)))
        self.assertTrue(self.is_xmas(kst_ms(2026, 12, 1, 0, 0, 0)))
        self.assertTrue(self.is_xmas(kst_ms(2026, 12, 25, 23, 59, 59)))
        self.assertFalse(self.is_xmas(kst_ms(2026, 12, 26, 0, 0, 0)))
        self.assertFalse(self.is_xmas(kst_ms(2026, 11, 30, 23, 59, 59)))

    def test_utc_crossing_midnight_kst(self):
        # 2026-12-25 15:00 UTC == 2026-12-26 00:00 KST → 꺼짐, 2026-12-25 14:59:59 UTC == 12-25 23:59:59 KST → 켜짐
        self.assertFalse(self.is_xmas(int(datetime.datetime(2026, 12, 25, 15, 0, 0, tzinfo=datetime.timezone.utc).timestamp() * 1000)))
        self.assertTrue(self.is_xmas(int(datetime.datetime(2026, 12, 25, 14, 59, 59, tzinfo=datetime.timezone.utc).timestamp() * 1000)))

    def test_far_future_off(self):
        self.assertFalse(self.is_xmas(kst_ms(2027, 12, 20, 12, 0, 0)))


class XmasAppJsTest(unittest.TestCase):
    def test_app_js_uses_extracted_date_function(self):
        app = bs.APP_JS_CODE
        self.assertIn("function isXmasSeason(nowMs)", app)
        # 한 번 붙이고 끝내지 않고, 현재 시각 기준으로 매번 다시 판정해 켜고 끈다(12/25에 열어 둔 탭도 12/26에 꺼짐)
        self.assertIn('body.classList.toggle("xmas-season", !!isXmasSeason(ms));', app)
        self.assertIn('document.addEventListener("visibilitychange"', app)
        self.assertIn("window.addEventListener(\"pageshow\"", app)
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            dist_app = f.read()
        self.assertEqual(dist_app, app)
        if esprima is not None:
            esprima.parseScript(dist_app)


class XmasMarkupTest(unittest.TestCase):
    """크리스마스 시즌 템플릿(시즌 중 빌드에만 실리는 마크업·CSS).

    시즌이 끝난 빌드(2026-12-26~)는 이 마크업·CSS를 통째로 빼고 내보내므로(strip_xmas_offseason_html),
    템플릿 원문(build_site.py)에서 검증한다. f-string의 중괄호 이중 표기는 되돌려 놓는다.
    """

    @classmethod
    def setUpClass(cls):
        with open(os.path.join(REPO_ROOT, "build_site.py"), encoding="utf-8-sig") as f:
            cls.index = f.read().replace("{{", "{").replace("}}", "}")

    def test_holiday_badge_ruby_gold(self):
        html = self.index
        self.assertIn('class="hero-eyebrow hero-eyebrow-xmas"', html)
        self.assertIn('class="xmas-badge-row"', html)
        self.assertIn('class="xmas-badge"', html)
        self.assertIn("MERRY XMAS · ~12/25", html)
        # 루비 레드 그라데이션 배경 + 샴페인 골드 그라데이션 테두리
        self.assertIn("background: linear-gradient(135deg, #A51D1D 0%, #7F1D1D 55%, #5A1014 100%) padding-box, linear-gradient(135deg, #FFF3C8 0%, #EBCB76 26%, #B07C22 48%, #F6DC94 70%, #FFF7DC 100%) border-box", html)
        self.assertIn("color: #FFEDB8", html)
        # 골드 트리 SVG
        self.assertIn('id="xbGold"', html)
        self.assertIn('fill="url(#xbGold)"', html)

    def test_hero_aurora_and_gold_title(self):
        html = self.index
        hero_rule = re.search(r"body\.xmas-season \.dark-hero \{([^}]*)\}", html)
        self.assertIsNotNone(hero_rule)
        rule = hero_rule.group(1)
        # 루비·에메랄드·샴페인 골드 오로라
        self.assertIn("rgba(190,24,60,0.42)", rule)
        self.assertIn("rgba(5,150,105,0.38)", rule)
        self.assertIn("rgba(246,223,160,0.30)", rule)
        # 제목 포인트 컬러를 샴페인 골드로 (가독성 유지)
        self.assertIn("body.xmas-season .dark-hero .hero-h span { background: linear-gradient(90deg, #FFF0C2 0%, #F8D577 48%, #EFB94E 100%);", html)

    def test_top_corner_gold_ornaments(self):
        html = self.index
        self.assertIn('class="xmas-ornament xmas-ornament-l"', html)
        self.assertIn('class="xmas-ornament xmas-ornament-r"', html)
        self.assertIn('id="xoGoldL"', html)
        self.assertIn('id="xoGoldR"', html)
        self.assertIn('id="xoRubyL"', html)
        self.assertIn('id="xoRubyR"', html)
        # 오너먼트 2개 모두 aria-hidden + pointer-events: none
        self.assertEqual(html.count('class="xmas-ornament xmas-ornament-'), 2)
        self.assertRegex(html, r"body\.xmas-season \.xmas-ornament \{[^}]*pointer-events: none;")
        self.assertIn('aria-hidden="true" focusable="false"', html)

    def test_falling_snow_particles(self):
        html = self.index
        self.assertIn('class="xmas-snow" aria-hidden="true"', html)
        spans = re.findall(r'<span class="xs[^"]*" style="([^"]+)"></span>', html)
        self.assertGreaterEqual(len(spans), 10)
        self.assertLessEqual(len(spans), 12)
        durations, sizes, opacities = [], set(), set()
        for style in spans:
            d = re.search(r"--d:([\d.]+)s", style)
            s = re.search(r"--s:([\d.]+)px", style)
            o = re.search(r"--o:([\d.]+)", style)
            self.assertIsNotNone(d, style)
            self.assertIsNotNone(s, style)
            self.assertIsNotNone(o, style)
            durations.append(float(d.group(1)))
            sizes.add(float(s.group(1)))
            opacities.add(float(o.group(1)))
        # 6~10초 천천히 낙하, 크기·투명도 제각각
        self.assertTrue(all(6.0 <= d <= 10.0 for d in durations), durations)
        self.assertGreaterEqual(len(sizes), 4)
        self.assertGreaterEqual(len(opacities), 5)
        self.assertIn("@keyframes xmas-fall {", html)
        self.assertRegex(html, r"body\.xmas-season \.xmas-snow \{[^}]*pointer-events: none;")
        self.assertIn("animation: xmas-fall var(--d, 8s) linear var(--dl, 0s) infinite;", html)
        # 모션 최소화 존중
        self.assertRegex(html, r"@media \(prefers-reduced-motion: reduce\) \{\s*body\.xmas-season \.xmas-snow \.xs \{ animation: none;")

    def test_research_console_gold_top_line(self):
        html = self.index
        self.assertRegex(html, r"body\.xmas-season \.step-card \{[^}]*border-color: rgba\(232,197,106,0\.36\);")
        self.assertRegex(html, r"body\.xmas-season \.step-card::before \{[^}]*background: linear-gradient\(90deg, rgba\(246,223,160,0\) 0%, #F6DFA0 18%, #FFF6D6 50%, #E8C56A 82%, rgba\(232,197,106,0\) 100%\);")
        self.assertIn("box-shadow: 0 0 12px rgba(246,223,160,0.65)", html)

    def test_old_emoji_badge_and_red_green_wash_removed(self):
        html = self.index
        self.assertNotIn("🎄", html)
        self.assertNotIn("메리 크리스마스", html)
        self.assertNotIn("HOLIDAY · ~12/25", html)
        self.assertNotIn("xmas-glow", html)
        self.assertNotIn("rgba(220,38,38,.16)", html)
        self.assertNotIn("rgba(248,113,113,.5)", html)
        self.assertNotIn("rgba(22,163,74,.10)", html)
        # 기본(비시즌)에는 장식 전부 숨김
        self.assertIn(".xmas-badge, .xmas-badge-row, .xmas-snow, .xmas-ornament { display: none; }", html)


class XmasOffseasonCleanupTest(unittest.TestCase):
    """2026-12-26 이후 빌드: 크리스마스 배지·마크업·CSS 잔존 0건 + 시즌 중 빌드는 그대로."""

    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.index = f.read()

    def test_build_day_gate(self):
        self.assertTrue(bs.is_xmas_build_day("2026-12-01"))
        self.assertTrue(bs.is_xmas_build_day("2026-12-25"))
        self.assertFalse(bs.is_xmas_build_day("2026-12-26"))
        self.assertFalse(bs.is_xmas_build_day("2027-01-01"))

    def test_offseason_build_has_no_christmas_residue(self):
        # 2026-12-26 이후 빌드는 크리스마스 배지·장식 마크업/CSS를 아예 싣지 않는다
        if bs.is_xmas_build_day():
            self.skipTest("크리스마스 시즌 중 빌드")
        for needle in ("xmas-badge", "xmas-snow", "xmas-ornament", "hero-eyebrow-xmas",
                       "MERRY XMAS", "~12/25", "xmas-season", "xoGold"):
            self.assertNotIn(needle, self.index, needle)
        # 히어로 레이아웃 기본 규칙과 hero-in은 남는다
        self.assertIn('<div class="hero-in">', self.index)
        self.assertIn(".hero-in { position: relative; z-index: 1; }", self.index)
        self.assertIn('<div class="hero-eyebrow">NAEJIPCUT · 직노20퍼센트 RESEARCH</div>', self.index)

    def test_inseason_untouched_and_offseason_strip(self):
        sample = (
            "<style>\n" + bs.XMAS_CSS_BLOCK_START + "\n"
            "  .dark-hero { position: relative; overflow: hidden; }\n"
            "  .hero-in { position: relative; z-index: 1; }\n"
            "  .xmas-badge, .xmas-badge-row, .xmas-snow, .xmas-ornament { display: none; }\n"
            "  body.xmas-season .xmas-badge { color: #FFEDB8; }\n"
            + bs.XMAS_CSS_BLOCK_END + "\n.ny {}\n</style>\n"
            "<div class=\"dark-hero\">\n" + bs.XMAS_MARKUP_BLOCK_START + " top -->\n"
            "  <svg class=\"xmas-ornament xmas-ornament-l\"></svg>\n"
            "  <div class=\"xmas-snow\"></div>\n  </div>\n"
            + bs.XMAS_MARKUP_BLOCK_END + "\n"
            "      " + bs.XMAS_HERO_EYEBROW + "\n"
            "      <div class=\"xmas-badge-row\"><span class=\"xmas-badge\">MERRY XMAS · ~12/25</span></div>\n"
            "      <div class=\"hero-title-wrap\"></div>\n</div>"
        )
        # 시즌 중(≤ 12/25) 빌드는 손대지 않는다
        self.assertEqual(bs.strip_xmas_offseason_html(sample, "2026-12-25"), sample)
        out = bs.strip_xmas_offseason_html(sample, "2026-12-26")
        for needle in ("xmas-badge", "xmas-snow", "xmas-ornament", "hero-eyebrow-xmas", "MERRY XMAS", "body.xmas-season"):
            self.assertNotIn(needle, out, needle)
        self.assertIn('<div class="hero-eyebrow">NAEJIPCUT · 직노20퍼센트 RESEARCH</div>', out)
        self.assertIn('<div class="hero-title-wrap"></div>', out)
        self.assertIn('<div class="hero-in">', out)
        self.assertIn(".dark-hero { position: relative; overflow: hidden; }", out)
        self.assertIn(".ny {}", out)


@unittest.skipIf(quickjs is None, "quickjs 패키지가 없어 실행 테스트를 건너뜁니다")
class SeasonClassRuntimeTest(unittest.TestCase):
    """applySeasonClasses(): 12/25에 열어 둔 탭·PWA라도 다시 볼 때 시즌 클래스를 현재 시각으로 다시 판정한다."""

    @classmethod
    def setUpClass(cls):
        app = bs.APP_JS_CODE
        s = app.index("var XMAS_SEASON_START_YMD")
        e = app.index("(function() {", s)
        cls.ctx = quickjs.Context()
        cls.ctx.eval(
            "var __cls = {};\n"
            "var document = { body: { classList: { toggle: function(c, on) { if (on) __cls[c] = true; else delete __cls[c]; return !!on; } } } };\n"
        )
        cls.ctx.eval(app[s:e])

    def _classes(self, ms, search=""):
        self.ctx.eval("applySeasonClasses(%d, %s)" % (ms, json.dumps(search)))
        return json.loads(self.ctx.eval("JSON.stringify(Object.keys(__cls).sort())"))

    def test_christmas_off_after_midnight_even_in_open_tab(self):
        self.assertEqual(self._classes(kst_ms(2026, 12, 25, 23, 59, 59)), ["xmas-season"])
        # 12/26 00:00 KST: 크리스마스 클래스 제거 + 2027 새해 스킨 ON
        self.assertEqual(self._classes(kst_ms(2026, 12, 26, 0, 0, 0)), ["ny2027-season"])
        self.assertEqual(self._classes(kst_ms(2026, 12, 26, 10, 0, 0)), ["ny2027-season"])
        # 2027-01-08 00:00 KST 이후 모두 OFF
        self.assertEqual(self._classes(kst_ms(2027, 1, 8, 0, 0, 0)), [])

    def test_preview_query_forces_ny2027_only(self):
        self.assertEqual(self._classes(kst_ms(2027, 2, 1, 12, 0, 0), "?ny2027=1"), ["ny2027-season"])
        self.assertEqual(self._classes(kst_ms(2027, 2, 1, 12, 0, 0), "?ny2027=0"), [])


if __name__ == "__main__":
    unittest.main()
