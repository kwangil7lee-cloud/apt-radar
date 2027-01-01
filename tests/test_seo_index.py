"""내집컷 메인(`/`) 네이버 SEO 색인 개선 검증 테스트.

실행: python3 -m unittest tests.test_seo_index -v  (저장소 루트에서)

- 정적: dist/index.html · build_site.py
  * 문서의 <h1> 은 정확히 1개 — 첫 방문 V2A 히어로 `<h1 class="v2a-hl">` 만 남기고
    재방문 히어로(`h2.v2a-hl`)와 숨은 옛 뷰 제목 3개(`h2.hero-h`)는 같은 클래스/스타일의 <h2> 로 바꿨다
  * 옛 뷰 제목 CSS 는 h1 태그 선택자가 아니라 클래스(.hero-h)에 걸려 그대로다
  * 메인 index.html 안에 /list/{지역}-{예산} 내부 링크 15~20개(.v2a-seo-link)가 있고,
    모두 dist/list/{slug}.html 실존 페이지를 가리킨다(중복·빈 라벨 없음)
  * 그 링크 묶음은 #v2aHome .v2a-scroll 안, 하단 보조 줄(.v2a-links) 다음·.v2a-in 바깥에 있는
    자연스러운 푸터(.v2a-seo) — display:none 아님, body.v2a-on 숨김 묶음에도 없다
- 렌더(Playwright): 390×844 · 375×812 · 360×800 × 첫 방문/재방문
  * 첫 화면은 그대로 한 화면(문서 scrollHeight == 뷰포트, 가로 넘침 0) — 도크·하단 보조 줄·히어로 높이 변화 0
    · 하단 보조 줄 바닥이 뷰포트 - 6px(v2a-in 아래 여백) 그대로
  * .v2a-seo 푸터는 display:block 이고 첫 화면 뷰포트 바로 아래(스크롤 전 top >= 뷰포트)에 있다
  * .v2a-scroll 을 끝까지 스크롤하면 푸터가 화면에 들어오고, 문서 scrollHeight 는 그대로
  * 서브 화면을 갔다 홈으로 돌아오면 스크롤 컨테이너도 맨 위로 초기화된다
- canonical(SeoCanonicalTest): 모든 SEO 페이지가 자기 자신의 절대 URL canonical 을 정확히 1개만
  <head> 안에 선언(중복 0·누락 0) · sitemap 15,030 URL 과 일치 · 빌더 템플릿 5곳에 각 1개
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
    from playwright.sync_api import sync_playwright  # type: ignore
except Exception:  # pragma: no cover
    sync_playwright = None

DIST = os.path.join(REPO_ROOT, "dist")
LIST_DIR = os.path.join(DIST, "list")
SAVED = {
    "v": 2,
    "cond": {"mode": "LIVE", "reg": "ALL", "cash": 20000, "inc": 10000, "houses": 1, "first": 0, "hh300": 1, "goal": "MAX"},
    "savedAt": "2026-12-26T09:00:00.000Z",
    "items": {},
}
FIRST_H1 = '<h1 class="v2a-hl"><em>내 월급 기준 컷</em>,<br>얼마까지 버틸까?</h1>'
RETURN_H2 = '<h2 class="v2a-hl"><span class="v2a-hsub" id="v2aCondLine">저장한 내 조건</span>지금 <em>버틸 수 있는 집</em></h2>'


class SeoIndexStaticTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.html = f.read()
        with open(os.path.join(REPO_ROOT, "build_site.py"), encoding="utf-8-sig") as f:
            cls.source = f.read()
        cls.home = cls.html[cls.html.index('id="v2aHome"'):cls.html.index('id="v2aSub"')]

    def test_exactly_one_h1_in_index(self):
        html = self.html
        self.assertEqual(len(re.findall(r"<h1[\s>]", html)), 1)   # 문서 전체에 <h1> 은 정확히 1개
        self.assertEqual(html.count("<h1"), 1)
        self.assertEqual(html.count("</h1>"), 1)
        # 남은 하나는 첫 방문 V2A 히어로 — 확정 카피 그대로
        self.assertEqual(html.count(FIRST_H1), 1)
        # 재방문 히어로는 같은 클래스(.v2a-hl)의 <h2> — CSS 가 클래스에만 걸려 0px 변화
        self.assertEqual(html.count(RETURN_H2), 1)
        self.assertEqual(html.count('class="v2a-hl"'), 2)
        self.assertNotIn('<h1 class="v2a-hl"><span class="v2a-hsub"', html)
        # 숨은 옛 뷰 제목 3개도 h2.hero-h 로 교체
        self.assertEqual(html.count('<h2 class="hero-h">'), 3)
        for text in ("내 월급으로 <span>버틸 수 있는</span> 집은?",
                     "단지명 · 지역 <span>직접 검색</span>",
                     "내 <span>관심 단지</span> 보관함"):
            self.assertIn(f'<h2 class="hero-h">{text}</h2>', html)
            self.assertNotIn(f"<h1>{text}</h1>", html)
        self.assertNotIn("<h1>", html)

    def test_old_view_heading_css_is_class_based(self):
        html = self.html
        # 옛 뷰(dark-hero) 제목 스타일은 h1 태그가 아니라 .hero-h 클래스에 걸려 그대로 유지된다
        self.assertIn(".dark-hero .hero-h { font-size: 23px; font-weight: 900; letter-spacing: -0.6px; color: #FFFFFF; line-height: 1.25; }", html)
        self.assertIn(".dark-hero .hero-h span { background: linear-gradient(90deg, #38BDF8, #C084FC);", html)
        self.assertNotIn(".dark-hero h1", html)
        self.assertNotIn(".dark-hero h1 span", html)
        # V2A 히어로 제목 스타일은 원래부터 클래스(.v2a-hl) 기반 — h1→h2 교체가 시각·레이아웃을 바꾸지 않는다
        self.assertIn(".v2a-hl { margin-top: 8px; font-size: 32px; line-height: 1.3; font-weight: 900; letter-spacing: -1.2px; color: #FFFFFF; word-break: keep-all; }", html)
        self.assertIn(".v2a-hl em { font-style: normal; color: var(--v2a-gold); }", html)
        # 빌더 소스에도 h1 은 첫 방문 히어로 하나뿐
        fn = self.source[self.source.index("def build_v2a_home_html("):self.source.index("def build_v2a_views_html(")]
        self.assertEqual(len(re.findall(r"<h1[\s>]", fn)), 1)
        self.assertIn(FIRST_H1, fn)
        self.assertIn(RETURN_H2, fn)

    def test_v2a_seo_footer_links_resolve_to_real_list_pages(self):
        m = re.search(r'<footer class="v2a-seo"[^>]*>(.*?)</footer>', self.home, re.S)
        self.assertIsNotNone(m)
        block = m.group(1)
        self.assertIn("예산 × 지역으로 먼저 찾아보기", block)
        links = re.findall(r'<a class="v2a-seo-link" href="([^"]+)">([^<]+)</a>', block)
        self.assertGreaterEqual(len(links), 15)
        self.assertLessEqual(len(links), 20)
        hrefs = [h for h, _ in links]
        self.assertEqual(len(set(hrefs)), len(hrefs))          # 중복 없음
        for href, label in links:
            self.assertTrue(href.startswith("/list/"), href)
            self.assertTrue(label.strip(), href)
            slug = href[len("/list/"):]
            self.assertTrue(os.path.exists(os.path.join(LIST_DIR, slug + ".html")), href)
        for want in ("/list/seoul-3eok", "/list/gyeonggi-3eok", "/list/incheon-2eok",
                     "/list/busan-2eok", "/list/daegu-2eok", "/list/all-3eok"):
            self.assertIn(want, hrefs)
        # 슬러그 목록은 20개, 모두 서로 다르고 실제 랜딩 슬러그 규칙(지역-예산[-first])을 따른다
        self.assertEqual(len(bs.V2A_SEO_FOOTER_SLUGS), 20)
        self.assertEqual(len(set(bs.V2A_SEO_FOOTER_SLUGS)), 20)
        for slug in bs.V2A_SEO_FOOTER_SLUGS:
            region, budget = slug.split("-")[0], slug.split("-")[1]
            self.assertIn(region, bs.LANDING_REGIONS)
            self.assertIn(budget, bs.LANDING_BUDGET_SLUG.values())
        # 기존 하단 .seo-links 푸터(8개)는 그대로 남아 있다
        old = self.html[self.html.index('<footer class="seo-links"'):]
        old = old[:old.index("</footer>")]
        self.assertEqual(len(re.findall(r'<a class="seo-link" href="/list/[^"]+">', old)), 8)

    def test_v2a_seo_footer_sits_below_first_screen_and_is_not_hidden(self):
        html, home = self.html, self.home
        # 홈은 .v2a-scroll(100dvh 스크롤 컨테이너) 안에 .v2a-in(첫 화면) + .v2a-seo(푸터) 순서
        self.assertIn('id="v2aHome" class="v2a" aria-label="내집컷 첫 화면">\n  <div class="v2a-scroll">\n  <div class="v2a-in">', home)
        self.assertIn(".v2a-scroll { height: 100vh; height: 100dvh; overflow-y: auto;", html)
        self.assertIn(".v2a-seo { max-width: 480px;", html)
        self.assertIn(".v2a-seo-link { display: inline-block;", html)
        # 하단 보조 줄(.v2a-links) 푸터를 닫고 .v2a-in 바깥으로 나온 뒤, .v2a-scroll 안에서 .v2a-seo 가 이어진다
        self.assertIn('</footer>\n  </div>\n  <footer class="v2a-seo"', home)
        self.assertIn('  </footer>\n  </div>\n</section>', home)
        self.assertLess(home.index('<footer class="v2a-links">'), home.index('<footer class="v2a-seo"'))
        self.assertLess(home.index('<footer class="v2a-seo"'), home.rindex("</section>"))
        # display:none 숨김 링크가 아니다 — v2a-on 숨김 묶음에도, .v2a-seo 규칙에도 display:none 이 없다
        hide = html[html.index("body.v2a-on .brand-bar, body.v2a-on .dark-hero"):]
        hide = hide[:hide.index("}")]
        self.assertNotIn("v2a-seo", hide)
        self.assertNotIn("v2a-seo-link { display: none", html)
        self.assertNotIn(".v2a-seo { display: none", html)

    def test_builder_only_draws_footer_when_links_are_given(self):
        t = {"verdict_key": "risk", "verdict_txt": "위험", "sale_short": "5.8억", "net_man": 520,
             "pmt": 199, "mgmt": 60, "remain": 261, "pct": 38, "note": "n", "anchor": None}
        without = bs.build_v2a_home_html(10, t)
        self.assertNotIn("v2a-seo", without)
        self.assertEqual(without.count("<h1"), 1)
        with_links = bs.build_v2a_home_html(10, t, v2a_seo_links=[("/list/seoul-3eok", "서울 3억")])
        self.assertIn('<a class="v2a-seo-link" href="/list/seoul-3eok">서울 3억</a>', with_links)
        # 실제 생성된 랜딩 페이지만 남긴다 — 없는 슬러그는 빠진다
        pages = [{"slug": "seoul-3eok", "short_label": "서울 3억"}, {"slug": "busan-2eok", "short_label": "부산 2억"}]
        self.assertEqual(bs.v2a_seo_footer_links(pages),
                         [("/list/seoul-3eok", "서울 3억"), ("/list/busan-2eok", "부산 2억")])

    def test_sitemap_count_and_cloudflare_file_cap(self):
        # 15,030 = 홈 1 + 예산×지역 랜딩 29 + 단지 상세 15,000(SEO_PAGE_LIMIT) — 전체 단지 35,152는 data.js 에만 있다
        with open(os.path.join(DIST, "sitemap.xml"), encoding="utf-8") as f:
            sitemap = f.read()
        self.assertEqual(sitemap.count("<url>"), 15030)
        self.assertEqual(bs.SEO_PAGE_LIMIT, 15000)
        self.assertEqual(bs.CF_PAGES_FILE_LIMIT, 20000)
        self.assertEqual(len([n for n in os.listdir(LIST_DIR) if n.endswith(".html")]), 29)


CANONICAL_BASE = "https://apt-radar-5gh.pages.dev"
CANONICAL_TAG_RE = re.compile(rb'<link\b[^>]*\brel=["\']canonical["\'][^>]*>', re.I)
CANONICAL_HREF_RE = re.compile(rb'\bhref=["\']([^"\']*)["\']', re.I)
HEAD_END_RE = re.compile(rb"</head\s*>", re.I)
# Google·Naver 소유확인용 평문 파일 — HTML 페이지가 아니라 canonical 대상이 아니다
VERIFY_FILES = ("google894f2b1e5c838284.html", "naver88d08aa267b4ce5fe3521adc264171ae.html")
# index 1 + privacy 1 + list 29 + compare 132 + apt 15,000
CANONICAL_PAGE_COUNT = 15163


class SeoCanonicalTest(unittest.TestCase):
    """검색엔진 표준 URL(`<link rel="canonical">`) 회귀 가드.

    구글 서치콘솔 '사용자 선언 표준 URL' 이 비지 않도록 빌드된 모든 SEO 페이지가
    자기 자신의 절대 URL 을 canonical 로 정확히 1개만(중복 0·누락 0) <head> 안에 선언하는지 확인한다.
    - index `/` · privacy `/privacy.html` · list `/list/{slug}` · compare `/compare/{slug}` · apt `/apt/{cid}.html`
    - canonical 은 sitemap 의 색인 URL(홈 1 + list 29 + apt 15,000)과 일치하고, compare 는 noindex 라 sitemap 밖이다
    """

    @classmethod
    def setUpClass(cls):
        with open(os.path.join(REPO_ROOT, "build_site.py"), encoding="utf-8-sig") as f:
            cls.source = f.read()
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.index_html = f.read()
        cls.pages = {}      # rel path -> {"count", "hrefs", "in_head"}
        cls.families = {}   # family -> [rel path, ...]
        for root, _, files in os.walk(DIST):
            for fn in sorted(files):
                if not fn.endswith(".html") or fn in VERIFY_FILES:
                    continue
                path = os.path.join(root, fn)
                rel = "/" + os.path.relpath(path, DIST).replace(os.sep, "/")
                with open(path, "rb") as f:
                    raw = f.read()
                tags = list(CANONICAL_TAG_RE.finditer(raw))
                hrefs = []
                for tag in tags:
                    m = CANONICAL_HREF_RE.search(tag.group(0))
                    hrefs.append(m.group(1).decode("utf-8") if m else "")
                head_end = HEAD_END_RE.search(raw)
                in_head = bool(tags) and head_end is not None and tags[-1].start() < head_end.start()
                if rel == "/index.html":
                    fam = "index"
                elif rel == "/privacy.html":
                    fam = "privacy"
                else:
                    fam = rel.strip("/").split("/")[0]   # list · compare · apt
                cls.pages[rel] = {"count": len(tags), "hrefs": hrefs, "in_head": in_head}
                cls.families.setdefault(fam, []).append(rel)
        with open(os.path.join(DIST, "sitemap.xml"), encoding="utf-8") as f:
            cls.sitemap = f.read()

    @staticmethod
    def _expected(rel):
        """그 페이지가 자기 자신을 가리켜야 하는 정확한 절대 URL (슬래시·.html 규칙은 sitemap 과 같다)."""
        if rel == "/index.html":
            return CANONICAL_BASE + "/"
        if rel == "/privacy.html":
            return CANONICAL_BASE + "/privacy.html"
        if rel.startswith("/apt/"):
            return bs._apt_page_url(rel[len("/apt/"):-len(".html")])   # 한글 단지는 URL 인코딩 포함
        return CANONICAL_BASE + rel[:-len(".html")]                     # /list/{slug} · /compare/{slug}

    def test_every_seo_page_has_exactly_one_self_canonical(self):
        # 페이지 수 고정 — 새 SEO 페이지 계열이 생기면 canonical 가드에 잡히도록 기대값도 함께 갱신한다
        self.assertEqual(len(self.pages), CANONICAL_PAGE_COUNT)
        self.assertEqual({k: len(v) for k, v in self.families.items()},
                         {"index": 1, "privacy": 1, "list": 29, "compare": 132, "apt": 15000})
        bad = []
        for rel, info in self.pages.items():
            if info["count"] != 1:
                bad.append((rel, "tag_count", info["count"]))
            elif info["hrefs"][0] != self._expected(rel):
                bad.append((rel, "href", info["hrefs"][0], self._expected(rel)))
            elif not info["in_head"]:
                bad.append((rel, "not_in_head"))
        self.assertEqual(bad, [], f"canonical 누락·중복·불일치 {len(bad)}건: {bad[:10]}")

    def test_canonical_is_absolute_https_url_on_site_origin(self):
        bad = []
        for rel, info in self.pages.items():
            for href in info["hrefs"]:
                if not href.startswith(CANONICAL_BASE + "/"):
                    bad.append((rel, href))
        self.assertEqual(bad, [], bad[:10])
        # 빌더의 URL 헬퍼도 같은 절대 주소를 쓴다
        self.assertEqual(bs.SITE_BASE_URL, CANONICAL_BASE)
        self.assertEqual(bs.landing_page_url("seoul-3eok"), CANONICAL_BASE + "/list/seoul-3eok")
        self.assertTrue(bs._apt_page_url("32148").startswith(CANONICAL_BASE + "/apt/"))

    def test_index_head_canonical_matches_og_url(self):
        html = self.index_html
        self.assertEqual(len(CANONICAL_TAG_RE.findall(html.encode("utf-8"))), 1)
        self.assertIn('<link rel="canonical" href="https://apt-radar-5gh.pages.dev/">', html)
        og_url = re.search(r'<meta property="og:url" content="(.*?)">', html).group(1)
        self.assertEqual(og_url, CANONICAL_BASE + "/")
        head = html[html.index("<head>"):html.index("</head>")]
        self.assertEqual(head.count('rel="canonical"'), 1)
        self.assertLess(head.index('name="robots"'), head.index('rel="canonical"'))
        self.assertLess(head.index('rel="canonical"'), head.index('property="og:type"'))

    def test_sitemap_indexed_urls_equal_canonical_urls(self):
        locs = re.findall(r"<loc>([^<]+)</loc>", self.sitemap)
        self.assertEqual(len(locs), 15030)   # 홈 1 + list 29 + apt 15,000 (compare 는 noindex)
        canon_urls = {self._expected(rel): rel for rel, _ in self.pages.items()
                      if not rel.startswith("/compare/") and rel != "/privacy.html"}
        self.assertEqual(set(locs), set(canon_urls))
        sm = set(locs)
        for rel in self.families["compare"]:
            self.assertNotIn(self._expected(rel), sm)

    def test_build_templates_emit_exactly_one_canonical_each(self):
        def fn_src(name):
            m = re.search(r"^def " + re.escape(name) + r"\(.*?(?=^def |\Z)", self.source, re.S | re.M)
            self.assertIsNotNone(m, name)
            return m.group(0)
        cases = [
            ("build_rows_and_index", '<link rel="canonical" href="{SITE_BASE_URL}/">'),
            ("render_landing_html", '<link rel="canonical" href="{_esc_html(canonical)}">'),
            ("render_detail_html", '<link rel="canonical" href="{_esc_html(canon_url)}">'),
            ("render_compare_share_html", '<link rel="canonical" href="{_esc_html(canonical)}">'),
            ("build_privacy_html", '<link rel="canonical" href="https://apt-radar-5gh.pages.dev/privacy.html">'),
        ]
        for name, literal in cases:
            body = fn_src(name)
            self.assertEqual(body.count('rel="canonical"'), 1, f"{name}: canonical 은 정확히 1개만")
            self.assertIn(literal, body, name)
        # 빌더 소스 전체에서도 canonical 태그는 이 5곳뿐 — 템플릿 밖 중복 생성 없음
        self.assertEqual(self.source.count('rel="canonical"'), 5)
        priv = bs.build_privacy_html()
        self.assertEqual(len(CANONICAL_TAG_RE.findall(priv.encode("utf-8"))), 1)
        self.assertIn('rel="canonical" href="https://apt-radar-5gh.pages.dev/privacy.html"', priv)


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
  const rect = (el) => { if (!el) return null; const b = el.getBoundingClientRect();
    return { top: b.top, bottom: b.bottom, left: b.left, right: b.right, w: b.width, h: b.height }; };
  const sc = q('#v2aHome .v2a-scroll');
  const hero = document.body.classList.contains('v2a-returning') ? q('.v2a-hero-return') : q('.v2a-hero-first');
  const h1s = Array.from(document.querySelectorAll('h1'));
  const visH1 = h1s.filter((el) => el.getClientRects().length > 0);
  const retH = q('.v2a-hero-return .v2a-hl');
  const seoLinks = Array.from(document.querySelectorAll('.v2a-seo-link'));
  return {
    returning: document.body.classList.contains('v2a-returning'),
    vw: window.innerWidth, vh: window.innerHeight,
    scrollH: document.documentElement.scrollHeight, scrollW: document.documentElement.scrollWidth,
    h1Count: h1s.length, visH1: visH1.length,
    visH1Text: visH1.length ? visH1[0].innerText.replace(/\\s+/g, ' ').trim() : null,
    retTag: retH ? retH.tagName : null, retDisplay: retH ? getComputedStyle(retH).display : null,
    hero: rect(hero), heroTag: hero && hero.querySelector('.v2a-hl') ? hero.querySelector('.v2a-hl').tagName : null,
    dock: rect(q('.v2a-dock')), links: rect(q('.v2a-links')), v2aIn: rect(q('#v2aHome .v2a-in')), rankEntry: rect(q('#v2aRankEntry')), tday: rect(q('.v2a-tday')), sig: rect(q('#v2aSigBar')), upd: rect(q('#v2aUpdChip')),
    sc: sc ? { clientH: sc.clientHeight, scrollH: sc.scrollHeight, scrollTop: sc.scrollTop, overflowY: getComputedStyle(sc).overflowY } : null,
    seo: rect(q('.v2a-seo')), seoDisplay: q('.v2a-seo') ? getComputedStyle(q('.v2a-seo')).display : null,
    seoLinkCount: seoLinks.length,
    seoLinkVisible: seoLinks.length ? seoLinks[0].getClientRects().length > 0 : false,
  };
}"""


@unittest.skipIf(sync_playwright is None, "playwright 없음")
class SeoIndexRenderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = _ThreadingServer(("127.0.0.1", 0), _DistHandler)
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

    def _open(self, width, height, saved):
        ctx = self.browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=1,
                                       is_mobile=True, locale="ko-KR", service_workers="block")
        if saved:
            ctx.add_init_script("try { localStorage.setItem('jikno_saved_condition', %s); } catch (e) {}"
                                % json.dumps(json.dumps(SAVED, ensure_ascii=False)))
        page = ctx.new_page()
        page.goto(self.base + "/", wait_until="networkidle")
        page.wait_for_function("document.body.classList.contains('v2a-on') && document.body.classList.contains('v2a-auth-ready')")
        page.wait_for_timeout(250)
        return ctx, page

    def test_first_screen_unchanged_and_seo_footer_below_fold(self):
        for width, height in ((390, 844), (375, 812), (360, 800)):
            for saved in (False, True):
                label = (width, height, "return" if saved else "first")
                ctx, page = self._open(width, height, saved)
                try:
                    m = page.evaluate(MEASURE_JS)
                    # 1) 문서에 <h1> 은 정확히 하나(첫 방문 히어로) — 재방문 화면에서 보이는 제목은 <h2>
                    self.assertEqual(m["h1Count"], 1, label)
                    if saved:
                        self.assertEqual(m["visH1"], 0, label)
                        self.assertEqual(m["retTag"], "H2", label)
                        self.assertEqual(m["retDisplay"], "block", label)
                        self.assertEqual(m["heroTag"], "H2", label)
                    else:
                        self.assertEqual(m["visH1"], 1, label)
                        self.assertEqual(m["visH1Text"], "내 월급 기준 컷, 얼마까지 버틸까?", label)
                        self.assertEqual(m["heroTag"], "H1", label)
                    # 2) 첫 화면은 그대로 한 화면 — 문서 스크롤 0, 가로 넘침 0
                    self.assertEqual(m["scrollH"], height, label)
                    self.assertEqual(m["scrollW"], width, label)
                    # 3) 세로 리듬(2027-01-02) — 오늘의 변동 칩 ↔ 히어로 ↔ 내집 티켓 ↔ 도크 세 간격은 균일한 고정 8px(신호등 바 ↔ 칩 8px과 같은 리듬),
                    #    화면이 커서 남는 높이는 간격 사이가 아니라 맨 아래에 둔다. 하단 보조 줄은 도크 아래 6px.
                    self.assertAlmostEqual(m["v2aIn"]["h"], height, delta=0.5, msg=str(label))
                    # [내집 순위] 전용 미니 티켓 카드(#v2aRankEntry) 1칸 — 카드 높이 66px(≤380 은 60px)
                    self.assertIsNotNone(m["rankEntry"], label)
                    self.assertAlmostEqual(m["rankEntry"]["h"], 60.0 if width <= 380 else 66.0, delta=0.5, msg=str(label))
                    gap_top = m["hero"]["top"] - m["tday"]["bottom"]
                    gap_he = m["rankEntry"]["top"] - m["hero"]["bottom"]
                    gap_ed = m["dock"]["top"] - m["rankEntry"]["bottom"]
                    self.assertAlmostEqual(gap_top, gap_he, delta=0.6, msg=str(label))
                    self.assertAlmostEqual(gap_he, gap_ed, delta=0.6, msg=str(label))
                    self.assertAlmostEqual(gap_top, 8.0, delta=0.6, msg=str(label))  # 고정 8px — 38~61px로 벌어지던 auto 배분 제거
                    # 신호등 바 ↔ 오늘의 변동: 칩이 없으면 8px, 1회성 업데이트 칩이 떠 있으면 4px + 칩 + 4px
                    upd = m.get("upd") or {}
                    if upd.get("h", 0) > 0:
                        self.assertAlmostEqual(upd["top"] - m["sig"]["bottom"], 4.0, delta=0.6, msg=str(label))
                        self.assertAlmostEqual(m["tday"]["top"] - upd["bottom"], 4.0, delta=0.6, msg=str(label))
                    else:
                        self.assertAlmostEqual(m["tday"]["top"] - m["sig"]["bottom"], 8.0, delta=0.6, msg=str(label))
                    self.assertAlmostEqual(m["links"]["top"] - m["dock"]["bottom"], 6.0, delta=0.5, msg=str(label))
                    # 남는 높이는 맨 아래(하단 보조 줄 아래)에 남는다 — 도크·보조 줄은 첫 화면 안
                    self.assertLessEqual(m["dock"]["bottom"], height, label)
                    self.assertLessEqual(m["links"]["bottom"], height - 5.5, label)
                    self.assertGreaterEqual(m["links"]["bottom"], height - 160.0, label)
                    # 4) 스크롤 컨테이너는 100dvh, 첫 화면 바로 아래에 .v2a-seo 푸터가 display:block 으로 대기
                    self.assertEqual(m["sc"]["clientH"], height, label)
                    self.assertEqual(m["sc"]["overflowY"], "auto", label)
                    self.assertGreaterEqual(m["sc"]["scrollH"], height, label)
                    self.assertEqual(m["seoDisplay"], "block", label)
                    self.assertEqual(m["seoLinkCount"], 20, label)
                    self.assertGreaterEqual(m["seo"]["top"], height - 0.5, label)   # 첫 화면 뷰포트 밖(아래)
                    self.assertGreater(m["seo"]["h"], 100, label)
                    # 5) .v2a-scroll 을 끝까지 스크롤하면 푸터가 화면 안에 들어오고 문서 스크롤은 그대로 0
                    after = page.evaluate("""() => {
                      const sc = document.querySelector('#v2aHome .v2a-scroll');
                      sc.scrollTop = 99999;
                      const f = document.querySelector('.v2a-seo').getBoundingClientRect();
                      const a = document.querySelector('.v2a-seo-link').getBoundingClientRect();
                      return { scrollTop: sc.scrollTop, footerTop: f.top, footerBottom: f.bottom,
                               linkW: a.width, linkH: a.height, linkRight: a.right, vw: window.innerWidth,
                               docScrollH: document.documentElement.scrollHeight };
                    }""")
                    self.assertGreater(after["scrollTop"], 0, label)
                    self.assertLess(after["footerTop"], height, label)
                    self.assertAlmostEqual(after["footerBottom"], height, delta=1.5, msg=str(label))
                    self.assertGreater(after["linkW"], 30, label)
                    self.assertGreaterEqual(after["linkH"], 30, label)
                    self.assertLessEqual(after["linkRight"], after["vw"], label)
                    self.assertEqual(after["docScrollH"], height, label)
                finally:
                    ctx.close()

    def test_returning_from_subview_resets_home_scroll_container(self):
        ctx, page = self._open(390, 844, False)
        try:
            page.evaluate("document.querySelector('#v2aHome .v2a-scroll').scrollTop = 99999")
            page.wait_for_timeout(100)
            page.evaluate("v2aOpenView('buy')")
            page.wait_for_timeout(150)
            page.evaluate("v2aGoHome()")
            page.wait_for_timeout(250)
            out = page.evaluate("""() => {
              const sc = document.querySelector('#v2aHome .v2a-scroll');
              const v2aSub = document.getElementById('v2aSub');
              return { view: document.body.getAttribute('data-v2a-view'), scrollTop: sc.scrollTop,
                       subHidden: v2aSub.hidden, docScrollH: document.documentElement.scrollHeight };
            }""")
            self.assertEqual(out["view"], "home")
            self.assertTrue(out["subHidden"])
            self.assertEqual(out["scrollTop"], 0)
            self.assertEqual(out["docScrollH"], 844)
        finally:
            ctx.close()


if __name__ == "__main__":
    unittest.main()
