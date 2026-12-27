"""V2A A안에서 PWA 홈 화면 설치 배너(#pwaInstallBanner) 복구 검증 테스트.

실행: python3 -m unittest tests.test_v2a_pwa_banner -v  (저장소 루트에서)

- 정적(CSS 계약): dist/index.html · build_site.py(V2A_CSS)
  * body.v2a-on 숨김 묶음에서 .pwa-install-banner 제거 (V2A 개편 때 배너가 통째로 숨겨졌던 원인)
  * body.v2a-on #pwaInstallBanner.show:not(.is-inapp) { display: block; } — .show일 때만 표시
  * standalone 숨김(body.is-standalone · @media display-mode: standalone)은 !important 규칙이 그대로 뒤에서 막는다
  * 배너가 뜬 V2A 첫 화면·서브 화면은 배너 높이(45px)만큼 100dvh를 줄여 레이아웃이 깨지지 않는다
  * V2A_CSS 원본(build_site.py)과 산출물(dist/index.html)이 동일
- 런타임(quickjs · tests/test_pwa_inapp.py 의 run_pwa 하네스 재사용):
  * 조건 저장(재방문) + v2a-on + 비 standalone → 배너 .show
  * 첫 방문(!hasSavedCondition) → 미표시
  * is-standalone → 미표시
  * 닫기(X) 저장됨 → 미표시 · 닫기 클릭 후 .show 제거 + localStorage 유지
"""
import os
import re
import sys
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
if TESTS_DIR not in sys.path:
    sys.path.insert(0, TESTS_DIR)

import build_site as bs  # noqa: E402

try:
    import quickjs  # type: ignore
except Exception:  # pragma: no cover - 환경에 따라 없을 수 있음
    quickjs = None

DIST = os.path.join(REPO_ROOT, "dist")
V2A_ON_RULE = "body.v2a-on #pwaInstallBanner.show:not(.is-inapp) { display: block; }"
V2A_HIDE_GROUP = (
    "body.v2a-on .brand-bar, body.v2a-on .dark-hero, body.v2a-on #imjangQuickWrap,\n"
    "  body.v2a-on #listSection, body.v2a-on .seo-links, body.v2a-on .bottom-nav, body.v2a-on .compare-bar { display: none !important; }"
)
V2A_COMP_RULES = [
    "body.v2a-on:has(> #pwaInstallBanner.show:not(.is-inapp)) #v2aHome,",
    "body.v2a-on:has(> #pwaInstallBanner.show:not(.is-inapp)) #v2aSub,",
    "body.v2a-on:has(> #pwaInstallBanner.show:not(.is-inapp)) .v2a-in { min-height: calc(100vh - 45px); min-height: calc(100dvh - 45px); }",
]
STANDALONE_BODY_RULE = "body.is-standalone .install-entry, body.is-standalone #pwaInstallBanner { display: none !important; }"
STANDALONE_MEDIA_RULE = "@media (display-mode: standalone) { .install-entry, #pwaInstallBanner { display: none !important; } }"


class V2APwaBannerCssTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.index = f.read()
        with open(os.path.join(REPO_ROOT, "build_site.py"), encoding="utf-8-sig") as f:
            cls.source = f.read()

    def test_source_v2a_css_matches_dist(self):
        self.assertIn(bs.V2A_CSS, self.index)

    def test_v2a_on_no_longer_hides_pwa_banner(self):
        self.assertIn(V2A_HIDE_GROUP, self.index)
        self.assertIn(V2A_HIDE_GROUP, bs.V2A_CSS)
        self.assertNotIn("body.v2a-on .pwa-install-banner", self.index)
        self.assertNotIn("body.v2a-on .pwa-install-banner", bs.V2A_CSS)
        # body.v2a-on ... display:none !important 규칙 중 어느 것도 배너를 숨기지 않는다
        for body_cls, html in (("dist", self.index), ("V2A_CSS", bs.V2A_CSS)):
            rules = re.findall(r"body\.v2a-on[^{}]*\{[^{}]*display\s*:\s*none\s*!important[^{}]*\}", html)
            self.assertTrue(rules, body_cls)
            for rule in rules:
                self.assertNotIn("pwa-install-banner", rule, body_cls)
                self.assertNotIn("pwaInstallBanner", rule, body_cls)

    def test_v2a_on_shows_banner_only_when_show_class(self):
        # .show일 때만 block — 첫 방문은 JS가 .show를 붙이지 않아 그대로 숨김(.pwa-install-banner{display:none})
        self.assertIn(V2A_ON_RULE, self.index)
        self.assertIn(V2A_ON_RULE, bs.V2A_CSS)
        self.assertIn(".pwa-install-banner { display: none;", self.index)
        self.assertIn(".pwa-install-banner.show { display: block; }", self.index)

    def test_standalone_guards_still_override_v2a_rule(self):
        # standalone 숨김은 !important라서 순서와 무관하게 v2a-on .show 표시(일반 선언)를 무조건 덮는다
        self.assertIn(STANDALONE_BODY_RULE, self.index)
        self.assertIn(STANDALONE_MEDIA_RULE, self.index)
        self.assertNotIn("!important", V2A_ON_RULE)

    def test_v2a_height_compensation_for_banner(self):
        for needle in V2A_COMP_RULES:
            self.assertIn(needle, self.index)
            self.assertIn(needle, bs.V2A_CSS)

    def test_banner_markup_precedes_v2a_home(self):
        self.assertEqual(self.index.count('id="pwaInstallBanner"'), 1)
        self.assertLess(self.index.index('id="pwaInstallBanner"'), self.index.index('id="v2aHome"'))
        self.assertLess(self.index.index('class="brand-bar"'), self.index.index('id="pwaInstallBanner"'))


@unittest.skipIf(quickjs is None, "quickjs 패키지가 없어 PWA 스크립트 실행 테스트를 건너뜁니다")
class V2APwaBannerRuntimeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import test_pwa_inapp  # type: ignore
        cls.run_pwa = staticmethod(test_pwa_inapp.run_pwa)
        cls.UA_CHROME_ANDROID = test_pwa_inapp.UA_CHROME_ANDROID
        cls.UA_KAKAO_ANDROID = test_pwa_inapp.UA_KAKAO_ANDROID

    def test_returning_saved_condition_with_v2a_on_shows_banner(self):
        body = "document.body.classList.add('v2a-on'); __out.v2aOn = document.body.classList.contains('v2a-on');"
        res = self.run_pwa(self.UA_CHROME_ANDROID, body=body, savedCondition=True)
        self.assertTrue(res["v2aOn"])
        self.assertTrue(res["bannerShown"])
        self.assertFalse(res["bannerInApp"])
        self.assertEqual(res["bannerTxt"], "홈 화면에 앱처럼 설치")
        self.assertEqual(res["bannerBtn"], "방법 보기")

    def test_first_visit_with_v2a_on_does_not_show_banner(self):
        body = "document.body.classList.add('v2a-on'); __out.v2aOn = document.body.classList.contains('v2a-on');"
        res = self.run_pwa(self.UA_CHROME_ANDROID, body=body)
        self.assertTrue(res["v2aOn"])
        self.assertFalse(res["bannerShown"])
        self.assertFalse(res["bannerInApp"])

    def test_standalone_never_shows_banner_even_with_saved_condition(self):
        body = "document.body.classList.add('v2a-on'); __out.v2aOn = document.body.classList.contains('v2a-on'); __out.standaloneCls = document.body.classList.contains('is-standalone');"
        res = self.run_pwa(self.UA_CHROME_ANDROID, body=body, savedCondition=True, standalone=True)
        self.assertTrue(res["v2aOn"])
        self.assertTrue(res["standaloneCls"])
        self.assertFalse(res["bannerShown"])

    def test_dismissed_saved_flag_hides_banner(self):
        res = self.run_pwa(self.UA_CHROME_ANDROID, body="document.body.classList.add('v2a-on');", savedCondition=True, dismissed=True)
        self.assertFalse(res["bannerShown"])

    def test_dismiss_after_show_hides_banner_and_persists_flag(self):
        body = (
            "document.body.classList.add('v2a-on');"
            "__out.beforeDismiss = document.getElementById('pwaInstallBanner').classList.contains('show');"
            "dismissPwaBanner();"
            "__out.dismissed = localStorage.getItem('apt_pwa_install_dismissed_v1');"
        )
        res = self.run_pwa(self.UA_CHROME_ANDROID, body=body, savedCondition=True)
        self.assertTrue(res["beforeDismiss"])
        self.assertFalse(res["bannerShown"])
        self.assertEqual(res["dismissed"], "1")

    def test_inapp_banner_logic_unchanged_on_v2a_on(self):
        # 인앱 안내 로직은 건드리지 않는다(기존 test_pwa_inapp 동작 그대로)
        res = self.run_pwa(self.UA_KAKAO_ANDROID, body="document.body.classList.add('v2a-on');")
        self.assertTrue(res["bannerShown"])
        self.assertTrue(res["bannerInApp"])


if __name__ == "__main__":
    unittest.main()
