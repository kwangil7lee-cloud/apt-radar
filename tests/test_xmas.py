"""크리스마스 시즌 테마(2026-12-01 ~ 12-25 KST 한정) 검증 테스트.

실행: python3 -m unittest discover -s tests -v  (저장소 루트에서)

- 날짜 판별 함수(isXmasSeason)가 KST 기준 12/25 23:59:59까지 켜지고 12/26 00:00부터 꺼지는지 quickjs 로 실행해 확인
- index.html: 루비 그라데이션+샴페인 골드 테두리 홀리데이 배지, 상단 코너 골드 오너먼트,
  낙하 눈송이 10~12개(6~10초, pointer-events none, prefers-reduced-motion 존중),
  히어로 오로라·리서치 콘솔 골드 상단 라인 글로우
- 기존 🎄 이모지·빨강/초록 배경·밋밋한 HOLIDAY 글래스 필이 남아 있지 않은지 확인
"""
import datetime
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
        self.assertIn('if (isXmasSeason(Date.now())) document.body.classList.add("xmas-season");', app)
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            dist_app = f.read()
        self.assertEqual(dist_app, app)
        if esprima is not None:
            esprima.parseScript(dist_app)


class XmasMarkupTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.index = f.read()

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
        self.assertIn("body.xmas-season .dark-hero h1 span { background: linear-gradient(90deg, #FFF0C2 0%, #F8D577 48%, #EFB94E 100%);", html)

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


if __name__ == "__main__":
    unittest.main()
