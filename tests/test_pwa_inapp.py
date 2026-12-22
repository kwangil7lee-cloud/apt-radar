"""인앱 브라우저(카톡·스레드·인스타·네이버 등) PWA 설치 안내 검증 테스트.

실행: python3 -m unittest discover -s tests -v  (저장소 루트에서)

- 감지: Threads(Barcelona·Threads)/KakaoTalk/Instagram/Naver/Facebook/Line/Daum UA → 앱 이름,
  일반 Chrome·iOS Safari·삼성 인터넷·iOS Chrome(CriOS) → 인앱 아님
- 카카오톡 인앱 자동 전환: 최초 진입 1회만 kakaotalk://web/openExternal?url=<encodeURIComponent(location.href)>
  · sessionStorage 1회 제한(재시도·무한 루프 방지), 이미 시도한 세션이면 다시 전환하지 않음
  · ?no_ext=1 우회 플래그면 자동 전환하지 않음
  · 그 밖의 인앱(스레드·인스타·네이버 등)은 자동 리다이렉트하지 않음
- 버튼 동작: 안드로이드 기타 인앱 '크롬으로 열기' → intent://{host+path+search}#Intent;scheme=https;package=com.android.chrome;end
  · iOS 기타 인앱은 자동/버튼 Safari 전환 없이 링크 복사 + 안내 문구
  · 링크 복사 버튼은 현재 URL을 클립보드로 복사
- 배너·모달: 인앱 배너 문구·버튼·닫기(localStorage), 안내 모달의 인앱 모드와 일반 브라우저 문구(크롬·삼성 인터넷·사파리)
"""
import json
import os
import sys
import unittest
from urllib.parse import quote, urlsplit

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

PWA_BLOCK_START = "var deferredPrompt = null;"
PWA_BLOCK_END = "function openGuideModal() {"

# 실제 모바일 인앱 브라우저 UA 모음
UA_KAKAO_ANDROID = (
    "Mozilla/5.0 (Linux; Android 14; SM-S918N Build/UP1A.231005.007; wv) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/130.0.6723.106 "
    "Mobile Safari/537.36 KAKAOTALK 11.6.0"
)
UA_KAKAO_IOS = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Mobile/15E148 KAKAOTALK 10.8.0"
)
UA_THREADS_ANDROID = (
    "Mozilla/5.0 (Linux; Android 14; Pixel 8 Build/AP2A.240805.005; wv) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/130.0.6723.106 "
    "Mobile Safari/537.36 Barcelona 382.0.0.29.86"
)
UA_THREADS_IOS = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Mobile/15E148 Barcelona 390.0.0.31.70"
)
UA_INSTAGRAM_ANDROID = (
    "Mozilla/5.0 (Linux; Android 14; SM-S918N Build/UP1A.231005.007; wv) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/130.0.6723.106 "
    "Mobile Safari/537.36 Instagram 365.0.0.35.75 Android (34/14; 420dpi; 1080x2400; "
    "samsung; SM-S918N; dm3q; qcom; ko_KR; 635903536)"
)
UA_NAVER_ANDROID = (
    "Mozilla/5.0 (Linux; Android 14; SM-S918N Build/UP1A.231005.007; wv) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/130.0.6723.106 "
    "Mobile Safari/537.36 NAVER(in-app; 12.1.0; naver_search)"
)
UA_FACEBOOK_ANDROID = (
    "Mozilla/5.0 (Linux; Android 14; SM-S918N Build/UP1A.231005.007; wv) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/130.0.6723.106 "
    "Mobile Safari/537.36 [FBAN/FB4A;FBAV/480.0.0.44.83;]"
)
UA_LINE_IOS = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Mobile/15E148 Safari/604.1 Line/14.19.0"
)
UA_DAUM_ANDROID = (
    "Mozilla/5.0 (Linux; Android 14; SM-S918N Build/UP1A.231005.007; wv) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/130.0.6723.106 "
    "Mobile Safari/537.36 DaumApps/9.2.0"
)
UA_CHROME_ANDROID = (
    "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/130.0.0.0 Mobile Safari/537.36"
)
UA_SAMSUNG_INTERNET = (
    "Mozilla/5.0 (Linux; Android 14; SM-S918N) AppleWebKit/537.36 (KHTML, like Gecko) "
    "SamsungBrowser/27.0 Chrome/125.0.0.0 Mobile Safari/537.36"
)
UA_SAFARI_IOS = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1"
)
UA_CHROME_IOS = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) CriOS/130.0.6723.90 Mobile/15E148 Safari/604.1"
)

HOME_HREF = "https://apt-radar-5gh.pages.dev/?mode=LIVE&reg=SEOUL&q=%EC%84%9C%EC%9A%B8"

PWA_SHIM_JS = r'''
var __cfg = __cfgJson;
var __out = {};
var __ls = {};
var __ss = {};
function __El(id) {
  this.id = id; this.style = {}; this.value = ""; this.innerText = ""; this.innerHTML = "";
  this.attrs = {}; this.classes = {};
  var self = this;
  this.classList = {
    add: function () { for (var i = 0; i < arguments.length; i++) self.classes[arguments[i]] = true; },
    remove: function () { for (var i = 0; i < arguments.length; i++) self.classes[arguments[i]] = false; },
    contains: function (c) { return !!self.classes[c]; },
    toggle: function (c, on) { self.classes[c] = !!on; }
  };
}
__El.prototype.setAttribute = function (k, v) { this.attrs[k] = String(v); };
__El.prototype.getAttribute = function (k) { return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; };
var __els = {};
var document = {
  body: new __El("body"),
  getElementById: function (id) { if (!__els[id]) __els[id] = new __El(id); return __els[id]; },
  querySelectorAll: function () { return []; },
  addEventListener: function () {},
  createElement: function (tag) { return new __El(tag); }
};
if (__cfg.savedCondition) __ls["jikno_saved_condition"] = "{}";
if (__cfg.dismissed) __ls["apt_pwa_install_dismissed_v1"] = "1";
if (__cfg.ssKakaoAuto) __ss["apt_pwa_kakao_auto_ext_v1"] = "1";
var localStorage = {
  getItem: function (k) { return Object.prototype.hasOwnProperty.call(__ls, k) ? __ls[k] : null; },
  setItem: function (k, v) { __ls[k] = String(v); }
};
var sessionStorage = {
  getItem: function (k) { return Object.prototype.hasOwnProperty.call(__ss, k) ? __ss[k] : null; },
  setItem: function (k, v) { __ss[k] = String(v); }
};
var navigator = { userAgent: __cfg.ua, maxTouchPoints: __cfg.touch || 0 };
var window = {
  matchMedia: function () { return { matches: !!__cfg.standalone }; },
  navigator: navigator,
  addEventListener: function () {}
};
var location = {
  href: __cfg.href, search: __cfg.search, host: __cfg.host,
  pathname: __cfg.pathname, hash: ""
};
function copyTextToClipboard(t) { __out.copied = t; return Promise.resolve(true); }
function copyTextFallback(t) { __out.copied = t; return true; }
function showAppToast(m) { __out.toast = m; }
function __snap() {
  var el = __els["pwaInstallBanner"];
  __out.bannerShown = !!(el && el.classes.show);
  __out.bannerInApp = !!(el && el.classes["is-inapp"]);
  __out.title = __els["pwaInAppTitle"] ? __els["pwaInAppTitle"].innerText : null;
  __out.sub = __els["pwaInAppSub"] ? __els["pwaInAppSub"].innerText : null;
  __out.openBtnText = __els["pwaInAppOpenBtn"] ? __els["pwaInAppOpenBtn"].innerText : null;
  __out.openBtnDisplay = __els["pwaInAppOpenBtn"] ? __els["pwaInAppOpenBtn"].style.display : null;
  __out.defDisplay = __els["pwaBannerDefault"] ? __els["pwaBannerDefault"].style.display : null;
  __out.inAppDisplay = __els["pwaInAppBox"] ? __els["pwaInAppBox"].style.display : null;
  __out.bannerTxt = __els["pwaBannerTxt"] ? __els["pwaBannerTxt"].innerText : null;
  __out.bannerBtn = __els["pwaBannerBtn"] ? __els["pwaBannerBtn"].innerText : null;
  __out.href = location.href;
  __out.ssKakao = __ss["apt_pwa_kakao_auto_ext_v1"] || null;
  __out.notice = __els["pwaGuideNotice"] ? __els["pwaGuideNotice"].innerText : null;
  __out.guideTitle = __els["pwaGuideTitle"] ? __els["pwaGuideTitle"].innerText : null;
  __out.steps = __els["pwaGuideSteps"] ? __els["pwaGuideSteps"].innerHTML : null;
  __out.actions = __els["pwaGuideActions"] ? __els["pwaGuideActions"].innerHTML : null;
}
'''


def pwa_extract():
    s = bs.APP_JS_CODE.index(PWA_BLOCK_START)
    e = bs.APP_JS_CODE.index(PWA_BLOCK_END, s)
    return bs.APP_JS_CODE[s:e]


def run_pwa(ua, href=HOME_HREF, body=None, **cfg_extra):
    """실제 APP_JS_CODE 의 PWA 블록을 quickjs 가짜 브라우저 환경에서 실행한다."""
    if quickjs is None:
        raise unittest.SkipTest("quickjs 패키지가 없어 PWA 스크립트 실행 테스트를 건너뜁니다")
    parts = urlsplit(href)
    cfg = {
        "ua": ua,
        "href": href,
        "search": ("?" + parts.query) if parts.query else "",
        "host": parts.netloc,
        "pathname": parts.path or "/",
    }
    cfg.update(cfg_extra)
    ctx = quickjs.Context()
    ctx.eval("var __cfgJson = " + json.dumps(cfg, ensure_ascii=False) + ";")
    ctx.eval(PWA_SHIM_JS)
    ctx.eval(pwa_extract())
    if body:
        ctx.eval(body)
    ctx.eval("__snap();")
    return json.loads(ctx.eval("JSON.stringify(__out)"))


class InAppDetectTest(unittest.TestCase):
    def test_inapp_ua_detection_and_app_names(self):
        cases = [
            (UA_KAKAO_ANDROID, "kakaotalk", "카카오톡"),
            (UA_KAKAO_IOS, "kakaotalk", "카카오톡"),
            (UA_THREADS_ANDROID, "threads", "스레드"),
            (UA_THREADS_IOS, "threads", "스레드"),
            (UA_INSTAGRAM_ANDROID, "instagram", "인스타그램"),
            (UA_NAVER_ANDROID, "naver", "네이버"),
            (UA_FACEBOOK_ANDROID, "facebook", "페이스북"),
            (UA_LINE_IOS, "line", "라인"),
            (UA_DAUM_ANDROID, "daum", "다음"),
        ]
        for ua, key, name in cases:
            body = (
                "var d = detectInAppBrowser();"
                "__out.key = d && d.key; __out.name = d && d.name;"
                "__out.isInApp = isInAppBrowser();"
            )
            res = run_pwa(ua, body=body)
            self.assertEqual(res["key"], key, ua)
            self.assertEqual(res["name"], name, ua)
            self.assertTrue(res["isInApp"], ua)

    def test_normal_browsers_are_not_inapp(self):
        for ua in [UA_CHROME_ANDROID, UA_SAMSUNG_INTERNET, UA_SAFARI_IOS, UA_CHROME_IOS]:
            res = run_pwa(ua, body="__out.detected = detectInAppBrowser(); __out.isInApp = isInAppBrowser();")
            self.assertIsNone(res["detected"], ua)
            self.assertFalse(res["isInApp"], ua)

    def test_display_names_match_source_list(self):
        for needle in [
            "function detectInAppBrowser(ua)",
            "function isInAppBrowser()",
            "PWA_KAKAO_AUTO_KEY",
            "KAKAOTALK", "Barcelona", "Threads", "Instagram", "NAVER\\(", "FBAN", "FBAV", "Line\\/", "DaumApps",
            "카카오톡", "스레드", "인스타그램", "네이버",
        ]:
            self.assertIn(needle, bs.APP_JS_CODE)


class KakaoAutoRedirectTest(unittest.TestCase):
    def test_kakaotalk_auto_open_external_once(self):
        # 최초 진입: kakaotalk://web/openExternal?url=<encodeURIComponent(location.href)> 로 1회 전환
        body = r'''
        __out.firstHref = location.href;
        __out.firstSs = sessionStorage.getItem("apt_pwa_kakao_auto_ext_v1");
        location.href = __cfg.href;
        var again = maybeAutoOpenKakaoExternal();
        __out.againReturned = again;
        __out.secondHref = location.href;
        '''
        res = run_pwa(UA_KAKAO_ANDROID, body=body)
        expected = "kakaotalk://web/openExternal?url=" + quote(HOME_HREF, safe="-_.!~*'()")
        self.assertEqual(res["firstHref"], expected)
        self.assertEqual(res["firstSs"], "1")
        self.assertFalse(res["againReturned"])
        self.assertEqual(res["secondHref"], HOME_HREF)  # 두 번째 호출은 전환하지 않음
        # 자동 전환을 시도해도 배너는 그대로 표시되어 차단·미전환 시 폴백 안내가 된다
        self.assertTrue(res["bannerShown"])
        self.assertTrue(res["bannerInApp"])
        self.assertTrue(res["title"].startswith("지금 카카오톡 안에서 열려 있어요"))
        self.assertEqual(res["openBtnText"], "외부 브라우저로 열기")

    def test_kakaotalk_ios_also_auto_once(self):
        res = run_pwa(UA_KAKAO_IOS)
        expected = "kakaotalk://web/openExternal?url=" + quote(HOME_HREF, safe="-_.!~*'()")
        self.assertEqual(res["href"], expected)
        self.assertEqual(res["ssKakao"], "1")

    def test_kakaotalk_already_tried_in_session_does_not_redirect(self):
        res = run_pwa(UA_KAKAO_ANDROID, ssKakaoAuto=True)
        self.assertEqual(res["href"], HOME_HREF)
        self.assertTrue(res["bannerShown"])
        self.assertTrue(res["bannerInApp"])

    def test_kakaotalk_no_ext_flag_skips_auto_redirect(self):
        href = "https://apt-radar-5gh.pages.dev/?no_ext=1&mode=LIVE&reg=SEOUL"
        res = run_pwa(UA_KAKAO_ANDROID, href=href)
        self.assertEqual(res["href"], href)
        self.assertIsNone(res["ssKakao"])
        self.assertTrue(res["bannerShown"])
        self.assertTrue(res["bannerInApp"])
        self.assertEqual(res["openBtnText"], "외부 브라우저로 열기")

    def test_other_inapp_never_auto_redirects(self):
        for ua, name in [
            (UA_THREADS_ANDROID, "스레드"),
            (UA_THREADS_IOS, "스레드"),
            (UA_INSTAGRAM_ANDROID, "인스타그램"),
            (UA_NAVER_ANDROID, "네이버"),
            (UA_FACEBOOK_ANDROID, "페이스북"),
            (UA_LINE_IOS, "라인"),
            (UA_DAUM_ANDROID, "다음"),
        ]:
            body = "__out.autoReturn = maybeAutoOpenKakaoExternal();"
            res = run_pwa(ua, body=body)
            self.assertFalse(res["autoReturn"], ua)
            self.assertEqual(res["href"], HOME_HREF, ua)
            self.assertIsNone(res["ssKakao"], ua)
            self.assertIn(name, res["title"], ua)

    def test_normal_browser_auto_is_noop(self):
        res = run_pwa(UA_CHROME_ANDROID, body="__out.autoReturn = maybeAutoOpenKakaoExternal();")
        self.assertFalse(res["autoReturn"])
        self.assertEqual(res["href"], HOME_HREF)


class InAppBannerAndButtonTest(unittest.TestCase):
    def test_threads_android_banner_has_chrome_button_and_copy(self):
        res = run_pwa(UA_THREADS_ANDROID)
        self.assertTrue(res["bannerShown"])
        self.assertTrue(res["bannerInApp"])
        self.assertEqual(res["title"], "지금 스레드 안에서 열려 있어요")
        self.assertIn("외부 브라우저(크롬·삼성 인터넷·사파리)로 열어야 앱으로 설치돼요.", res["sub"])
        self.assertEqual(res["openBtnText"], "크롬으로 열기")
        self.assertNotEqual(res["openBtnDisplay"], "none")
        self.assertEqual(res["defDisplay"], "none")
        self.assertEqual(res["inAppDisplay"], "flex")

    def test_android_other_inapp_open_button_builds_intent_url(self):
        body = "openInAppExternal();"
        res = run_pwa(UA_THREADS_ANDROID, body=body)
        self.assertEqual(
            res["href"],
            "intent://apt-radar-5gh.pages.dev/?mode=LIVE&reg=SEOUL&q=%EC%84%9C%EC%9A%B8"
            "#Intent;scheme=https;package=com.android.chrome;end",
        )
        # 쿼리스트링(조건 링크)도 유지한 채 크롬 intent 로 전달
        href = "https://apt-radar-5gh.pages.dev/?mode=LIVE&reg=SEOUL&cash=30000"
        res2 = run_pwa(UA_INSTAGRAM_ANDROID, href=href, body="openInAppExternal();")
        self.assertEqual(
            res2["href"],
            "intent://apt-radar-5gh.pages.dev/?mode=LIVE&reg=SEOUL&cash=30000"
            "#Intent;scheme=https;package=com.android.chrome;end",
        )
        res3 = run_pwa(UA_NAVER_ANDROID, href=href, body="openInAppExternal();")
        self.assertTrue(res3["href"].startswith("intent://apt-radar-5gh.pages.dev/?mode=LIVE&reg=SEOUL&cash=30000#Intent;"))

    def test_kakao_open_button_uses_open_external(self):
        href = "https://apt-radar-5gh.pages.dev/?no_ext=1&mode=LIVE"
        res = run_pwa(UA_KAKAO_ANDROID, href=href, body="openInAppExternal();")
        self.assertEqual(res["href"], "kakaotalk://web/openExternal?url=" + quote(href, safe="-_.!~*'()"))

    def test_ios_other_inapp_only_copy_and_safari_steps(self):
        res = run_pwa(UA_THREADS_IOS)
        self.assertTrue(res["bannerShown"])
        self.assertTrue(res["bannerInApp"])
        self.assertEqual(res["title"], "지금 스레드 안에서 열려 있어요")
        self.assertEqual(res["openBtnDisplay"], "none")  # iOS 기타 인앱: Safari 자동/버튼 전환 없음
        self.assertIn("우측 하단/상단 메뉴(···) → Safari로 열기 → 공유 → 홈 화면에 추가", res["sub"])
        body = "openInAppExternal();"
        res2 = run_pwa(UA_THREADS_IOS, body=body)
        self.assertEqual(res2["href"], HOME_HREF)

    def test_kakao_ios_banner_shows_open_and_safari_fallback(self):
        res = run_pwa(UA_KAKAO_IOS)
        self.assertEqual(res["openBtnText"], "외부 브라우저로 열기")
        self.assertIn("우측 메뉴(···) → Safari로 열기", res["sub"])

    def test_copy_link_copies_current_url(self):
        body = "copyInAppLink(document.getElementById('pwaInAppCopyBtn'));"
        res = run_pwa(UA_THREADS_ANDROID, body=body)
        self.assertEqual(res["copied"], HOME_HREF)

    def test_dismissed_banner_stays_hidden(self):
        for ua in [UA_KAKAO_ANDROID, UA_THREADS_ANDROID, UA_KAKAO_IOS, UA_THREADS_IOS]:
            res = run_pwa(ua, dismissed=True)
            self.assertFalse(res["bannerShown"], ua)

    def test_standalone_app_never_shows_inapp_banner(self):
        res = run_pwa(UA_THREADS_ANDROID, standalone=True, body="__out.autoReturn = maybeAutoOpenKakaoExternal();")
        self.assertFalse(res["bannerShown"])
        self.assertEqual(res["href"], HOME_HREF)

    def test_normal_browser_banner_needs_saved_condition(self):
        # 기존 규칙 유지: 일반 브라우저 배너는 조건 저장 후에만 노출
        res = run_pwa(UA_CHROME_ANDROID)
        self.assertFalse(res["bannerShown"])
        self.assertFalse(res["bannerInApp"])
        res2 = run_pwa(UA_CHROME_ANDROID, savedCondition=True)
        self.assertTrue(res2["bannerShown"])
        self.assertFalse(res2["bannerInApp"])
        self.assertEqual(res2["bannerTxt"], "홈 화면에 앱처럼 설치")
        self.assertEqual(res2["bannerBtn"], "방법 보기")

    def test_dismiss_stores_localstorage(self):
        body = "dismissPwaBanner(); __out.dismissed = localStorage.getItem('apt_pwa_install_dismissed_v1');"
        res = run_pwa(UA_THREADS_ANDROID, body=body)
        self.assertEqual(res["dismissed"], "1")
        self.assertFalse(res["bannerShown"])


class InAppGuideModalTest(unittest.TestCase):
    def test_guide_mode_by_ua(self):
        cases = [
            (UA_CHROME_ANDROID, "android"),
            (UA_SAFARI_IOS, "ios-safari"),
            (UA_THREADS_ANDROID, "android-inapp"),
            (UA_KAKAO_ANDROID, "android-inapp"),
            (UA_THREADS_IOS, "ios-inapp"),
            (UA_KAKAO_IOS, "ios-inapp"),
        ]
        for ua, mode in cases:
            res = run_pwa(ua, body="__out.mode = pwaGuideMode();")
            self.assertEqual(res["mode"], mode, ua)

    def test_android_inapp_guide_actions_and_notice(self):
        body = "renderPwaGuide('android-inapp');"
        res = run_pwa(UA_THREADS_ANDROID, body=body)
        self.assertIn("지금 스레드 안에서 열려 있어요", res["notice"])
        self.assertIn("외부 브라우저(크롬·삼성 인터넷)로 열어야 앱으로 설치돼요.", res["notice"])
        self.assertEqual(res["guideTitle"], "먼저 크롬으로 열어주세요")
        self.assertIn("크롬으로 열기 버튼 탭", res["steps"])
        self.assertIn("pwaGuideOpenBtn", res["actions"])
        self.assertIn("크롬으로 열기", res["actions"])
        self.assertIn("pwaGuideCopyBtn", res["actions"])
        self.assertIn("링크 복사", res["actions"])

    def test_kakao_android_inapp_guide(self):
        res = run_pwa(UA_KAKAO_ANDROID, href="https://apt-radar-5gh.pages.dev/?no_ext=1", body="renderPwaGuide('android-inapp');")
        self.assertEqual(res["guideTitle"], "먼저 외부 브라우저로 열어주세요")
        self.assertIn("외부 브라우저로 열기 버튼 탭", res["steps"])
        self.assertIn("외부 브라우저로 열기", res["actions"])
        self.assertIn("pwaGuideCopyBtn", res["actions"])

    def test_ios_inapp_guide_copy_only(self):
        res = run_pwa(UA_THREADS_IOS, body="renderPwaGuide('ios-inapp');")
        self.assertIn("지금 스레드 안에서 열려 있어요", res["notice"])
        self.assertIn("우측 하단/상단 메뉴(···) → Safari로 열기 → 공유 → 홈 화면에 추가", res["notice"])
        self.assertIn("Safari로 열기 선택", res["steps"])
        self.assertIn("pwaGuideCopyBtn", res["actions"])
        self.assertNotIn("pwaGuideOpenBtn", res["actions"])

    def test_kakao_ios_inapp_guide_has_open_button(self):
        res = run_pwa(UA_KAKAO_IOS, href="https://apt-radar-5gh.pages.dev/?no_ext=1", body="renderPwaGuide('ios-inapp');")
        self.assertIn("pwaGuideOpenBtn", res["actions"])
        self.assertIn("외부 브라우저로 열기", res["actions"])
        self.assertIn("우측 하단/상단 메뉴(···) → Safari로 열기 → 공유 → 홈 화면에 추가", res["notice"])

    def test_normal_android_guide_includes_samsung_internet_tip(self):
        res = run_pwa(UA_SAMSUNG_INTERNET, body="renderPwaGuide('android');")
        self.assertIn("Chrome 또는 삼성 인터넷에서 열기", res["steps"])
        self.assertIn("현재 페이지 추가", res["steps"])
        self.assertIn("홈 화면 / 앱 설치", res["steps"])
        self.assertEqual(res["actions"], "")  # 일반 브라우저에는 인앱 액션 버튼 없음
        self.assertIn("크롬·삼성 인터넷·사파리", res["steps"])

    def test_safari_ios_guide_unchanged(self):
        res = run_pwa(UA_SAFARI_IOS, body="renderPwaGuide('ios-safari');")
        self.assertIn("화면 하단 공유(□↑) 탭", res["steps"])
        self.assertIn("우측 상단 추가 탭", res["steps"])
        self.assertEqual(res["actions"], "")


class InAppStaticMarkupTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.index = f.read()
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            cls.app = f.read()
        with open(os.path.join(DIST, "sw.js"), encoding="utf-8") as f:
            cls.sw = f.read()
        with open(os.path.join(REPO_ROOT, "build_site.py"), encoding="utf-8-sig") as f:
            cls.source = f.read()

    def test_dist_app_matches_source_and_is_valid_js(self):
        self.assertEqual(self.app, bs.APP_JS_CODE)
        if esprima is not None:
            esprima.parseScript(self.app)

    def test_inapp_banner_markup_in_built_html_and_source(self):
        for html in (self.index, self.source):
            for needle in [
                'id="pwaBannerDefault"',
                'id="pwaInAppBox"',
                'id="pwaInAppTitle"',
                'id="pwaInAppSub"',
                'id="pwaInAppOpenBtn"',
                'id="pwaInAppCopyBtn"',
                'onclick="openInAppExternal()"',
                'onclick="copyInAppLink(this)"',
                'id="pwaInAppClose"',
                "지금 인앱 브라우저에서 열려 있어요",
                "외부 브라우저(크롬·삼성 인터넷·사파리)로 열어야 앱으로 설치돼요.",
            ]:
                self.assertIn(needle, html)

    def test_guide_actions_markup_and_css(self):
        for html in (self.index, self.source):
            for needle in [
                'id="pwaGuideActions"',
                'class="pwa-guide-actions"',
                "크롬 · 삼성 인터넷 · 사파리 모두 지원해요",
            ]:
                self.assertIn(needle, html)
        for needle in [".pwa-guide-actions", ".pwa-guide-action", ".pwa-inapp-in", ".pwa-install-banner.is-inapp"]:
            self.assertIn(needle, self.index)

    def test_cache_busting_version_changes_with_app_js(self):
        import re
        m = re.search(r'<script src="app\.js\?v=([0-9a-f]{10})"></script>', self.index)
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), bs.asset_version(bs.APP_JS_CODE))
        self.assertEqual(self.sw, bs.PWA_SW_JS)

    def test_inapp_js_source_markers(self):
        for needle in [
            "function maybeAutoOpenKakaoExternal()",
            "kakaotalk://web/openExternal?url=",
            "encodeURIComponent(href)",
            "function buildAndroidChromeIntentUrl(href)",
            '"intent://" + rest + "#Intent;scheme=https;package=com.android.chrome;end"',
            "sessionStorage.getItem(PWA_KAKAO_AUTO_KEY) === \"1\"",
            "sessionStorage.setItem(PWA_KAKAO_AUTO_KEY, \"1\")",
            "pwaSearchHasNoExt()",
            "[?&]no_ext(=1)?(&|$)",
            "function openInAppExternal()",
            "function copyInAppLink(btn)",
            "function showInAppBanner()",
            "function pwaGuideMode()",
            '"android-inapp"',
            "우측 하단/상단 메뉴(···) → Safari로 열기 → 공유 → 홈 화면에 추가",
            "메뉴(≡) → [현재 페이지 추가] → [홈 화면 / 앱 설치]",
        ]:
            self.assertIn(needle, self.app)


if __name__ == "__main__":
    unittest.main()
