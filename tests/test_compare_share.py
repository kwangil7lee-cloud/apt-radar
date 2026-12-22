"""성적표 '배우자·친구와 조건 비교하기' 공유 링크 검증.

실행: python3 -m unittest discover -s tests -v  (저장소 루트에서)

- #flexShareBar에 '배우자·친구와 조건 비교하기' 추가, 기존 4개 버튼(공유·저장·문구 복사·링크 포함 복사) 유지
- quickjs로 copyFlexCompareLink 실행: 비교 문구·mode=compare flex_copy 이벤트,
  링크에 현금·연소득·실부담 숫자가 절대 들어가지 않고 reg·mode·goal·hh300·utm만 담기는지 검증
- visit 이벤트의 utm_campaign→campaign prop, docs/analytics-events.md 갱신 검증
"""
import json
import os
import sys
import unittest
from urllib.parse import parse_qs, urlparse

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)
if os.path.dirname(os.path.abspath(__file__)) not in sys.path:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import build_site as bs  # noqa: E402

try:
    import esprima  # type: ignore
except Exception:  # pragma: no cover
    esprima = None

REUSED_HARNESS = None
_mk_row = None
try:
    from test_flex_share import _run_js as REUSED_HARNESS  # type: ignore
    from test_flex_share import mk_row as _mk_row  # type: ignore
except Exception:  # pragma: no cover
    REUSED_HARNESS = None
    _mk_row = None

DIST = os.path.join(REPO_ROOT, "dist")


class CompareShareStaticTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.index = f.read()
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            cls.app = f.read()
        with open(os.path.join(REPO_ROOT, "build_site.py"), encoding="utf-8-sig") as f:
            cls.source = f.read()
        with open(os.path.join(REPO_ROOT, "docs", "analytics-events.md"), encoding="utf-8") as f:
            cls.doc = f.read()

    def test_compare_button_in_share_bar_and_existing_buttons_kept(self):
        for html in (self.index, self.source):
            bar = html.index('id="flexShareBar"')
            flex = html.index('id="flexCard"')
            rule = html.index('id="ruleBanner"')
            self.assertTrue(flex < bar < rule)
            for needle in [
                'id="flexShareBtn" onclick="shareFlexReport()"',
                "<span>성적표 이미지 공유</span>",
                'id="flexSaveBtn" onclick="saveFlexReportImage()"',
                "<span>성적표 이미지 저장</span>",
                'id="flexCopyBtn" onclick="copyFlexReportText(false)"',
                "<span>공유 문구 복사</span>",
                'id="flexCompareBtn" onclick="copyFlexCompareLink()"',
                "<span>배우자·친구와 조건 비교하기</span>",
                "현금·연봉 금액은 담지 않고, 지역·조건만 링크에 담아요",
                'id="flexCopyLinkBtn" onclick="copyFlexReportText(true)"',
                "링크 포함해 복사 (Threads · 카톡용)",
            ]:
                self.assertIn(needle, html)
            # 기존 흐름(주 버튼 → 저장·문구 복사 → 비교하기 → 링크 포함 복사) 순서 유지
            self.assertLess(html.index('id="flexCopyBtn"'), html.index('id="flexCompareBtn"'))
            self.assertLess(html.index('id="flexCompareBtn"'), html.index('id="flexCopyLinkBtn"'))

    def test_compare_share_css_dark_glass_gold(self):
        for needle in [
            ".fc-share-compare {{ width: 100%; min-height: 44px; margin-top: 8px;",
            "border: 1px solid rgba(251,191,36,0.48);",
            ".fc-share-compare-hint {{ margin-top: 5px;",
            ".fc-share-compare {{ min-height: 42px; font-size: 12px; gap: 6px; }}",
        ]:
            self.assertIn(needle, self.source)

    def test_compare_js_and_privacy_policy_in_link_builder(self):
        self.assertEqual(self.app, bs.APP_JS_CODE)
        for needle in [
            'var FLEX_COMPARE_URL_BASE = "https://apt-radar-5gh.pages.dev/";',
            "function buildFlexCompareLink(cond)",
            "function buildFlexCompareText(r, cond, link)",
            "function copyFlexCompareLink()",
            '"utm_source=share"',
            '"utm_campaign=compare_link"',
            'flexTrack("flex_copy", { grade: r.grade, mode: "compare" });',
            "배우자·친구와 조건 비교하기",
        ]:
            self.assertIn(needle, self.app)
        link_fn = self.app[self.app.index("function buildFlexCompareLink(cond)"):]
        link_fn = link_fn[:link_fn.index("function buildFlexCompareText")]
        for forbidden in ("cash", "inc", "net", "houses", "live_cash"):
            self.assertNotIn(forbidden, link_fn, f"비교 링크에는 금액·소득 맥락이 들어가면 안 됩니다: {forbidden}")
        if esprima is not None:
            esprima.parseScript(self.app)

    def test_visit_campaign_and_docs_updated(self):
        self.assertIn('var camp = (params.get("utm_campaign") || "").toLowerCase();', self.app)
        self.assertIn('track("visit", camp ? { campaign: camp } : {}, true);', self.app)
        for needle in [
            "utm_campaign",
            "compare_link",
            "detail_to_tier",
            "apt_detail",
            "`compare`",
            "campaign` prop",
            "이벤트 18개",
        ]:
            self.assertIn(needle, self.doc)


@unittest.skipIf(REUSED_HARNESS is None or _mk_row is None, "quickjs 테스트 하네스 없음")
class CompareShareRuntimeTest(unittest.TestCase):
    def _rows(self):
        # 서울 10곳 + 경기 10곳 — 올림차순 가격, 현금 3억으로 몇 곳 선택 가능한 분포
        rows = []
        for i in range(1, 11):
            rows.append(_mk_row("S%02d" % i, "SEOUL", "구로구", i * 5000, req=i * 2500, jr=60))
        for i in range(1, 11):
            rows.append(_mk_row("M%02d" % i, "METRO", "부천시 원미구", 50000 + i * 5000, req=(50000 + i * 5000) // 2, jr=60))
        return rows

    def _run_compare(self, rows, cond_js, pre_call=""):
        body = (
            "var __rows = " + json.dumps(rows, ensure_ascii=False) + ";\n"
            "__resetFx(__rows, {});\n"
            + cond_js + "\n"
            + pre_call + "\n"
            + r"""
        __out.r = computeFlexReport(currentCond());
        __out.grade = __out.r ? __out.r.grade : null;
        __out.title = __out.r ? __out.r.title : null;
        __out.reachEm = __out.r ? __out.r.reachEm : null;
        copyFlexCompareLink();
        __out.copied = __copied;
        __out.tracked = __tracked;
        __out.toasts = __toasts;
        """
        )
        return REUSED_HARNESS(body)

    def test_compare_copy_text_event_and_privacy(self):
        rows = self._rows()
        cond = 'curMode = "LIVE"; curRegion = "SEOUL"; curCash = 34567; curIncome = 8765; curGoal = "SAFE"; curHh300 = false; curNetMonthly = 0; curView = "FILTER";'
        res = self._run_compare(rows, cond)
        self.assertTrue(res["r"] is not None, "등급표가 계산되어야 합니다")
        payload = res["copied"][0]
        expected_head = (
            "나 내집컷에서 %s등급(%s, 전국 상위 %s) 나왔어!\n"
            "서울 기준 네 조건(현금·연봉)도 넣어 보고 몇 등급 나오는지 비교해 보자.\n"
            % (res["grade"], res["title"], res["reachEm"])
        )
        self.assertTrue(payload.startswith(expected_head), payload)
        link = payload.strip().split("\n")[-1]
        u = urlparse(link)
        self.assertEqual(u.scheme, "https")
        self.assertEqual(u.netloc, "apt-radar-5gh.pages.dev")
        qs = parse_qs(u.query)
        self.assertEqual(qs["mode"], ["LIVE"])
        self.assertEqual(qs["reg"], ["SEOUL"])
        self.assertEqual(qs["goal"], ["SAFE"])
        self.assertEqual(qs["hh300"], ["0"])
        self.assertEqual(qs["utm_source"], ["share"])
        self.assertEqual(qs["utm_campaign"], ["compare_link"])
        # 개인정보 원칙: 현금·연소득 숫자는 문구·링크 어디에도 없다
        for leak in ("34567", "34,567", "3억 4,567", "8765", "8,765", "cash=", "inc=", "net=", "income="):
            self.assertNotIn(leak, payload, "금액·소득이 비교 공유 문구에 담기면 안 됩니다: " + leak)
        # flex_copy(mode: compare) 이벤트
        events = [(ev, props) for ev, props in res["tracked"] if ev == "flex_copy"]
        self.assertEqual(len(events), 1, res["tracked"])
        self.assertEqual(events[0][1].get("mode"), "compare")
        self.assertEqual(events[0][1].get("grade"), res["grade"])
        self.assertNotIn("cash", json.dumps(events[0][1], ensure_ascii=False))
        self.assertIn("비교 링크와 문구를 복사했어요", res["toasts"][-1])

    def test_gap_mode_region_and_goal_in_link(self):
        # GAP 모드·부산 지역 — 부산 단지만 채워 등급표가 계산되게 한다
        rows = []
        for i in range(1, 11):
            rows.append(_mk_row("B%02d" % i, "BUSAN", "해운대구", i * 5000, req=i * 2500, jr=60, gap=1000))
        cond = 'curMode = "GAP"; curRegion = "BUSAN"; curCash = 77777; curIncome = 9999; curGoal = "REBOUND"; curHh300 = true; curView = "FILTER";'
        res = self._run_compare(rows, cond)
        payload = res["copied"][0]
        self.assertIn("부산 기준 네 조건(현금·연봉)도 넣어 보고 몇 등급 나오는지 비교해 보자.", payload)
        link = payload.strip().split("\n")[-1]
        qs = parse_qs(urlparse(link).query)
        self.assertEqual(qs["mode"], ["GAP"])
        self.assertEqual(qs["reg"], ["BUSAN"])
        self.assertEqual(qs["goal"], ["REBOUND"])
        self.assertEqual(qs["hh300"], ["1"])
        self.assertEqual(qs["utm_source"], ["share"])
        self.assertEqual(qs["utm_campaign"], ["compare_link"])
        for leak in ("77777", "9999", "cash=", "inc="):
            self.assertNotIn(leak, payload)

    def test_build_compare_link_never_emits_amount_fields(self):
        body = r"""
        __out.link = buildFlexCompareLink({ mode: "LIVE", reg: "ALL", cash: 123456, inc: 65432, goal: "MAX", hh300: true, houses: 2, net: 777 });
       """
        res = REUSED_HARNESS(body)
        link = res["link"]
        for leak in ("123456", "65432", "777", "cash", "inc", "net", "houses"):
            self.assertNotIn(leak, link, "비교 링크에 담기면 안 되는 값: " + leak)
        qs = parse_qs(urlparse(link).query)
        self.assertEqual(sorted(qs.keys()), ["goal", "hh300", "mode", "reg", "utm_campaign", "utm_source"])

    def test_no_report_shows_toast_without_copying_or_tracking(self):
        cond = 'curMode = "LIVE"; curRegion = "ALL"; curCash = 30000; curIncome = 10000; curGoal = "MAX"; curHh300 = true; curView = "FILTER";'
        res = self._run_compare([], cond)
        self.assertIsNone(res["r"])
        self.assertEqual(res["copied"], [])
        self.assertEqual(res["tracked"], [])
        self.assertIn("성적표를 준비 중이에요", res["toasts"][0])


if __name__ == "__main__":
    unittest.main()
