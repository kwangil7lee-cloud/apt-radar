"""정식 도메인 naejipcut.kr 이전(2027-01-02) — 이사 안내 팝업 + 사이트 오리진 단일 상수 + 전환 체크리스트 검증.

배경: 2027-01-02 호스팅케이알에서 naejipcut.kr 결제 완료. 아직 DNS 연결 전이라 canonical·og:url·sitemap·공유 URL은
apt-radar-5gh.pages.dev 그대로 두고(깨진 링크 금지), build_site.py 의 SITE_ORIGIN 한 줄만 나중에 바꾸면 되게 모았다.
운영 호스트(apt-radar-5gh.pages.dev) 방문자에게만 하루 한 번 "내집컷이 정식 주소로 이사했어요" 모달을 띄운다.

검증:
- 정적: 문구·버튼·링크·숨김 마크업, MIGRATION_ENABLED 스위치, CSS, 기존 URL 회귀 없음(여전히 pages.dev), 단일 상수화, 문서 체크리스트
- 런타임(quickjs): 호스트 판정표(운영/새 주소/로컬/프리뷰/?preview_migration=1), 경로·쿼리·해시 유지 이동 URL,
  하루 닫기(localStorage KST 날짜), 로그인 힌트 표시 규칙, 스위치 OFF
- Playwright 390x844: ?preview_migration=1 미리보기 노출·닫기·재노출 차단·로그인 힌트, 운영 호스트(모의) 자동 노출,
  naejipcut.kr·www 에서는 미노출, 브랜치 프리뷰는 쿼리 있을 때만 노출, pageerror 0, 가로 넘침 0

실행: python3 -m unittest tests.test_domain_migration -v  (저장소 루트에서)
"""
import datetime
import functools
import http.server
import json
import os
import re
import socketserver
import sys
import threading
import unittest
import urllib.request
from urllib.parse import urlparse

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

try:
    from playwright.sync_api import sync_playwright  # type: ignore
except Exception:  # pragma: no cover
    sync_playwright = None

DIST = os.path.join(REPO_ROOT, "dist")
BUILD_SRC = os.path.join(REPO_ROOT, "build_site.py")
DOC = os.path.join(REPO_ROOT, "docs", "domain-migration.md")
KST = datetime.timezone(datetime.timedelta(hours=9))

TITLE = "내집컷이 정식 주소로 이사했어요"
DESC = "이제 naejipcut.kr에서 더 빠르게 만나보세요. 로그인한 계정의 저장 조건과 관심 단지는 새 주소에서 같은 계정으로 로그인하면 그대로 복구됩니다."
PRIMARY = "naejipcut.kr로 이동"
LATER = "오늘 하루 닫기"
HINT = "먼저 로그인해서 조건 저장하기"
DISMISS_KEY = "naejipcut_migration_dismissed"
BLOCK_START = "/* ── 정식 도메인 이사 안내(naejipcut.kr) ──"
BLOCK_END = "/* ── V2A 홈(첫 화면 A안)"


def kst_ms(y, m, d, hh=0, mm=0):
    return int(datetime.datetime(y, m, d, hh, mm, tzinfo=KST).timestamp() * 1000)


def migration_block(js, enabled=None):
    s = js.index(BLOCK_START)
    e = js.index(BLOCK_END, s)
    block = js[s:e]
    if enabled is not None:
        needle = "var MIGRATION_ENABLED = true;"
        repl = "var MIGRATION_ENABLED = false;" if not enabled else needle
        assert needle in block
        block = block.replace(needle, repl, 1)
    return block


MIG_STUBS = r'''
var __ls = {};
var localStorage = {
  getItem: function (k) { return Object.prototype.hasOwnProperty.call(__ls, k) ? __ls[k] : null; },
  setItem: function (k, v) { __ls[k] = String(v); },
  removeItem: function (k) { delete __ls[k]; }
};
function __mkEl(id) {
  return { id: id, hidden: true, attrs: {}, focused: false,
    setAttribute: function (k, v) { this.attrs[k] = String(v); },
    getAttribute: function (k) { return this.attrs[k]; },
    focus: function () { this.focused = true; } };
}
var __els = { migModal: __mkEl("migModal"), migGoBtn: __mkEl("migGoBtn"), migCard: __mkEl("migCard"), migHint: __mkEl("migHint"), migDismissBtn: __mkEl("migDismissBtn") };
var __bodyCls = {};
var __docListeners = [];
var document = {
  getElementById: function (id) { return __els[id] || null; },
  body: { classList: { add: function (c) { __bodyCls[c] = 1; }, remove: function (c) { delete __bodyCls[c]; } } },
  addEventListener: function (ev, fn) { __docListeners.push([ev, fn]); }
};
var location = { hostname: "apt-radar-5gh.pages.dev", pathname: "/", search: "", hash: "" };
var V2A_AUTH = { ready: true, configured: true, loggedIn: false };
var __authOpened = 0;
function v2aAuthOpen() { __authOpened++; }
'''


def mig_ctx(enabled=None):
    """이사 안내 JS 블록 + DOM/localStorage 스텁을 올린 quickjs 컨텍스트."""
    ctx = quickjs.Context()
    ctx.eval(migration_block(bs.APP_JS_CODE, enabled=enabled))
    ctx.eval(MIG_STUBS)
    return ctx


class DomainMigrationStaticTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.index = f.read()
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            cls.app = f.read()
        with open(BUILD_SRC, encoding="utf-8-sig") as f:
            cls.src = f.read()
        with open(os.path.join(DIST, "sitemap.xml"), encoding="utf-8") as f:
            cls.sitemap = f.read()
        with open(os.path.join(DIST, "robots.txt"), encoding="utf-8") as f:
            cls.robots = f.read()
        with open(os.path.join(DIST, "privacy.html"), encoding="utf-8") as f:
            cls.privacy = f.read()
        with open(DOC, encoding="utf-8") as f:
            cls.doc = f.read()
        a = cls.index.index('<div id="migModal"')
        b = cls.index.index("<!-- 공유 링크 복사 토스트 -->", a)
        cls.modal_html = cls.index[a:b]

    def test_app_js_matches_build_and_parses(self):
        self.assertEqual(self.app, bs.APP_JS_CODE)
        if esprima is not None:
            esprima.parseScript(self.app)

    def test_switch_default_and_constants(self):
        # 기본값 True — 머지 전 DNS·HTTPS 확인을 전제로 머지 즉시 켜진다(문서·PR 본문에 명시)
        self.assertIs(bs.MIGRATION_ENABLED, True)
        self.assertEqual(bs.MIGRATION_FROM_HOST, "apt-radar-5gh.pages.dev")
        self.assertEqual(bs.MIGRATION_TO_ORIGIN, "https://naejipcut.kr")
        self.assertEqual(bs.MIGRATION_TO_HOST, "naejipcut.kr")
        self.assertIn("naejipcut.kr", bs.MIGRATION_STAY_HOSTS)
        self.assertIn("www.naejipcut.kr", bs.MIGRATION_STAY_HOSTS)
        self.assertEqual(bs.MIGRATION_PREVIEW_PARAM, "preview_migration")
        self.assertEqual(bs.MIGRATION_DISMISS_KEY, DISMISS_KEY)
        for needle in (
            "var MIGRATION_ENABLED = true;",
            'var MIGRATION_FROM_HOST = "apt-radar-5gh.pages.dev";',
            'var MIGRATION_TO_ORIGIN = "https://naejipcut.kr";',
            'var MIGRATION_TO_HOST = "naejipcut.kr";',
            'var MIGRATION_STAY_HOSTS = {"naejipcut.kr": 1, "www.naejipcut.kr": 1};',
            'var MIGRATION_PREVIEW_PARAM = "preview_migration";',
            'var MIGRATION_DISMISS_KEY = "naejipcut_migration_dismissed";',
            "function v2aMigHostEligible(host, search) {",
            "function v2aMigTargetUrl(pathname, search, hash) {",
            "function v2aMigBoot() {",
        ):
            self.assertIn(needle, self.app)
        # 부트 블록 끝(화면을 다 그린 뒤)에서 호출한다 — v2aHomeBoot() 뒤
        self.assertIn("try { v2aMigBoot(); } catch (eMig) {}", self.app)
        self.assertGreater(self.app.index("try { v2aMigBoot(); } catch (eMig) {}"), self.app.index("v2aHomeBoot();"))
        # 로그인 상태가 늦게 확정돼도 힌트 한 줄이 맞춰진다
        a = self.app.index("function v2aAuthRender() {")
        b = self.app.index("function v2aAuthOpen() {", a)
        self.assertIn("v2aMigSyncHint", self.app[a:b])

    def test_modal_markup_and_copy(self):
        self.assertEqual(self.index.count('id="migModal"'), 1)
        html = self.modal_html
        self.assertIn('<div id="migModal" class="mig-m" hidden role="dialog" aria-modal="true" aria-labelledby="migTitle" aria-describedby="migDesc">', html)
        self.assertIn('<h3 class="mig-m-title" id="migTitle">%s</h3>' % TITLE, html)
        self.assertIn('<p class="mig-m-desc" id="migDesc">%s</p>' % DESC, html)
        # 주 버튼: 새 주소 루트(열릴 때 JS가 현재 경로·쿼리·해시로 href를 채운다)
        self.assertIn('<a class="mig-m-go" id="migGoBtn" href="https://naejipcut.kr/">%s</a>' % PRIMARY, html)
        # 보조 버튼: 오늘 하루 닫기(당일 날짜 저장)
        self.assertIn('<button type="button" class="mig-m-later" id="migDismissBtn" onclick="v2aMigDismissToday()">%s</button>' % LATER, html)
        # 비로그인 힌트 한 줄(로그인 창 열기)
        self.assertIn('<p class="mig-m-hint" id="migHint">로그인 전이라면 <button type="button" class="mig-m-hint-link" onclick="v2aMigLogin()">%s</button></p>' % HINT, html)
        # 주소 교체 시각: 옛 주소 → 새 주소
        self.assertIn('<span class="mig-m-old">apt-radar-5gh.pages.dev</span>', html)
        self.assertIn('<span class="mig-m-new">naejipcut.kr</span>', html)
        # 과한 이모지 없음(이모지 코드포인트 미사용)
        self.assertFalse(any(ord(ch) >= 0x1F000 for ch in html), "모달 문구·마크업에 이모지 금지")

    def test_modal_css(self):
        for needle in (
            "body.mig-open { overflow: hidden; }",
            ".mig-m { position: fixed; inset: 0; z-index: 260; display: flex; align-items: center; justify-content: center; padding: 20px; }",
            ".mig-m[hidden] { display: none !important; }",
            ".mig-m-card { position: relative; width: 100%; max-width: 340px; padding: 24px 22px 16px; border-radius: 22px;",
            ".mig-m-card:focus { outline: none; }",
            ".mig-m-go:focus-visible { outline: 2px solid #0F1B2D; outline-offset: 3px; }",
            ".mig-m-hint[hidden] { display: none; }",
            "@media (prefers-reduced-motion: reduce) { .mig-m-card { animation: none; } }",
        ):
            self.assertIn(needle, self.index)

    def test_canonical_urls_now_point_to_new_domain(self):
        # 2027-01-02 DNS·HTTPS·로그인·GSC 도메인 소유확인까지 끝나 SITE_ORIGIN 을 https://naejipcut.kr 로 전환했다.
        # canonical·og:url·sitemap·robots·공유 URL·카드 푸터가 모두 새 주소를 가리킨다.
        self.assertEqual(bs.SITE_ORIGIN, "https://naejipcut.kr")
        self.assertEqual(bs.SITE_ORIGIN_HOST, "naejipcut.kr")
        self.assertEqual(bs.SITE_BASE_URL, "https://naejipcut.kr")
        self.assertIn('<link rel="canonical" href="https://naejipcut.kr/">', self.index)
        self.assertIn('<meta property="og:url" content="https://naejipcut.kr/">', self.index)
        self.assertIn('<link rel="canonical" href="https://naejipcut.kr/privacy.html">', self.privacy)
        self.assertIn("<loc>https://naejipcut.kr/</loc>", self.sitemap)
        self.assertNotIn("apt-radar-5gh.pages.dev", self.sitemap)
        self.assertIn("Sitemap: https://naejipcut.kr/sitemap.xml", self.robots)
        self.assertNotIn('<link rel="canonical" href="https://apt-radar-5gh.pages.dev', self.index)
        self.assertNotIn('<meta property="og:url" content="https://apt-radar-5gh.pages.dev', self.index)
        # 상세·랜딩·공유 비교 정적 페이지 canonical 도 새 주소다
        for rel in ("apt/32148.html", "list/seoul-3eok.html", "compare/seoul-live-s.html"):
            with open(os.path.join(DIST, rel), encoding="utf-8") as f:
                page = f.read()
            self.assertIn('<link rel="canonical" href="https://naejipcut.kr/', page, rel)
            self.assertNotIn('rel="canonical" href="https://apt-radar-5gh.pages.dev', page, rel)
        # 공유 URL·카드 푸터·기본 base 도 새 주소
        for needle in (
            'var FLEX_SHARE_URL = "https://naejipcut.kr/?utm_source=share&utm_campaign=max_card";',
            'var FLEX_COMPARE_URL_BASE = "https://naejipcut.kr/";',
            'var V2A_VERDICT_SHARE_URL = "https://naejipcut.kr/?utm_source=share&utm_campaign=verdict";',
            'var V2A_RANK_BASE = "https://naejipcut.kr/";',
            'var FLEX_CARD_FOOTER = "내집컷 naejipcut.kr · 매일 08:30 업데이트";',
            'if (!base) base = "https://naejipcut.kr/";',
        ):
            self.assertIn(needle, self.app)
        # app.js 에 옛 호스트는 "어디서 오는 방문자에게 팝업을 띄울지"(MIGRATION_FROM_HOST) 한 곳에만 남는다
        self.assertEqual(self.app.count("apt-radar-5gh.pages.dev"), 1)
        self.assertIn('var MIGRATION_FROM_HOST = "apt-radar-5gh.pages.dev";', self.app)
        # 치환 누락(플레이스홀더 잔존) 없음
        for ph in ("__SITE_ORIGIN__", "__SITE_ORIGIN_HOST__", "__MIGRATION_", "__DOMAIN_MIGRATION_JS__"):
            self.assertNotIn(ph, self.app)

    def test_single_site_origin_constant(self):
        # 사이트 오리진은 build_site.py 의 SITE_ORIGIN 한 곳에서만 나온다(주석 제외 코드 줄에 리터럴 1회)
        self.assertIn('SITE_ORIGIN = "https://naejipcut.kr"', self.src)
        self.assertIn('SITE_ORIGIN_HOST = SITE_ORIGIN.split("://", 1)[-1]', self.src)
        self.assertIn("SITE_BASE_URL = SITE_ORIGIN", self.src)
        # 팝업이 가리키는 새 주소도 같은 상수에서 파생된다
        self.assertIn("MIGRATION_TO_ORIGIN = SITE_ORIGIN", self.src)
        self.assertIn("MIGRATION_TO_HOST = SITE_ORIGIN_HOST", self.src)
        code_lines = [ln for ln in self.src.splitlines() if not ln.strip().startswith("#")]
        code = "\n".join(code_lines)
        self.assertEqual(code.count("https://naejipcut.kr"), 1)
        # 옛 호스트 리터럴도 MIGRATION_FROM_HOST 한 곳뿐
        self.assertIn('MIGRATION_FROM_HOST = "apt-radar-5gh.pages.dev"', self.src)
        self.assertEqual(code.count("apt-radar-5gh.pages.dev"), 1)
        # 템플릿(HTML·privacy)은 빌드 때 상수로 채운다
        self.assertIn('__SITE_ORIGIN__', self.src)
        self.assertIn('__SITE_ORIGIN_HOST__', self.src)
        self.assertEqual(bs.build_privacy_html().count("naejipcut.kr"), 2)

    def test_naver_site_verification_meta_in_head(self):
        # 네이버 서치어드바이저 https://naejipcut.kr 소유확인 메타태그(2027-01-02 수령) — <head> 안에 추가
        token = "b34ae56d2e15fbbc9c80da5f226b9d79a1f1480f"
        self.assertEqual(bs.NAVER_SITE_VERIFICATION, token)
        self.assertIn('NAVER_SITE_VERIFICATION = "%s"' % token, self.src)
        page = self.index
        head = page[page.index("<head>") + len("<head>"):page.index("</head>")]
        self.assertIn('<meta name="naver-site-verification" content="%s" />' % token, head)
        self.assertEqual(page.count('name="naver-site-verification"'), 1)
        # 기존 파일 확인은 지우지 않고 그대로 둔다(빌드가 계속 생성)
        with open(os.path.join(DIST, "naver88d08aa267b4ce5fe3521adc264171ae.html"), encoding="utf-8") as f:
            self.assertEqual(f.read().strip(), "naver-site-verification: naver88d08aa267b4ce5fe3521adc264171ae.html")
        self.assertIn("naver-site-verification: naver88d08aa267b4ce5fe3521adc264171ae.html", self.src)

    def test_migration_doc_checklist(self):
        for needle in (
            "naejipcut.kr", "apt-radar-5gh.pages.dev", "네임서버", "호스팅케이알", "Custom domains",
            "AUTH_ALLOWED_ORIGINS", "/api/auth/kakao/callback", "/api/auth/google/callback",
            "Bulk Redirects", "Include subdomains OFF", "301", "MIGRATION_ENABLED", "preview_migration",
            "Search Console", "서치어드바이저", "sitemap.xml", "SITE_ORIGIN", "MIGRATION_DISMISS_KEY",
            # 2027-01-02 실서비스 확인 완료 표시 · 머지 전 사용자 최종 확인 · 네이버 소유확인 메타
            "✅ 완료 (2027-01-02)", "사용자 최종 확인", "비즈 앱 전환", "naver-site-verification",
        ):
            self.assertIn(needle, self.doc)
        # 비밀값·개인정보를 문서에 남기지 않는다
        self.assertNotIn("@gmail", self.doc)
        self.assertNotRegex(self.doc, r"01[016789]-?\d{3,4}-?\d{4}")


@unittest.skipIf(quickjs is None, "quickjs 없음")
class DomainMigrationRuntimeTest(unittest.TestCase):
    def test_host_eligibility_matrix(self):
        ctx = mig_ctx()
        cases = [
            ("apt-radar-5gh.pages.dev", "", True),
            ("apt-radar-5gh.pages.dev", "?q=1", True),
            ("APT-RADAR-5GH.PAGES.DEV", "", True),
            ("apt-radar-5gh.pages.dev.", "", True),
            ("naejipcut.kr", "", False),
            ("naejipcut.kr", "?preview_migration=1", False),
            ("www.naejipcut.kr", "", False),
            ("www.naejipcut.kr", "?preview_migration=1", False),
            ("localhost", "", False),
            ("localhost", "?preview_migration=1", True),
            ("127.0.0.1", "", False),
            ("127.0.0.1", "?cash=10000&preview_migration=1", True),
            ("feat-x.apt-radar-5gh.pages.dev", "", False),
            ("feat-x.apt-radar-5gh.pages.dev", "?preview_migration=1", True),
            ("feat-x.apt-radar-5gh.pages.dev", "?preview_migration=0", False),
            ("", "?preview_migration=1", False),
        ]
        for host, search, want in cases:
            got = ctx.eval("v2aMigHostEligible(%s, %s)" % (json.dumps(host), json.dumps(search)))
            self.assertEqual(bool(got), want, "%s%s" % (host, search))

    def test_target_url_keeps_path_query_hash(self):
        ctx = mig_ctx()
        cases = [
            ("/", "", "", "https://naejipcut.kr/"),
            ("/list/seoul-3eok", "?utm_source=threads", "", "https://naejipcut.kr/list/seoul-3eok?utm_source=threads"),
            ("/", "?utm_source=threads&cash=30000", "#top", "https://naejipcut.kr/?utm_source=threads&cash=30000#top"),
            ("/apt/123.html", "?q=%EC%84%9C%EC%9A%B8", "", "https://naejipcut.kr/apt/123.html?q=%EC%84%9C%EC%9A%B8"),
            # 테스트용 preview_migration 만 걷어낸다
            ("/", "?preview_migration=1", "", "https://naejipcut.kr/"),
            ("/", "?preview_migration=1&utm_source=threads", "", "https://naejipcut.kr/?utm_source=threads"),
            ("/", "?utm_source=threads&utm_campaign=rank_card&preview_migration=1", "", "https://naejipcut.kr/?utm_source=threads&utm_campaign=rank_card"),
            ("x/y", "", "", "https://naejipcut.kr/x/y"),
        ]
        for path, search, h, want in cases:
            got = ctx.eval("v2aMigTargetUrl(%s, %s, %s)" % (json.dumps(path), json.dumps(search), json.dumps(h)))
            self.assertEqual(got, want)

    def test_dismiss_stores_kst_date_and_blocks_same_day(self):
        ctx = mig_ctx()
        morning = kst_ms(2027, 1, 2, 7, 30)
        self.assertEqual(ctx.eval("v2aMigTodayKst(%d)" % morning), "2027-01-02")
        # KST 자정 직후(UTC로는 전날)도 한국 날짜로 저장한다
        self.assertEqual(ctx.eval("v2aMigTodayKst(%d)" % kst_ms(2027, 1, 2, 0, 5)), "2027-01-02")
        self.assertEqual(ctx.eval("v2aMigTodayKst(%d)" % kst_ms(2027, 1, 1, 23, 59)), "2027-01-01")
        self.assertIs(bool(ctx.eval("v2aMigDismissedToday(%d)" % morning)), False)
        ctx.eval("v2aMigDismissToday(%d)" % morning)
        self.assertEqual(ctx.eval("localStorage.getItem(%s)" % json.dumps(DISMISS_KEY)), "2027-01-02")
        self.assertIs(bool(ctx.eval("v2aMigDismissedToday(%d)" % morning)), True)
        self.assertIs(bool(ctx.eval("v2aMigDismissedToday(%d)" % kst_ms(2027, 1, 2, 23, 59))), True)
        self.assertIs(bool(ctx.eval("v2aMigDismissedToday(%d)" % kst_ms(2027, 1, 3, 0, 1))), False)
        # 닫으면 모달이 숨고 스크롤 잠금이 풀린다
        self.assertIs(ctx.eval("document.getElementById('migModal').hidden"), True)
        self.assertIs(ctx.eval("!!__bodyCls['mig-open']"), False)

    def test_boot_on_prod_host_sets_link_and_hint(self):
        ctx = mig_ctx()
        ctx.eval('location.hostname = "apt-radar-5gh.pages.dev"; location.pathname = "/"; location.search = "?utm_source=threads&cash=30000"; location.hash = "#top";')
        self.assertIs(bool(ctx.eval("v2aMigBoot()")), True)
        self.assertIs(ctx.eval("document.getElementById('migModal').hidden"), False)
        self.assertEqual(ctx.eval("document.getElementById('migGoBtn').getAttribute('href')"), "https://naejipcut.kr/?utm_source=threads&cash=30000#top")
        self.assertIs(ctx.eval("document.getElementById('migCard').focused"), True)
        self.assertIs(ctx.eval("document.getElementById('migGoBtn').focused"), False)
        self.assertIs(ctx.eval("!!__bodyCls['mig-open']"), True)
        # 비로그인 → 힌트 한 줄 보임
        self.assertIs(ctx.eval("document.getElementById('migHint').hidden"), False)
        # 로그인됨 → 힌트 숨김
        ctx.eval("V2A_AUTH.loggedIn = true; v2aMigSyncHint();")
        self.assertIs(ctx.eval("document.getElementById('migHint').hidden"), True)
        # 로그인 기능이 꺼진 환경(configured=false) → 힌트 숨김
        ctx.eval("V2A_AUTH.loggedIn = false; V2A_AUTH.configured = false; v2aMigSyncHint();")
        self.assertIs(ctx.eval("document.getElementById('migHint').hidden"), True)
        ctx.eval("V2A_AUTH.configured = true; v2aMigSyncHint();")
        self.assertIs(ctx.eval("document.getElementById('migHint').hidden"), False)

    def test_boot_off_on_new_domain_and_local_without_flag(self):
        ctx = mig_ctx()
        for host, search in (("naejipcut.kr", ""), ("naejipcut.kr", "?preview_migration=1"), ("www.naejipcut.kr", ""),
                             ("localhost", ""), ("127.0.0.1", ""), ("feat-x.apt-radar-5gh.pages.dev", "")):
            ctx.eval("location.hostname = %s; location.search = %s;" % (json.dumps(host), json.dumps(search)))
            self.assertIs(bool(ctx.eval("v2aMigBoot()")), False, host + search)
            self.assertIs(ctx.eval("document.getElementById('migModal').hidden"), True)
        # 프리뷰·로컬은 테스트 플래그가 있을 때만
        ctx.eval('location.hostname = "localhost"; location.search = "?preview_migration=1";')
        self.assertIs(bool(ctx.eval("v2aMigBoot()")), True)
        self.assertIs(ctx.eval("document.getElementById('migModal').hidden"), False)

    def test_switch_off_disables_popup(self):
        ctx = mig_ctx(enabled=False)
        self.assertIs(ctx.eval("MIGRATION_ENABLED"), False)
        self.assertIs(bool(ctx.eval("v2aMigBoot()")), False)
        self.assertIs(ctx.eval("document.getElementById('migModal').hidden"), True)
        ctx.eval('location.hostname = "localhost"; location.search = "?preview_migration=1";')
        self.assertIs(bool(ctx.eval("v2aMigBoot()")), False)

    def test_dismissed_today_blocks_boot_and_next_day_shows_again(self):
        ctx = mig_ctx()
        today = kst_ms(2027, 1, 2, 10, 0)
        ctx.eval("v2aMigDismissToday(%d)" % today)
        self.assertIs(bool(ctx.eval("v2aMigBoot()")), False)
        # 다음 날 같은 시각 → 다시 뜬다
        ctx.eval("localStorage.setItem(%s, %s)" % (json.dumps(DISMISS_KEY), json.dumps("2027-01-01")))
        self.assertIs(bool(ctx.eval("v2aMigBoot()")), True)
        self.assertIs(ctx.eval("document.getElementById('migModal').hidden"), False)

    def test_login_link_closes_modal_and_opens_auth(self):
        ctx = mig_ctx()
        self.assertIs(bool(ctx.eval("v2aMigBoot()")), True)
        ctx.eval("v2aMigLogin()")
        self.assertIs(ctx.eval("document.getElementById('migModal').hidden"), True)
        self.assertIs(ctx.eval("!!__bodyCls['mig-open']"), False)
        self.assertEqual(ctx.eval("__authOpened"), 1)

    def test_escape_key_dismisses_for_today(self):
        ctx = mig_ctx()
        self.assertIs(bool(ctx.eval("v2aMigBoot()")), True)
        self.assertEqual(ctx.eval("__docListeners.length"), 1)
        ctx.eval("__docListeners[0][0]")
        self.assertEqual(ctx.eval("__docListeners[0][0]"), "keydown")
        ctx.eval("__docListeners[0][1]({ key: 'a' });")
        self.assertIs(ctx.eval("document.getElementById('migModal').hidden"), False)
        ctx.eval("__docListeners[0][1]({ key: 'Escape' });")
        self.assertIs(ctx.eval("document.getElementById('migModal').hidden"), True)
        self.assertIs(bool(ctx.eval("v2aMigDismissedToday(%d)" % int(datetime.datetime.now(KST).timestamp() * 1000))), True)


class _DistHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@unittest.skipIf(sync_playwright is None, "playwright 없음")
class DomainMigrationPlaywrightTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        handler = functools.partial(_DistHandler, directory=DIST)
        socketserver.TCPServer.allow_reuse_address = True
        cls.srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
        cls.srv.daemon_threads = True
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = "http://127.0.0.1:%d/" % cls.srv.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    @staticmethod
    def _mock_api(pg):
        pg.route("**/api/event", lambda r: r.fulfill(status=202, content_type="application/json", body='{"stored":true}'))
        pg.route("**/api/auth/providers", lambda r: r.fulfill(status=200, content_type="application/json", body='{"configured":true,"kakao":true,"google":true}'))
        pg.route("**/api/auth/me", lambda r: r.fulfill(status=200, content_type="application/json", body='{"loggedIn":false}'))
        pg.route("**/api/me/**", lambda r: r.fulfill(status=401, content_type="application/json", body="{}"))
        pg.route("**/api/housing-signal*", lambda r: r.fulfill(status=404, content_type="application/json", body="{}"))

    def _proxy(self, route):
        """다른 호스트(apt-radar-5gh.pages.dev·naejipcut.kr·프리뷰)를 로컬 dist 로 그대로 서빙한다."""
        u = urlparse(route.request.url)
        if u.path == "/api/auth/providers":
            return route.fulfill(status=200, content_type="application/json", body='{"configured":true,"kakao":true,"google":true}')
        if u.path == "/api/auth/me":
            return route.fulfill(status=200, content_type="application/json", body='{"loggedIn":false}')
        if u.path == "/api/event":
            return route.fulfill(status=202, content_type="application/json", body='{"stored":true}')
        if u.path.startswith("/api/"):
            return route.fulfill(status=404, content_type="application/json", body="{}")
        target = self.base.rstrip("/") + u.path + (("?" + u.query) if u.query else "")
        try:
            with urllib.request.urlopen(target, timeout=15) as r:
                body = r.read()
                ctype = r.headers.get("content-type") or "application/octet-stream"
                return route.fulfill(status=r.status, headers={"content-type": ctype}, body=body)
        except Exception:
            return route.fulfill(status=404, body="")

    def _new_ctx(self, browser, hosts=None):
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                  is_mobile=True, has_touch=True, service_workers="block")
        if hosts:
            for rx in hosts:
                ctx.route(re.compile(rx), self._proxy)
        return ctx

    def test_preview_flag_modal_dismiss_and_login_hint(self):
        with sync_playwright() as p:
            browser = p.chromium.launch()
            ctx = self._new_ctx(browser)
            pg = ctx.new_page()
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            self._mock_api(pg)
            try:
                pg.goto(self.base + "?preview_migration=1", wait_until="networkidle")
                pg.wait_for_timeout(900)
                modal = pg.locator("#migModal")
                self.assertTrue(modal.is_visible())
                # 문구·버튼
                self.assertEqual(pg.locator("#migTitle").inner_text().strip(), TITLE)
                self.assertEqual(pg.locator("#migDesc").inner_text().strip(), DESC)
                go = pg.locator("#migGoBtn")
                self.assertEqual(go.inner_text().strip(), PRIMARY)
                self.assertEqual(go.get_attribute("href"), "https://naejipcut.kr/")
                self.assertEqual(pg.locator("#migDismissBtn").inner_text().strip(), LATER)
                hint = pg.locator("#migHint")
                self.assertTrue(hint.is_visible())
                self.assertIn(HINT, hint.inner_text())
                # 390x844 한 화면 안 · 가로 넘침 0 · 버튼 터치 크기
                self.assertEqual(pg.evaluate("() => document.documentElement.scrollWidth"), 390)
                card = pg.locator(".mig-m-card").bounding_box()
                self.assertGreaterEqual(card["x"], 0)
                self.assertLessEqual(card["x"] + card["width"], 390)
                self.assertGreaterEqual(card["y"], 0)
                self.assertLessEqual(card["y"] + card["height"], 844)
                gb = go.bounding_box()
                self.assertGreaterEqual(gb["width"], 280)
                self.assertGreaterEqual(gb["height"], 48)
                self.assertGreaterEqual(pg.locator("#migDismissBtn").bounding_box()["height"], 40)
                self.assertEqual(errs, [])
                self.assertTrue(pg.evaluate("() => !!document.body.classList.contains('mig-open')"))
                # 오늘 하루 닫기 → localStorage 에 한국 날짜 저장 · 재로드 시 재노출 차단
                pg.locator("#migDismissBtn").click()
                pg.wait_for_timeout(250)
                self.assertFalse(modal.is_visible())
                self.assertFalse(pg.evaluate("() => document.body.classList.contains('mig-open')"))
                today = datetime.datetime.now(KST).strftime("%Y-%m-%d")
                self.assertEqual(pg.evaluate("(k) => localStorage.getItem(k)", DISMISS_KEY), today)
                pg.reload(wait_until="networkidle")
                pg.wait_for_timeout(900)
                self.assertFalse(pg.locator("#migModal").is_visible())
                self.assertEqual(pg.evaluate("() => document.documentElement.scrollWidth"), 390)
                # 닫기 기록을 지우면 같은 날에도 다시 뜬다
                pg.evaluate("(k) => localStorage.removeItem(k)", DISMISS_KEY)
                pg.reload(wait_until="networkidle")
                pg.wait_for_timeout(900)
                self.assertTrue(pg.locator("#migModal").is_visible())
                # 비로그인 힌트 → 누르면 모달을 닫고 로그인 바텀시트를 연다
                pg.locator(".mig-m-hint-link").click()
                pg.wait_for_timeout(400)
                self.assertFalse(pg.locator("#migModal").is_visible())
                self.assertTrue(pg.locator("#v2aAuthModal").is_visible())
                self.assertEqual(errs, [])
                ctx.close()
            finally:
                browser.close()

    def test_prod_host_shows_modal_and_keeps_current_url(self):
        with sync_playwright() as p:
            browser = p.chromium.launch()
            ctx = self._new_ctx(browser, hosts=[r"^https://apt-radar-5gh\.pages\.dev/.*$"])
            pg = ctx.new_page()
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            try:
                # 쿼리 없는 첫 방문: preview_migration 없이도 운영 호스트라 바로 뜬다
                pg.goto("https://apt-radar-5gh.pages.dev/", wait_until="networkidle")
                pg.wait_for_timeout(900)
                self.assertTrue(pg.locator("#migModal").is_visible())
                self.assertEqual(pg.locator("#migGoBtn").get_attribute("href"), "https://naejipcut.kr/")
                self.assertEqual(pg.evaluate("() => document.documentElement.scrollWidth"), 390)
                # utm 이 붙은 유입: 지금 주소의 경로·쿼리·해시를 그대로 새 주소로 옮긴다
                pg.goto("https://apt-radar-5gh.pages.dev/?utm_source=threads&cash=30000#top", wait_until="networkidle")
                pg.wait_for_timeout(900)
                self.assertTrue(pg.locator("#migModal").is_visible())
                href = pg.locator("#migGoBtn").get_attribute("href")
                cur = pg.evaluate("() => location.pathname + location.search + location.hash")
                self.assertEqual(href, "https://naejipcut.kr" + cur)
                self.assertIn("utm_source=threads", href)
                self.assertNotIn("preview_migration", href)
                # 같은 날 두 번째 방문도 그대로(닫기 전에는 노출 유지)
                pg.reload(wait_until="networkidle")
                pg.wait_for_timeout(900)
                self.assertTrue(pg.locator("#migModal").is_visible())
                # 오늘 하루 닫기 → 새로고침해도 안 뜸
                pg.locator("#migDismissBtn").click()
                pg.wait_for_timeout(250)
                pg.reload(wait_until="networkidle")
                pg.wait_for_timeout(900)
                self.assertFalse(pg.locator("#migModal").is_visible())
                self.assertEqual(pg.evaluate("() => document.documentElement.scrollWidth"), 390)
                self.assertEqual(errs, [])
                ctx.close()
            finally:
                browser.close()

    def test_new_domain_never_shows_modal(self):
        with sync_playwright() as p:
            browser = p.chromium.launch()
            ctx = self._new_ctx(browser, hosts=[r"^https://(www\.)?naejipcut\.kr/.*$"])
            pg = ctx.new_page()
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            try:
                for url in ("https://naejipcut.kr/", "https://naejipcut.kr/?preview_migration=1", "https://www.naejipcut.kr/"):
                    pg.goto(url, wait_until="networkidle")
                    pg.wait_for_timeout(900)
                    self.assertFalse(pg.locator("#migModal").is_visible(), url)
                    self.assertEqual(pg.evaluate("() => document.documentElement.scrollWidth"), 390)
                self.assertEqual(errs, [])
                ctx.close()
            finally:
                browser.close()

    def test_branch_preview_shows_only_with_preview_flag(self):
        with sync_playwright() as p:
            browser = p.chromium.launch()
            ctx = self._new_ctx(browser, hosts=[r"^https://[a-z0-9-]+\.apt-radar-5gh\.pages\.dev/.*$"])
            pg = ctx.new_page()
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            try:
                pg.goto("https://feat-naejipcut-domain.apt-radar-5gh.pages.dev/", wait_until="networkidle")
                pg.wait_for_timeout(900)
                self.assertFalse(pg.locator("#migModal").is_visible())
                pg.goto("https://feat-naejipcut-domain.apt-radar-5gh.pages.dev/?preview_migration=1", wait_until="networkidle")
                pg.wait_for_timeout(900)
                self.assertTrue(pg.locator("#migModal").is_visible())
                # 미리보기 쿼리는 새 주소 링크에 넘기지 않는다
                self.assertEqual(pg.locator("#migGoBtn").get_attribute("href"), "https://naejipcut.kr/")
                self.assertEqual(errs, [])
                ctx.close()
            finally:
                browser.close()


if __name__ == "__main__":
    unittest.main()
