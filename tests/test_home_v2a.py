"""내집컷 V2A A안 첫 화면(처음 방문 판정 티저 · 저장 후 재방문 대시보드 · 2027 정미년 배지) 검증 테스트.

실행: python3 -m unittest discover -s tests -v  (저장소 루트에서)

- 정적: dist/index.html · dist/app.js · build_site.py
  * #v2aHome(기본 숨김) 이 첫 화면으로 들어가고, body.v2a-on 일 때만 표시 · 기존 .dark-hero/#listSection/.bottom-nav 는 숨김
  * 처음 방문 히어로: 담백한 '내 월급 기준 컷' 톤(무거운 '통장 생존 판정' 금지) · 예시 배지 · 판정 티저 · 테라코타 CTA 1방
  * 저장 후 재방문 히어로: 내 기준 필 · 내 판정·가능 단지 자세히 보기 · 조건 링크 복사
  * 4아이콘 도크: 버틸 수 있는 집(테라코타) · 살 수 있는 집 · 내 정보 입력/수정 · 성적표 카드(입력 전 비활성/자물쇠 → 재방문 골드+체크)
  * 2027 정미년 배지: 딥 네이비 + 샴페인 골드 테두리 + 램 단일 선 + 테라코타 未 인장, 시즌 게이트(body.ny2027-season)에서만 노출
  * 단지 수는 실데이터(len(items)/ROWS.length) 바인딩 — 하드코딩 금지
- 빌드 계산: v2a_example_teaser 가 calc_real_cash_info_man(SSOT)·_calc_pmt_man 으로 실제 rows_data 에서 예시를 계산하는지
- 런타임(quickjs): v2aShouldShow(조건 쿼리·share/tax 무입력 랜딩·q 검색은 기존 흐름 유지) · 판정 3단 · 재방문 계산 ·
  v2aRender(첫 방문/재방문 토글·성적표 카드 활성) · v2aStart(input_start 1회) · saveFilterState 가드 · 부트 순서
"""
import json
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
except Exception:  # pragma: no cover
    quickjs = None

try:
    import esprima  # type: ignore
except Exception:  # pragma: no cover
    esprima = None

DIST = os.path.join(REPO_ROOT, "dist")
V2A_JS_START = "/* ── V2A 홈(첫 화면 A안)"
BOOT_START = 'var initQ = new URLSearchParams(location.search).get("q");'


def _v2a_block(html):
    i = html.index("<!-- ── V2A 홈")
    j = html.index('<!-- 상단 딥 네이비 리서치 콘솔 -->')
    return html[i:j]


def _v2a_js(app_js):
    s = app_js.index(V2A_JS_START)
    e = app_js.index(BOOT_START, s)
    return app_js[s:e]


class V2AStaticMarkupTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.index = f.read()
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            cls.app = f.read()
        with open(os.path.join(REPO_ROOT, "build_site.py"), encoding="utf-8-sig") as f:
            cls.source = f.read()
        cls.sec = _v2a_block(cls.index)

    def test_app_js_matches_dist_and_syntax(self):
        self.assertEqual(self.app, bs.APP_JS_CODE)
        self.assertNotIn("__V2A_HOME_JS__", self.app)
        self.assertIn("function v2aHomeBoot()", self.app)
        if esprima is not None:
            esprima.parseScript(self.app)

    def test_v2a_home_sits_before_dark_hero_and_is_hidden_by_default(self):
        html = self.index
        self.assertEqual(html.count('id="v2aHome"'), 1)
        self.assertLess(html.index('id="v2aHome"'), html.index('<div class="dark-hero">'))
        self.assertLess(html.index('<div class="brand-bar">'), html.index('id="v2aHome"'))
        for needle in [
            "#v2aHome { display: none; }",
            "body.v2a-on #v2aHome { display: block;",
            "body.v2a-on .brand-bar, body.v2a-on .dark-hero, body.v2a-on #imjangQuickWrap,",
            "body.v2a-on #listSection, body.v2a-on .seo-links, body.v2a-on .bottom-nav, body.v2a-on .compare-bar { display: none !important; }",
        ]:
            self.assertIn(needle, html)
        # PWA 설치 배너는 V2A 숨김 묶음에서 빠지고 .show일 때만 상단 한 줄로 복구된다(test_v2a_pwa_banner.py)
        self.assertNotIn("body.v2a-on .pwa-install-banner", html)

    def test_header_logo_and_realdata_subtext_no_hardcoded_count(self):
        sec = self.sec
        self.assertIn('<span class="v2a-word">내집컷</span>', sec)
        self.assertIn('<span class="v2a-only-first">매일 08:30 실거래 업데이트</span>', sec)
        self.assertIn('<span class="v2a-only-return">실데이터 자동 반영</span>', sec)
        # 단지 수는 빌드 실데이터(len(items)) 값 — 기존 히어로 서브라인과 같은 숫자여야 한다
        m = re.search(r'data-v2a-rows>([\d,]+)개 단지<', sec)
        self.assertTrue(m, "data-v2a-rows 단지 수가 없습니다")
        sub_n = re.search(r'class="sub-line">내 현금·월급 컷에 딱 드는 집 · 전국 ([\d,]+)개 단지', self.index)
        self.assertTrue(sub_n)
        self.assertEqual(m.group(1), sub_n.group(1))
        # 빌드 템플릿은 n_items 인자를 받아 포맷한다(35,135/35,152 같은 리터럴 하드코딩 금지)
        fn = self.source[self.source.index("def build_v2a_home_html("):self.source.index("V2A_CSS = r'''")]
        self.assertIn("전국 <span data-v2a-rows>{n_items:,}개 단지</span>", fn)
        self.assertNotIn("35,152", fn)
        self.assertNotIn("35,135", fn)

    def test_2027_year_badge_design_and_season_gate(self):
        sec = self.sec
        # 딥 네이비 + 매트 샴페인 골드 테두리 + 미니 양 단일 선 + 테라코타 未 인장
        self.assertIn('<span class="v2a-year" role="img" aria-label="2027 정미년">', sec)
        self.assertRegex(sec, r'<span class="v2a-year" role="img" aria-label="2027 정미년"><svg class="v2a-ram" viewBox="0 0 64 64"')
        # '정미년'은 .v2a-year-kr 로 감싸 모바일(≤445px)·닉네임 표시(has-nick) 때만 접어 '羊 + 2027 + 未' 컴팩트 배지로 보여 준다
        self.assertIn('<span class="v2a-year-txt"><b>2027</b><span class="v2a-year-kr"> 정미년</span></span>', sec)
        self.assertIn('#v2aAuthTop.has-nick + .v2a-year .v2a-year-kr { display: none; }', self.index)
        self.assertIn('.v2a-year .v2a-year-kr { display: none; }', self.index)
        self.assertIn('<span class="v2a-year-seal" aria-hidden="true">未</span>', sec)
        self.assertIn(".v2a-year { display: none;", self.index)
        self.assertIn("body.ny2027-season .v2a-year { display: inline-flex; }", self.index)
        self.assertIn("linear-gradient(180deg, #1D3252 0%, #12233B 46%, #0A1526 100%) padding-box", self.index)
        self.assertIn("linear-gradient(145deg, #D57049 0%, #C65D3B 46%, #A4452A 100%)", self.index)
        # 기존 히어로의 PR #39 정미년 배지는 그대로 둔다(기존 테스트·동선 보존)
        self.assertIn('class="ny2027-badge-row"', self.index)
        # 배지는 헤더(브랜드 옆)에 있다
        self.assertLess(sec.index("v2a-word"), sec.index("v2a-year"))
        self.assertLess(sec.index("v2a-year"), sec.index("v2a-hero-first"))

    def test_first_visit_copy_teaser_cta(self):
        sec = self.sec
        # 37행 합의 톤: 담백한 '내 월급 기준 컷' — 무거운 '통장 생존 판정' 금지
        self.assertNotIn("통장 생존 판정", self.index)
        self.assertNotIn("통장 생존 판정", self.source)
        self.assertIn('<div class="v2a-kick">살 수 있는 집 vs 버틸 수 있는 집</div>', sec)
        self.assertIn('<h1 class="v2a-hl"><em>내 월급 기준 컷</em>,<br>얼마까지 버틸까?</h1>', sec)
        self.assertIn('<span class="v2a-demo">예시</span>', sec)
        self.assertRegex(sec, r'<span class="v2a-pcond">[\d.]+억 아파트 · 세후 월 \d+만</span>')
        self.assertIn('<div class="v2a-plbl">진짜 남는 돈</div>', sec)
        self.assertIn('<span class="v2a-unit">만 원 / 월</span>', sec)
        self.assertIn('<span>월급 부담률</span>', sec)
        self.assertIn('aria-label="판정 맛보기 예시"', sec)
        # 원리금·관리비·월급 = 남는 돈 원장
        self.assertRegex(sec, r'<span>월급 <b>\d+</b></span><span class="op">−</span><span>원리금 <b>\d+</b></span><span class="op">−</span><span>관리비 <b>60</b></span><span class="op">=</span><span class="res">[\d,]+만</span>')
        # 예시는 실데이터 근거·가정을 투명하게 밝힌다
        self.assertIn("실거래 ", sec)
        self.assertIn("관리비 60만 가정", sec)
        # 테라코타 풀폭 CTA 1방 → v2aStart() · 무료·로그인 없음
        self.assertIn('class="v2a-cta" id="v2aCtaFirst" onclick="v2aStart()">내 조건 10초 판정하기', sec)
        self.assertIn('<div class="v2a-cta-sub">무료<i>·</i>로그인 없음</div>', sec)
        self.assertIn(".v2a-cta { display: flex; align-items: center; justify-content: center; gap: 8px; width: 100%; height: 56px;", self.index)
        self.assertIn("background: linear-gradient(180deg, #DB6E46 0%, #C65D3B 52%, #A9472A 100%);", self.index)

    def test_teaser_numbers_are_consistent(self):
        m = re.search(r'<span>월급 <b>(\d+)</b></span><span class="op">−</span><span>원리금 <b>(\d+)</b></span><span class="op">−</span><span>관리비 <b>(\d+)</b></span><span class="op">=</span><span class="res">([\d,]+)만</span>', self.sec)
        self.assertTrue(m)
        net, pmt, mgmt, remain = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4).replace(",", ""))
        self.assertEqual(net - pmt - mgmt, remain)
        pct = int(re.search(r'<span>월급 부담률</span><b>(\d+)%</b>', self.sec).group(1))
        self.assertEqual(round(pmt / net * 100), pct)
        # 25% 이하 안정 · 42% 이하 주의 · 초과 위험
        want = "safe" if pct <= 25 else ("warn" if pct <= 42 else "risk")
        self.assertIn('v2a-verdict v2a-v-%s' % want, self.sec)

    def test_returning_dashboard_markup(self):
        sec = self.sec
        self.assertIn('<section class="v2a-hero v2a-hero-return" aria-label="저장한 조건 재방문 판정">', sec)
        self.assertIn('<span class="v2a-live" aria-hidden="true"></span><span id="v2aUpdTxt">', sec)
        self.assertIn('<span class="v2a-hsub" id="v2aCondLine">', sec)
        self.assertIn('지금 <em>버틸 수 있는 집</em></h2>', sec)
        self.assertIn('<span class="v2a-mine">내 기준</span>', sec)
        self.assertIn('id="v2aProof"', sec)
        self.assertIn('id="v2aRemainNum"', sec)
        self.assertIn('<span>가능 단지 <b id="v2aElig">-</b></span>', sec)
        self.assertIn('<span class="v2a-dd" id="v2aBargain">급매 -</span>', sec)
        self.assertIn('id="v2aNote"', sec)
        self.assertIn('id="v2aCtaReturn" onclick="v2aOpenResults(\'list\')">내 판정·가능 단지 자세히 보기', sec)
        # 하단 도크 '내 정보 수정'과 중복되는 안내 줄은 두지 않는다(첫 방문 히어로의 '무료·로그인 없음'만 남는다)
        ret_hero = sec[sec.index('class="v2a-hero v2a-hero-return"'):sec.index('id="v2aRankEntry"')]
        self.assertNotIn("v2a-cta-sub", ret_hero)
        self.assertNotIn("관심 조건 변경은 하단", sec)
        # 2027-01-02 디자인 피드백 3): 하단 텍스트 링크 → 4×2(8개) 아이콘 그리드 + 그리드 아래 작은 '앱 건의·오류 제보 →' 링크 1개
        self.assertIn('onclick="v2aOpenView(\'watch\')">', sec)
        self.assertIn('onclick="v2aLink(\'imjang\')">', sec)
        self.assertIn('<div class="v2a-l1 v2a-foot-ask"><button type="button" class="v2a-lk v2a-lk-feedback" onclick="v2aOpenView(\'feedback\')">앱 건의·오류 제보 →</button></div>', sec)
        # 2행 보조 4아이콘은 첫 방문·재방문 공통 한 벌(라벨이 같아 두 벌을 만들지 않는다)
        self.assertEqual(sec.count('class="v2a-d v2a-d2 '), 2)   # apply · news (나머지 2개는 class="v2a-d v2a-d2")
        self.assertEqual(sec.count('class="v2a-d v2a-d2'), 4)
        self.assertNotIn("v2a-foot-first", sec)
        # 두 벌을 CSS 로 토글한다
        self.assertIn("body.v2a-returning .v2a-hero-first { display: none; }", self.index)
        self.assertIn("body.v2a-returning .v2a-hero-return { display: flex; }", self.index)

    def test_dock_icons_and_report_card_lock_states(self):
        sec = self.sec
        # 4×2(8아이콘) 도크: 1행 4(core·rc + class="v2a-d" 2) + 2행 보조 4(class="v2a-d v2a-d2…")
        self.assertEqual(sec.count('class="v2a-d v2a-d-core"'), 1)
        self.assertEqual(sec.count('class="v2a-d v2a-d-rc"'), 1)
        self.assertEqual(sec.count("<button type=\"button\" class=\"v2a-d\""), 2)  # 살 수 있는 집 · 내 정보
        self.assertEqual(sec.count("<button type=\"button\" class=\"v2a-d v2a-d2"), 4)  # 관심·임장·청약·뉴스
        # 1행 4아이콘 순서: 버틸 수 있는 집(테라코타) → 살 수 있는 집 → 내 정보 → 성적표 카드(맨 뒤)
        dock = sec[sec.index('<nav class="v2a-dock"'):sec.index('</nav>', sec.index('<nav class="v2a-dock"'))]
        order = [dock.index("버틸 수 있는 집"), dock.index("살 수 있는 집"), dock.index("내 정보 입력"), dock.index("성적표 카드")]
        self.assertEqual(order, sorted(order))
        # 2행 4아이콘은 1행 아래에 순서대로: 관심 단지 → 임장 체크 → 청약 캘린더 → 부동산 뉴스
        order2 = [dock.index("관심 단지"), dock.index("임장 체크"), dock.index("청약 캘린더"), dock.index("부동산 뉴스")]
        self.assertEqual(order2, sorted(order2))
        self.assertGreater(order2[0], order[3])
        # 2027-01-02: 8카드 높이·폭·아이콘·라벨 기준선 통일 — grid-auto-rows:1fr + 카드 세로 가운데 정렬, 2행만의 축소 규격 제거
        self.assertIn(".v2a-dock { flex: 0 0 auto; display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); grid-auto-rows: 1fr; gap: 6px 7px; }", self.index)
        self.assertIn(".v2a-d { position: relative; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 7px; width: 100%; height: 100%; min-width: 0;", self.index)
        self.assertNotIn(".v2a-d2 .v2a-ico", self.index)
        self.assertNotIn(".v2a-d2 .v2a-lb", self.index)
        self.assertNotIn(".v2a-d2 { gap:", self.index)
        self.assertIn('onclick="v2aDock(\'survive\')"', sec)
        self.assertIn('onclick="v2aDock(\'buy\')"', sec)
        self.assertIn('onclick="v2aDock(\'info\')"', sec)
        self.assertIn('onclick="v2aDock(\'rc\')"', sec)
        self.assertIn('<span class="v2a-only-first">내 정보 입력</span><span class="v2a-only-return">내 정보 수정</span>', sec)
        # 입력 전: 맨 뒤 연한 비활성 + 자물쇠 + aria-disabled
        self.assertIn('id="v2aDockRc" onclick="v2aDock(\'rc\')" aria-disabled="true"', sec)
        self.assertIn(".v2a-d-rc { border: 1px dashed rgba(15, 27, 45, .18);", self.index)
        self.assertIn(".v2a-lock { position: absolute; top: -4px; right: -5px;", self.index)
        # 저장 후 재방문: 골드 테두리 + 골드 체크 배지
        self.assertIn("body.v2a-returning .v2a-d-rc { border: 1.5px solid rgba(216, 184, 120, .78);", self.index)
        self.assertIn("body.v2a-returning .v2a-unlock { display: grid; }", self.index)
        self.assertIn("body.v2a-returning .v2a-lock { display: none; }", self.index)
        self.assertIn('<span class="v2a-unlock" aria-hidden="true">', sec)

    def test_js_contract_strings(self):
        app = self.app
        for needle in [
            "function v2aShouldShow()",
            'if (typeof hasFilterQuery !== "undefined" && hasFilterQuery) return false;',
            'if (typeof needsOwnConditionLanding !== "undefined" && needsOwnConditionLanding) return false;',
            'try { if (window.radarTrack) window.radarTrack("input_start", {}, true); } catch (e) {}',
            "function v2aOpenCondition()",
            "function v2aOpenResults(mode)",
            "function v2aDock(item)",
            "function v2aLink(kind)",
            'document.body.classList.toggle("v2a-returning", isRet);',
            'rc.setAttribute("aria-disabled", isRet ? "false" : "true");',
            'document.querySelectorAll("[data-v2a-rows]")',
            "function v2aReturningData(saved)",
            "var psi = calcStressInfo(out.topRow);",
        ]:
            self.assertIn(needle, app, needle)
        # 42행: 도크·재방문 CTA(v2aDock·v2aOpenResults·v2aOpenView)는 전용 화면만 열고 input_complete 를 가짜로 남기지 않는다.
        # input_complete(collapseFilterPanel)는 '내 정보 입력' 화면의 저장 CTA(v2aSaveInput)에서만 실제 입력 완료로 실행한다.
        block = _v2a_js(app)
        for fn_name, nxt in [("function v2aDock(item)", "function v2aLink(kind)"), ("function v2aOpenResults(mode)", "function v2aDock(item)"), ("function v2aOpenView(view, opts)", "function v2aGoHome()")]:
            fn_src = block[block.index(fn_name):block.index(nxt, block.index(fn_name))]
            self.assertNotIn("collapseFilterPanel", fn_src, fn_name)
        save_src = block[block.index("function v2aSaveInput()"):block.index("function v2aScrollTo(el)")]
        self.assertIn("saveMyCondition()", save_src)
        self.assertIn("collapseFilterPanel()", save_src)
        # 견적 링크 복사는 저장 조건의 링크를 그대로 쓴다
        self.assertIn("shareOrCopyLink(buildConditionLinkForCond(sc.cond),", block)

    def test_boot_order_and_save_filter_state_guard(self):
        app = self.app
        boot = app[app.index(BOOT_START):]
        # 부트 블록에는 부르기만 한다(v2aHomeBoot 정의는 부트 밖) — 기존 부트 테스트 하네스가 깨지지 않게 try/catch
        self.assertNotIn("function v2aHomeBoot", boot)
        self.assertIn("try { v2aHomeBoot(); } catch (e) {}", boot)
        i_boot_call = boot.index("try { v2aHomeBoot(); } catch (e) {}")
        i_render = boot.index("  renderAll();\n}")
        self.assertLess(i_boot_call, i_render)  # 첫 renderAll 보다 먼저 켜서 주소창이 기본 조건으로 덮이지 않는다
        # saveFilterState 가드 (평형대 areaB를 남기고 홈이 떠 있는 동안 기본 조건으로 덮지 않는다)
        self.assertIn('if (typeof v2aHomeActive === "function" && v2aHomeActive()) {', app)
        self.assertIn('saveV2aAreaBands((typeof curAreaB !== "undefined" && curAreaB) ? curAreaB.slice() : []);', app)


class V2ABuildTimeTest(unittest.TestCase):
    def test_net_monthly_and_verdict(self):
        self.assertEqual(bs.v2a_net_monthly_man(7700), 520)
        self.assertEqual(bs.v2a_net_monthly_man(6000), 420)
        self.assertEqual(bs.v2a_net_monthly_man(10000), 650)
        self.assertEqual(bs.v2a_net_monthly_man(0), 0)
        self.assertEqual(bs.v2a_verdict_for(25), ("safe", "안정"))
        self.assertEqual(bs.v2a_verdict_for(39), ("warn", "주의"))
        self.assertEqual(bs.v2a_verdict_for(42), ("warn", "주의"))
        self.assertEqual(bs.v2a_verdict_for(43), ("risk", "위험"))
        self.assertEqual(bs.v2a_eok_short(60000), "6억")
        self.assertEqual(bs.v2a_eok_short(58300), "5.8억")

    def _row(self, sale, hh=800, area=84.0, toheo=0, group="BUSAN", sgg="해운대구", emd="우동", nm="테스트단지"):
        r = [0] * 29
        r[1] = group
        r[2] = sgg
        r[3] = emd
        r[4] = nm
        r[5] = hh
        r[6] = sale
        r[25] = area
        r[26] = toheo
        return r

    def test_example_teaser_uses_real_ssot_formula(self):
        rows = [
            self._row(75000, nm="상한초과"),          # 6억 상한 밖
            self._row(60000, hh=800, nm="적격최고"),   # 조건: 6억 이하 최고 적격
            self._row(60000, hh=300, nm="동률소단지"),
            self._row(60000, hh=900, toheo=1, nm="토허제"),  # 토허제 제외
            self._row(55000, hh=100, nm="300세대미만"),      # 300세대 미만 제외
            self._row(58000, hh=1200, nm="적격낮음"),
        ]
        t = bs.v2a_example_teaser(rows)
        self.assertTrue(t["ok"])
        self.assertEqual(t["sale"], 60000)
        self.assertEqual(t["sale_short"], "6억")
        self.assertEqual(t["net_man"], 520)
        info = bs.calc_real_cash_info_man(60000, 84.0, False, "BUSAN", houses=1, first_home=0, income_man=7700, mode="LIVE")
        pmt = bs._calc_pmt_man(info["loan"], 4.0, 30)
        self.assertEqual(t["pmt"], pmt)
        self.assertEqual(t["mgmt"], 60)
        self.assertEqual(t["remain"], 520 - pmt - 60)
        self.assertEqual(t["pct"], int(round(pmt / 520 * 100)))
        self.assertEqual(t["verdict_key"], bs.v2a_verdict_for(t["pct"])[0])
        self.assertIn("실거래 6억 단지(해운대구 우동) 기준", t["note"])
        self.assertIn("관리비 60만 가정", t["note"])

    def test_example_teaser_fallback_without_data(self):
        t = bs.v2a_example_teaser([])
        self.assertFalse(t["ok"])
        self.assertEqual(t["net_man"], 520)
        self.assertEqual(t["remain"], 520 - t["pmt"] - 60)
        self.assertIn("관리비 60만 가정", t["note"])

    def test_html_builder_uses_args(self):
        t = {"verdict_key": "risk", "verdict_txt": "위험", "sale_short": "5.8억", "net_man": 520, "pmt": 199,
             "mgmt": 60, "remain": 261, "pct": 38, "note": "테스트 각주"}
        html = bs.build_v2a_home_html(12345, t)
        self.assertIn("전국 <span data-v2a-rows>12,345개 단지</span>", html)
        self.assertIn('<span class="v2a-pcond">5.8억 아파트 · 세후 월 520만</span>', html)
        self.assertIn("v2a-verdict v2a-v-risk", html)
        self.assertIn('<span class="v2a-num">261</span>', html)
        self.assertIn('style="width:38%"', html)
        self.assertIn("테스트 각주", html)
        # 음수 남는 돈은 − 표기 + is-sm
        t2 = dict(t, remain=-12, pct=120, verdict_key="risk")
        html2 = bs.build_v2a_home_html(1, t2)
        self.assertIn('<span class="v2a-num">−12</span>', html2)
        self.assertIn('style="width:100%"', html2)


V2A_RUNTIME_HEAD = r'''
var __out = {};
var __tracked = [];
function setTimeout(fn, ms) { return 0; }
function __El(id) { this.id = id; this.style = {}; this.attrs = {}; this.textContent = ""; this.innerHTML = ""; this.hidden = false; }
__El.prototype.setAttribute = function (k, v) { this.attrs[k] = String(v); };
__El.prototype.getAttribute = function (k) { return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; };
var __bodyCls = {};
var __ids = {};
function __mk(id) { if (!__ids[id]) __ids[id] = new __El(id); return __ids[id]; }
var __rowNodes = [__mk("rowsNode")];
var document = {
  body: { classList: {
    add: function (c) { __bodyCls[c] = true; },
    remove: function (c) { __bodyCls[c] = false; },
    toggle: function (c, on) { if (on === undefined) on = !__bodyCls[c]; __bodyCls[c] = !!on; },
    contains: function (c) { return !!__bodyCls[c]; }
  } },
  getElementById: function (id) { return __mk(id); },
  querySelectorAll: function (sel) { if (sel === "[data-v2a-rows]") return __rowNodes; return []; }
};
var window = { DATA_DATE: "2026.12.26", radarTrack: function (ev) { __tracked.push(ev); }, scrollTo: function () {} };
var ROWS = [];
var isFullLoaded = false, isLiteLoaded = true;
var hasFilterQuery = false, needsOwnConditionLanding = false, initQ = null;
var __saved = null;
var __log = [];
function sanitizeCond(c) {
  c = c || {};
  return { mode: c.mode === "GAP" ? "GAP" : "LIVE", reg: c.reg || "ALL", cash: Number(c.cash) || 0, houses: c.houses || 1,
           first: c.first ? 1 : 0, inc: Number(c.inc) || 0, goal: c.goal || "MAX", hh300: c.hh300 !== 0, net: Number(c.net) || 0 };
}
function condKey(c) { return [c.mode, c.reg, c.cash, c.houses, c.first, c.inc, c.goal, c.net].join("|"); }
function withCond(cond, fn) {
  var a = curMode, b = curIncome, c = curHouses, d = curFirstHome;
  curMode = cond.mode; curIncome = cond.inc; curHouses = cond.first ? 1 : cond.houses; curFirstHome = cond.first ? 1 : 0;
  try { return fn(); } finally { curMode = a; curIncome = b; curHouses = c; curFirstHome = d; }
}
var curMode = "LIVE", curIncome = 0, curHouses = 1, curFirstHome = 0, curCash = 30000;
function passCoreFilters(d, cond) { return !!(d && d.ok); }
function calcRealBurden(d, mode) { return d.req; }
function calcStressInfo(d) { return { hasLoan: true, m4: d.m4 }; }
function estimateNetMonthlyMan(a) { if (!a || a <= 0) return 0; var r = a <= 4000 ? 0.88 : (a <= 6000 ? 0.84 : (a <= 8000 ? 0.81 : (a <= 10000 ? 0.78 : (a <= 15000 ? 0.73 : 0.68)))); return Math.round(a * r / 12); }
function fmtEok(m) { return Math.round(m / 10000) + "억"; }
function shortCashText(v) { return v >= 10000 ? (Math.round((v / 10000) * 10) / 10) + "억" : v + "만 원"; }
function shortIncomeText(v) { return v >= 10000 ? "연봉 " + (Math.round((v / 10000) * 10) / 10) + "억" : "연봉 " + (Math.round((v / 1000) * 10) / 10) + "천만"; }
function getSavedCondition() { return __saved; }
function compareSavedCondition() { return __cmp; }
var __cmp = null;
function applyCondToCurrent(c) { __log.push("apply"); }
function setFilterCollapsed(v) { __log.push("collapse:" + v); }
function renderAll() { __log.push("render"); }
function showAppToast(m) { __log.push("toast:" + m); }
function setGoal(g) { __log.push("goal:" + g); }
function setView(v) { __log.push("view:" + v); }
function shareOrCopyLink(url, title) { __log.push("share:" + url); return url; }
function buildConditionLinkForCond(c) { return "https://x/?" + condKey(c); }
function buildConditionSummaryBase(c) { return "요약"; }
function clampCashValue(v) { return v; }
'''


def _run_v2a(body_js, setup_js=""):
    if quickjs is None:
        raise unittest.SkipTest("quickjs 패키지가 없어 실행 테스트를 건너뜁니다")
    ctx = quickjs.Context()
    ctx.eval(V2A_RUNTIME_HEAD)
    ctx.eval(_v2a_js(bs.APP_JS_CODE))
    if setup_js:
        ctx.eval(setup_js)
    ctx.eval(body_js)
    return json.loads(ctx.eval("JSON.stringify(__out)"))


def _mk_rows_js():
    return r'''
function R(id, sale, req, m4, score, sig, ok) { var a = new Array(29).fill(0); a[0] = id; a[5] = 500; a[6] = sale; a[13] = score || 0; a[17] = sig || ""; a.req = req; a.m4 = m4 || 0; a.ok = ok !== false; return a; }
ROWS = [R("A", 60000, 19000, 201, 80, "DROP"), R("B", 50000, 15000, 160, 40, ""), R("C", 70000, 25000, 230, 90, "DROP"), R("D", 55000, 19000, 180, 50, "KB_LOW")];
'''


@unittest.skipIf(quickjs is None, "quickjs 없음")
class V2ARuntimeTest(unittest.TestCase):
    def test_should_show_rules_preserve_existing_flows(self):
        out = _run_v2a("""
          __out.a = v2aShouldShow();
          hasFilterQuery = true; __out.b = v2aShouldShow(); hasFilterQuery = false;
          needsOwnConditionLanding = true; __out.c = v2aShouldShow(); needsOwnConditionLanding = false;
          initQ = "해운대"; __out.d = v2aShouldShow(); initQ = null;
          __out.e = v2aShouldShow();
        """)
        self.assertEqual(out, {"a": True, "b": False, "c": False, "d": False, "e": True})

    def test_soft_landing_opens_v2a_home_despite_filter_query(self):
        # 2027-01-01: 유튜브 프리셋·공유·세금/월급 유입(v2aSoftLanding)은 조건 쿼리가 있어도 V2-A 홈으로 연다(q 검색만 예외)
        out = _run_v2a("""
          hasFilterQuery = true;
          v2aSoftLanding = true; __out.a = v2aShouldShow();
          needsOwnConditionLanding = true; __out.b = v2aShouldShow();
          initQ = "해운대"; __out.c = v2aShouldShow(); initQ = null;
          v2aSoftLanding = false; __out.d = v2aShouldShow();
        """)
        self.assertEqual(out, {"a": True, "b": True, "c": False, "d": False})

    def test_verdict_and_rate(self):
        out = _run_v2a("""
          __out.v = [v2aVerdictFor(0), v2aVerdictFor(25), v2aVerdictFor(26), v2aVerdictFor(42), v2aVerdictFor(43)];
          __out.r = [v2aNetRatePct(7000), v2aNetRatePct(10000), v2aNetRatePct(20000)];
          __out.upd = v2aUpdLabel();
        """)
        self.assertEqual([x["txt"] for x in out["v"]], ["안정", "안정", "주의", "주의", "위험"])
        self.assertEqual([x["key"] for x in out["v"]], ["safe", "safe", "warn", "warn", "risk"])
        self.assertEqual(out["r"], [81, 78, 68])
        self.assertEqual(out["upd"], "내 조건 기준 · 12/26 08:30 갱신")

    def test_returning_data_counts_and_money(self):
        out = _run_v2a("""
          var d = v2aReturningData({ cond: { mode: "LIVE", reg: "ALL", cash: 20000, inc: 10000, houses: 1, first: 0, hh300: 1 } });
          __out = { cnt: d.cnt, bargain: d.bargain, topSale: d.topSale, pmt: d.pmt, pct: d.pct, remain: d.remain, net: d.netMan, vk: d.verdict.key, vt: d.verdict.txt, note: d.note };
        """, _mk_rows_js())
        self.assertEqual(out["cnt"], 3)       # A·B·D (C 는 현금 초과)
        self.assertEqual(out["bargain"], 2)   # A(80점) · D(KB_LOW)
        self.assertEqual(out["topSale"], 60000)
        self.assertEqual(out["net"], 650)
        self.assertEqual(out["pmt"], 201)
        self.assertEqual(out["pct"], round(201 / 650 * 100))
        self.assertEqual(out["remain"], 650 - 201 - 60)
        self.assertEqual((out["vk"], out["vt"]), ("warn", "주의"))
        self.assertEqual(out["note"], "연봉 1억 × 78% ÷ 12 = 세후 월 650만 추정 · 관리비 60만 가정")

    def test_returning_data_net_override_gap_and_empty(self):
        out = _run_v2a("""
          var a = v2aReturningData({ cond: { mode: "LIVE", cash: 20000, inc: 0, net: 520, houses: 1, hh300: 1 } });
          __out.a = { net: a.netMan, note: a.note };
          var g = v2aReturningData({ cond: { mode: "GAP", cash: 20000, inc: 10000, houses: 1, hh300: 1 } });
          __out.g = { pmt: g.pmt, vt: g.verdict.txt, note: g.note };
          ROWS = []; __v2aCache = { rowsRef: null, key: "", data: null };
          var e = v2aReturningData({ cond: { mode: "LIVE", cash: 20000, inc: 10000, houses: 1, hh300: 1 } });
          __out.e = { cnt: e.cnt, topRow: e.topRow, remain: e.remain };
        """, _mk_rows_js())
        self.assertEqual(out["a"]["net"], 520)
        self.assertIn("입력한 월 실수령 520만 적용", out["a"]["note"])
        self.assertEqual(out["g"]["pmt"], 0)
        self.assertEqual(out["g"]["vt"], "갭투자")
        self.assertIn("관리비만 반영", out["g"]["note"])
        self.assertEqual(out["e"]["cnt"], 0)
        self.assertIsNone(out["e"]["topRow"])

    def test_render_first_vs_returning_and_dock_state(self):
        out = _run_v2a("""
          v2aHomeBoot();
          __out.boot = { on: __bodyCls["v2a-on"], ret: !!__bodyCls["v2a-returning"], rc: document.getElementById("v2aDockRc").getAttribute("aria-disabled"), rowsTxt: __rowNodes[0].textContent };
          __saved = { cond: { mode: "LIVE", reg: "ALL", cash: 20000, inc: 10000, houses: 1, first: 0, hh300: 1 } };
          __cmp = { newOnes: ["x", "y"] };
          v2aRender();
          __out.ret = { cls: !!__bodyCls["v2a-returning"], rc: document.getElementById("v2aDockRc").getAttribute("aria-disabled"),
                        cond: document.getElementById("v2aCondLine").textContent, top: document.getElementById("v2aTopSale").textContent,
                        verdict: document.getElementById("v2aVerdict").innerHTML, vcls: document.getElementById("v2aVerdict").className, remain: document.getElementById("v2aRemainNum").textContent,
                        pct: document.getElementById("v2aGaugePct").textContent, fill: document.getElementById("v2aGaugeFill").style.width,
                        elig: document.getElementById("v2aElig").textContent, bar: document.getElementById("v2aBargain").textContent,
                        newTxt: document.getElementById("v2aNewWrap").innerHTML, shown: document.getElementById("v2aNewWrap").hidden === false,
                        ledger: document.getElementById("v2aLedger").innerHTML, note: document.getElementById("v2aNote").textContent,
                        proof: document.getElementById("v2aProof").className };
        """, _mk_rows_js())
        self.assertEqual(out["boot"], {"on": True, "ret": False, "rc": "true", "rowsTxt": "4개 단지"})
        r = out["ret"]
        self.assertTrue(r["cls"])
        self.assertEqual(r["rc"], "false")
        self.assertEqual(r["cond"], "현금 2억 · 월 650만")
        self.assertEqual(r["top"], "최고 6억")
        self.assertIn("주의", r["verdict"])
        self.assertEqual(r["vcls"], "v2a-verdict v2a-v-warn")
        self.assertEqual(r["remain"], "389")
        self.assertEqual(r["pct"], "31%")
        self.assertEqual(r["fill"], "31%")
        self.assertEqual(r["elig"], "3곳")
        self.assertEqual(r["bar"], "급매 2곳")
        self.assertTrue(r["shown"])
        self.assertIn("새로 열린 집 <b>2곳</b>", r["newTxt"])
        self.assertIn("원리금 <b>201</b>", r["ledger"])
        self.assertIn("res\">389만", r["ledger"])
        self.assertEqual(r["proof"], "v2a-proof v2a-is-warn")
        # 새로 열린 집이 없으면 숨긴다(가짜 델타 금지)
        out2 = _run_v2a("""
          __saved = { cond: { mode: "LIVE", reg: "ALL", cash: 20000, inc: 10000, houses: 1, first: 0, hh300: 1 } };
          __cmp = { newOnes: [] };
          v2aHomeBoot(); v2aRender();
          __out = { hidden: document.getElementById("v2aNewWrap").hidden, html: document.getElementById("v2aNewWrap").innerHTML };
        """, _mk_rows_js())
        self.assertTrue(out2["hidden"])
        self.assertEqual(out2["html"], "")

    def test_boot_skipped_for_condition_query_and_exit_flows(self):
        out = _run_v2a("""
          hasFilterQuery = true; v2aHomeBoot(); __out.a = { on: !!__bodyCls["v2a-on"] };
          hasFilterQuery = false; v2aHomeBoot(); __out.b = !!__bodyCls["v2a-on"];
          v2aStart(); __out.c = { on: !!__bodyCls["v2a-on"], view: V2A_VIEW, tracked: __tracked.slice(), log: __log.slice() };
        """)
        self.assertFalse(out["a"]["on"])
        self.assertTrue(out["b"])
        # 42행: 처음 방문 CTA(v2aStart)는 홈을 끄지 않고 전용 '내 정보 입력' 화면(input)을 연다
        self.assertTrue(out["c"]["on"])
        self.assertEqual(out["c"]["view"], "input")
        self.assertEqual(out["c"]["tracked"], ["input_start"])
        self.assertIn("collapse:false", out["c"]["log"])

    def test_open_results_applies_saved_condition_without_input_complete(self):
        out = _run_v2a("""
          v2aHomeBoot();
          __saved = { cond: { mode: "LIVE", reg: "ALL", cash: 20000, inc: 10000, houses: 1, first: 0, hh300: 1 } };
          v2aOpenResults("list");
          __out = { on: !!__bodyCls["v2a-on"], view: V2A_VIEW, log: __log.slice(), tracked: __tracked.slice() };
        """)
        # 42행: 재방문 CTA(v2aOpenResults)는 전용 '버틸 수 있는 집'(survive) 화면을 열고 저장 조건을 적용한다
        self.assertTrue(out["on"])
        self.assertEqual(out["view"], "survive")
        self.assertEqual(out["tracked"], [])  # 자동 표시 경로는 input_start/complete 를 남기지 않는다
        self.assertIn("apply", out["log"])
        self.assertNotIn("collapse:true", out["log"])
        # v2aOpenResults 경로는 input_start(radarTrack) 를 부르지 않는다
        self.assertNotIn("v2aStart", bs.APP_JS_CODE[bs.APP_JS_CODE.index("function v2aOpenResults(mode)"):bs.APP_JS_CODE.index("function v2aDock(item)")])

    def test_dock_rc_locked_toast_and_copycond_link(self):
        out = _run_v2a("""
          v2aHomeBoot();
          v2aDock("rc");
          __out.a = { log: __log.slice(), on: !!__bodyCls["v2a-on"], view: V2A_VIEW };
          __log = [];
          __saved = { cond: { mode: "LIVE", reg: "ALL", cash: 20000, inc: 10000, houses: 1, first: 0, hh300: 1 } };
          v2aHomeBoot();
          v2aLink("copycond");
          __out.b = { log: __log.slice(), on: !!__bodyCls["v2a-on"], view: V2A_VIEW };
        """, _mk_rows_js())
        self.assertTrue(any(x.startswith("toast:") for x in out["a"]["log"]))
        # 42행: 입력 전 성적표 카드는 잠겨 있고, 누르면 안내 후 '내 정보 입력'(input) 화면으로 간다
        self.assertTrue(out["a"]["on"])
        self.assertEqual(out["a"]["view"], "input")
        self.assertIn("collapse:false", out["a"]["log"])
        # 조건 링크 복사는 저장 조건 링크를 공유하고 화면(재방문 홈)은 그대로 둔다
        self.assertTrue(out["b"]["on"])
        self.assertTrue(any(x.startswith("share:https://x/?") for x in out["b"]["log"]))


SAVE_FILTER_SHIM = r'''
var __out = { replaced: 0 };
var location = { search: "", origin: "https://x", pathname: "/" };
function URLSearchParams(q) {
  this._m = {};
  var s = String(q || "").replace(/^\?/, "");
  if (s) s.split("&").forEach(function (kv) { var i = kv.indexOf("="); var k = i === -1 ? kv : kv.slice(0, i); var v = i === -1 ? "" : kv.slice(i + 1); this._m[decodeURIComponent(k)] = decodeURIComponent(v); }, this);
}
URLSearchParams.prototype.get = function (k) { return Object.prototype.hasOwnProperty.call(this._m, k) ? this._m[k] : null; };
URLSearchParams.prototype.set = function (k, v) { this._m[k] = String(v); };
URLSearchParams.prototype.delete = function (k) { delete this._m[k]; };
URLSearchParams.prototype.toString = function () { var self = this; return Object.keys(this._m).map(function (k) { return encodeURIComponent(k) + "=" + encodeURIComponent(self._m[k]); }).join("&"); };
var history = { replaceState: function () { __out.replaced++; } };
var localStorage = { setItem: function () {} };
var document = { getElementById: function () { return { value: "" }; } };
function clampCashValue(v) { return v; }
var curMode = "LIVE", curRegion = "ALL", curCash = 30000, curGoal = "MAX", curIncome = 10000, curNetMonthly = 0, curHouses = 1, curFirstHome = 0, curHh300 = true;
var pristineLanding = false;
'''


@unittest.skipIf(quickjs is None, "quickjs 없음")
class V2ASaveFilterGuardTest(unittest.TestCase):
    def _run(self, active_js):
        ctx = quickjs.Context()
        ctx.eval(SAVE_FILTER_SHIM)
        ctx.eval(bs.APP_JS_CODE[bs.APP_JS_CODE.index("function saveFilterState() {"):bs.APP_JS_CODE.index("/* ── 공유용 조건 딥링크")])
        ctx.eval(active_js)
        ctx.eval("saveFilterState();")
        return json.loads(ctx.eval("JSON.stringify(__out)"))

    def test_v2a_on_skips_url_and_state_overwrite(self):
        res = self._run("function v2aHomeActive() { return true; }")
        self.assertEqual(res["replaced"], 0)

    def test_off_writes_url_as_before(self):
        res = self._run("function v2aHomeActive() { return false; }")
        self.assertEqual(res["replaced"], 1)

    def test_missing_v2a_function_keeps_old_behavior(self):
        # 다른 테스트의 saveFilterState 단독 하네스처럼 v2aHomeActive 가 없어도 기존과 같이 동작한다
        res = self._run("")
        self.assertEqual(res["replaced"], 1)


if __name__ == "__main__":
    unittest.main()
