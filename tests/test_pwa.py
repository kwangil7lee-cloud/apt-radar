"""PWA(홈 화면에 앱처럼 설치) 검증 테스트.

실행: python3 -m unittest discover -s tests -v  (저장소 루트에서)

- 매니페스트 JSON·아이콘 PNG 크기(190/512/maskable/apple-touch), <head> 메타 태그
- sw.js: /api/* 절대 캐시 금지, HTML Network-First(오프라인 시 캐시 폴백), 정적 아이콘·매니페스트만 캐시
  → quickjs 로 서비스 워커를 가짜 캐시·fetch 환경에서 실제로 실행해 검증한다.
- 설치 배너: standalone 숨김, × 닫기 localStorage 유지, beforeinstallprompt 원클릭, iOS 공유 안내
"""
import json
import os
import re
import struct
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
ICON_SIZES = {
    "icon-192.png": 192,
    "icon-512.png": 512,
    "icon-512-maskable.png": 512,
    "apple-touch-icon.png": 180,
}


def png_size(path):
    """PNG IHDR 에서 (width, height) 를 읽는다(Pillow 불필요)."""
    with open(path, "rb") as f:
        head = f.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
        raise AssertionError("PNG 시그니처가 아닙니다: " + path)
    return struct.unpack(">II", head[16:24])


class PwaManifestTest(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(DIST, bs.PWA_MANIFEST_FILE), encoding="utf-8") as f:
            self.manifest = json.load(f)

    def test_manifest_fields(self):
        m = self.manifest
        self.assertEqual(m["name"], "아파트 레이더 | 내 돈으로 살 수 있는 집")
        self.assertEqual(m["short_name"], "아파트레이더")
        self.assertEqual(m["start_url"], "/")
        self.assertEqual(m["scope"], "/")
        self.assertEqual(m["display"], "standalone")
        self.assertEqual(m["theme_color"], "#070B14")
        self.assertEqual(m["background_color"], "#0B101E")
        self.assertEqual(m["icons"], bs.build_pwa_manifest()["icons"])

    def test_manifest_icons_are_declared_and_exist(self):
        icons = {i["src"]: i for i in self.manifest["icons"]}
        self.assertIn("/icon-192.png", icons)
        self.assertIn("/icon-512.png", icons)
        self.assertIn("/icon-512-maskable.png", icons)
        self.assertEqual(icons["/icon-192.png"]["sizes"], "192x192")
        self.assertEqual(icons["/icon-512.png"]["sizes"], "512x512")
        self.assertEqual(icons["/icon-512-maskable.png"]["sizes"], "512x512")
        self.assertIn("maskable", icons["/icon-512-maskable.png"]["purpose"])
        for src, size in ICON_SIZES.items():
            path = os.path.join(DIST, src.lstrip("/"))
            self.assertTrue(os.path.exists(path), path + " 누락")
            self.assertEqual(png_size(path), (size, size), src)

    def test_icon_sources_exist_in_repo(self):
        # build_site.py 가 매일 dist 를 새로 만들 때 복사하는 원본(pwa/)
        for name, size in ICON_SIZES.items():
            src = os.path.join(REPO_ROOT, bs.PWA_SOURCE_DIR, name)
            self.assertTrue(os.path.exists(src), src + " 누락")
            self.assertEqual(png_size(src), (size, size), src)
        with open(os.path.join(REPO_ROOT, "scripts", "generate_pwa_icons.py"), encoding="utf-8") as f:
            gen = f.read()
        self.assertIn("icon-512-maskable.png", gen)
        self.assertIn("apple-touch-icon.png", gen)


class PwaHeadTagsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.index = f.read()
        with open(os.path.join(DIST, "apt", "32148.html"), encoding="utf-8") as f:
            cls.detail = f.read()
        with open(os.path.join(REPO_ROOT, "build_site.py"), encoding="utf-8") as f:
            cls.source = f.read()

    def _check_head(self, html):
        for needle in [
            '<link rel="manifest" href="/manifest.webmanifest">',
            '<meta name="theme-color" content="#070B14">',
            '<link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png">',
            '<meta name="apple-mobile-web-app-capable" content="yes">',
            '<meta name="apple-mobile-web-app-title" content="아파트레이더">',
            '<link rel="icon" type="image/png" sizes="192x192" href="/icon-192.png">',
        ]:
            self.assertIn(needle, html)

    def test_index_head(self):
        self._check_head(self.index)

    def test_detail_page_head_and_sw_register(self):
        self._check_head(self.detail)
        self.assertIn('navigator.serviceWorker.register("/sw.js")', self.detail)

    def test_head_tags_live_in_build_source(self):
        # build_site.py 에 있어야 매일 자동 갱신에도 유지된다
        self.assertIn("def _pwa_head_tags()", self.source)
        for needle in [
            "manifest.webmanifest",
            "apple-mobile-web-app-title",
            "아파트레이더",
            "apple-touch-icon.png",
        ]:
            self.assertIn(needle, self.source)

    def test_install_banner_markup_in_built_html_and_source(self):
        for html in (self.index, self.source):
            for needle in [
                'id="pwaInstallBanner"',
                'id="pwaBannerTxt"',
                'id="pwaBannerBtn"',
                'onclick="activatePwaBanner()"',
                'onclick="dismissPwaBanner()"',
                "홈 화면에 앱처럼 설치",
            ]:
                self.assertIn(needle, html)
        self.assertIn('class="top-search-btn install-entry"', self.index)
        # 배너는 문서 흐름 안(브랜드 바 바로 아래)에 있어야 헤더·탭바와 겹치지 않는다
        self.assertLess(self.index.index('class="brand-bar"'), self.index.index('id="pwaInstallBanner"'))
        self.assertLess(self.index.index('id="pwaInstallBanner"'), self.index.index('class="dark-hero"'))
        self.assertIn("body.is-standalone .install-entry, body.is-standalone #pwaInstallBanner", self.index)
        self.assertIn("@media (display-mode: standalone)", self.index)

    def test_install_guide_modal_markup_in_built_html_and_source(self):
        # iOS Safari · 인앱 브라우저 · Android 공통 설치 가이드 모달
        for html in (self.index, self.source):
            for needle in [
                'id="installModal"',
                'class="pwa-guide-backdrop"',
                'class="pwa-guide-card"',
                'role="dialog"',
                'id="pwaGuideTitle"',
                'id="pwaGuideNotice"',
                'id="pwaGuideSteps"',
                'id="pwaGuideConfirm"',
                'src="/icon-192.png"',
                "아파트 레이더",
                "홈 화면에 앱처럼 추가하기",
                'onclick="closeInstallGuide()"',
            ]:
                self.assertIn(needle, html)
        self.assertIn("body.is-standalone #installModal", self.index)
        self.assertIn(".pwa-guide-backdrop.open", self.index)
        self.assertIn("body.pwa-guide-open", self.index)

    def test_dist_file_count_under_cloudflare_limit(self):
        count = sum(len(files) for _, _, files in os.walk(DIST))
        self.assertLessEqual(count, bs.CF_PAGES_FILE_LIMIT)
        # 2만 파일 한도에서 천 개 이상 여유
        self.assertLessEqual(count, bs.CF_PAGES_FILE_LIMIT - 1000)


class PwaAppJsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = bs.APP_JS_CODE
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            cls.dist_app = f.read()

    def test_app_js_matches_dist_and_is_valid(self):
        self.assertEqual(self.dist_app, self.app)
        if esprima is not None:
            esprima.parseScript(self.dist_app)

    def test_banner_and_sw_logic(self):
        app = self.app
        for needle in [
            'navigator.serviceWorker.register("/sw.js")',
            'var PWA_BANNER_DISMISS_KEY = "apt_pwa_install_dismissed_v1";',
            'matchMedia("(display-mode: standalone)")',
            "function isStandaloneApp()",
            "function isIosSafariBrowser()",
            "function showPwaBanner(kind)",
            "function dismissPwaBanner()",
            "function activatePwaBanner()",
            'window.addEventListener("beforeinstallprompt"',
            'showPwaBanner("prompt")',
            'showPwaBanner("ios")',
            'document.body.classList.add("is-standalone")',
            "공유(□↑) → 홈 화면에 추가",
            'window.addEventListener("appinstalled"',
        ]:
            self.assertIn(needle, app)
        # standalone/닫힘 상태이거나 아직 조건을 저장하지 않았으면 배너를 띄우지 않는다 (c01dc0240 설치 배너 지연)
        self.assertIn("if (isStandaloneApp() || pwaBannerIsDismissed() || !hasSavedCondition()) { hidePwaBanner(); return; }", app)
        # iOS Safari 판별: 앱 내 브라우저(카톡·인스타·스레드 등) 제외
        self.assertIn("CriOS|FxiOS|EdgiOS|OPiOS|KAKAOTALK|Instagram|FBAN|FBAV|NAVER|Threads|Barcelona", app)
        # 원클릭 설치: deferredPrompt.prompt() 호출
        self.assertIn("deferredPrompt.prompt();", app)

    def test_install_guide_modal_script(self):
        app = self.app
        for needle in [
            "function isIosDevice()",
            "function isInAppBrowser()",
            "function pwaGuideMode()",
            "function renderPwaGuide(mode)",
            "function openGuideModal()",
            "function openInstallGuide()",
            "function closeInstallGuide()",
            "function triggerInstallPrompt()",
            'btn.innerText = "방법 보기"',
            # iOS Safari 3단계
            '"ios-safari"',
            "화면 하단 공유(□↑) 탭",
            "홈 화면에 추가 선택",
            "우측 상단 추가 탭",
            # iOS 인앱 브라우저 3단계
            '"ios-inapp"',
            "먼저 Safari로 열어주세요",
            "Safari로 열기 선택",
            "공유(□↑) → 홈 화면에 추가",
            # Android(beforeinstallprompt 없음) 3단계
            '"android"',
            "Chrome 또는 삼성 인터넷에서 열기",
            "우측 상단 메뉴(⋮) 탭",
            "홈 화면에 추가 선택",
            # 닫기: × / 배경 / 확인 / Esc 모두 closeInstallGuide
            "document.body.classList.remove(\"pwa-guide-open\")",
            'e.key === "Escape"',
            # standalone 자동 숨김
            "function openGuideModal() {\n  if (isStandaloneApp()) return;",
        ]:
            self.assertIn(needle, app)
        # beforeinstallprompt 가 있으면 원클릭 설치 팝업으로 바로 진입
        self.assertIn("if (deferredPrompt) { triggerInstallPrompt(); return; }", app)
        # 상단 버튼과 배너 버튼 모두 openInstallGuide() 로 연결
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            index = f.read()
        self.assertIn('id="pwaInstallBanner"', index)
        self.assertIn('id="topInstallBtn"', index)
        self.assertIn('onclick="openInstallGuide()"', index)


SW_SHIM_JS = r'''
var __handlers = {};
var __state = {
  fetchCalls: [],
  putCalls: [],
  deleteCalls: [],
  matchCalls: [],
  skipWaiting: false,
  claim: false,
  fetchFail: false,
  fetchStatus: 200
};
function URL(u) {
  var m = String(u).match(/^([a-zA-Z][a-zA-Z0-9+.-]*):\/\/([^\/?#]+)([^?#]*)/);
  this.protocol = m ? m[1] + ":" : "";
  this.origin = m ? m[1] + "://" + m[2] : "";
  this.pathname = m && m[3] ? m[3] : "/";
}
function __key(k) {
  if (typeof k === "string") return new URL("https://apt-radar-5gh.pages.dev" + k).pathname;
  return new URL(k.url).pathname;
}
function __makeResponse(url, id) {
  return {
    ok: true, status: 200, type: "basic", url: url, _id: id || null,
    clone: function () { return { ok: true, status: 200, type: "basic", url: url, _id: (id || "") + ":clone" }; }
  };
}
var __caches = {};
var caches = {
  open: function (name) {
    if (!__caches[name]) __caches[name] = {};
    var store = __caches[name];
    return Promise.resolve({
      put: function (k, res) { __state.putCalls.push({ cache: name, key: __key(k), resId: res && res._id || null }); store[__key(k)] = res; return Promise.resolve(); },
      keys: function () { return Promise.resolve(Object.keys(store).map(function (p) { return { url: "https://apt-radar-5gh.pages.dev" + p }; })); }
    });
  },
  keys: function () { return Promise.resolve(Object.keys(__caches)); },
  delete: function (name) { __state.deleteCalls.push(name); delete __caches[name]; return Promise.resolve(true); },
  match: function (k) {
    var key = __key(k);
    __state.matchCalls.push(key);
    var names = Object.keys(__caches);
    for (var i = 0; i < names.length; i++) {
      if (Object.prototype.hasOwnProperty.call(__caches[names[i]], key)) return Promise.resolve(__caches[names[i]][key]);
    }
    return Promise.resolve(undefined);
  }
};
function fetch(req, opts) {
  var url = typeof req === "string" ? req : req.url;
  __state.fetchCalls.push(url);
  if (__state.fetchFail) return Promise.reject(new Error("network down"));
  var resp = { ok: __state.fetchStatus >= 200 && __state.fetchStatus < 300, status: __state.fetchStatus, type: "basic", url: url, _id: "net:" + __key(req) };
  resp.clone = function () { return { ok: resp.ok, status: resp.status, type: "basic", url: url, _id: (resp._id || "") + ":clone" }; };
  return Promise.resolve(resp);
}
var Response = { error: function () { return { ok: false, status: 0, type: "error", _id: "response-error" }; } };
var self = {
  location: { origin: "https://apt-radar-5gh.pages.dev" },
  addEventListener: function (type, fn) { __handlers[type] = fn; },
  skipWaiting: function () { __state.skipWaiting = true; return Promise.resolve(); },
  clients: { claim: function () { __state.claim = true; return Promise.resolve(); } }
};
'''

SW_DRIVER_JS = r'''
var __cfg = __cfgJson;
var __out = {};
if (__cfg.seed) {
  for (var name in __cfg.seed) {
    for (var i = 0; i < __cfg.seed[name].length; i++) {
      var p = __cfg.seed[name][i];
      if (!__caches[name]) __caches[name] = {};
      __caches[name][p] = __makeResponse("https://apt-radar-5gh.pages.dev" + p, "cached:" + p);
    }
  }
}
if (__cfg.oldCaches) { for (var j = 0; j < __cfg.oldCaches.length; j++) __caches[__cfg.oldCaches[j]] = {}; }
var __p = null;
if (__cfg.type === "fetch") {
  __state.fetchFail = !!__cfg.offline;
  var responded = false;
  var ev = {
    request: { url: __cfg.url, method: __cfg.method || "GET", mode: __cfg.mode || "cors" },
    respondWith: function (p) { responded = true; __p = Promise.resolve(p).then(function (res) { __out.response = res ? { ok: res.ok, status: res.status, type: res.type, _id: res._id || null } : null; }, function (e) { __out.error = String(e); }); }
  };
  __handlers["fetch"](ev);
  __out.responded = responded;
} else if (__cfg.type === "install") {
  __handlers["install"]({ waitUntil: function (p) { __p = Promise.resolve(p); } });
} else if (__cfg.type === "activate") {
  __handlers["activate"]({ waitUntil: function (p) { __p = Promise.resolve(p); } });
}
function __collect() {
  __out.fetchCalls = __state.fetchCalls.slice();
  __out.putCalls = __state.putCalls.slice();
  __out.matchCalls = __state.matchCalls.slice();
  __out.deleteCalls = __state.deleteCalls.slice();
  __out.skipWaiting = __state.skipWaiting;
  __out.claim = __state.claim;
  __out.cachesAfter = Object.keys(__caches).map(function (n) { return { name: n, keys: Object.keys(__caches[n]) }; });
  __doneResult = JSON.stringify(__out);
}
if (__p) {
  __p.then(function () { return null; }, function (e) { __out.error = String(e); return null; })
    .then(function () { return null; })
    .then(__collect);
} else {
  __collect();
}
'''


def run_sw(cfg):
    """sw.js 를 quickjs 가짜 환경에서 실행하고 결과 상태를 돌려준다."""
    if quickjs is None:
        raise unittest.SkipTest("quickjs 패키지가 없어 서비스 워커 실행 테스트를 건너뜁니다")
    ctx = quickjs.Context()
    ctx.eval(SW_SHIM_JS)
    ctx.eval(bs.PWA_SW_JS)
    ctx.eval("var __doneResult = null;")
    ctx.eval("var __cfgJson = " + json.dumps(cfg, ensure_ascii=False) + ";")
    ctx.eval(SW_DRIVER_JS)
    for _ in range(2000):
        ctx.execute_pending_job()
        if ctx.eval("__doneResult !== null"):
            break
    res = ctx.eval("__doneResult")
    if not res:
        # 남은 마이크로태스크를 한 번 더 돌린다
        for _ in range(2000):
            ctx.execute_pending_job()
            if ctx.eval("__doneResult !== null"):
                break
        res = ctx.eval("__doneResult")
    if not res or res == "null":
        raise AssertionError("서비스 워커 시나리오가 끝나지 않았습니다: " + json.dumps(cfg, ensure_ascii=False))
    return json.loads(res)


class ServiceWorkerTest(unittest.TestCase):
    ORIGIN = "https://apt-radar-5gh.pages.dev"

    def test_sw_file_matches_source_and_is_valid_js(self):
        with open(os.path.join(DIST, "sw.js"), encoding="utf-8") as f:
            dist_sw = f.read()
        self.assertEqual(dist_sw, bs.PWA_SW_JS)
        if esprima is not None:
            esprima.parseScript(dist_sw)

    def test_install_precaches_static_icons_and_manifest(self):
        out = run_sw({"type": "install"})
        pathed = sorted(out["fetchCalls"])
        self.assertEqual(pathed, sorted([
            "/manifest.webmanifest", "/icon-192.png", "/icon-512.png",
            "/icon-512-maskable.png", "/apple-touch-icon.png",
        ]))
        static = [c for c in out["cachesAfter"] if c["name"] == "apt-radar-static-v1"]
        self.assertEqual(len(static), 1)
        self.assertEqual(sorted(static[0]["keys"]), sorted([
            "/manifest.webmanifest", "/icon-192.png", "/icon-512.png",
            "/icon-512-maskable.png", "/apple-touch-icon.png",
        ]))
        self.assertTrue(out["skipWaiting"])

    def test_activate_cleans_old_caches_and_claims(self):
        out = run_sw({"type": "activate", "oldCaches": ["apt-radar-old-v0"]})
        self.assertIn("apt-radar-old-v0", out["deleteCalls"])
        self.assertTrue(out["claim"])
        names = [c["name"] for c in out["cachesAfter"]]
        self.assertNotIn("apt-radar-old-v0", names)

    def test_api_requests_are_never_intercepted_or_cached(self):
        for method, url in [
            ("GET", self.ORIGIN + "/api/feedback?days=14"),
            ("POST", self.ORIGIN + "/api/feedback"),
            ("GET", self.ORIGIN + "/api/event"),
        ]:
            out = run_sw({"type": "fetch", "method": method, "url": url, "mode": "cors"})
            self.assertFalse(out["responded"], f"{method} {url} 는 respondWith 하면 안 됨")
            self.assertEqual(out["fetchCalls"], [])
            self.assertEqual(out["putCalls"], [])
            self.assertEqual(out["cachesAfter"], [])

    def test_non_get_and_cross_origin_not_intercepted(self):
        out = run_sw({"type": "fetch", "method": "POST", "url": self.ORIGIN + "/", "mode": "navigate"})
        self.assertFalse(out["responded"])
        out = run_sw({"type": "fetch", "method": "GET", "url": "https://www.google-analytics.com/g/collect", "mode": "cors"})
        self.assertFalse(out["responded"])

    def test_static_icon_is_cache_first(self):
        out = run_sw({"type": "fetch", "url": self.ORIGIN + "/icon-192.png",
                      "seed": {"apt-radar-static-v1": ["/icon-192.png"]}})
        self.assertTrue(out["responded"])
        self.assertEqual(out["response"]["_id"], "cached:/icon-192.png")
        self.assertEqual(out["fetchCalls"], [])  # 캐시에 있으면 네트워크 안 탐

    def test_static_icon_cache_miss_fetches_and_stores(self):
        out = run_sw({"type": "fetch", "url": self.ORIGIN + "/manifest.webmanifest"})
        self.assertTrue(out["responded"])
        self.assertEqual(out["response"]["_id"], "net:/manifest.webmanifest")
        self.assertEqual(out["putCalls"][0]["cache"], "apt-radar-static-v1")
        self.assertEqual(out["putCalls"][0]["key"], "/manifest.webmanifest")

    def test_html_is_network_first_and_caches_latest(self):
        out = run_sw({"type": "fetch", "url": self.ORIGIN + "/?mode=LIVE&reg=ALL", "mode": "navigate",
                      "seed": {"apt-radar-html-v1": ["/"]}})
        self.assertTrue(out["responded"])
        # 캐시가 있어도 먼저 네트워크에서 받는다
        self.assertEqual(out["fetchCalls"], [self.ORIGIN + "/?mode=LIVE&reg=ALL"])
        self.assertEqual(out["response"]["_id"], "net:/")
        self.assertEqual(out["putCalls"][0]["cache"], "apt-radar-html-v1")
        self.assertEqual(out["putCalls"][0]["key"], "/")  # 쿼리스트링 제거한 경로로 최신 HTML 저장

    def test_detail_page_is_network_first(self):
        url = self.ORIGIN + "/apt/32148.html"
        out = run_sw({"type": "fetch", "url": url, "mode": "navigate",
                      "seed": {"apt-radar-html-v1": ["/apt/32148.html"]}})
        self.assertEqual(out["fetchCalls"], [url])
        self.assertEqual(out["response"]["_id"], "net:/apt/32148.html")
        self.assertEqual(out["putCalls"][0]["key"], "/apt/32148.html")

    def test_html_offline_falls_back_to_cache(self):
        out = run_sw({"type": "fetch", "url": self.ORIGIN + "/", "mode": "navigate", "offline": True,
                      "seed": {"apt-radar-html-v1": ["/"]}})
        self.assertEqual(out["response"]["_id"], "cached:/")
        self.assertEqual(out["putCalls"], [])  # 실패한 응답은 저장하지 않음

    def test_offline_unvisited_detail_falls_back_to_cached_home(self):
        out = run_sw({"type": "fetch", "url": self.ORIGIN + "/apt/99999.html", "mode": "navigate", "offline": True,
                      "seed": {"apt-radar-html-v1": ["/"]}})
        self.assertEqual(out["response"]["_id"], "cached:/")

    def test_offline_without_any_cache_returns_error_response(self):
        out = run_sw({"type": "fetch", "url": self.ORIGIN + "/", "mode": "navigate", "offline": True})
        self.assertEqual(out["response"]["_id"], "response-error")

    def test_app_and_data_js_are_not_handled_by_sw(self):
        for path in ["/app.js?v=2026-12-20", "/data.js?v=2026-12-20", "/og-cover.png"]:
            out = run_sw({"type": "fetch", "url": self.ORIGIN + path})
            self.assertFalse(out["responded"], path + " 는 서비스 워커가 개입하지 않음")


if __name__ == "__main__":
    unittest.main()
