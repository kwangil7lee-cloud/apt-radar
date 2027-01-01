# -*- coding: utf-8 -*-
"""66행: 홈 1줄 신호등 바 → 전국 16개 시·도 신호등 지도 (19호기 housing_signal.v1) 검증.

실행: python3 -m unittest tests.test_housing_signal_map -v  (저장소 루트에서)

- 정적: dist/index.html · dist/app.js · build_site.py · functions/api/event.js · docs/analytics-events.md
  * 홈: 헤더 아래 36px 1줄 바(#v2aSigBar, onclick="v2aOpenSignal()") — 첫 상태는 '불러오는 중…'(거짓 숫자 없음)
  * 전용 화면 #v2aViewSignal(body[data-v2a-view="signal"]) + body 상태 머신 CSS + 제목 '전국 시·도 신호등 지도'
  * 빌드 스냅샷 <script type="application/json" id="v2aSigSnap"> — 19호기 공개 JSON과 같은 스키마, 45일 지난 스냅샷·깨진 스키마는 거부
  * 외부 CDN·라이브러리 0개(인라인 SVG만), 데이터는 공개 raw.githubusercontent .json 하나
  * 이벤트 signal_bar_click · signal_province_select 허용 목록 + 문서
- 런타임(Playwright, 외부 fetch는 가로채 fixture로 대체):
  * 390·360 홈: 바 높이 24~44px · 한 줄(말줄임 0) · 첫 화면(도크·하단 줄) 그대로 · 히어로 글자 잘림 0
  * 바 클릭 → 지도 화면: 기준월·집계 칩 3개·수도권 확대 3칸·지도 핀 13개+라벨·상세 카드·16개 시·도 전체 리스트·규칙·출처·면책
  * 핀/수도권/리스트 탭 → 상세 카드 갱신 + signal_province_select(region 영문 키, from) · ← 홈 복귀
  * 실시간 fetch가 스냅샷을 덮어쓴다 · 실패 시 스냅샷 유지 · 스냅샷도 없으면 '최신 신호등을 불러오지 못했어요' + 다시 불러오기 성공
  * 묵은 데이터(45일 초과)·깨진 스키마는 쓰지 않는다 · 320·360·390 가로 넘침 0 · 지도 라벨 겹침 0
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
from datetime import datetime, timedelta, timezone

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import build_site as bs  # noqa: E402

try:
    import esprima  # type: ignore
except Exception:  # pragma: no cover
    esprima = None

try:
    from playwright.sync_api import sync_playwright  # type: ignore
except Exception:  # pragma: no cover
    sync_playwright = None

DIST = os.path.join(REPO_ROOT, "dist")
EVENT_JS = os.path.join(REPO_ROOT, "functions", "api", "event.js")
DOC = os.path.join(REPO_ROOT, "docs", "analytics-events.md")
BUILD_SRC = os.path.join(REPO_ROOT, "build_site.py")
FIXTURE = os.path.join(REPO_ROOT, "tests", "fixtures", "housing_signal_sample.json")
SIGNAL_URL = "https://raw.githubusercontent.com/kwangil7lee-cloud/threads-cards/main/data/housing_signal.json"
KST = timezone(timedelta(hours=9))
ORDER = ["서울", "부산", "대구", "인천", "대전", "울산", "세종", "경기", "강원", "충북", "충남", "전북", "전남광주", "경북", "경남", "제주"]


def _fixture():
    with open(FIXTURE, encoding="utf-8") as f:
        return json.load(f)


def _fresh(data):
    """테스트가 언제 돌아도 실시간 데이터로 인식되도록 기준 시각을 지금으로 맞춘 사본."""
    d = json.loads(json.dumps(data, ensure_ascii=False))
    now = datetime.now(KST)
    d["generated_at"] = now.isoformat(timespec="seconds")
    d["published_date"] = now.strftime("%Y.%m.%d")
    return d


def _fresh_index_html(html, keep_snapshot=True):
    """index.html의 내장 스냅샷을 테스트 시점 기준으로 신선하게(또는 제거) 바꾼 사본."""
    m = re.search(r'<script type="application/json" id="v2aSigSnap">(.*?)</script>', html, re.S)
    if not m:
        return html
    if not keep_snapshot:
        return html[:m.start()] + html[m.end():]
    snap = json.loads(m.group(1))
    snap = _fresh(snap)
    raw = json.dumps(snap, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c").replace(">", "\\u003e")
    return html[:m.start()] + '<script type="application/json" id="v2aSigSnap">' + raw + '</script>' + html[m.end():]


def _sub_block(html):
    i = html.index('<!-- ── V2A 전용 서브 화면')
    j = html.index('<!-- 상단 딥 네이비 리서치 콘솔 -->')
    return html[i:j]


def _home_block(html):
    i = html.index('<!-- ── V2A 홈(첫 화면 A안)')
    j = html.index('<!-- ── V2A 전용 서브 화면')
    return html[i:j]


class HousingSignalStaticTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.index = f.read()
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            cls.app = f.read()
        with open(BUILD_SRC, encoding="utf-8-sig") as f:
            cls.src = f.read()
        with open(EVENT_JS, encoding="utf-8") as f:
            cls.event_js = f.read()
        with open(DOC, encoding="utf-8") as f:
            cls.doc = f.read()
        cls.home = _home_block(cls.index)
        cls.sub = _sub_block(cls.index)
        cls.fixture = _fixture()

    def test_app_js_matches_build_and_is_valid_js(self):
        self.assertEqual(self.app, bs.APP_JS_CODE)
        if esprima is not None:
            esprima.parseScript(self.app)

    def test_home_one_line_bar_markup(self):
        home = self.home
        self.assertEqual(home.count('id="v2aSigBar"'), 1)
        self.assertIn('class="v2a-sigbar" id="v2aSigBar" onclick="v2aOpenSignal()"', home)
        self.assertIn('<span class="v2a-sigbar-k">오늘의 신호등</span>', home)
        self.assertIn('<span class="v2a-sigbar-v is-loading" id="v2aSigBarVals">불러오는 중…</span>', home)
        self.assertIn('>지도 보기</span>', home)
        # 헤더 바로 아래 · 히어로·도크보다 위 — 1줄 바 자리
        self.assertLess(home.index("</header>"), home.index('id="v2aSigBar"'))
        self.assertLess(home.index('id="v2aSigBar"'), home.index("id=\"v2aUpdChip\""))
        self.assertLess(home.index('id="v2aSigBar"'), home.index("v2a-hero-first"))
        self.assertLess(home.index('id="v2aSigBar"'), home.index("v2a-dock"))
        # 초기 HTML에는 숫자를 지어내지 않는다(불러오는 중…만)
        bar = home[home.index('id="v2aSigBar"'):home.index("</button>", home.index('id="v2aSigBar"'))]
        self.assertNotIn("유리", bar)
        self.assertNotIn("관망", bar)
        self.assertNotIn("주의", bar)
        self.assertIn(".v2a-sigbar { flex: 0 0 auto; display: flex; align-items: center; gap: 5px; width: 100%; height: 36px;", self.index)
        # 2027-01-02 디자인 피드백 4): 색 점·라벨·숫자가 한 줄 베이스라인 위에서 수직 정렬 일치 — 숫자를 flex 가운데 정렬(인라인-flex)로 두지 않는다
        self.assertIn(".v2a-sigbar-i { display: inline; font-weight: 900; white-space: nowrap; }", self.index)
        self.assertIn('.v2a-sigbar-i::before { content: ""; display: inline-block; width: 6px; height: 6px; border-radius: 50%; margin-right: 3px; vertical-align: middle; }', self.index)
        self.assertIn(".v2a-sigbar-i b { font-weight: 900; font-variant-numeric: tabular-nums; }", self.index)
        self.assertNotIn(".v2a-sigbar-i { display: inline-flex;", self.index)

    def test_snapshot_script_embedded_and_valid(self):
        m = re.search(r'<script type="application/json" id="v2aSigSnap">(.*?)</script>', self.index, re.S)
        self.assertIsNotNone(m, "빌드 스냅샷 #v2aSigSnap 이 index.html에 없습니다")
        snap = json.loads(m.group(1))
        self.assertTrue(bs.housing_signal_snapshot_valid(snap))
        self.assertEqual(snap["schema"], "housing_signal.v1")
        self.assertEqual([p for p in snap["provinces_order"]], ORDER)
        for name in ORDER:
            self.assertIn(name, snap["provinces"])
        # 스냅샷 스크립트는 app.js보다 먼저(부트 때 바로 읽는다)
        self.assertLess(self.index.index('id="v2aSigSnap"'), self.index.index('<script src="app.js?v='))
        # 데이터 안에 '</script>' 조기 종료가 없다
        self.assertNotIn("</script>", m.group(1).lower())

    def test_signal_view_section_and_state_machine_css(self):
        sub = self.sub
        self.assertEqual(sub.count('id="v2aViewSignal"'), 1)
        self.assertIn('<section class="v2a-view" id="v2aViewSignal" aria-label="전국 시·도 신호등 지도">', sub)
        self.assertIn('<div id="v2aSignalBody" class="v2a-sig"><div class="v2a-loading">신호등을 불러오는 중…</div></div>', sub)
        # 뉴스 화면 뒤 · #v2aSub 안(공통 ← 홈 상단 바 #v2aSubBar 사용)
        self.assertLess(sub.index('id="v2aViewNews"'), sub.index('id="v2aViewSignal"'))
        self.assertLess(sub.index('id="v2aSubBar"'), sub.index('id="v2aViewSignal"'))
        self.assertIn('body.v2a-on[data-v2a-view="signal"] #v2aSub { display: block; }', self.index)
        self.assertIn('body.v2a-on[data-v2a-view="signal"] #v2aHome { display: none !important; }', self.index)
        self.assertIn('body[data-v2a-view="signal"] #v2aViewSignal { display: block; }', self.index)
        # 화면 제목
        self.assertIn('signal: "전국 시·도 신호등 지도"', self.app)
        # 기존 화면 제목 계약 유지
        self.assertIn('changes: "오늘의 변동", news: "부동산 뉴스", signal: "전국 시·도 신호등 지도"', self.app)

    def test_new_css_classes_do_not_collide_outside_block(self):
        marker = "/* ══ V2A 전용 서브 화면(42행)"
        i = self.index.find(marker)
        j = self.index.find("</style>", i)
        new_css = self.index[i:j]
        old_css = self.index[:i] + self.index[j:]
        new_cls = set(re.findall(r"\.(v2a-[a-z0-9-]+)", new_css))
        old_cls = set(re.findall(r"\.(v2a-[a-z0-9-]+)", old_css))
        allowed = {"v2a-cta", "v2a-ledger", "v2a-on", "v2a-verdict"}
        self.assertEqual(sorted((new_cls & old_cls) - allowed), [])
        # 66행 신호등 스타일은 전부 새 블록 안(호환 클래스 v2a-on 제외)
        for cls in ("v2a-sigbar", "v2a-sig-mapcard", "v2a-sig-detail", "v2a-sig-row", "v2a-sig-metro", "v2a-sig-chips", "v2a-sig-foot"):
            self.assertIn("." + cls + (" {" if cls == "v2a-sigbar" else ""), new_css)
        # 홈 1줄 바 높이 36px · 지도 크림/네이비/신호색
        self.assertIn("background: #FBF7F0;", new_css)
        self.assertIn(".v2a-sig-dot.is-g { background: #10B981; }", new_css)
        self.assertIn(".v2a-sig-dot.is-y { background: #F59E0B; }", new_css)
        self.assertIn(".v2a-sig-dot.is-r { background: #F43F5E; }", new_css)
        # 모바일 390 한 화면 유지: 히어로 세로 여백 압축(1줄 바 자리)은 기존 글자 크기 규칙을 건드리지 않는다
        self.assertIn(".v2a-hl { margin-top: 8px; font-size: 32px; line-height: 1.3; font-weight: 900; letter-spacing: -1.2px; color: #FFFFFF; word-break: keep-all; }", self.index)
        self.assertIn(".v2a-cta { display: flex; align-items: center; justify-content: center; gap: 8px; width: 100%; height: 56px;", self.index)

    def test_js_contract_no_external_library(self):
        app = self.app
        for needle in [
            'var V2A_SIGNAL_URL = "https://raw.githubusercontent.com/kwangil7lee-cloud/threads-cards/main/data/housing_signal.json";',
            'var V2A_SIGNAL_SCHEMA = "housing_signal.v1";',
            "function v2aSignalBoot()",
            "function v2aSignalFetch(force)",
            "function v2aOpenSignal()",
            "function v2aSignalSelect(name, from)",
            "function v2aSignalViewHtml(d)",
            "function v2aSignalSvg(d, sel)",
            "function v2aSignalDetailHtml(d, name)",
            "function v2aSignalRowHtml(d, name, sel)",
            "function v2aSignalFootHtml(d)",
            "function v2aRenderSignal()",
            'window.radarTrack("signal_bar_click", {})',
            'window.radarTrack("signal_province_select", { region: V2A_SIGNAL_KEYS[name] || "etc", from: src })',
            "최신 신호등을 불러오지 못했어요",
            "숫자는 신호등을 불러온 뒤에만 보여 드려요. 잠시 뒤 다시 시도해 주세요.",
            "fetch(V2A_SIGNAL_URL, { cache: \"no-store\" })",
            'try { v2aSignalBoot(); } catch (e) {}',
            'else if (view === "signal") v2aRenderSignal();',
        ]:
            self.assertIn(needle, app, needle)
        # 인라인 SVG 대한민국 지도 — 외부 CDN·차트 라이브러리 없음
        self.assertIn('viewBox="0 0 358 336" role="group" aria-label="대한민국 16개 시·도 신호등 지도"', app)
        self.assertNotIn("<script src=\"http", self.index)
        self.assertNotIn("cdn.", app.lower())
        self.assertNotIn("d3.js", app.lower())
        # 시·도 영문 키는 이벤트 props 규칙(영소문자·숫자·_)을 통과한다
        m = re.search(r"var V2A_SIGNAL_KEYS = \{(.*?)\};", app)
        self.assertIsNotNone(m)
        keys = re.findall(r':\s*"([^"]+)"', m.group(1))
        self.assertEqual(len(keys), 16)
        for k in keys:
            self.assertRegex(k, r"^[a-z0-9_]{1,32}$")

    def test_event_allowlist_and_docs(self):
        m = re.search(r"const EVENTS = new Set\(\[(.*?)\]\);", self.event_js, re.S)
        events = re.findall(r'"([a-z0-9_]+)"', m.group(1))
        self.assertIn("signal_bar_click", events)
        self.assertIn("signal_province_select", events)
        self.assertIn("이벤트 31개", self.doc)
        for needle in ("`signal_bar_click`", "`signal_province_select`", "housing_signal.json", "`region`", "`from`", "`map`", "`metro`", "`list`"):
            self.assertIn(needle, self.doc, needle)

    def test_snapshot_helpers_validate_and_reject(self):
        fx = self.fixture
        self.assertTrue(bs.housing_signal_snapshot_valid(fx))
        self.assertTrue(bs.housing_signal_snapshot_fresh(fx))
        now = datetime(2026, 12, 30, 22, 0, tzinfo=KST)
        future = now + timedelta(days=46)
        self.assertFalse(bs.housing_signal_snapshot_fresh(fx, now=future))
        # 깨진 스키마·누락 시·도·잘못된 등급은 거부
        bad = json.loads(json.dumps(fx)); bad["schema"] = "housing_signal.v0"
        self.assertFalse(bs.housing_signal_snapshot_valid(bad))
        bad = json.loads(json.dumps(fx)); del bad["provinces"]["제주"]
        self.assertFalse(bs.housing_signal_snapshot_valid(bad))
        bad = json.loads(json.dumps(fx)); bad["provinces"]["서울"]["final_level"] = "x"
        self.assertFalse(bs.housing_signal_snapshot_valid(bad))
        bad = json.loads(json.dumps(fx)); bad["provinces_order"] = bad["provinces_order"][:15]
        self.assertFalse(bs.housing_signal_snapshot_valid(bad))
        # 스냅샷 스크립트 안전 내장: '</script>' 조기 종료 없음(‘<’ 이스케이프), JSON 그대로 복원
        evil = json.loads(json.dumps(fx)); evil["disclaimer"] = "</script><script>alert(1)</script>"
        html = bs.build_signal_snapshot_html(evil)
        self.assertTrue(html.startswith('<script type="application/json" id="v2aSigSnap">'))
        self.assertTrue(html.endswith("</script>\n"))
        inner = html[html.index(">") + 1:html.rindex("</script>")]
        self.assertNotIn("</script>", inner.lower())
        self.assertEqual(json.loads(inner)["disclaimer"], evil["disclaimer"])
        self.assertEqual(bs.build_signal_snapshot_html(None), "")
        # 로컬 파일·네트워크 없이도(None) 빌드가 깨지지 않는다
        self.assertIsNone(bs.load_housing_signal_snapshot(fetch=False))


class _DistHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, code, obj):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/api/"):
            return self._json(404, {"ok": False})
        return super().do_GET()

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n:
            self.rfile.read(n)
        self.send_response(202)
        self.end_headers()


class _ThreadingServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    allow_reuse_address = True
    daemon_threads = True


@unittest.skipIf(sync_playwright is None, "playwright 없음")
class HousingSignalDomTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = _ThreadingServer(("127.0.0.1", 0), functools.partial(_DistHandler, directory=DIST))
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.base = "http://127.0.0.1:%d" % cls.port
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.index = f.read()
        cls.fixture = _fixture()
        cls.pw = sync_playwright().start()
        try:
            cls.browser = cls.pw.chromium.launch()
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

    def _open(self, width=390, height=844, saved=None, signal="ok", snapshot=True, data=None):
        """signal: "ok" 실시간 성공 · "abort" 네트워크 실패 · ("bad", obj) 스키마/묵은 데이터 응답."""
        ctx = self.browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=1,
                                       is_mobile=True, has_touch=True, locale="ko-KR", service_workers="block")
        if saved:
            ctx.add_init_script("try { localStorage.setItem('jikno_saved_condition', %s); } catch (e) {}"
                                % json.dumps(json.dumps(saved, ensure_ascii=False)))
        page = ctx.new_page()
        events = []
        page.route("**/api/event", lambda route: (events.append(route.request.post_data),
                                                   route.fulfill(status=202, content_type="application/json", body='{"stored":true}')))
        html = _fresh_index_html(self.index, keep_snapshot=snapshot)
        page.route("**/index.html", lambda route: route.fulfill(status=200, content_type="text/html; charset=utf-8", body=html))

        state = {"signal": signal}

        def _sig(route):
            mode = state["signal"]
            if mode == "abort":
                return route.abort()
            if isinstance(mode, tuple) and mode[0] == "bad":
                body = json.dumps(mode[1], ensure_ascii=False)
                return route.fulfill(status=200, content_type="application/json", body=body)
            body = json.dumps(_fresh(data or self.fixture), ensure_ascii=False)
            return route.fulfill(status=200, content_type="application/json", body=body)

        page.route(SIGNAL_URL, _sig)
        page.goto(self.base + "/index.html", wait_until="domcontentloaded", timeout=60000)
        page.wait_for_function("document.body.classList.contains('v2a-on')", timeout=30000)
        # 첫 fetch(스냅샷 부트 뒤 실시간 요청)가 성공·실패로 끝날 때까지
        page.wait_for_function("window.__v2aSignal && window.__v2aSignal.done === true", timeout=15000)
        page.wait_for_timeout(250)
        return ctx, page, events, state

    BAR_JS = r"""
    () => {
      const q = s => document.querySelector(s);
      const r = el => { if (!el) return null; const b = el.getBoundingClientRect(); return {t: b.top, b: b.bottom, h: b.height, l: b.left, r: b.right}; };
      const bar = q('#v2aSigBar'), vals = q('#v2aSigBarVals');
      const ret = document.body.classList.contains('v2a-returning');
      const hero = ret ? q('.v2a-hero-return') : q('.v2a-hero-first');
      const tag = hero ? hero.querySelector('.v2a-tagline') : null;
      const st = window.__v2aSignal || {};
      return {
        vw: innerWidth, vh: innerHeight, docW: document.documentElement.scrollWidth, docH: document.documentElement.scrollHeight,
        bar: r(bar), vals: vals ? {t: vals.innerText.replace(/\s+/g, ' ').trim(), sw: vals.scrollWidth, cw: vals.clientWidth} : null,
        aria: bar ? bar.getAttribute('aria-label') : null,
        goT: q('#v2aSigBarGoT') ? q('#v2aSigBarGoT').textContent : null,
        header: r(q('.v2a-top')), hero: r(hero), tag: r(tag), dock: r(q('.v2a-dock')), links: r(q('.v2a-links')), inn: r(q('#v2aHome .v2a-in')),
        heroScrollH: hero ? hero.scrollHeight : null, heroClientH: hero ? hero.clientHeight : null,
        state: st.state || null, live: !!st.live, hasData: !!st.data
      };
    }
    """

    VIEW_JS = r"""
    () => {
      const q = s => document.querySelector(s);
      const over = [];
      document.querySelectorAll('#v2aSub *').forEach(el => {
        const b = el.getBoundingClientRect();
        if (!b.width || !b.height) return;
        if (b.right > innerWidth + 0.5 || b.left < -0.5) over.push({cls: String(el.className).slice(0, 24), l: Math.round(b.left), r: Math.round(b.right)});
        if (el.children.length === 0 && el.scrollWidth > el.clientWidth + 1 && el.clientWidth > 0) {
          const cs = getComputedStyle(el);
          if (cs.overflow !== 'visible' || cs.textOverflow === 'ellipsis') over.push({clip: (el.textContent || '').slice(0, 30), sw: el.scrollWidth, cw: el.clientWidth});
        }
      });
      return {
        vw: innerWidth, docW: document.documentElement.scrollWidth, view: document.body.getAttribute('data-v2a-view'),
        title: q('#v2aSubTitle') ? q('#v2aSubTitle').textContent : null,
        basis: q('.v2a-sig-basis') ? q('.v2a-sig-basis').innerText.replace(/\s+/g, ' ') : null,
        chips: Array.from(document.querySelectorAll('.v2a-sig-chip')).map(e => e.innerText.replace(/\s+/g, ' ').trim()),
        metro: Array.from(document.querySelectorAll('.v2a-sig-mc')).map(e => e.getAttribute('data-sig-region')),
        metroTxt: Array.from(document.querySelectorAll('.v2a-sig-mc')).map(e => e.innerText.replace(/\s+/g, ' ').trim()),
        pins: Array.from(document.querySelectorAll('.v2a-sig-pin')).map(e => e.getAttribute('data-sig-region')),
        labels: Array.from(document.querySelectorAll('.v2a-sig-pinlbl')).map(e => e.textContent),
        svg: q('#v2aSigMap svg') ? q('#v2aSigMap svg').getAttribute('viewBox') : null,
        detail: q('#v2aSigDetail') ? q('#v2aSigDetail').innerText.replace(/\s+/g, ' ') : null,
        rows: Array.from(document.querySelectorAll('.v2a-sig-row')).map(e => e.getAttribute('data-sig-region')),
        selRows: Array.from(document.querySelectorAll('.v2a-sig-row.is-sel')).map(e => e.getAttribute('data-sig-region')),
        selPins: Array.from(document.querySelectorAll('.v2a-sig-pin.is-sel')).map(e => e.getAttribute('data-sig-region')),
        selMc: Array.from(document.querySelectorAll('.v2a-sig-mc.is-sel')).map(e => e.getAttribute('data-sig-region')),
        foot: q('.v2a-sig-foot') ? q('.v2a-sig-foot').innerText.replace(/\s+/g, ' ') : null,
        state: q('.v2a-sig-state') ? q('.v2a-sig-state').innerText.replace(/\s+/g, ' ') : null,
        retryBtn: !!q('.v2a-sig-retry'),
        over: over.slice(0, 12), overCount: over.length,
        bar: !!document.querySelector('#v2aSigBar'),
        maps: document.querySelectorAll('#v2aSigMap svg').length,
        imgs: document.querySelectorAll('#v2aSignalBody img, #v2aSignalBody iframe, #v2aSignalBody script').length
      };
    }
    """

    def _evs(self, events, name=None):
        out = []
        for e in events:
            if not e:
                continue
            try:
                j = json.loads(e)
            except Exception:
                continue
            if name is None or j.get("event") == name:
                out.append(j)
        return out

    def test_home_bar_line_and_first_screen_intact_390_360_375(self):
        saved = {"v": 2, "cond": {"mode": "LIVE", "reg": "ALL", "cash": 20000, "inc": 10000, "houses": 1, "first": 0, "hh300": 1, "goal": "MAX"},
                 "savedAt": "2026-12-26T09:00:00.000Z", "items": {}}
        for width, height in ((390, 844), (375, 812), (360, 800)):
            for sv in (None, saved):
                ctx, page, _, _ = self._open(width, height, saved=sv)
                try:
                    m = page.evaluate(self.BAR_JS)
                    lbl = (width, height, "return" if sv else "first")
                    self.assertEqual(m["docW"], m["vw"], lbl)
                    self.assertEqual(m["docH"], height, lbl)
                    # 1줄 바: 36px(24~44 허용) · 헤더 바로 아래 · 히어로 위
                    self.assertTrue(34 <= m["bar"]["h"] <= 44, (lbl, m["bar"]))
                    self.assertGreaterEqual(m["bar"]["t"], m["header"]["b"] - 0.5, lbl)
                    self.assertLessEqual(m["bar"]["b"], m["hero"]["t"] + 0.5, lbl)
                    # 바 내용: 실데이터 집계 · 한 줄(말줄임 0)
                    v = m["vals"]
                    self.assertIn("유리 6", v["t"], lbl)
                    self.assertIn("관망 9", v["t"], lbl)
                    self.assertIn("주의 1", v["t"], lbl)
                    self.assertIn("(서울)", v["t"], lbl)
                    self.assertGreaterEqual(v["sw"], v["cw"] - 1, lbl)
                    self.assertLessEqual(v["sw"], v["cw"] + 1, lbl)
                    self.assertIn("오늘의 신호등 · 유리 6 · 관망 9 · 주의 1(서울)", m["aria"] or "", lbl)
                    self.assertEqual(m["goT"], "지도 보기", lbl)
                    # 첫 화면 그대로: 도크·하단 줄이 뷰포트 안 · 히어로 글자 잘림 0
                    # 2027-01-02: 세 간격 10px 고정으로 내용이 촘촘히 쌓이고 남는 높이는 맨 아래에 둠(보조 줄은 도크 아래 6px)
                    self.assertLessEqual(m["dock"]["b"], height + 0.5, lbl)
                    self.assertAlmostEqual(m["links"]["t"] - m["dock"]["b"], 6.0, delta=0.5, msg=str(lbl))
                    self.assertLessEqual(m["links"]["b"], height - 5.5, lbl)
                    self.assertAlmostEqual(m["inn"]["h"], height, delta=0.6, msg=str(lbl))
                    self.assertLessEqual(m["heroScrollH"], m["heroClientH"] + 0.5, lbl)
                    self.assertLessEqual(m["tag"]["b"], m["hero"]["b"] - 1, lbl)
                    # 홈 바를 연출하려고 기존 요소를 숨기거나 옮기지 않았다
                    self.assertTrue(m["hasData"] and m["live"], lbl)
                finally:
                    ctx.close()

    def test_bar_click_opens_full_map_view_with_all_16_provinces(self):
        ctx, page, events, _ = self._open(390, 844)
        try:
            page.click("#v2aSigBar")
            page.wait_for_function("document.body.getAttribute('data-v2a-view') === 'signal'", timeout=8000)
            page.wait_for_timeout(300)
            m = page.evaluate(self.VIEW_JS)
            self.assertEqual(m["view"], "signal")
            self.assertEqual(m["title"], "전국 시·도 신호등 지도")
            self.assertEqual(m["docW"], m["vw"])
            self.assertEqual(m["overCount"], 0, m["over"])
            self.assertIn("국토부 2026.10 · 부동산원 2026.11", m["basis"])
            self.assertEqual(m["chips"], ["유리 6 곳", "관망 9 곳", "주의 1 곳"])
            # 수도권 확대 박스 3칸
            self.assertEqual(m["metro"], ["서울", "인천", "경기"])
            self.assertIn("미분양 −20.1%", m["metroTxt"][0])
            self.assertIn("매매 +6.2%", m["metroTxt"][1])
            self.assertIn("전세 66.7%", m["metroTxt"][2])
            # 인라인 SVG 지도: 수도권 3곳을 뺀 13개 핀 + 라벨(이름) · 나머지 3곳은 수도권 확대 박스에서 탭
            self.assertEqual(m["svg"], "0 0 358 336")
            self.assertEqual(len(m["pins"]), 13)
            self.assertEqual(sorted(m["pins"] + m["metro"]), sorted(ORDER))
            self.assertEqual(sorted(m["labels"]), sorted([p for p in ORDER if p not in ("서울", "인천", "경기")]))
            self.assertEqual(m["maps"], 1)
            self.assertEqual(m["imgs"], 0)  # 외부 이미지·스크립트 0
            # 기본 선택 = 유일한 주의 지역(서울) · 상세 카드 3지표
            d = m["detail"]
            for needle in ("서울", "종합 주의", "합산 점수", "−2", "미분양", "796호", "−20.1%", "주의", "매매거래량", "7,593건", "+3.8%", "전년 −51.1%", "관망", "아파트 전세가율", "52.6%", "+0.2%p"):
                self.assertIn(needle, d, needle)
            # 16개 시·도 전체 요약 리스트(빠짐없이, 순서 그대로)
            self.assertEqual(m["rows"], ORDER)
            self.assertEqual(m["selRows"], ["서울"])
            self.assertEqual(m["selPins"], [])
            self.assertEqual(m["selMc"], ["서울"])
            # 각주: 기준월·전남광주 합산 공표·3신호 규칙·출처·면책
            f = m["foot"]
            for needle in ("3신호 판정 규칙", "미분양", "+2% 이상 유리", "−2% 이하 주의", "매매거래량", "+20% 이상 주의", "−5% 이하 주의",
                           "전세가율", "80% 이상 주의", "60~80% 유리", "55~60% 관망", "55% 미만 주의", "합산", "+2 이상 유리", "−2 이하 주의",
                           "전남광주", "17개 시·도", "국토교통부", "한국부동산원", "2026.11", "공개 통계를 규칙으로 해석한 참고 지표이며 투자 권유가 아니다."):
                self.assertIn(needle, f, needle)
            # 바 클릭 이벤트
            bars = self._evs(events, "signal_bar_click")
            self.assertEqual(len(bars), 1)
            self.assertEqual(bars[0].get("props") or {}, {})
        finally:
            ctx.close()

    def test_province_select_from_pin_metro_list_and_back_home(self):
        ctx, page, events, _ = self._open(390, 844)
        try:
            page.click("#v2aSigBar")
            page.wait_for_function("document.body.getAttribute('data-v2a-view') === 'signal'", timeout=8000)
            page.wait_for_timeout(200)
            # 1) 지도 핀: 부산
            page.click('.v2a-sig-pin[data-sig-region="부산"]')
            page.wait_for_timeout(150)
            m = page.evaluate(self.VIEW_JS)
            self.assertEqual(m["selPins"], ["부산"])
            self.assertEqual(m["selRows"], ["부산"])
            self.assertEqual(m["selMc"], [])
            for needle in ("부산", "종합 관망", "합산 점수", "+1", "6,625호", "−4.4%", "3,332건", "+15.6%", "전년 −19.9%", "70.1%", "+0.2%p"):
                self.assertIn(needle, m["detail"], needle)
            # 2) 수도권 확대: 인천
            page.click('.v2a-sig-mc[data-sig-region="인천"]')
            page.wait_for_timeout(150)
            m = page.evaluate(self.VIEW_JS)
            self.assertEqual(m["selMc"], ["인천"])
            self.assertEqual(m["selPins"], [])
            self.assertEqual(m["selRows"], ["인천"])
            for needle in ("인천", "종합 유리", "+2", "3,393호", "+4.1%", "+6.2%", "70.9%"):
                self.assertIn(needle, m["detail"], needle)
            # 3) 16개 시·도 요약 리스트: 제주
            page.click('.v2a-sig-row[data-sig-region="제주"]')
            page.wait_for_timeout(150)
            m = page.evaluate(self.VIEW_JS)
            self.assertEqual(m["selRows"], ["제주"])
            for needle in ("제주", "종합 유리", "3,226호", "−0.8%", "681건", "+46.8%", "66.1%"):
                self.assertIn(needle, m["detail"], needle)
            # 이벤트: region은 영문 키 · from은 map/metro/list
            sel = self._evs(events, "signal_province_select")
            self.assertEqual([(e["props"]["region"], e["props"]["from"]) for e in sel],
                             [("busan", "map"), ("incheon", "metro"), ("jeju", "list")])
            for e in sel:
                self.assertTrue(set(e["props"].keys()) <= {"region", "from"})
            # ← 홈 복귀
            page.click("#v2aBackBtn")
            page.wait_for_function("document.body.getAttribute('data-v2a-view') === 'home'", timeout=8000)
            page.wait_for_timeout(200)
            self.assertTrue(page.evaluate("!!document.querySelector('#v2aSigBar') && document.getElementById('v2aHome').offsetHeight > 0"))
        finally:
            ctx.close()

    def test_map_labels_do_not_collide_and_no_overflow_320_360_390(self):
        for width, height in ((390, 844), (360, 800), (320, 568)):
            ctx, page, _, _ = self._open(width, height)
            try:
                page.click("#v2aSigBar")
                page.wait_for_function("document.body.getAttribute('data-v2a-view') === 'signal'", timeout=8000)
                page.wait_for_timeout(250)
                m = page.evaluate(self.VIEW_JS)
                self.assertEqual(m["docW"], m["vw"], width)
                self.assertEqual(m["overCount"], 0, (width, m["over"]))
                self.assertEqual(m["rows"], ORDER, width)
                col = page.evaluate(r"""() => {
                  const svg = document.querySelector('#v2aSigMap svg');
                  const sr = svg.getBoundingClientRect(); const sc = sr.width / 358;
                  const labels = Array.from(document.querySelectorAll('.v2a-sig-pinlbl')).map(e => { const b = e.getBoundingClientRect(); return {t: e.textContent, l: b.left, r: b.right, tp: b.top, b: b.bottom}; });
                  const pins = Array.from(document.querySelectorAll('.v2a-sig-pin')).map(g => { const c = g.querySelector('.v2a-sig-hit'); return {n: g.getAttribute('data-sig-region'), x: sr.left + Number(c.getAttribute('cx')) * sc, y: sr.top + Number(c.getAttribute('cy')) * sc}; });
                  const m = 5 * sc; const bad = [];
                  for (let i = 0; i < labels.length; i++) for (let j = i + 1; j < labels.length; j++) {
                    const a = labels[i], b = labels[j];
                    if (a.l < b.r && b.l < a.r && a.tp < b.b && b.tp < a.b) bad.push(['label-label', a.t, b.t]);
                  }
                  for (const lb of labels) for (const p of pins) {
                    if (lb.t === p.n) continue;
                    if (p.x > lb.l - m && p.x < lb.r + m && p.y > lb.tp - m && p.y < lb.b + m) bad.push(['label-pin', lb.t, p.n]);
                  }
                  const svgR = svg.getBoundingClientRect();
                  for (const lb of labels) if (lb.l < svgR.left - 0.5 || lb.r > svgR.right + 0.5) bad.push(['out', lb.t]);
                  return bad;
                }""")
                self.assertEqual(col, [], width)
            finally:
                ctx.close()

    def test_live_fetch_overrides_snapshot(self):
        live = _fixture()
        live["provinces"]["서울"]["final_level"] = "g"   # 스냅샷(서울 주의)을 실시간 응답이 덮어쓴다
        live["provinces"]["서울"]["final_grade"] = "유리"
        ctx, page, _, _ = self._open(390, 844, data=live)
        try:
            m = page.evaluate(self.BAR_JS)
            self.assertTrue(m["live"])
            self.assertIn("유리 7", m["vals"]["t"])
            self.assertIn("관망 9", m["vals"]["t"])
            self.assertIn("주의 0", m["vals"]["t"])
            self.assertNotIn("(서울)", m["vals"]["t"])
            page.click("#v2aSigBar")
            page.wait_for_function("document.body.getAttribute('data-v2a-view') === 'signal'", timeout=8000)
            page.wait_for_timeout(200)
            v = page.evaluate(self.VIEW_JS)
            self.assertEqual(v["chips"], ["유리 7 곳", "관망 9 곳", "주의 0 곳"])
            # 실시간 데이터에 주의 지역이 없으면 첫 지역(서울)이 기본 선택
            self.assertEqual(v["selRows"], ["서울"])
        finally:
            ctx.close()

    def test_fetch_fail_keeps_snapshot_honest(self):
        ctx, page, _, _ = self._open(390, 844, signal="abort")
        try:
            m = page.evaluate(self.BAR_JS)
            self.assertEqual(m["state"], "ready")
            self.assertFalse(m["live"])  # 스냅샷만 — 실시간 수신은 실패
            self.assertIn("유리 6", m["vals"]["t"])
            self.assertNotIn("불러오지 못했어요", m["vals"]["t"])
            page.click("#v2aSigBar")
            page.wait_for_function("document.body.getAttribute('data-v2a-view') === 'signal'", timeout=8000)
            page.wait_for_timeout(200)
            v = page.evaluate(self.VIEW_JS)
            self.assertEqual(v["rows"], ORDER)
            self.assertIn("국토부 2026.10 · 부동산원 2026.11", v["basis"])
            self.assertIsNone(v["state"])
        finally:
            ctx.close()

    def test_no_snapshot_and_fetch_fail_shows_error_then_retry_loads(self):
        ctx, page, events, state = self._open(390, 844, signal="abort", snapshot=False)
        try:
            m = page.evaluate(self.BAR_JS)
            self.assertEqual(m["state"], "error")
            self.assertFalse(m["hasData"])
            self.assertIn("최신 신호등을 불러오지 못했어요", m["vals"]["t"])
            self.assertNotIn("유리", m["vals"]["t"])          # 거짓 숫자 없음
            self.assertNotIn("관망", m["vals"]["t"])
            self.assertEqual(m["goT"], "다시 시도")
            # 다시 시도돼도 실패하면 지도 화면은 오류 상태 + 다시 불러오기 버튼만
            page.click("#v2aSigBar")
            page.wait_for_function("document.body.getAttribute('data-v2a-view') === 'signal'", timeout=8000)
            page.wait_for_timeout(300)
            v = page.evaluate(self.VIEW_JS)
            self.assertEqual(v["rows"], [])
            self.assertEqual(v["maps"], 0)
            self.assertTrue(v["retryBtn"])
            self.assertIn("최신 신호등을 불러오지 못했어요", v["state"])
            self.assertIn("숫자는 신호등을 불러온 뒤에만 보여 드려요", v["state"])
            self.assertEqual(v["docW"], v["vw"])
            self.assertEqual(v["overCount"], 0, v["over"])
            # 이제 실시간 응답이 살아나면 '다시 불러오기'로 복구
            state["signal"] = "ok"
            page.click(".v2a-sig-retry")
            page.wait_for_function("document.querySelectorAll('.v2a-sig-row').length === 16", timeout=8000)
            page.wait_for_timeout(200)
            v = page.evaluate(self.VIEW_JS)
            self.assertEqual(v["rows"], ORDER)
            self.assertEqual(v["maps"], 1)
            self.assertIn("796호", v["detail"])
            self.assertEqual(v["chips"], ["유리 6 곳", "관망 9 곳", "주의 1 곳"])
        finally:
            ctx.close()

    def test_stale_or_invalid_live_payload_not_shown(self):
        # 45일 지난 데이터 → 쓰지 않는다(묵은 신호등 금지)
        stale = _fixture()
        stale["generated_at"] = (datetime.now(KST) - timedelta(days=60)).isoformat(timespec="seconds")
        stale["published_date"] = (datetime.now(KST) - timedelta(days=60)).strftime("%Y.%m.%d")
        ctx, page, _, _ = self._open(390, 844, signal=("bad", stale), snapshot=False)
        try:
            m = page.evaluate(self.BAR_JS)
            self.assertEqual(m["state"], "error")
            self.assertIn("최신 신호등을 불러오지 못했어요", m["vals"]["t"])
            self.assertNotIn("유리", m["vals"]["t"])
        finally:
            ctx.close()
        # 깨진 스키마 응답도 거부
        broken = _fixture()
        broken["schema"] = "housing_signal.v0"
        ctx, page, _, _ = self._open(390, 844, signal=("bad", broken), snapshot=False)
        try:
            m = page.evaluate(self.BAR_JS)
            self.assertEqual(m["state"], "error")
            self.assertNotIn("유리", m["vals"]["t"])
        finally:
            ctx.close()


if __name__ == "__main__":
    unittest.main()
