"""내집컷 3종 유입·이탈 최적화 검증.

실행: python3 -m unittest discover -s tests -v  (저장소 루트에서)

1) 예산×지역 SEO 랜딩 페이지(/list/{slug}, 29개) + sitemap 반영 + 메인 푸터 링크
   - 메인 앱과 같은 LTV(생애최초 지방 80%·수도권/규제 70%, 일반 규제지역 40%, 비규제 70%/2주택 60%)·
     취득세·중개보수 공식으로 매칭 단지 수를 계산해 페이지 숫자와 일치하는지 검증
   - CTA `내 정확한 등급·성적표 계산하기` 의 href(지역·예산·first=0/1·inc=0·utm_source=seo_list·
     utm_campaign=budget_region_landing)와 대표 단지 상세 링크 존재 검증
2) data-lite.js(열+사전 인코딩 경량 인덱스) ↔ data.js(11.7MB, 100% 호환 유지)
   - 크기 절감, ?v= 내용 해시·스크립트 순서, expandLiteRows → computeFlexReport 결과가
     FULL_ROWS와 완전히 같은지 quickjs로 검증
3) 단지 상세 15,000개 `같은 예산 주변 TOP 3` 내부 링크 + compare_link 정적 공유 미리보기
   - 같은 구/군 우선·±20% 근접·자신 제외, 실제 존재하는 /apt/{cid}.html로만 연결
   - /compare/{reg}-{mode}[-{grade}] 정적 페이지·등급별 OG 카드 PNG(1200x630)와
     buildFlexCompareLink 경로 검증
"""
import gzip
import json
import os
import re
import struct
import sys
import unittest
from urllib.parse import parse_qs, unquote, urlparse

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
LIST_DIR = os.path.join(DIST, "list")
COMPARE_DIR = os.path.join(DIST, "compare")
OG_DIR = os.path.join(DIST, "og")


def _png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    assert head[:8] == b"\x89PNG\r\n\x1a\n", path
    w, h = struct.unpack(">II", head[16:24])
    return w, h


def _load_full_rows():
    with open(os.path.join(DIST, "data.js"), encoding="utf-8") as f:
        raw = f.read()
    assert raw.startswith("window.FULL_ROWS=")
    end = raw.rindex(";if(window.onFullRowsLoaded)")
    return json.loads(raw[len("window.FULL_ROWS="):end])


def _load_lite_payload():
    with open(os.path.join(DIST, "data-lite.js"), encoding="utf-8") as f:
        raw = f.read()
    assert raw.startswith("window.LITE_DATA=")
    end = raw.rindex(";if(window.onLiteRowsLoaded)")
    return json.loads(raw[len("window.LITE_DATA="):end])


class LandingPageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pages = bs.build_landing_combos()
        cls.slugs = sorted(bs.landing_slug(c["region"], c["budget"], c["first"]) for c in cls.pages)
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.index_html = f.read()
        with open(os.path.join(DIST, "sitemap.xml"), encoding="utf-8") as f:
            cls.sitemap = f.read()

    def test_landing_page_count_and_slugs_in_range(self):
        self.assertEqual(len(self.slugs), 29)  # 25 일반 + 4 생애최초
        self.assertEqual(len(set(self.slugs)), 29)
        files = sorted(f[:-5] for f in os.listdir(LIST_DIR) if f.endswith(".html"))
        self.assertEqual(files, self.slugs)
        for slug in ("seoul-1eok", "seoul-2eok", "seoul-3eok", "seoul-5eok", "seoul-7eok",
                     "gyeonggi-3eok", "incheon-2eok", "busan-2eok", "daegu-2eok", "all-3eok",
                     "seoul-3eok-first", "gyeonggi-3eok-first", "busan-2eok-first", "all-3eok-first"):
            self.assertIn(slug, files)

    def test_no_thin_duplicate_budget_pages_per_region(self):
        # 같은 지역에서 예산을 올려도 매칭 단지가 사실상 그대로인 조합은 만들지 않는다
        self.assertNotIn("incheon-5eok", self.slugs)
        self.assertNotIn("incheon-7eok", self.slugs)
        self.assertNotIn("daegu-5eok", self.slugs)
        self.assertNotIn("daegu-7eok", self.slugs)
        self.assertNotIn("busan-7eok", self.slugs)
        # 각 일반 페이지의 매칭 수는 모두 다르다
        counts = []
        for c in self.pages:
            if c["first"]:
                continue
            slug = bs.landing_slug(c["region"], c["budget"], False)
            with open(os.path.join(LIST_DIR, slug + ".html"), encoding="utf-8") as f:
                html = f.read()
            m = re.search(r"<span>매칭 단지</span><strong>([\d,]+)곳</strong>", html)
            self.assertIsNotNone(m, slug)
            counts.append((slug, int(m.group(1).replace(",", ""))))
        by_region = {}
        for slug, cnt in counts:
            rk = slug.split("-")[0]
            by_region.setdefault(rk, []).append(cnt)
        for rk, arr in by_region.items():
            self.assertEqual(len(arr), len(set(arr)), f"{rk} 예산별 매칭 단지 수가 겹칩니다: {arr}")

    def test_landing_html_meta_cta_and_cross_links_seoul_3eok(self):
        with open(os.path.join(LIST_DIR, "seoul-3eok.html"), encoding="utf-8") as f:
            html = f.read()
        title = re.search(r"<title>(.*?)</title>", html).group(1)
        desc = re.search(r'<meta name="description" content="(.*?)">', html).group(1)
        og_title = re.search(r'<meta property="og:title" content="(.*?)">', html).group(1)
        og_desc = re.search(r'<meta property="og:description" content="(.*?)">', html).group(1)
        og_img = re.search(r'<meta property="og:image" content="(.*?)">', html).group(1)
        og_alt = re.search(r'<meta property="og:image:alt" content="(.*?)">', html).group(1)
        tw_card = re.search(r'<meta name="twitter:card" content="(.*?)">', html).group(1)
        canonical = re.search(r'<link rel="canonical" href="(.*?)">', html).group(1)
        self.assertEqual(canonical, "https://apt-radar-5gh.pages.dev/list/seoul-3eok")
        self.assertEqual(og_title, title)
        self.assertEqual(og_desc, desc)
        self.assertIn("서울", title)
        self.assertIn("3억", title)
        self.assertIn("175곳", title)
        self.assertTrue(title.endswith("| 내집컷"))
        self.assertIn("서울", desc)
        self.assertIn("3억", desc)
        self.assertIn("175", desc)
        self.assertEqual(og_img, "https://apt-radar-5gh.pages.dev/og/list-cover.png")
        self.assertIn("서울 3억", og_alt)
        self.assertEqual(tw_card, "summary_large_image")
        self.assertIn('name="robots" content="index,follow,max-image-preview:large"', html)
        # CTA: 텍스트 그대로 + 메인 앱 실거주 조건·예산 프리필 + UTM
        self.assertIn("내 정확한 등급·성적표 계산하기", html)
        cta = re.search(r'id="listTierCta" href="([^"]+)"', html).group(1).replace("&amp;", "&")
        qs = parse_qs(urlparse(cta).query)
        self.assertEqual(qs["mode"], ["LIVE"])
        self.assertEqual(qs["reg"], ["SEOUL"])
        self.assertEqual(qs["cash"], ["30000"])
        self.assertEqual(qs["goal"], ["MAX"])
        self.assertEqual(qs["houses"], ["1"])
        self.assertEqual(qs["hh300"], ["1"])
        self.assertEqual(qs["inc"], ["0"])
        self.assertEqual(qs["first"], ["0"])
        self.assertEqual(qs["utm_source"], ["seo_list"])
        self.assertEqual(qs["utm_campaign"], ["budget_region_landing"])
        # 예산·소득·LTV 기준 안내(최신 LTV 정책 문구)
        for needle in ("비규제 70%", "규제지역(토허제) 40%", "생애최초", "지방 비규제 80%(최대 6억)",
                       "수도권·규제지역 70%(시가별 6/4/2억", "2주택 비규제 60%", "연소득 제한 없음",
                       "300세대 이상"):
            self.assertIn(needle, html)
        # 내부 교차 링크: 같은 지역 다른 예산 + 다른 지역 같은 예산 + 생애최초 페이지
        for href in ("/list/seoul-1eok", "/list/seoul-2eok", "/list/seoul-5eok", "/list/seoul-7eok",
                     "/list/gyeonggi-3eok", "/list/incheon-3eok", "/list/busan-3eok", "/list/daegu-3eok",
                     "/list/all-3eok", "/list/seoul-3eok-first", "/"):
            self.assertIn(f'href="{href}"', html)
        # 대표 단지 20개가 실제 상세 페이지(/apt/{cid}.html)로 연결
        links = re.findall(r'class="apt" href="/apt/([^"]+)\.html"', html)
        self.assertEqual(len(links), 20)
        for cid in links:
            self.assertTrue(os.path.exists(os.path.join(DIST, "apt", unquote(cid) + ".html")), cid)

    def test_landing_first_home_page_cta_and_callout(self):
        with open(os.path.join(LIST_DIR, "seoul-3eok-first.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertIn("생애최초 서울 3억", html)
        self.assertIn("482곳", html)
        cta = re.search(r'id="listTierCta" href="([^"]+)"', html).group(1).replace("&amp;", "&")
        qs = parse_qs(urlparse(cta).query)
        self.assertEqual(qs["first"], ["1"])
        self.assertEqual(qs["houses"], ["1"])
        self.assertEqual(qs["cash"], ["30000"])
        self.assertEqual(qs["utm_source"], ["seo_list"])
        # 일반 기준 페이지로 되돌아가는 링크
        self.assertIn('href="/list/seoul-3eok"', html)

    def test_landing_counts_match_main_app_formula_for_all_pages(self):
        rows = _load_full_rows()
        metrics = []
        for r in rows:
            sale = float(r[6] or 0)
            if sale <= 0:
                continue
            area = float(r[25] or 0)
            area_arg = area if area > 0 else 84
            toheo = int(r[26] or 0) == 1
            bg = bs.calc_real_burden_man(sale, area_arg, toheo, r[1], houses=1, first_home=0, income_man=0, mode="LIVE")
            bf = bs.calc_real_burden_man(sale, area_arg, toheo, r[1], houses=1, first_home=1, income_man=0, mode="LIVE")
            metrics.append((r[1], r[2], int(r[5] or 0), bg, bf))
        for c in self.pages:
            rk, budget, first = c["region"], c["budget"], c["first"]
            cnt = sum(1 for (grp, sgg, hh, bg, bf) in metrics
                      if hh >= 300 and bs.landing_region_match(grp, sgg, rk)
                      and (bf if first else bg) > 0 and (bf if first else bg) <= budget)
            slug = bs.landing_slug(rk, budget, first)
            with open(os.path.join(LIST_DIR, slug + ".html"), encoding="utf-8") as f:
                html = f.read()
            m = re.search(r"<span>매칭 단지</span><strong>([\d,]+)곳</strong>", html)
            self.assertIsNotNone(m, slug)
            self.assertEqual(int(m.group(1).replace(",", "")), cnt, slug)

    def test_sitemap_has_all_landing_and_detail_urls(self):
        for slug in self.slugs:
            self.assertIn(f"<loc>https://apt-radar-5gh.pages.dev/list/{slug}</loc>", self.sitemap)
        self.assertEqual(self.sitemap.count("<url>"), 15001 + len(self.slugs))  # 홈 + 상세 15,000 + 랜딩 29
        self.assertNotIn("/compare/", self.sitemap)  # 공유 미리보기 페이지는 noindex·sitemap 제외

    def test_index_footer_links_representative_landing_pages(self):
        footer = self.index_html[self.index_html.index('<footer class="seo-links"'):]
        footer = footer[:footer.index("</footer>")]
        self.assertIn("예산 × 지역으로 먼저 찾아보기", footer)
        links = re.findall(r'<a class="seo-link" href="([^"]+)">([^<]+)</a>', footer)
        self.assertEqual(len(links), 8)
        hrefs = [h for h, _ in links]
        for slug in ("seoul-3eok", "seoul-5eok", "gyeonggi-3eok", "incheon-2eok",
                     "busan-2eok", "daegu-2eok", "all-3eok", "seoul-3eok-first"):
            self.assertIn(f"/list/{slug}", hrefs)
        with open(os.path.join(REPO_ROOT, "build_site.py"), encoding="utf-8-sig") as f:
            source = f.read()
        self.assertIn(".seo-links {{", source)

    def test_landing_region_classifier_matches_prefix_rules(self):
        self.assertTrue(bs.landing_region_match("METRO", "수원시 영통구", "gyeonggi"))
        self.assertTrue(bs.landing_region_match("METRO", "성남시 분당구", "gyeonggi"))
        self.assertFalse(bs.landing_region_match("METRO", "부평구", "gyeonggi"))
        self.assertTrue(bs.landing_region_match("METRO", "부평구", "incheon"))
        self.assertTrue(bs.landing_region_match("METRO", "연수구", "incheon"))
        self.assertFalse(bs.landing_region_match("METRO", "수원시 영통구", "incheon"))
        self.assertTrue(bs.landing_region_match("DAEGU", "수성구", "daegu"))
        self.assertFalse(bs.landing_region_match("SEOUL", "강남구", "gyeonggi"))
        self.assertTrue(bs.landing_region_match("LOCAL", "의창구", "all"))


class DataLiteTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.index_html = f.read()
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            cls.app = f.read()
        with open(os.path.join(DIST, "data.js"), "rb") as f:
            cls.data_bytes = f.read()
        with open(os.path.join(DIST, "data-lite.js"), "rb") as f:
            cls.lite_bytes = f.read()
        cls.payload = _load_lite_payload()
        cls.full_rows = _load_full_rows()

    def test_lite_size_and_cache_busting_script_order(self):
        self.assertLess(len(self.lite_bytes), len(self.data_bytes) * 0.35,
                        f"data-lite({len(self.lite_bytes):,})가 data.js({len(self.data_bytes):,})의 35%를 넘습니다")
        lite_text = self.lite_bytes.decode("utf-8")
        self.assertIn("window.LITE_DATA=", lite_text)
        self.assertTrue(lite_text.endswith(";if(window.onLiteRowsLoaded)window.onLiteRowsLoaded();"))
        m_lite = re.search(r'<script src="data-lite\.js\?v=([0-9a-f]{10})" defer[^>]*></script>', self.index_html)
        m_data = re.search(r'<script src="data\.js\?v=([0-9a-f]{10})" defer', self.index_html)
        self.assertIsNotNone(m_lite, "index.html data-lite.js?v=내용해시 스크립트 태그 필요")
        self.assertIsNotNone(m_data, "index.html data.js?v=내용해시 스크립트 태그 필요")
        self.assertEqual(m_lite.group(1), bs.asset_version(lite_text))
        self.assertEqual(m_data.group(1), bs.asset_version(self.data_bytes.decode("utf-8")))
        # data-lite가 먼저 실행되고, data.js는 경량 인덱스 렌더 뒤 비동기로 받는다
        self.assertLess(self.index_html.index('src="data-lite.js'), self.index_html.index('src="data.js'))
        self.assertIn('onerror="window.onFullRowsFailed&&window.onFullRowsFailed()"', self.index_html)
        data_tag = self.index_html[self.index_html.index('src="data.js'):]
        data_tag = data_tag[:data_tag.index(">")]
        self.assertIn('type="text/plain"', data_tag)
        self.assertIn('id="fullDataLazy"', data_tag)
        for needle in (
            "function expandLiteRows()",
            "window.onLiteRowsLoaded = function()",
            "window.onLiteRowsFailed = function() { loadFullDataScript(); };",
            "function loadFullDataScript()",
            'document.getElementById("fullDataLazy")',
            "s.async = true;",
            "loadFullDataScript();",
        ):
            self.assertIn(needle, self.app)
        if esprima is not None:
            esprima.parseScript(self.app)

    def test_lite_payload_preserves_all_card_fields_and_order(self):
        p = self.payload
        self.assertEqual(p["n"], len(self.full_rows))
        col, dic = p["col"], p["dict"]
        field_map = {"g": 1, "s": 2, "e": 3, "sig": 17, "t1": 18, "t2": 19, "warn": 21, "rtd": 23, "ym": 27}
        num_map = {"hh": 5, "sale": 6, "lease": 7, "j": 8, "gap": 9, "score": 13, "rta": 24, "area": 25, "to": 26}
        for i, r in enumerate(self.full_rows):
            self.assertEqual(str(col["cid"][i]), str(r[0]))
            self.assertEqual(col["nm"][i], str(r[4] or ""))
            for name, ci in field_map.items():
                self.assertEqual(dic[name][col[name][i]], str(r[ci] if r[ci] is not None else ""))
            for name, ci in num_map.items():
                self.assertAlmostEqual(float(col[name][i]), float(r[ci] or 0), places=1, msg=f"{name} row {i}")

    def test_omitted_detail_fields_are_not_needed_for_first_screen_calc(self):
        # expandLiteRows가 만드는 29칸 모양: 상세 시트 전용 필드(10,11,12,14,15,16,20,22,28)만 null
        app = bs.APP_JS_CODE
        start = app.index("function expandLiteRows() {")
        body = app[start:app.index("window.onLiteRowsLoaded = function()", start)]
        row_src = body[body.index("out[i] = ["):body.index("];", body.index("out[i] = ["))]
        slots = [x.strip() for x in row_src[len("out[i] = ["):].split(",")]
        self.assertEqual(len(slots), 29)
        for idx in (10, 11, 12, 14, 15, 16, 20, 22, 28):
            self.assertEqual(slots[idx], "null", f"expandLiteRows[{idx}]는 null이어야 합니다")

    @unittest.skipIf(quickjs is None, "quickjs 없음")
    def test_expand_lite_rows_shape_and_callback(self):
        rows_sample = [
            ["101", "SEOUL", "강남구", "역삼동", "테스트1", 500, 85000, 55000, 64.7, 30000,
             25500, 2494, 374, 72, 10, 10, 5, "DROP", "시세 대비 -3.0%", "급매 실거래", "사유",
             "YELLOW", "주의", "2026.12.01", 82000, 84.9, 1, "2015.01", []],
            ["RT_부산_테스트2", "BUSAN", "해운대구", "중동", "테스트2", 0, 50000, 0, 0.0, 0,
             30000, 1500, 220, 10, 0, 0, 0, "RT_ONLY", "KB 시세 없음", "최근 실거래 1건", "실거래 기준",
             "", "", "", 0, 75.0, 0, "신축·실거래", []],
        ]
        lite_js = bs.build_lite_data_js(rows_sample)
        ctx = quickjs.Context()
        ctx.eval("var window = {}; window.__called = 0; window.onLiteRowsLoaded = function(){ window.__called++; };")
        ctx.eval("var document = { getElementById: function(){ return null; }, querySelectorAll: function(){ return []; } };")
        ctx.eval(lite_js)
        self.assertEqual(ctx.eval("window.__called"), 1)
        app = bs.APP_JS_CODE
        s = app.index("function expandLiteRows() {")
        e = app.index("window.onLiteRowsLoaded = function() {", s)
        ctx.eval(app[s:e])
        out = json.loads(ctx.eval("JSON.stringify(expandLiteRows())"))
        self.assertEqual(len(out), 2)
        for i, (row, exp) in enumerate(zip(out, rows_sample)):
            self.assertEqual(len(row), 29)
            self.assertEqual(row[0], str(exp[0]))
            self.assertEqual(row[1], exp[1])
            self.assertEqual(row[2], exp[2])
            self.assertEqual(row[3], exp[3])
            self.assertEqual(row[4], exp[4])
            self.assertEqual(row[5], exp[5])
            self.assertEqual(row[6], exp[6])
            self.assertEqual(row[7], exp[7])
            self.assertAlmostEqual(row[8], exp[8], places=1)
            self.assertEqual(row[9], exp[9])
            self.assertEqual(row[13], exp[13])
            self.assertEqual(row[17], exp[17])
            self.assertEqual(row[18], exp[18])
            self.assertEqual(row[19], exp[19])
            self.assertEqual(row[21], exp[21])
            self.assertEqual(row[23], exp[23])
            self.assertEqual(row[24], exp[24])
            self.assertAlmostEqual(row[25], exp[25], places=1)
            self.assertEqual(row[26], exp[26])
            self.assertEqual(row[27], exp[27])
            for idx in (10, 11, 12, 14, 15, 16, 20, 22, 28):
                self.assertIsNone(row[idx], f"row[{idx}]는 null이어야 합니다")
            self.assertEqual(row[28], None)

    @unittest.skipIf(quickjs is None, "quickjs 없음")
    def test_compute_flex_report_identical_between_lite_and_full_rows(self):
        app = bs.APP_JS_CODE

        def _ex(a, b):
            s = app.index(a)
            return app[s:app.index(b, s)]

        harness = r'''
        var window = {};
        var document = { getElementById: function(){ return null; }, querySelectorAll: function(){ return []; } };
        var curMode = "LIVE", curRegion = "ALL", curCash = 30000, curHouses = 1, curFirstHome = 0, curIncome = 10000;
        var curGoal = "MAX", curHh300 = true, curNetMonthly = 0, curView = "FILTER";
        var isFullLoaded = false, isLiteLoaded = false;
        var ROWS = [];
        var ROW_MAP = new Map();
        function rebuildMap() {}
        function updateSggOptions() {}
        function renderAll() {}
        '''
        ctx = quickjs.Context()
        ctx.eval(harness)
        for a, b in [
            ("function filterRegionLabel(r) {", "function filterHouseLabel(h) {"),
            ("function fmtEok(m) {", "function fmtBuiltYear(ym) {"),
            ("// ── 주택 보유·구입 조건별 LTV·한도 정책", "function syncFirstHomeBtn() {"),
            ("function calcRealCashInfo(d, mode) {", "function addExtraCash(addMan) {"),
            ("function sanitizeCond(c) {", "function eligibleUnder(cond) {"),
            ("function calcPMTMan(loanMan, annualRatePct, years) {", "// ── 1단계 내 조건 등급표 카드 ──"),
            ("// ── 1단계 내 조건 등급표 카드 ──", "function applyTypeToRow(d, idx) {"),
            ("var REGION_GYEONGGI_PREFIXES", "function updateSggOptions() {"),
            ("function expandLiteRows() {", "window.onLiteRowsLoaded = function() {"),
        ]:
            ctx.eval(_ex(a, b))
        with open(os.path.join(DIST, "data-lite.js"), encoding="utf-8") as f:
            lite_js = f.read()
        with open(os.path.join(DIST, "data.js"), encoding="utf-8") as f:
            full_js = f.read()
        ctx.eval("window.onLiteRowsLoaded = function(){};")
        ctx.eval(lite_js)
        ctx.eval("ROWS = expandLiteRows(); isLiteLoaded = true; __flexCache = { rowsRef: null, key: '', report: null };")
        conds = [
            '({mode:"LIVE", reg:"ALL", cash:30000, houses:1, first:0, inc:0, goal:"MAX", hh300:true})',
            '({mode:"LIVE", reg:"SEOUL", cash:30000, houses:1, first:0, inc:0, goal:"MAX", hh300:true})',
            '({mode:"LIVE", reg:"SEOUL", cash:30000, houses:1, first:1, inc:0, goal:"MAX", hh300:true})',
            '({mode:"LIVE", reg:"GYEONGGI", cash:30000, houses:1, first:0, inc:0, goal:"MAX", hh300:true})',
            '({mode:"LIVE", reg:"INCHEON", cash:20000, houses:1, first:0, inc:0, goal:"MAX", hh300:true})',
            '({mode:"LIVE", reg:"BUSAN", cash:20000, houses:1, first:1, inc:0, goal:"MAX", hh300:true})',
            '({mode:"GAP", reg:"BUSAN", cash:5000, houses:1, first:0, inc:0, goal:"REBOUND", hh300:true})',
            '({mode:"LIVE", reg:"ALL", cash:50000, houses:1, first:0, inc:8000, goal:"SAFE", hh300:false})',
        ]
        js_tpl = ('JSON.stringify((function(){ var r = computeFlexReport(%s); return r ? '
                  '{grade:r.grade, topPct:r.topPct, eligibleCount:r.eligibleCount, total:r.total, '
                  'regionTotal:r.regionTotal, nationalPct:r.nationalPct, positives:r.positives, '
                  'location:r.location, reachEm:r.reachEm} : null; })())')

        def _run():
            return [json.loads(ctx.eval(js_tpl % c)) for c in conds]

        lite_res = _run()
        ctx.eval("window.onFullRowsLoaded = function(){};")
        ctx.eval(full_js)
        ctx.eval("ROWS = window.FULL_ROWS; isLiteLoaded = false; isFullLoaded = true; __flexCache = { rowsRef: null, key: '', report: null };")
        full_res = _run()
        for c, a, b in zip(conds, lite_res, full_res):
            self.assertIsNotNone(a, c)
            self.assertEqual(a, b, f"data-lite와 data.js 등급표 결과가 달라졌습니다: {c}")


class NearbyTop3Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sample = {
            "cid": "100", "nm": "기준단지", "sgg": "송파구", "emd": "잠실동", "hh": 1000,
            "group": "SEOUL", "j_ratio": 60.0, "gap_man": 20000,
            "rep": {"sale_avg": 100000, "lease_avg": 60000, "area": 84.9},
        }

    def _mk(self, cid, sale, sgg="송파구", grp="SEOUL", emd="잠실동", nm=None):
        return {"cid": cid, "nm": nm or f"단지{cid}", "sgg": sgg, "emd": emd, "hh": 800, "group": grp,
                "j_ratio": 60.0, "gap_man": 20000,
                "rep": {"sale_avg": sale, "lease_avg": sale * 0.6, "area": 84.9}}

    def test_prefers_same_sgg_within_20_percent_excludes_self(self):
        items = [self.sample] + [
            self._mk("1", 95000), self._mk("2", 110000, sgg="강동구"), self._mk("3", 102000),
            self._mk("4", 88000, sgg="강동구"), self._mk("5", 200000),
            self._mk("6", 120000, sgg="송파구"), self._mk("7", 50000, grp="BUSAN", sgg="해운대구"),
        ]
        idx = bs.build_nearby_index(items)
        top = bs.find_nearby_top3(self.sample, idx)
        self.assertEqual(len(top), 3)
        cids = [n["item"]["cid"] for n in top]
        self.assertNotIn("100", cids)
        # 같은 구(송파구) 5% 이내 2곳이 먼저: 102000(+2%), 95000(-5%)
        self.assertEqual(cids[:2], ["3", "1"])
        self.assertTrue(all(n["same_sgg"] for n in top[:2]))
        # 3번째는 같은 시/도 ±20% 중 가까운 120000(+20%) 또는 강동구 88000
        self.assertIn(cids[2], ("6", "4", "2"))
        self.assertLessEqual(abs(top[2]["diff_ratio"]), 0.20)
        for n in top:
            self.assertIn(n["item"]["group"], ("SEOUL", "BUSAN"))

    def test_falls_back_to_same_group_nearest_when_no_close_price(self):
        items = [self.sample] + [
            self._mk("1", 40000), self._mk("2", 180000), self._mk("3", 30000),
            self._mk("4", 50000, grp="BUSAN", sgg="해운대구"), self._mk("5", 90000, grp="BUSAN", sgg="해운대구"),
        ]
        idx = bs.build_nearby_index(items)
        top = bs.find_nearby_top3(self.sample, idx)
        self.assertEqual(len(top), 3)
        # 같은 시/도(서울) 단지가 전국(부산)보다 먼저 채워진다
        cids = [n["item"]["cid"] for n in top]
        self.assertEqual(set(cids), {"1", "2", "3"})

    def test_nationwide_fallback_when_group_has_too_few(self):
        items = [self.sample] + [
            self._mk("1", 101000, grp="BUSAN", sgg="해운대구"),
            self._mk("2", 99000, grp="BUSAN", sgg="해운대구"),
            self._mk("3", 105000, grp="DAEGU", sgg="수성구"),
        ]
        idx = bs.build_nearby_index(items)
        top = bs.find_nearby_top3(self.sample, idx)
        self.assertEqual(len(top), 3)
        self.assertEqual([n["item"]["cid"] for n in top], ["1", "2", "3"])

    def test_render_detail_html_includes_nearby_only_when_given(self):
        plain = bs.render_detail_html(self.sample)
        self.assertNotIn('id="nearbyTop3"', plain)
        idx = bs.build_nearby_index([self.sample, self._mk("1", 98000), self._mk("2", 103000), self._mk("3", 97000)])
        top = bs.find_nearby_top3(self.sample, idx)
        html = bs.render_detail_html(self.sample, nearby=top)
        self.assertIn('id="nearbyTop3"', html)
        self.assertIn("같은 예산 주변 TOP 3", html)
        self.assertEqual(len(re.findall(r'class="nb-item" href="/apt/[^"]+\.html"', html)), 3)
        self.assertNotIn('href="/apt/100.html"', html)  # 자신 제외
        self.assertIn("같은 구", html)
        self.assertIn("전용 84.9㎡ (약 34평형)", html)
        self.assertIn("매매 9억 8,000만", html)
        self.assertIn("2.0% · 2,000만 낮음", html)

    def test_built_detail_pages_have_three_valid_nearby_links(self):
        apt_dir = os.path.join(DIST, "apt")
        files = [f for f in os.listdir(apt_dir) if f.endswith(".html")]
        self.assertEqual(len(files), 15000)
        checked = 0
        for fname in files[::30] + ["32148.html"]:  # 500개 표본 + 대표 페이지
            with open(os.path.join(apt_dir, fname), encoding="utf-8") as f:
                html = f.read()
            self.assertIn('id="nearbyTop3"', html, fname)
            self.assertIn("같은 예산 주변 TOP 3", html, fname)
            links = re.findall(r'class="nb-item" href="/apt/([^"]+)\.html"', html)
            self.assertEqual(len(links), 3, fname)
            self_d = fname[:-5]
            for l in links:
                d = unquote(l)
                self.assertNotEqual(d, self_d)
                self.assertTrue(os.path.exists(os.path.join(apt_dir, d + ".html")), f"{fname} -> {d}")
            checked += 1
        self.assertGreater(checked, 400)
        # 전체 15,000개 페이지 적용 건수
        applied = 0
        for fname in files:
            with open(os.path.join(apt_dir, fname), encoding="utf-8") as f:
                if 'id="nearbyTop3"' in f.read():
                    applied += 1
        self.assertEqual(applied, 15000)


class CompareSharePreviewTest(unittest.TestCase):
    def test_compare_share_pages_and_og_cards_exist(self):
        files = sorted(f[:-5] for f in os.listdir(COMPARE_DIR) if f.endswith(".html"))
        # 11개 지역 × 2개 모드 × (기본 + S/A/B/C/D 5등급) = 132
        self.assertEqual(len(files), len(bs.COMPARE_REGIONS) * len(bs.COMPARE_MODES) * (1 + len(bs.COMPARE_GRADES)))
        for slug in ("all-live", "seoul-live", "seoul-live-s", "busan-gap-d", "incheon-live-b", "gyeonggi-live-a"):
            self.assertIn(slug, files)
        for g in ("default", "s", "a", "b", "c", "d"):
            p = os.path.join(OG_DIR, f"compare-{g}.png")
            self.assertTrue(os.path.exists(p), p)
            self.assertEqual(_png_size(p), (1200, 630))
            self.assertGreater(os.path.getsize(p), 20000)
        p = os.path.join(OG_DIR, "list-cover.png")
        self.assertEqual(_png_size(p), (1200, 630))

    def test_compare_share_page_og_meta_and_redirect(self):
        with open(os.path.join(COMPARE_DIR, "seoul-live-s.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertIn("<title>내집컷 S등급 도전장 · 서울 실거주</title>", html)
        og_title = re.search(r'<meta property="og:title" content="(.*?)">', html).group(1)
        og_desc = re.search(r'<meta property="og:description" content="(.*?)">', html).group(1)
        og_img = re.search(r'<meta property="og:image" content="(.*?)">', html).group(1)
        og_alt = re.search(r'<meta property="og:image:alt" content="(.*?)">', html).group(1)
        canonical = re.search(r'<link rel="canonical" href="(.*?)">', html).group(1)
        self.assertEqual(og_title, "내집컷 S등급 도전장 · 서울 실거주")
        self.assertIn("서울 실거주", og_desc)
        self.assertIn("S등급", og_desc)
        self.assertEqual(og_img, "https://apt-radar-5gh.pages.dev/og/compare-s.png")
        self.assertIn("S등급 조건 비교 카드", og_alt)
        self.assertEqual(canonical, "https://apt-radar-5gh.pages.dev/compare/seoul-live-s")
        self.assertIn('name="twitter:card" content="summary_large_image"', html)
        self.assertIn('name="robots" content="noindex,follow"', html)
        # 브라우저에서는 공유 링크의 쿼리(utm 포함)를 그대로 들고 메인 앱으로 이동
        self.assertIn('location.replace("/" + q + (location.hash || ""));', html)
        self.assertIn("utm_campaign=compare_link", html)
        with open(os.path.join(COMPARE_DIR, "seoul-live.html"), encoding="utf-8") as f:
            base_html = f.read()
        self.assertIn("서울 실거주 조건 비교 · 내집컷 등급 대결", base_html)
        self.assertEqual(re.search(r'<meta property="og:image" content="(.*?)">', base_html).group(1),
                         "https://apt-radar-5gh.pages.dev/og/compare-default.png")

    def test_compare_link_builder_points_to_static_condition_grade_page(self):
        app = bs.APP_JS_CODE
        start = app.index("function buildFlexCompareLink(cond)")
        body = app[start:app.index("function buildFlexCompareText", start)]
        self.assertIn('var g = (arguments.length > 1 && arguments[1]) ? String(arguments[1]).toUpperCase().replace(/[^SABCD]/g, "") : "";', body)
        self.assertIn('FLEX_COMPARE_URL_BASE + "compare/" + slug + "?" + parts.join("&")', body)
        self.assertIn("buildFlexCompareLink(cond, r.grade)", app)
        for forbidden in ("cash", "inc", "net", "houses", "live_cash"):
            self.assertNotIn(forbidden, body)
        if esprima is not None:
            esprima.parseScript(app)

    @unittest.skipIf(quickjs is None, "quickjs 없음")
    def test_compare_link_runtime_with_and_without_grade(self):
        app = bs.APP_JS_CODE
        s = app.index("function sanitizeCond(c) {")
        e = app.index("function shortCashText(v) {", s)
        ctx = quickjs.Context()
        ctx.eval("var FLEX_COMPARE_URL_BASE = 'https://apt-radar-5gh.pages.dev/';")
        ctx.eval(app[s:e])
        ctx.eval(app[app.index("function buildFlexCompareLink(cond)"):app.index("function buildFlexCompareText")])
        with_grade = ctx.eval('buildFlexCompareLink({ mode: "LIVE", reg: "SEOUL", cash: 12345, inc: 6789, goal: "MAX", hh300: true }, "S")')
        without = ctx.eval('buildFlexCompareLink({ mode: "GAP", reg: "BUSAN", goal: "REBOUND", hh300: false })')
        u1, u2 = urlparse(with_grade), urlparse(without)
        self.assertEqual(u1.path, "/compare/seoul-live-s")
        self.assertEqual(u2.path, "/compare/busan-gap")
        self.assertEqual(sorted(parse_qs(u1.query).keys()), ["goal", "hh300", "mode", "reg", "utm_campaign", "utm_source"])
        self.assertNotIn("12345", with_grade)
        self.assertNotIn("6789", with_grade)
        # 링크가 가리키는 정적 페이지가 실제 dist에 존재
        self.assertTrue(os.path.exists(os.path.join(COMPARE_DIR, "seoul-live-s.html")))
        self.assertTrue(os.path.exists(os.path.join(COMPARE_DIR, "busan-gap.html")))
        for u in (u1, u2):
            self.assertTrue(os.path.exists(os.path.join(OG_DIR, "compare-s.png")))


class BrandLogoPerfTest(unittest.TestCase):
    def test_logo_assets_optimized_and_compatible(self):
        png = os.path.join(DIST, "brand_logo.png")
        webp = os.path.join(DIST, "brand_logo.webp")
        self.assertTrue(os.path.exists(png))
        self.assertTrue(os.path.exists(webp))
        png_size = os.path.getsize(png)
        webp_size = os.path.getsize(webp)
        self.assertLess(png_size, 400 * 1024, f"brand_logo.png {png_size:,} bytes")
        self.assertLess(webp_size, 60 * 1024, f"brand_logo.webp {webp_size:,} bytes")
        self.assertEqual(_png_size(png), (1200, 610))
        with open(webp, "rb") as f:
            head = f.read(16)
        self.assertEqual(head[:4], b"RIFF")
        self.assertEqual(head[8:12], b"WEBP")
        # 원본(3,985,644 bytes) 대비 90% 이상 절감
        self.assertLess(png_size + webp_size, 3985644 * 0.1)
        # 루트 원본도 최적화된 같은 파일(빌드가 그대로 복사)
        with open(os.path.join(REPO_ROOT, "brand_logo.png"), "rb") as f1, open(png, "rb") as f2:
            self.assertEqual(f1.read(), f2.read())


if __name__ == "__main__":
    unittest.main()
