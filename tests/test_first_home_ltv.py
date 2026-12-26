"""생애최초 LTV(지방 80%·수도권/규제 70%)·일반 규제지역 40% 최신화 + 등급 카드 로딩 스켈레톤/캐시 버스팅 검증.

실행: python3 -m unittest discover -s tests -v  (저장소 루트에서)

- quickjs로 실제 calcDynamicLoan/getLoanRule 실행:
  · 생애최초 지방(수도권 밖 비규제): LTV 80% · 최대 6억 상한
  · 생애최초 수도권·규제지역: LTV 70% · 시가별 상한(15억↓ 6억 / 15~25억 4억 / 25억↑ 2억) · 6개월 전입 의무 문구
  · 일반 규제지역(토허제): 무주택·처분조건부 1주택 40%(시가별 상한), 2주택 이상 0%
  · 일반 비규제: 무주택·1주택 70%, 2주택 이상 60% (기존 유지)
  · 기존 URL·저장 조건(first 파라미터 없음) 하위호환, first=1 이면 houses=1로 모순 정리
- 상세 페이지(render_detail_html)의 규제지역 LTV 40%·시가별 상한 반영과 안내 문구
- 로딩 전 다크 글래스 스켈레톤 노출 → 데이터 로딩 완료 후 실제 등급 카드 전환
- 캐시 버스팅: app.js?v=<내용해시> · data.js?v=<내용해시>, sw.js 캐시 버전(v3/v2) 갱신
"""
import json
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
except Exception:  # pragma: no cover
    quickjs = None

try:
    import esprima  # type: ignore
except Exception:  # pragma: no cover
    esprima = None

DIST = os.path.join(REPO_ROOT, "dist")


def _extract(app, start_marker, end_marker):
    s = app.index(start_marker)
    e = app.index(end_marker, s)
    return app[s:e]


LOAN_BLOCK_START = "// ── 주택 보유·구입 조건별 LTV·한도 정책"
LOAN_BLOCK_END = "function syncFirstHomeBtn()"
SANITIZE_START = "function sanitizeCond(c) {"
SANITIZE_END = "function shortCashText(v) {"


def _run_loan_js(body):
    ctx = quickjs.Context()
    ctx.eval(_extract(bs.APP_JS_CODE, LOAN_BLOCK_START, LOAN_BLOCK_END))
    ctx.eval("var __out = {};")
    ctx.eval(body)
    return json.loads(ctx.eval("JSON.stringify(__out)"))


class FirstHomeStaticTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.index = f.read()
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            cls.app = f.read()
        with open(os.path.join(DIST, "data.js"), encoding="utf-8") as f:
            cls.data_js = f.read()
        with open(os.path.join(DIST, "sw.js"), encoding="utf-8") as f:
            cls.sw = f.read()
        with open(os.path.join(REPO_ROOT, "build_site.py"), encoding="utf-8-sig") as f:
            cls.source = f.read()

    def test_first_home_toggle_and_hint_in_markup(self):
        self.assertEqual(self.app, bs.APP_JS_CODE)
        for html in (self.index, self.source):
            for needle in [
                'id="firstHomeBtn"',
                "onclick=\"toggleFirstHome()\"",
                'aria-pressed="false"',
                "생애최초 무주택 (지방 80% · 수도권 70%)",
                'id="loanRuleHint"',
                "무주택·처분조건부 1주택 40%(시가별 6·4·2억 상한)",
                'id="shLoanNote"',
            ]:
                self.assertIn(needle, html)
        for needle in [
            "function getLoanRule(isToheo, houses, firstHome, group, priceMan)",
            "function isSudogwonGroup(group)",
            "function loanPriceCapMan(priceMan)",
            "function toggleFirstHome()",
            "function syncFirstHomeBtn()",
            "function syncLoanRuleHint()",
            "6개월 내 전입 의무",
            "지방 비규제 LTV 80% (최대 6억)",
            "수도권·규제지역 LTV 70% (시가별 6/4/2억)",
            "규제지역 무주택·처분조건부 1주택 LTV 40% (시가별 6/4/2억 상한)",
            "생애최초는 무주택 구입 기준",
            'if (curFirstHome) params.set("first", "1"); else params.delete("first");',
            'var pFirst = params.get("first");',
            'if (first) houses = 1; // 생애최초는 무주택 구입 기준',
            '["mode", "reg", "cash", "goal", "inc", "net", "houses", "first", "hh300"]',
        ]:
            self.assertIn(needle, self.app)
        if esprima is not None:
            esprima.parseScript(self.app)

    def test_stale_ltv_50_percent_removed_everywhere(self):
        app = bs.APP_JS_CODE
        self.assertNotIn("ltv = houses === 1 ? 0.5 : 0.0", app)
        self.assertNotIn("ltv = houses === 1 ? 0.7 : 0.6", app)
        self.assertNotIn("curHouses === 1 ? 50 : 0", app)
        self.assertNotIn("hNow === 1 ? 50 : 0", app)
        self.assertNotIn("ltv50", app)
        # 상세 페이지·임장·상세 CTA 프리필은 메인 앱과 같은 SSOT(detail_real_cash_info)로 계산한다
        self.assertIn("def detail_real_cash_info(item, dm=None):", self.source)
        self.assertIn('ssot = detail_real_cash_info(item, dm)', self.source)
        self.assertIn('ltv_rate = ssot["ltv_pct"] / 100.0', self.source)
        # 예전 상세 페이지만의 40%/70% 하드코딩·round 계산은 남아 있지 않는다
        self.assertNotIn('ltv_amt = min(int(round(rep["sale_avg"] * 0.40)), cap_man)', self.source)
        self.assertNotIn('ltv_amt = min(int(round(rep["sale_avg"] * 0.40)), cap)', self.source)
        self.assertNotIn("ltv_rate = 0.40", self.source)
        self.assertNotIn("ltv_rate = 0.70", self.source)
        self.assertNotIn('ltv_amt = int(round(sale * 0.70))', self.source)
        self.assertNotIn("loan = min(int(round(r[6] * 0.40)), cap)", self.source)

    def test_cache_busting_uses_content_hashes_and_bumps_sw_caches(self):
        m_app = re.search(r'<script src="app\.js\?v=([0-9a-f]{10})"></script>', self.index)
        m_data = re.search(r'<script src="data\.js\?v=([0-9a-f]{10})" defer', self.index)
        self.assertIsNotNone(m_app, "index.html app.js?v=내용해시 스크립트 태그 필요")
        self.assertIsNotNone(m_data, "index.html data.js?v=내용해시 스크립트 태그 필요")
        self.assertEqual(m_app.group(1), bs.asset_version(bs.APP_JS_CODE))
        self.assertEqual(m_data.group(1), bs.asset_version(self.data_js))
        self.assertNotEqual(m_app.group(1), bs.asset_version(bs.APP_JS_CODE + "x"))
        # data.js 로딩 실패 시에도 등급 카드가 로딩 문구에 갇히지 않는다
        self.assertIn('onerror="window.onFullRowsFailed&&window.onFullRowsFailed()"', self.index)
        # 서비스 워커: 캐시 버전 갱신 + 이전 캐시 정리 + skipWaiting/clients.claim
        self.assertEqual(self.sw, bs.PWA_SW_JS)
        self.assertIn('var APT_RADAR_STATIC_CACHE = "apt-radar-static-v3";', self.sw)
        self.assertIn('var APT_RADAR_HTML_CACHE = "apt-radar-html-v2";', self.sw)
        self.assertIn("self.skipWaiting()", self.sw)
        self.assertIn("self.clients.claim()", self.sw)
        self.assertIn("caches.delete(key)", self.sw)
        # 로딩 완료 콜백에서 등급 카드를 즉시 다시 그린다
        self.assertIn("if (typeof renderFlexCard === \"function\") renderFlexCard();", self.app)

    def test_loading_skeleton_markup_and_mobile_fallbacks(self):
        for html in (self.index, self.source):
            for needle in [
                ".fc-skel-title",
                ".fc-skel-gauge",
                ".fc-skel-pills span",
                "@keyframes fcSkelMove",
                "@supports not ((-webkit-background-clip: text) or (background-clip: text))",
                ".loan-hint",
                ".sh-loan-note",
                "-webkit-text-fill-color: var(--fc-mid)",
            ]:
                self.assertIn(needle, html)
        self.assertIn(".fc-skel {", self.index)
        self.assertIn(".fc-skel {{", self.source)
        for needle in [
            "var FLEX_SKELETON_HTML = '<div class=\"fc-inner fc-skel\"",
            "전국 35,000여 단지 기준으로 내 등급을 계산하고 있어요…",
            "보유 현금·월급 컷에 닿는 단지 데이터를 불러오는 중이에요.",
            "el.innerHTML = FLEX_SKELETON_HTML;",
            "el.style.display = \"block\";",
            "function renderFlexCard()",
            "window.onFullRowsFailed = function()",
            "단지 데이터를 불러오지 못했어요",
            "생애최초 우대가 유리할 때 자동 적용 (불리한 구간은 일반 기준)",
            "function getEffectiveLoanRule(isToheo, houses, firstHome, group, priceMan, incomeMan)",
            "function loanAmountForRule(priceMan, incomeMan, rule)",
        ]:
            self.assertIn(needle, self.app)
        # 필터 안내 문구(초기값)와 상세 페이지 안내 문구 확인
        self.assertIn("무주택·처분조건부 1주택 40%(시가별 6·4·2억 상한)", self.index)
        self.assertIn("생애최초 우대가 유리할 때 자동 적용돼요(불리한 구간은 일반 기준)", self.source)


class DetailPageLtvTest(unittest.TestCase):
    def _sample(self, sale, sgg="강남구", emd="논현동", group="SEOUL"):
        return {
            "cid": "1" if group == "SEOUL" else "12112",
            "nm": "테스트아파트",
            "sgg": sgg,
            "emd": emd,
            "hh": 1200,
            "gap_man": 20000,
            "j_ratio": 65.0,
            "rc": "0",
            "group": group,
            "rep": {"sale_avg": sale, "lease_avg": sale * 0.6, "area": 84.9},
            "rt": {"deal_amt": sale, "deal_date": "2026-12-01", "diff_avg": 0.0, "sig_type": "RT_NORM"},
        }

    def test_toheo_detail_page_uses_ltv_40_percent_with_price_tier_cap(self):
        # 10억(<=15억): 40% = 4억 (상한 6억) → 대출 40,000만
        h1 = bs.render_detail_html(self._sample(100000))
        self.assertIn("LTV 40%", h1)
        self.assertNotIn("LTV 50%", h1)
        self.assertIn("실거주 총 실부담 (LTV 40%+부대비)", h1)
        # 20억(15~25억): 40% = 8억이지만 상한 4억 → 대출 40,000만
        h2 = bs.render_detail_html(self._sample(200000))
        self.assertIn("LTV 40%", h2)
        # 30억(>25억): 상한 2억 → 대출 20,000만
        h3 = bs.render_detail_html(self._sample(300000))
        self.assertIn("LTV 40%", h3)
        # 상세 페이지 안내 문구에 생애최초 기준도 함께 적는다
        for h in (h1, h2, h3):
            self.assertIn("생애최초는 지방 비규제 80%(최대 6억) · 수도권·규제지역 70%(시가별 6·4·2억 · 6개월 내 전입 의무)", h)

    def test_detail_page_loan_amount_matches_40_percent_and_caps(self):
        import build_site as bs2

        def loan_of(sale):
            html = bs2.render_detail_html(self._sample(sale))
            row = re.search(r"<span>실거주 총 실부담 \(LTV 40%\+부대비\)</span><strong>(.*?)</strong>", html)
            self.assertIsNotNone(row)
            return row.group(1)

        # 실부담 = 메인 앱 SSOT(calcRealCashInfo 미러)와 같은 식:
        # 매매가 - min(floor(매매가×0.4), 시가별 상한) + 취득세(+농특세)·중개보수(VAT)
        for sale, cap in [(100000, 60000), (200000, 40000), (300000, 20000)]:
            item = self._sample(sale)
            info = bs.detail_real_cash_info(item)
            self.assertEqual(info["loan"], min(int(sale * 0.40), cap))
            self.assertEqual(loan_of(sale), bs.fmt_eok(info["real_cash"]))
            self.assertEqual(info["real_cash"],
                             (sale - info["loan"]) + info["tax_total"] + info["fee_total"])

    def test_non_toheo_detail_page_stays_ltv_70_percent(self):
        h = bs.render_detail_html(self._sample(85000, sgg="해운대구", emd="중동", group="BUSAN"))
        self.assertIn("LTV 70%", h)
        self.assertNotIn("LTV 50%", h)


@unittest.skipIf(quickjs is None, "quickjs 없음")
class LoanRuleRuntimeTest(unittest.TestCase):
    def test_first_home_local_80_percent_with_6eok_cap(self):
        body = r'''
        __out.rows = [
          ["지방5억", calcDynamicLoan(50000, 0, 1, 0, 1, "BUSAN")],
          ["지방10억", calcDynamicLoan(100000, 0, 1, 0, 1, "BUSAN")],
          ["지방20억", calcDynamicLoan(200000, 0, 1, 0, 1, "LOCAL")],
          ["지방10억_DSR3억", calcDynamicLoan(100000, 0, 1, 5000, 1, "BUSAN")],
          ["지방_규제플래그", calcDynamicLoan(100000, 1, 1, 0, 1, "DAEGU")]
        ];
        var r = getLoanRule(0, 1, 1, "BUSAN", 100000);
        __out.rule = { ltvPct: r.ltvPct, capMan: r.capMan, label: r.label, note: r.note, local: r.local };
        __out.pureFirst = {
          "5억": loanAmountForRule(50000, 0, r),
          "10억": loanAmountForRule(100000, 0, r)
        };
        '''
        res = _run_loan_js(body)
        rows = dict(res["rows"])
        # 생애최초 우대(80%·6억 상한)가 유리할 때만 적용되고, 불리한 구간은 일반 무주택 70%로 보장된다
        self.assertEqual(rows["지방5억"], 40000)       # 5억 × 80% = 4억 > 일반 3.5억
        self.assertEqual(rows["지방10억"], 70000)      # 일반 7억이 6억 상한보다 크므로 일반 기준 유지
        self.assertEqual(rows["지방20억"], 140000)     # 일반 70% 14억 유지
        self.assertEqual(rows["지방10억_DSR3억"], 30000)  # 연소득 5천 × 6 = 3억 DSR 상한 (둘 다 동일)
        self.assertEqual(rows["지방_규제플래그"], 60000)  # 규제 플래그면 일반 40%(4억) vs 생애최초 70%·6억 = 6억
        self.assertEqual(res["rule"]["ltvPct"], 80)
        self.assertEqual(res["rule"]["capMan"], 60000)
        self.assertTrue(res["rule"]["local"])
        self.assertIn("지방 비규제 LTV 80%", res["rule"]["label"])
        self.assertIn("6억", res["rule"]["note"])
        self.assertIn("생애최초 우대가 유리할 때 자동 적용 (불리한 구간은 일반 기준)", res["rule"]["note"])
        # 순수 생애최초 룰(loanAmountForRule)만 보면 5억=4억·10억=6억(상한)
        self.assertEqual(res["pureFirst"]["5억"], 40000)
        self.assertEqual(res["pureFirst"]["10억"], 60000)

    def test_first_home_metro_and_regulated_70_percent_tiered_caps(self):
        body = r'''
        __out.rows = {
          "서울10억": calcDynamicLoan(100000, 1, 1, 0, 1, "SEOUL"),
          "서울11억": calcDynamicLoan(110000, 1, 1, 0, 1, "SEOUL"),
          "서울15억": calcDynamicLoan(150000, 1, 1, 0, 1, "SEOUL"),
          "서울15억1만": calcDynamicLoan(150001, 1, 1, 0, 1, "SEOUL"),
          "서울20억": calcDynamicLoan(200000, 1, 1, 0, 1, "SEOUL"),
          "서울30억": calcDynamicLoan(300000, 1, 1, 0, 1, "SEOUL"),
          "경기비규제10억": calcDynamicLoan(100000, 0, 1, 0, 1, "METRO"),
          "경기비규제25억": calcDynamicLoan(250000, 0, 1, 0, 1, "METRO"),
          "부산생애_수도권아님": calcDynamicLoan(100000, 0, 1, 0, 1, "BUSAN")
        };
        var r = getLoanRule(1, 1, 1, "SEOUL", 200000);
        __out.rule = { ltvPct: r.ltvPct, capMan: r.capMan, label: r.label, note: r.note };
        var mr = getLoanRule(0, 1, 1, "METRO", 200000);
        __out.metroTier = {
          "15억": loanAmountForRule(150000, 0, mr),
          "15억1만": loanAmountForRule(150001, 0, mr),
          "25억": loanAmountForRule(250000, 0, mr),
          "25억1만": loanAmountForRule(250001, 0, mr),
          "30억": loanAmountForRule(300000, 0, mr)
        };
        '''
        res = _run_loan_js(body)
        rows = res["rows"]
        # 규제지역(서울): 일반 40%(상한 6/4/2억) vs 생애최초 70%(상한 6/4/2억) 중 큰 값
        self.assertEqual(rows["서울10억"], 60000)      # 일반 4억 vs 생애최초 7억→상한 6억
        self.assertEqual(rows["서울11억"], 60000)      # 일반 4.4억 vs 생애최초 6억
        self.assertEqual(rows["서울15억"], 60000)      # 일반 6억 = 생애최초 6억
        self.assertEqual(rows["서울15억1만"], 40000)   # 15억 초과 → 상한 4억
        self.assertEqual(rows["서울20억"], 40000)
        self.assertEqual(rows["서울30억"], 20000)      # 25억 초과 → 상한 2억
        # 수도권 비규제는 일반 70%(상한 없음)가 더 크므로 일반 기준 유지
        self.assertEqual(rows["경기비규제10억"], 70000)
        self.assertEqual(rows["경기비규제25억"], 175000)
        self.assertEqual(rows["부산생애_수도권아님"], 70000)  # 지방 10억: 일반 7억 > 생애최초 상한 6억
        self.assertEqual(res["rule"]["ltvPct"], 70)
        self.assertEqual(res["rule"]["capMan"], 40000)
        self.assertIn("수도권·규제지역 LTV 70%", res["rule"]["label"])
        self.assertIn("6개월 내 전입 의무", res["rule"]["note"])
        # 순수 생애최초 룰의 시가별 상한(15억↓ 6억 / 15~25억 4억 / 25억↑ 2억)
        self.assertEqual(res["metroTier"]["15억"], 60000)
        self.assertEqual(res["metroTier"]["15억1만"], 40000)
        self.assertEqual(res["metroTier"]["25억"], 40000)
        self.assertEqual(res["metroTier"]["25억1만"], 20000)
        self.assertEqual(res["metroTier"]["30억"], 20000)

    def test_first_home_never_less_than_general_rule(self):
        body = r'''
        function pair(price, toheo, inc, grp) {
          return { normal: calcDynamicLoan(price, toheo, 1, inc, 0, grp), first: calcDynamicLoan(price, toheo, 1, inc, 1, grp) };
        }
        __out.pairs = {
          "지방5억": pair(50000, 0, 0, "BUSAN"),
          "지방10억": pair(100000, 0, 0, "BUSAN"),
          "지방20억": pair(200000, 0, 0, "LOCAL"),
          "서울11억": pair(110000, 1, 0, "SEOUL"),
          "서울10억": pair(100000, 1, 0, "SEOUL"),
          "경기비규제10억": pair(100000, 0, 0, "METRO"),
          "지방5억_DSR4천": pair(50000, 0, 4000, "BUSAN"),
          "서울11억_DSR4천": pair(110000, 1, 4000, "SEOUL")
        };
        '''
        res = _run_loan_js(body)
        p = res["pairs"]
        # 요청된 핵심 보장: 생애최초 >= 일반 (불리한 구간은 일반 기준)
        self.assertGreaterEqual(p["지방10억"]["first"], p["지방10억"]["normal"])
        self.assertEqual(p["지방10억"]["first"], 70000)
        self.assertEqual(p["지방5억"]["first"], 40000)
        self.assertEqual(p["지방5억"]["normal"], 35000)
        self.assertGreater(p["지방5억"]["first"], p["지방5억"]["normal"])
        self.assertEqual(p["서울11억"]["first"], 60000)
        self.assertEqual(p["서울11억"]["normal"], 44000)
        self.assertGreater(p["서울11억"]["first"], p["서울11억"]["normal"])
        for k, v in p.items():
            self.assertGreaterEqual(v["first"], v["normal"], k)
        # DSR 소득 한도는 두 룰에 동일하게 적용된다 (연소득 4천 × 6 = 2.4억)
        self.assertEqual(p["지방5억_DSR4천"]["normal"], 24000)
        self.assertEqual(p["지방5억_DSR4천"]["first"], 24000)
        self.assertEqual(p["서울11억_DSR4천"]["normal"], 24000)
        self.assertEqual(p["서울11억_DSR4천"]["first"], 24000)
        # 경기 비규제 10억: 일반 7억 유지
        self.assertEqual(p["경기비규제10억"]["first"], 70000)

    def test_general_regulated_40_percent_and_multi_home_zero(self):
        body = r'''
        __out.rows = {
          "규제_무주택1주택_10억": calcDynamicLoan(100000, 1, 1, 0, 0, "SEOUL"),
          "규제_무주택1주택_20억": calcDynamicLoan(200000, 1, 1, 0, 0, "SEOUL"),
          "규제_무주택1주택_30억": calcDynamicLoan(300000, 1, 1, 0, 0, "SEOUL"),
          "규제_2주택": calcDynamicLoan(100000, 1, 2, 0, 0, "SEOUL"),
          "규제_3주택": calcDynamicLoan(100000, 1, 3, 0, 0, "SEOUL"),
          "규제_4주택": calcDynamicLoan(100000, 1, 4, 0, 0, "SEOUL"),
          "비규제_1주택": calcDynamicLoan(100000, 0, 1, 0, 0, "BUSAN"),
          "비규제_2주택": calcDynamicLoan(100000, 0, 2, 0, 0, "BUSAN"),
          "비규제_3주택": calcDynamicLoan(100000, 0, 3, 0, 0, "BUSAN")
        };
        var r40 = getLoanRule(1, 1, 0, "SEOUL", 100000);
        var r0 = getLoanRule(1, 2, 0, "SEOUL", 100000);
        __out.r40 = { ltvPct: r40.ltvPct, label: r40.label, note: r40.note };
        __out.r0 = { ltvPct: r0.ltvPct, label: r0.label };
        '''
        res = _run_loan_js(body)
        rows = res["rows"]
        self.assertEqual(rows["규제_무주택1주택_10억"], 40000)   # 10억 × 40% = 4억 (상한 6억)
        self.assertEqual(rows["규제_무주택1주택_20억"], 40000)   # 8억 vs 상한 4억
        self.assertEqual(rows["규제_무주택1주택_30억"], 20000)   # 12억 vs 상한 2억
        self.assertEqual(rows["규제_2주택"], 0)
        self.assertEqual(rows["규제_3주택"], 0)
        self.assertEqual(rows["규제_4주택"], 0)
        self.assertEqual(rows["비규제_1주택"], 70000)            # 비규제 70% 유지
        self.assertEqual(rows["비규제_2주택"], 60000)            # 비규제 60% 유지
        self.assertEqual(rows["비규제_3주택"], 60000)
        self.assertEqual(res["r40"]["ltvPct"], 40)
        self.assertIn("무주택·처분조건부 1주택 LTV 40%", res["r40"]["label"])
        self.assertIn("2주택 이상은 LTV 0%", res["r40"]["note"])
        self.assertEqual(res["r0"]["ltvPct"], 0)
        self.assertIn("LTV 0%", res["r0"]["label"])

    def test_backward_compatible_arguments_without_first_or_group(self):
        body = r'''
        __out.rows = {
          "옛호출_규제1주택": calcDynamicLoan(100000, 1, 1, 0),
          "옛호출_비규제1주택": calcDynamicLoan(100000, 0, 1, 0),
          "옛호출_비규제2주택": calcDynamicLoan(100000, 0, 2, 0),
          "getMaxLoanMan_규제": getMaxLoanMan(100000, 1),
          "getMaxLoanMan_비규제": getMaxLoanMan(100000, 0)
        };
        '''
        res = _run_loan_js(body)
        self.assertEqual(res["rows"]["옛호출_규제1주택"], 40000)
        self.assertEqual(res["rows"]["옛호출_비규제1주택"], 70000)
        self.assertEqual(res["rows"]["옛호출_비규제2주택"], 60000)
        self.assertEqual(res["rows"]["getMaxLoanMan_규제"], 40000)
        self.assertEqual(res["rows"]["getMaxLoanMan_비규제"], 70000)


@unittest.skipIf(quickjs is None, "quickjs 없음")
class CondSanitizeRuntimeTest(unittest.TestCase):
    def test_sanitize_cond_keeps_first_flag_and_normalizes_houses(self):
        body = r'''
        __out.legacy = sanitizeCond({ mode: "LIVE", reg: "ALL", cash: 30000, houses: 1, inc: 10000 });
        __out.firstWithTwo = sanitizeCond({ mode: "LIVE", reg: "ALL", cash: 30000, houses: 2, first: 1, inc: 10000 });
        __out.firstStr = sanitizeCond({ first: "1", houses: 3 });
        __out.firstBool = sanitizeCond({ first: true, houses: 1 });
        __out.keyLegacy = condKey({ houses: 1 });
        __out.keyFirst = condKey({ houses: 1, first: 1 });
        curFirstHome = 1; curHouses = 1;
        __out.current = currentCond();
        '''
        globals_js = (
            "var curMode='LIVE', curRegion='ALL', curCash=30000, curHouses=1, curFirstHome=0, "
            "curIncome=10000, curGoal='MAX', curHh300=true, curNetMonthly=0;\n"
        )
        ctx = quickjs.Context()
        ctx.eval(globals_js)
        ctx.eval(_extract(bs.APP_JS_CODE, SANITIZE_START, SANITIZE_END))
        ctx.eval("var __out = {};")
        ctx.eval(body)
        res = json.loads(ctx.eval("JSON.stringify(__out)"))
        self.assertEqual(res["legacy"]["first"], 0)
        self.assertEqual(res["legacy"]["houses"], 1)
        self.assertEqual(res["firstWithTwo"]["first"], 1)
        self.assertEqual(res["firstWithTwo"]["houses"], 1)  # 생애최초는 무주택 기준으로 정리
        self.assertEqual(res["firstStr"]["first"], 1)
        self.assertEqual(res["firstStr"]["houses"], 1)
        self.assertEqual(res["firstBool"]["first"], 1)
        self.assertNotEqual(res["keyLegacy"], res["keyFirst"])
        self.assertEqual(res["current"]["first"], 1)


FILTER_SHIM_JS = r'''
var __out = {};
function __El(id) {
  this.id = id; this.style = {}; this.value = ""; this.innerText = "";
  this.attrs = {}; this.classes = {};
  var self = this;
  this.classList = {
    toggle: function (c, on) { self.classes[c] = !!on; },
    add: function (c) { self.classes[c] = true; },
    remove: function (c) { self.classes[c] = false; },
    contains: function (c) { return !!self.classes[c]; }
  };
}
__El.prototype.setAttribute = function (k, v) { this.attrs[k] = String(v); };
__El.prototype.getAttribute = function (k) { return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; };
var __ids = {};
var document = {
  getElementById: function (id) { if (!__ids[id]) __ids[id] = new __El(id); return __ids[id]; },
  querySelectorAll: function () { return []; }
};
var __ls = {};
var localStorage = {
  getItem: function (k) { return Object.prototype.hasOwnProperty.call(__ls, k) ? __ls[k] : null; },
  setItem: function (k, v) { __ls[k] = String(v); }
};
function URLSearchParams(q) {
  this._m = {};
  var s = String(q || "").replace(/^\?/, "");
  if (s) {
    s.split("&").forEach(function (kv) {
      if (!kv) return;
      var i = kv.indexOf("=");
      var k = i === -1 ? kv : kv.slice(0, i);
      var v = i === -1 ? "" : kv.slice(i + 1);
      this._m[decodeURIComponent(k)] = decodeURIComponent(v);
    }, this);
  }
}
URLSearchParams.prototype.get = function (k) { return Object.prototype.hasOwnProperty.call(this._m, k) ? this._m[k] : null; };
URLSearchParams.prototype.set = function (k, v) { this._m[k] = String(v); };
URLSearchParams.prototype.delete = function (k) { delete this._m[k]; };
URLSearchParams.prototype.toString = function () {
  var self = this;
  return Object.keys(this._m).map(function (k) { return encodeURIComponent(k) + "=" + encodeURIComponent(self._m[k]); }).join("&");
};
function fmtEok(m) { return String(m); }
function syncHh300Btn() {}
function syncFirstHomeBtn() {}
var curMode = "LIVE", curRegion = "ALL", curCash = 30000, curHouses = 1, curFirstHome = 0, curIncome = 10000;
var curGoal = "MAX", curHh300 = true, curNetMonthly = 0, curSgg = "ALL", curAreaF = "ALL", curAgeF = "ALL", curHhF = 0, curPriceF = "ALL", curSortF = "DEFAULT";
'''


def _run_filter(js_setup, body):
    ctx = quickjs.Context()
    ctx.eval(FILTER_SHIM_JS)
    ctx.eval(_extract(bs.APP_JS_CODE, "function saveFilterState() {", "/* ── 공유용 조건 딥링크"))
    ctx.eval(js_setup)
    ctx.eval(body)
    return json.loads(ctx.eval("JSON.stringify(__out)"))


@unittest.skipIf(quickjs is None, "quickjs 없음")
class UrlParamBackwardCompatTest(unittest.TestCase):
    def test_first_param_and_old_links_restore(self):
        body = r'''
        restoreFilterState();
        __out.parsed = { houses: curHouses, first: curFirstHome, mode: curMode, reg: curRegion, cash: curCash, inc: curIncome };
        saveFilterState();
        '''
        # first=1 & houses=2 (모순 링크) → 생애최초=1, houses=1로 정리, URL에도 first=1 유지
        res = _run_filter('var location = { search: "?mode=LIVE&reg=SEOUL&cash=30000&houses=2&first=1", origin: "x", pathname: "/" }; var history = { replaceState: function (a, b, url) { __out.lastUrl = url; } };', body)
        self.assertEqual(res["parsed"]["first"], 1)
        self.assertEqual(res["parsed"]["houses"], 1)
        self.assertEqual(res["parsed"]["reg"], "SEOUL")
        self.assertIn("first=1", res["lastUrl"])
        self.assertIn("houses=1", res["lastUrl"])

        # 기존 링크(first 없음) 하위호환: first=0, houses 그대로
        res2 = _run_filter('var location = { search: "?mode=LIVE&reg=BUSAN&cash=30000&houses=2", origin: "x", pathname: "/" }; var history = { replaceState: function (a, b, url) { __out.lastUrl = url; } };', body)
        self.assertEqual(res2["parsed"]["first"], 0)
        self.assertEqual(res2["parsed"]["houses"], 2)
        self.assertEqual(res2["parsed"]["reg"], "BUSAN")
        self.assertNotIn("first=", res2["lastUrl"])

        # 첫 방문(파라미터 없음) → 기본값 무주택·1주택(first=0)
        res3 = _run_filter('var location = { search: "", origin: "x", pathname: "/" }; var history = { replaceState: function (a, b, url) { __out.lastUrl = url; } };', body)
        self.assertEqual(res3["parsed"]["first"], 0)
        self.assertEqual(res3["parsed"]["houses"], 1)

    def test_localstorage_state_roundtrip_includes_first(self):
        setup = 'var location = { search: "", origin: "x", pathname: "/" }; var history = { replaceState: function (a, b, url) { __out.lastUrl = url; } };' + \
            'localStorage.setItem("jikno_filter_state", JSON.stringify({ mode: "GAP", reg: "ALL", cash: 50000, goal: "MAX", inc: 8000, net: 0, houses: 3, first: 1, hh300: 1 }));'
        body = r'''
        restoreFilterState();
        __out.parsed = { houses: curHouses, first: curFirstHome, mode: curMode, cash: curCash, inc: curIncome };
        saveFilterState();
        __out.saved = JSON.parse(localStorage.getItem("jikno_filter_state"));
        '''
        res = _run_filter(setup, body)
        self.assertEqual(res["parsed"]["first"], 1)
        self.assertEqual(res["parsed"]["houses"], 1)  # saved.first=1 → 무주택 기준으로 정리
        self.assertEqual(res["parsed"]["mode"], "GAP")
        self.assertEqual(res["saved"]["first"], 1)
        self.assertIn("first=1", res["lastUrl"])

        # first 없는 기존 저장 조건 → first=0 유지
        setup2 = 'var location = { search: "", origin: "x", pathname: "/" }; var history = { replaceState: function (a, b, url) { __out.lastUrl = url; } };' + \
            'localStorage.setItem("jikno_filter_state", JSON.stringify({ mode: "LIVE", reg: "ALL", cash: 30000, goal: "MAX", inc: 10000, net: 0, houses: 2, hh300: 1 }));'
        res2 = _run_filter(setup2, body)
        self.assertEqual(res2["parsed"]["first"], 0)
        self.assertEqual(res2["parsed"]["houses"], 2)
        self.assertEqual(res2["saved"]["first"], 0)
        self.assertNotIn("first=", res2["lastUrl"])


@unittest.skipIf(quickjs is None, "quickjs 없음")
class FlexSkeletonTransitionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from test_flex_report_card import HARNESS_JS, _extract_flex_block, mk_row  # type: ignore

        cls.harness = HARNESS_JS
        cls.block = _extract_flex_block(bs.APP_JS_CODE)
        cls.rows = [
            mk_row("A1", "METRO", "부천시 원미구", 89000, req=29000, jr=62, score=50),
            mk_row("X1", "METRO", "부천시 원미구", 120000, req=100000, jr=55),
            mk_row("X2", "METRO", "부천시 원미구", 130000, req=100000, jr=55),
            mk_row("C1", "METRO", "수원시 영통구", 20000, req=12000, jr=50),
            mk_row("C2", "METRO", "수원시 영통구", 21000, req=12000, jr=50),
            mk_row("C3", "METRO", "수원시 영통구", 22000, req=12000, jr=50),
        ]

    def _run(self, body):
        ctx = quickjs.Context()
        ctx.eval(self.harness)
        ctx.eval(self.block)
        ctx.eval("var __out = {};")
        ctx.eval(body)
        return json.loads(ctx.eval("JSON.stringify(__out)"))

    def test_skeleton_shown_before_full_data_then_grade_card(self):
        body = "var __rows = " + json.dumps(self.rows, ensure_ascii=False) + ";\n" + r'''
        __resetFx(__rows, {});
        isFullLoaded = false;
        ROWS = __rows.slice(0, 2);
        curView = "FILTER";
        curMode = "LIVE"; curRegion = "METRO"; curCash = 30000; curIncome = 10000; curHouses = 1; curHh300 = true;
        renderFlexCard();
        __out.loadingDisplay = __ids.flexCard.style.display;
        __out.loadingHtml = __ids.flexCard.innerHTML;
        // data.js 로딩 완료 → 실제 등급 카드로 즉시 전환
        isFullLoaded = true;
        ROWS = __rows;
        renderFlexCard();
        __out.loadedDisplay = __ids.flexCard.style.display;
        __out.loadedHtml = __ids.flexCard.innerHTML;
        __out.loadedTier = __ids.flexCard.getAttribute("data-tier");
        '''
        res = self._run(body)
        self.assertEqual(res["loadingDisplay"], "block")
        self.assertIn("fc-skel", res["loadingHtml"])
        self.assertIn("전국 35,000여 단지 기준으로 내 등급을 계산하고 있어요", res["loadingHtml"])
        self.assertIn("fc-skel-gauge", res["loadingHtml"])
        self.assertIn("fc-skel-pills", res["loadingHtml"])
        self.assertNotIn("fc-seal-letter", res["loadingHtml"])
        self.assertEqual(res["loadedDisplay"], "block")
        self.assertIn("fc-seal-letter", res["loadedHtml"])
        self.assertNotIn("fc-skel", res["loadedHtml"])
        self.assertIn(res["loadedTier"], ["S", "A", "B", "C", "D"])

    def test_skeleton_hidden_in_search_tab(self):
        body = "var __rows = " + json.dumps(self.rows, ensure_ascii=False) + ";\n" + r'''
        __resetFx(__rows, {});
        isFullLoaded = false;
        ROWS = __rows.slice(0, 2);
        curView = "SEARCH";
        renderFlexCard();
        __out.searchDisplay = __ids.flexCard.style.display;
        '''
        res = self._run(body)
        self.assertEqual(res["searchDisplay"], "none")


if __name__ == "__main__":
    unittest.main()
