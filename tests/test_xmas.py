"""크리스마스 시즌 테마(2026-12-01 ~ 12-25 KST 한정) 검증 테스트.

실행: python3 -m unittest discover -s tests -v  (저장소 루트에서)

- 날짜 판별 함수(isXmasSeason)가 KST 기준 12/25 23:59:59까지 켜지고 12/26 00:00부터 꺼지는지 quickjs 로 실행해 확인
- index.html 뱃지·상단 빛망울 SVG(pointer-events: none, prefers-reduced-motion 존중)
- 기존 촌스러운 빨강/초록 배경·🎄 이모지 뱃지가 남아 있지 않은지 확인
"""
import datetime
import os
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

    def test_refined_badge_and_glow_present(self):
        html = self.index
        self.assertIn('class="hero-eyebrow hero-eyebrow-xmas"', html)
        self.assertIn('class="xmas-badge"', html)
        self.assertIn("HOLIDAY · ~12/25", html)
        self.assertIn('class="xmas-glow"', html)
        self.assertIn('aria-hidden="true"', html)
        # 상단 콘솔 빛망울은 클릭 방해 없음
        self.assertRegex(html, r"body\.xmas-season \.xmas-glow \{[^}]*pointer-events: none;")
        # 모션 최소화 존중 + 낙하 애니메이션 없이 은은한 반짝임(opacity)만
        self.assertIn("prefers-reduced-motion: reduce", html)
        self.assertIn("@keyframes xmas-twinkle { 0%, 100% { opacity: 0.55; } 50% { opacity: 1; } }", html)

    def test_old_emoji_badge_and_red_green_wash_removed(self):
        html = self.index
        self.assertNotIn("🎄", html)
        self.assertNotIn("메리 크리스마스", html)
        self.assertNotIn("rgba(220,38,38,.16)", html)
        self.assertNotIn("rgba(248,113,113,.5)", html)
        self.assertNotIn("rgba(22,163,74,.10)", html)
        # 샴페인 골드 계열 사용
        self.assertIn("rgba(229,193,88", html)
        self.assertIn("#E6D49A", html)


if __name__ == "__main__":
    unittest.main()
