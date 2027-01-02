"""내집컷 홈(V2-A) '메인 다크 카드 숨통 · 내 기준 배지 정중앙' 검증 테스트.

실행: python3 -m unittest tests.test_home_breathing -v  (저장소 루트에서)

2027-01-02 직노님 피드백(메인이 빡빡·'내 기준' 위아래 안 맞음) 반영 내용을 실제 브라우저에서 잰다.
- 정적: 히어로가 flex 로 남는 높이를 먹고 판정 박스가 늘어나는 CSS · 배지 inline-flex 가운데 정렬/광학 보정 CSS
- 런타임(Playwright): 390×844 · 390×900 · 360×800
  * 카드 밖 간격 8px 리듬은 그대로(칩↔히어로↔내집 티켓↔도크) · 도크 8카드 크기 동일
  * 화면이 클수록(390×900) 히어로가 더 커지고 판정 박스 줄 사이가 넓어진다(390×844보다 최소 40px 크고, 줄 간격 8px 이상)
  * 390×844·360×800 은 1회성 업데이트 칩이 떠 있어도 한 화면(도크·제보 줄까지) 안 · 가로 넘침 0
  * '내 기준' 배지: inline-flex 가운데 정렬 + 윗 패딩 보정으로 글자 잉크가 박스 중심에 온다(위·아래 여백 차 ≤ 1px)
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
DIST = os.path.join(REPO_ROOT, "dist")

try:
    from playwright.sync_api import sync_playwright  # type: ignore
except Exception:  # pragma: no cover
    sync_playwright = None

SAVED = {"v": 2, "cond": {"mode": "LIVE", "reg": "ALL", "cash": 100000, "inc": 15000, "houses": 1,
                          "first": 0, "hh300": 1, "goal": "MAX"},
         "savedAt": "2026-12-26T09:00:00.000Z", "items": {}}


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        p = self.path.split("?")[0]
        if p == "/api/auth/providers":
            return self._json(200, {"kakao": True, "google": True, "configured": False})
        if p == "/api/auth/me":
            return self._json(200, {"loggedIn": False})
        if p.startswith("/api/me/sync"):
            return self._json(200, {"ok": True, "hasData": False})
        if p.startswith("/api/"):
            return self._json(200, {"ok": True, "items": []})
        return super().do_GET()

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n:
            self.rfile.read(n)
        self.send_response(202)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"stored":true}')


class _Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    allow_reuse_address = True
    daemon_threads = True


MEASURE_JS = r"""() => {
  const q = s => document.querySelector(s);
  const r = el => { if (!el) return null; const b = el.getBoundingClientRect();
    return { t: +b.top.toFixed(2), b: +b.bottom.toFixed(2), h: +b.height.toFixed(2), w: +b.width.toFixed(2) }; };
  const hero = q('.v2a-hero-return');
  const proof = q('#v2aProof');
  const ps = ['.v2a-pt', '.v2a-pmid', '.v2a-g', '.v2a-ledger', '.v2a-anchor', '.v2a-delta', '.v2a-pnote'].map(s => proof.querySelector(s));
  const gaps = [];
  for (let i = 0; i < ps.length - 1; i++) {
    if (ps[i] && ps[i + 1] && ps[i].getClientRects().length && ps[i + 1].getClientRects().length) {
      gaps.push(+(ps[i + 1].getBoundingClientRect().top - ps[i].getBoundingClientRect().bottom).toFixed(2));
    }
  }
  const mine = q('#v2aProof .v2a-mine');
  const cs = getComputedStyle(mine);
  const mr = r(mine);
  // 배지 글자 잉크의 위·아래 여백 — 캔버스로 글자만 그린 폭/높이를 재 박스 안 위치를 어림한다
  const c = document.createElement('canvas').getContext('2d');
  c.font = cs.fontWeight + ' ' + cs.fontSize + ' ' + cs.fontFamily;
  const m = c.measureText('내 기준');
  const inkH = (m.actualBoundingBoxAscent || 8) + (m.actualBoundingBoxDescent || 2);
  const boxH = mr.h - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom);
  const topGap = (boxH - inkH) / 2;
  const dock = q('.v2a-dock');
  const cards = Array.from(document.querySelectorAll('.v2a-d'));
  return {
    vw: innerWidth, vh: innerHeight,
    docW: document.documentElement.scrollWidth, docH: document.documentElement.scrollHeight,
    hero: r(hero), proof: r(proof), gaps, minGap: gaps.length ? Math.min.apply(null, gaps) : null,
    chipToHero: +(hero.getBoundingClientRect().top - q('.v2a-tday').getBoundingClientRect().bottom).toFixed(2),
    heroToTicket: +((q('#v2aRankEntry') || q('#v2aMyHomesCard')).getBoundingClientRect().top - hero.getBoundingClientRect().bottom).toFixed(2),
    ticketToDock: +(dock.getBoundingClientRect().top - (q('#v2aRankEntry') || q('#v2aMyHomesCard')).getBoundingClientRect().bottom).toFixed(2),
    dockBottom: +dock.getBoundingClientRect().bottom.toFixed(2),
    linksBottom: +q('.v2a-links').getBoundingClientRect().bottom.toFixed(2),
    updVisible: !!(q('#v2aUpdChip') && q('#v2aUpdChip').getClientRects().length),
    cardH: cards.map(x => +x.getBoundingClientRect().height.toFixed(2)),
    cardW: cards.map(x => +x.getBoundingClientRect().width.toFixed(2)),
    mine: { h: mr.h, padTop: cs.paddingTop, display: cs.display, align: cs.alignItems, justify: cs.justifyContent, lineH: cs.lineHeight },
    ink: { inkH: +inkH.toFixed(2), boxH: +boxH.toFixed(2), topGap: +topGap.toFixed(2), bottomGap: +(boxH - inkH - topGap).toFixed(2) },
    heroScrollH: hero.scrollHeight, heroClientH: hero.clientHeight,
  };
}"""


class HomeBreathingStaticTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.index = f.read()

    def test_hero_grows_into_leftover_space(self):
        m = re.search(r"\.v2a-hero \{([^}]*)\}", self.index)
        self.assertIsNotNone(m)
        rule = m.group(1)
        self.assertIn("flex: 1 0 auto;", rule)          # 남는 높이를 히어로가 먹는다
        self.assertIn("flex-direction: column;", rule)
        m2 = re.search(r"\.v2a-proof \{([^}]*)\}", self.index)
        self.assertIsNotNone(m2)
        self.assertIn("flex: 1 0 auto;", m2.group(1))   # 판정 박스가 늘어나며 줄 사이 숨통
        self.assertIn("justify-content: space-between;", m2.group(1))

    def test_height_tiers_keep_low_screens_tight(self):
        # 861~940 은 '숨통' 규격, ≤830 은 지금 한 화면 규격 유지
        self.assertIn("@media (min-height: 861px) and (max-height: 940px) {", self.index)
        self.assertIn("  @media (max-height: 830px) {", self.index)
        # 카드 밖 세 간격은 8px 고정 리듬 그대로
        self.assertIn("margin-bottom: 8px; display: flex; flex-direction: column;", self.index)

    def test_badges_are_centered_inline_flex(self):
        mine = re.search(r"\.v2a-mine \{([^}]*)\}", self.index)
        self.assertIsNotNone(mine)
        self.assertIn("display: inline-flex; align-items: center; justify-content: center;", mine.group(1))
        self.assertIn("padding: 3.5px 8px 0;", mine.group(1))
        demo = re.search(r"\.v2a-demo \{([^}]*)\}", self.index)
        self.assertIn("justify-content: center;", demo.group(1))
        verdict = re.search(r"\.v2a-verdict \{([^}]*)\}", self.index)
        self.assertIn("justify-content: center;", verdict.group(1))
        saved = re.search(r"\n  \.v2a-saved-tag \{([^}]*)\}", self.index)   # 기본 규칙(미리 채움 오버라이드 제외)
        self.assertIn("justify-content: center;", saved.group(1))


@unittest.skipIf(sync_playwright is None, "playwright 없음")
class HomeBreathingDomTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = _Server(("127.0.0.1", 0), functools.partial(_Quiet, directory=DIST))
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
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

    def _measure(self, width, height, dismiss_chip=True):
        # 휴대폰과 같은 2배 화면(devicePixelRatio 2)에서 잰다 — 1배 화면은 폰트 서브픽셀 때문에
        # 히어로 내용 높이가 1px 단위로 달라져(기존에도 동일) 이 테스트의 기준이 흔들린다.
        ctx = self.browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=2,
                                       is_mobile=True, locale="ko-KR", service_workers="block")
        try:
            dis = "localStorage.setItem('naejipcut_upd_43_v3','1'); " if dismiss_chip else ""
            ctx.add_init_script("try { %slocalStorage.setItem('jikno_saved_condition', %s); } catch (e) {}"
                                % (dis, json.dumps(json.dumps(SAVED, ensure_ascii=False))))
            page = ctx.new_page()
            page.goto("http://127.0.0.1:%d/index.html" % self.port, wait_until="domcontentloaded")
            page.wait_for_function("document.body.classList.contains('v2a-on') && window.isFullLoaded === true", timeout=60000)
            page.wait_for_timeout(700)
            return page.evaluate(MEASURE_JS)
        finally:
            ctx.close()

    def test_hero_takes_leftover_space_and_keeps_eight_px_rhythm(self):
        small = self._measure(390, 844)
        big = self._measure(390, 900)
        # 카드 밖 간격은 8px 리듬 그대로
        for m in (small, big):
            self.assertAlmostEqual(m["chipToHero"], 8.0, delta=0.6)
            self.assertAlmostEqual(m["heroToTicket"], 8.0, delta=0.6)
            self.assertAlmostEqual(m["ticketToDock"], 8.0, delta=0.6)
            self.assertEqual(m["docW"], m["vw"])
        # 화면이 커지면 히어로가 그만큼 더 커진다(맨 아래 74→126px 로 벌어지던 휑함 → 카드가 흡수)
        self.assertGreater(big["hero"]["h"], small["hero"]["h"] + 40)
        self.assertGreater(big["proof"]["h"], small["proof"]["h"] + 30)
        # 맨 아래 여백은 어느 화면에서도 6px(제보 줄 아래)로 같다
        self.assertAlmostEqual(small["vh"] - small["linksBottom"], 6.0, delta=1.0)
        self.assertAlmostEqual(big["vh"] - big["linksBottom"], 6.0, delta=1.0)
        # 판정 박스 안 줄 사이 숨통: 390×900 은 8px 이상, 390×844 도 5px 이상
        self.assertGreaterEqual(big["minGap"], 8.0)
        self.assertGreaterEqual(small["minGap"], 5.0)
        # 히어로 내용은 잘리지 않고, 도크 8카드는 같은 크기
        for m in (small, big):
            self.assertLessEqual(m["heroScrollH"], m["heroClientH"] + 0.5)
            self.assertEqual(len(set(m["cardH"])), 1)
            self.assertEqual(len(set(m["cardW"])), 1)
            self.assertGreaterEqual(min(m["cardH"]), 60.0)

    def test_low_screens_stay_one_screen_even_with_update_chip(self):
        for w, h in ((390, 844), (360, 800)):
            m = self._measure(w, h, dismiss_chip=False)
            label = (w, h)
            self.assertTrue(m["updVisible"], label)          # 1회성 업데이트 칩이 떠 있는 상태
            self.assertLessEqual(m["dockBottom"], h + 0.5, label)
            self.assertLessEqual(m["linksBottom"], h - 5.5, label)
            self.assertLessEqual(m["linksBottom"], h + 0.5, label)
            self.assertEqual(m["docH"], h, label)
            self.assertEqual(m["docW"], w, label)

    def test_mine_badge_vertically_centered(self):
        m = self._measure(390, 844)
        mine, ink = m["mine"], m["ink"]
        # flex 컨테이너 안 자식이라 계산값은 blockified(flex) — 정렬·여백이 핵심이다
        self.assertIn(mine["display"], ("inline-flex", "flex"))
        self.assertEqual(mine["align"], "center")
        self.assertEqual(mine["justify"], "center")
        self.assertEqual(mine["h"], 22.0)
        # 글자 잉크 위·아래 여백이 같다(차 ≤ 1px) — 예전에는 위가 약 2px 좁아 위로 떠 보였다
        self.assertLessEqual(abs(ink["topGap"] - ink["bottomGap"]), 1.0, ink)
        self.assertGreater(ink["topGap"], 2.0, ink)


if __name__ == "__main__":
    unittest.main()
