"""내집컷 임장 준비팩(Stage 1 MVP) 검증.

실행: python3 -m unittest discover -s tests -v  (저장소 루트에서)

- 단지 상세 페이지(`/apt/{cid}.html`) 하단 고정 CTA `이 집, 임장 준비하기` + 인페이지 시트
- 자동 채움(단지명·지역·전용면적·세대수·연식·KB 매매/전세·최근 실거래·실부담·취득세·중개보수·월 원리금·전세가율·급매 점수)
- 데이터에서만 계산하는 '이 집에서 꼭 확인할 것 3개'
- 중개사에게 보낼 문자 템플릿(단지명·면적·KB/실거래가) + 복사 버튼 + 고정 질문 7개
- 현장 체크 10개(좋음/보통/나쁨, `localStorage` `naejipcut_imjang_v1`에 단지별 저장) + `필수` 배지 3개(05·06·09)
- 사진 찍을 자리 5곳 + 추가 확인·협상 신호(비예측 원칙)
- 이벤트 `imjang_open` / `imjang_check`(단지별 1회) / `imjang_copy_msg` — 금액·개인 입력값 미전송
- 만든 15,000개 상세 페이지 전수에 CTA·데이터·자산 링크 존재(기존 등급 체크 CTA도 유지)
"""
import json
import os
import re
import sys
import threading
import socketserver
import functools
import http.server
from datetime import datetime, timezone, timedelta
from urllib.parse import parse_qs, urlparse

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
    from playwright.sync_api import sync_playwright  # type: ignore
except Exception:  # pragma: no cover
    sync_playwright = None

DIST = os.path.join(REPO_ROOT, "dist")
EVENT_JS = os.path.join(REPO_ROOT, "functions", "api", "event.js")
KST = timezone(timedelta(hours=9))


def sample_item(**over):
    item = {
        "cid": "32148",
        "nm": "헬리오시티",
        "sgg": "송파구",
        "emd": "가락동",
        "hh": 9510,
        "gap_man": 150000,
        "j_ratio": 48.2,
        "rc": "0",
        "group": "SEOUL",
        "ym": "2019.08",
        "rep": {"sale_avg": 285000, "lease_avg": 137500, "area": 84.9},
        "rt": {"deal_amt": 278000, "deal_date": "2026-12-02", "diff_avg": -2.5, "sig_type": "RT_NORM"},
    }
    item.update(over)
    return item


def busan_item(**over):
    item = sample_item(
        cid="50123", nm="해운대힐스테이트위브", sgg="해운대구", emd="중동", hh=1200,
        gap_man=20000, j_ratio=65.0, group="BUSAN", ym="2015.05",
        rep={"sale_avg": 85000, "lease_avg": 55250, "area": 84.9},
        rt={"deal_amt": 83000, "deal_date": "2026-12-01", "diff_avg": -2.0, "sig_type": "RT_NORM"},
    )
    item.update(over)
    return item


def parse_imjang_data(html):
    m = re.search(r'<script id="imjangData" type="application/json">(.*?)</script>', html, re.S)
    assert m, "imjangData 스크립트가 없습니다"
    return json.loads(m.group(1))


class ImjangPayloadTest(unittest.TestCase):
    def test_auto_filled_facts_and_money_match_detail_page(self):
        item = sample_item()
        html = bs.render_detail_html(item)
        payload = parse_imjang_data(html)
        self.assertEqual(payload["cid"], "32148")
        self.assertEqual(payload["nm"], "헬리오시티")
        self.assertEqual(payload["loc"], "송파구 가락동")
        self.assertIn("전용 84.9㎡", payload["area"])
        self.assertEqual(payload["hh"], "9,510세대")
        self.assertEqual(payload["built"], "2019년 준공 · 7년차")
        self.assertEqual(payload["saleLbl"], "KB 매매")
        self.assertEqual(payload["saleTxt"], "28억 5,000만")
        self.assertEqual(payload["leaseTxt"], "13억 7,500만")
        self.assertIn("27억 8,000만", payload["rtTxt"])
        self.assertIn("2026-12-02", payload["rtTxt"])
        self.assertIn("KB 대비 -2.5%", payload["rtTxt"])
        self.assertEqual(payload["jTxt"], "48.2%")
        self.assertFalse(payload["jWarn"])
        self.assertTrue(payload["toheo"])
        self.assertEqual(payload["score"], bs.evaluate_decision_metrics(item)["bargain_score"])
        # 실부담·취득세·중개보수·월 원리금은 메인 앱과 같은 SSOT 공식(detail_real_cash_info · 4.0%·30년)
        self.assertEqual(payload["ltvPct"], 40)
        self.assertEqual(payload["liveTxt"], "27억 6,600만")
        self.assertIn("필요 현금 27억 6,600만", html)
        self.assertIn("월 원리금 (4.0%·30년)", html)
        self.assertEqual(payload["monthlyTxt"], "95만")
        ssot = bs.detail_real_cash_info(item)
        self.assertEqual(payload["taxTxt"], bs.fmt_eok(ssot["tax_total"]))
        self.assertEqual(payload["feeTxt"], bs.fmt_eok(ssot["fee_total"]))  # 중개보수 + 부가세 10%
        self.assertEqual(payload["liveMan"], ssot["real_cash"])

    def test_non_toheo_uses_70pct_ltv_and_monthly_basis(self):
        item = busan_item()
        payload = bs.build_imjang_payload(item)
        self.assertEqual(payload["ltvPct"], 70)
        self.assertFalse(payload["toheo"])
        ssot = bs.detail_real_cash_info(item)
        self.assertEqual(payload["monthlyTxt"], bs.fmt_eok(ssot["monthly"]))
        self.assertEqual(payload["liveMan"], ssot["real_cash"])

    def test_recent_trade_in_other_area_never_mismatches_shown_kb(self):
        # 헬리오시티: 대표 KB 매매(전용 84.9㎡) 28억 5,000만 vs 최근 실거래(전용 110.7㎡) 32억 8,000만
        # KB 대비 %는 그 거래 평형의 KB(33억) 기준이므로, 다른 평형 KB와 섞이지 않게 면적·기준을 명시한다.
        item = sample_item(rt={"deal_amt": 328000, "deal_date": "2026.12.08", "area": 110.7, "diff_avg": -0.6, "kb_sale": 330000, "sig_type": "RT_NORM"})
        payload = bs.build_imjang_payload(item)
        self.assertEqual(payload["saleTxt"], "28억 5,000만")
        self.assertIn("전용 110.7㎡", payload["rtTxt"])
        self.assertIn("32억 8,000만", payload["rtTxt"])
        self.assertIn("해당 면적 KB 33억 대비 -0.6%", payload["rtTxt"])
        self.assertNotIn("· KB 대비 -0.6%", payload["rtTxt"])
        self.assertNotIn("· KB 대비 -0.6%", payload["sms"])
        self.assertIn("최근 실거래는 전용 110.7㎡ 32억 8,000만 (2026.12.08 · 해당 면적 KB 33억 대비 -0.6%)", payload["sms"])
        html = bs.render_detail_html(item)
        self.assertIn("최근 실거래 (전용 110.7㎡)", html)

        # 같은 평형이면 기존처럼 간결하게 KB 대비 %만 표시
        same = sample_item(rt={"deal_amt": 278000, "deal_date": "2026-12-02", "area": 85.0, "diff_avg": -2.5, "kb_sale": 285000, "sig_type": "RT_NORM"})
        same_payload = bs.build_imjang_payload(same)
        self.assertEqual(same_payload["rtTxt"], "27억 8,000만 · 2026-12-02 · KB 대비 -2.5%")
        self.assertNotIn("최근 실거래 (전용", bs.render_detail_html(same))

        # 다른 평형인데 그 평형 KB가 없으면 KB 대비 %를 붙이지 않는다
        no_kb = sample_item(rt={"deal_amt": 328000, "deal_date": "2026.12.08", "area": 110.7, "diff_avg": -0.6, "sig_type": "RT_NORM"})
        no_kb_rt = bs.build_imjang_payload(no_kb)["rtTxt"]
        self.assertIn("전용 110.7㎡", no_kb_rt)
        self.assertNotIn("KB 대비", no_kb_rt)

    def test_j_ratio_80_or_more_marks_jeonse_warning_and_check(self):
        item = busan_item(j_ratio=82.4)
        payload = bs.build_imjang_payload(item)
        self.assertTrue(payload["jWarn"])
        self.assertEqual(payload["checks"][0][0], "전세 시세 직접 확인")
        self.assertIn("82.4%", payload["checks"][0][1])
        self.assertIn("역전세", payload["checks"][0][1])

    def test_three_checks_are_data_driven_and_never_predict(self):
        # 전세가율 80%↑ + 15년차 이상 + 실거래 없음 → 세 규칙이 그대로 뽑힌다
        old = busan_item(cid="70001", j_ratio=82.4, ym="2005.03", rt=None, hh=400, gap_man=5000)
        checks = bs.build_imjang_checks(old, bs.evaluate_decision_metrics(old))
        titles = [t for t, _ in checks]
        self.assertEqual(titles, ["전세 시세 직접 확인", "누수·배관·창호 상태 확인", "최근 거래 공백 이유 확인"])
        self.assertEqual(len(checks), 3)
        self.assertEqual(len(set(titles)), 3)

        # 토허제 + 대단지 서울 단지 → 토허제·대단지·기본 동선 순
        seoul = sample_item()
        checks = bs.build_imjang_checks(seoul, bs.evaluate_decision_metrics(seoul))
        titles = [t for t, _ in checks]
        self.assertEqual(titles[0], "실거주 의무·자금조달계획 체크")
        self.assertIn("동·호선별 차이 확인", titles)
        self.assertEqual(len(checks), 3)

        # 실거래가 오래됨(180일 초과)
        stale = busan_item(rt={"deal_amt": 80000, "deal_date": "2025-01-01", "diff_avg": -1.0, "sig_type": "RT_NORM"})
        titles = [t for t, _ in bs.build_imjang_checks(stale, bs.evaluate_decision_metrics(stale))]
        self.assertIn("최근 거래 공백 이유 확인", titles)

        # 실거래 할인 폭 / 70~80% 전세가율 / 필요 갭
        disc = busan_item(j_ratio=75.0, hh=500, gap_man=120000,
                          rt={"deal_amt": 78000, "deal_date": "2026-12-01", "diff_avg": -8.2, "sig_type": "DROP"})
        titles = [t for t, _ in bs.build_imjang_checks(disc, bs.evaluate_decision_metrics(disc))]
        self.assertIn("전세 보증·갭 점검", titles)
        self.assertIn("실거래 할인 폭 확인", titles)
        self.assertIn("자금 조달 계획 점검", titles)

        # 최소 데이터(세대수 100·전세 없음·연식 없음·실거래 없음)도 항상 3개
        bare = busan_item(cid="70002", hh=100, j_ratio=0.0, ym="", gap_man=0, rt=None, rep={"sale_avg": 50000, "lease_avg": 0, "area": 59.9})
        checks = bs.build_imjang_checks(bare, bs.evaluate_decision_metrics(bare))
        self.assertEqual(len(checks), 3)

        # 비예측 원칙: 사지 마세요/오른다/내린다 같은 단정·예측 표현 금지
        for it in (old, seoul, stale, disc, bare):
            for title, desc in bs.build_imjang_checks(it, bs.evaluate_decision_metrics(it)):
                joined = title + " " + desc
                for bad in ("사지 마세요", "사지마세요", "오른다", "내린다", "오를", "내릴", "투자 추천"):
                    self.assertNotIn(bad, joined)

        # RT_ 전용 행은 KB 대비 차이·전세 데이터를 만들지 않는다
        rt_only = busan_item(cid="RT_해운대구_테스트단지", rep={"sale_avg": 80000, "lease_avg": 0, "area": 84.9})
        payload = bs.build_imjang_payload(rt_only)
        self.assertEqual(payload["saleLbl"], "실거래 기준 추정")
        self.assertEqual(payload["leaseTxt"], "KB 전세 시세 없음")
        self.assertNotIn("KB 대비", payload["rtTxt"])

    def test_sms_template_populated_with_name_area_kb_and_recent_trade(self):
        payload = bs.build_imjang_payload(sample_item())
        sms = payload["sms"]
        self.assertIn("헬리오시티 전용 84.9㎡ 매물 문의드려요.", sms)
        self.assertIn("KB 매매 28억 5,000만 · KB 전세 13억 7,500만", sms)
        self.assertIn("최근 실거래는 27억 8,000만 (2026-12-02 · KB 대비 -2.5%)", sms)
        for i, q in enumerate(bs.IMJANG_REALTOR_QUESTIONS, 1):
            self.assertIn(f"{i}. {q}", sms)
        self.assertEqual(len(bs.IMJANG_REALTOR_QUESTIONS), 7)
        self.assertIn("임장 가능한 시간대", sms)

        # 최근 실거래 없음·KB 없는 RT 단지도 자연스러운 문구
        no_rt = bs.build_imjang_sms(busan_item(rt=None))
        self.assertIn("최근 실거래는 아직 없어요.", no_rt)
        rt_only = busan_item(cid="RT_해운대구_테스트단지", rep={"sale_avg": 80000, "lease_avg": 0, "area": 84.9})
        rt_sms = bs.build_imjang_sms(rt_only, is_rt=True)
        self.assertIn("KB 시세는 없고 실거래 기준 추정가 8억으로 보고 있어요.", rt_sms)
        self.assertNotIn("KB 대비", rt_sms)

    def test_checklist_config_matches_spec_and_required_three(self):
        self.assertEqual(
            bs.IMJANG_ITEMS,
            ["채광·방향", "뷰·동간 거리", "소음", "수압·배수", "곰팡이·결로",
             "누수 흔적", "창호·바닥", "엘리베이터·복도", "저녁 주차", "실제 도보 동선"],
        )
        self.assertEqual(len(bs.IMJANG_ITEMS), 10)
        self.assertEqual(bs.IMJANG_PHOTO_SPOTS, ["거실 뷰", "베란다 모서리", "화장실 천장", "복도", "저녁 주차장"])
        self.assertEqual([k for k, _ in bs.IMJANG_RATING_OPTIONS], ["good", "mid", "bad"])
        self.assertEqual([lbl for _, lbl in bs.IMJANG_RATING_OPTIONS], ["좋음", "보통", "나쁨"])
        self.assertEqual(bs.IMJANG_LS_KEY, "naejipcut_imjang_v1")
        self.assertEqual(bs.IMJANG_REQUIRED_ITEMS, ["곰팡이·결로", "누수 흔적", "저녁 주차"])
        idxs = [bs.IMJANG_ITEMS.index(x) for x in bs.IMJANG_REQUIRED_ITEMS]
        self.assertEqual(idxs, [4, 5, 8])  # 05 · 06 · 09

    def test_detail_page_markup_cta_head_link_and_mount(self):
        html = bs.render_detail_html(sample_item())
        self.assertIn('id="imjangCta"', html)
        self.assertIn("이 집, 임장 준비하기", html)
        self.assertIn('aria-controls="imjangSheet"', html)
        self.assertIn('id="imjangMount"', html)
        self.assertIn('<script id="imjangData" type="application/json">', html)
        self.assertRegex(html, r'<link rel="stylesheet" href="/imjang\.css\?v=[0-9a-f]{10}">')
        self.assertRegex(html, r'<script src="/imjang\.js\?v=[0-9a-f]{10}" defer></script>')
        # 임장 CSS 링크는 상세 페이지 인라인 <style>보다 먼저 온다
        self.assertLess(html.index("/imjang.css?v="), html.index("<style>"))
        # sticky CTA가 본문을 가리지 않도록 하단 여백 확보
        self.assertIn("padding: 0 16px 128px;", html)
        # 기존 등급 체크 CTA는 그대로 유지
        self.assertIn('id="detailTierCta"', html)
        self.assertIn("내 현금·연봉으로 이 집 등급 체크 (10초)", html)

    def test_payload_json_escapes_script_breakout(self):
        evil = sample_item(nm="</script><script>alert(1)</script>단지")
        html = bs.render_detail_html(evil)
        # 인라인 JSON 안에 raw </script> 가 끼어들면 안 된다
        self.assertNotIn("</script><script>alert(1)", html)
        payload = parse_imjang_data(html)
        self.assertEqual(payload["nm"], "</script><script>alert(1)</script>단지")


class ImjangStaticBuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.index = f.read()
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            cls.app = f.read()
        with open(os.path.join(DIST, "imjang.js"), encoding="utf-8") as f:
            cls.imjang_js = f.read()
        with open(os.path.join(DIST, "imjang.css"), encoding="utf-8") as f:
            cls.imjang_css = f.read()
        with open(EVENT_JS, encoding="utf-8") as f:
            cls.event_js = f.read()
        with open(os.path.join(REPO_ROOT, "docs", "analytics-events.md"), encoding="utf-8") as f:
            cls.doc = f.read()

    def test_imjang_assets_built_with_required_ui_tokens(self):
        css = self.imjang_css
        js = self.imjang_js
        for needle in (".imjang-cta-bar", ".imjang-cta", ".ij-backdrop", ".ij-sheet", ".ij-tabs",
                       ".ij-facts", ".ij-checks", ".ij-sms", ".ij-copy.is-done", ".ij-progress",
                       ".ij-opt", ".ij-row.is-required", ".ij-req", ".ij-photo-chip", ".ij-signal"):
            self.assertIn(needle, css, needle)
        self.assertIn("var IMJANG_CONFIG = ", js)
        self.assertIn('"lsKey":"naejipcut_imjang_v1"', js)
        self.assertIn('"requiredItems":["곰팡이·결로","누수 흔적","저녁 주차"]', js)
        for needle in ('track("imjang_open"', 'track("imjang_check"', 'track("imjang_copy_msg"',
                       "복사됨!", "navigator.clipboard", "fallbackCopy", "ij-lock",
                       'location.hash', "#imjang", "aria-pressed", "ij-req"):
            self.assertIn(needle, js, needle)
        # 이벤트 props에는 from 외에 금액·개인 입력값을 싣지 않는다
        self.assertIn('track("imjang_open", { from: from === "hash" ? "hash" : "cta" })', js)
        self.assertIn('track("imjang_check", {})', js)
        self.assertIn('track("imjang_copy_msg", {})', js)
        for line in re.findall(r"track\([^\n]+", js):
            self.assertNotIn("cash", line)
            self.assertNotIn("income", line)
        # 외부 CDN·외부 API 호출 없음
        for bad in ("http://", "https://", "cdn.", "googleapis", "cdnjs"):
            self.assertNotIn(bad, css)
            self.assertNotIn(bad, js)

    def test_specific_three_required_badges_wired_in_js_and_css(self):
        js = self.imjang_js
        self.assertIn("CFG.requiredItems.indexOf(CFG.items[i]) !== -1", js)
        self.assertIn('<span class="ij-req">필수</span>', js)
        self.assertIn('data-req="', js)
        # 체크 후 다시 그릴 때 is-required가 지워지지 않는다
        self.assertIn(r'row.className = "ij-row" + (row.getAttribute("data-req") === "1" ? " is-required" : "") + (done ? " is-done" : "");', js)
        self.assertIn(".ij-row.is-required", self.imjang_css)
        self.assertIn(".ij-req", self.imjang_css)

    def test_main_app_detail_sheet_has_light_imjang_link(self):
        for html in (self.index,):
            self.assertIn('id="shImjangLink"', html)
            # 앱의 04·05·06 카드와 같은 딥 네이비 + 골드 넘버 카드(07. 임장 준비팩)로 통일
            self.assertIn('<h4>07. 임장 준비팩</h4>', html)
            self.assertIn('class="sec-box gold-b sh-imjang-box"', html)
            self.assertIn("이 집, 임장 준비하기", html)
            self.assertIn("현장 체크 10개 · 중개사 문자 복사", html)
            self.assertIn(".sheet-imjang-link {", html)
            # 브라우저 플로팅 맨 위로(^) 버튼에 마지막 줄이 가리지 않도록 상세 시트 하단 여백 확보
            self.assertIn(".sheet.sheet-detail {", html)
            self.assertIn('class="sheet sheet-detail"', html)
        self.assertIn('shImjangLink.href = "/apt/" + encodeURIComponent(String(cid)) + ".html#imjang";', self.app)
        # 첫 화면 퍼널 영역(프리셋·등급표)은 건드리지 않는다 — 링크는 바텀시트 안에만 있다
        self.assertLess(self.index.index('id="sheetBackdrop"'), self.index.index('id="shImjangLink"'))
        # 임장 카드는 06. 실매물·지도 바로가기 뒤, 액션 버튼(관심 단지 저장) 앞에 온다
        self.assertLess(self.index.index('id="shLinksBox"'), self.index.index('id="shImjangBox"'))
        self.assertLess(self.index.index('id="shImjangBox"'), self.index.index('id="shSaveBtn"'))

    def test_event_api_and_docs_include_imjang_events(self):
        for ev in ("imjang_open", "imjang_check", "imjang_copy_msg"):
            self.assertIn('"%s"' % ev, self.event_js)
            self.assertIn("`%s`" % ev, self.doc)
        self.assertIn("이벤트 21개", self.doc)
        self.assertIn("naejipcut_imjang_v1", self.doc)
        self.assertIn("서버 업로드 없이", self.doc)

    def test_all_15000_detail_pages_have_cta_data_and_keep_tier_cta(self):
        apt_dir = os.path.join(DIST, "apt")
        names = [n for n in os.listdir(apt_dir) if n.endswith(".html")]
        self.assertEqual(len(names), 15000)
        needles = [b'id="imjangCta"', b'\xec\x9d\xb4 \xec\xa7\x91, \xec\x9e\x84\xec\x9e\xa5 \xec\xa4\x80\xeb\xb9\x84\xed\x95\x98\xea\xb8\xb0',
                   b'id="imjangData"', b'/imjang.js?v=', b'/imjang.css?v=', b'id="detailTierCta"']
        missing = []
        for name in names:
            with open(os.path.join(apt_dir, name), "rb") as f:
                data = f.read()
            if not all(n in data for n in needles):
                missing.append(name)
                if len(missing) >= 5:
                    break
        self.assertEqual(missing, [], f"임장 CTA/데이터가 빠진 상세 페이지: {missing}")

    def test_built_32148_page_payload_has_three_checks_and_sms(self):
        with open(os.path.join(DIST, "apt", "32148.html"), encoding="utf-8") as f:
            html = f.read()
        payload = parse_imjang_data(html)
        self.assertEqual(payload["cid"], "32148")
        self.assertEqual(len(payload["checks"]), 3)
        self.assertIn("임장 가능한 시간대", payload["sms"])
        self.assertEqual(len(bs.IMJANG_ITEMS), 10)
        self.assertIn("/imjang.css?v=", html)
        self.assertIn("/imjang.js?v=", html)


CORE_SHIM = r'''
var __store = {};
var window = {
  localStorage: {
    getItem: function (k) { return Object.prototype.hasOwnProperty.call(__store, k) ? __store[k] : null; },
    setItem: function (k, v) { __store[k] = String(v); }
  }
};
'''


@unittest.skipIf(quickjs is None, "quickjs 없음")
class ImjangCoreRuntimeTest(unittest.TestCase):
    def _ctx(self, pre_store=None):
        ctx = quickjs.Context()
        ctx.eval(CORE_SHIM)
        if pre_store:
            ctx.eval("__store[%s] = %s;" % (json.dumps(bs.IMJANG_LS_KEY), json.dumps(json.dumps(pre_store, ensure_ascii=False))))
        ctx.eval(bs.imjang_js_source())
        self.assertEqual(ctx.eval("typeof window.NaejipcutImjangCore"), "object")
        return ctx

    def _payload(self):
        return bs.build_imjang_payload(sample_item())

    def test_sheet_html_has_all_sections_counts_and_required_badges(self):
        ctx = self._ctx()
        ctx.eval("var D = " + json.dumps(self._payload(), ensure_ascii=False) + ";")
        html = ctx.eval("window.NaejipcutImjangCore.buildSheetHtml(D)")
        self.assertIn("① 임장 전 준비", html)
        self.assertIn("② 현장 체크 10개", html)
        self.assertIn("FIELD KIT · 임장 준비팩", html)
        self.assertIn("이 집에서 꼭 확인할 것 3개", html)
        self.assertIn("중개사에게 보낼 문자", html)
        self.assertIn("문자 복사", html)
        self.assertIn("복사됨!", bs.imjang_js_source())  # 문구는 스크립트에
        self.assertIn("중개사에게 물어볼 7가지", html)
        self.assertIn("사진 찍을 자리 5곳", html)
        self.assertIn("이 기기 브라우저에만 저장돼요", html)
        self.assertIn("추가 확인·협상 신호", html)
        self.assertIn("4.0%·30년", html)
        self.assertIn("역전세 주의", bs.imjang_js_source())
        self.assertEqual(len(re.findall(r'<div class="ij-row[" ]', html)), 10)
        self.assertEqual(html.count('class="ij-opt"'), 30)
        self.assertEqual(html.count('class="ij-photo-chip"'), 5)
        # 좋음/보통/나쁨 버튼 30개 모두 초기 미선택 (저장 토글 버튼은 제외)
        self.assertEqual(len(re.findall(r'class="ij-opt" data-idx="\d+" data-rating="[a-z]+" aria-pressed="false"', html)), 30)
        self.assertEqual(html.count('class="ij-check-no"'), 3)
        self.assertIn("0/10 체크", html)
        # 질문 7개만 details 안에
        details = html[html.index("<details"):html.index("</details>")]
        self.assertEqual(details.count("<li>"), 7)
        # 필수 배지 3개: 정확히 05·06·09 행
        req_rows = re.findall(r'<div class="ij-row is-required" data-idx="(\d+)" data-req="1">(.*?)</div></div>', html)
        self.assertEqual([int(i) for i, _ in req_rows], [4, 5, 8])
        self.assertEqual(html.count('<span class="ij-req">필수</span>'), 3)
        labels = [re.search(r'class="ij-item-label">(.*?)</span>', chunk).group(1) for _, chunk in req_rows]
        self.assertEqual(labels, ["곰팡이·결로", "누수 흔적", "저녁 주차"])
        # 비필수 행에는 배지가 없다
        for row_html in re.findall(r'<div class="ij-row" data-idx="\d+" data-req="0">(.*?)(?=<div class="ij-row|$)', html):
            self.assertNotIn("ij-req", row_html)

    def test_refresh_keeps_required_class_after_marking_item(self):
        src = bs.imjang_js_source()
        self.assertIn('row.getAttribute("data-req") === "1" ? " is-required" : ""', src)

    def test_ratings_persist_per_cid_and_first_check_fires_once(self):
        ctx = self._ctx()
        calls = [
            ('applyRating("32148", 4, "good")', True, 1),
            ('applyRating("32148", 5, "bad")', False, 2),
            ('applyRating("32148", 8, "mid")', False, 3),
            ('applyRating("32149", 0, "good")', True, 1),
        ]
        for expr, first, count in calls:
            res = json.loads(ctx.eval("JSON.stringify(window.NaejipcutImjangCore." + expr + ")"))
            self.assertTrue(res["changed"])
            self.assertEqual(res["firstCheck"], first, expr)
            self.assertEqual(res["count"], count, expr)

        store = json.loads(ctx.eval("JSON.stringify(JSON.parse(__store['naejipcut_imjang_v1']))"))
        self.assertEqual(store["32148"]["ratings"], {"4": "good", "5": "bad", "8": "mid"})
        self.assertTrue(store["32148"]["checkSent"])
        self.assertEqual(store["32149"]["ratings"], {"0": "good"})
        self.assertIn("updatedAt", store["32148"])
        self.assertEqual(
            ctx.eval('window.NaejipcutImjangCore.progressLabel(window.NaejipcutImjangCore.getCidState(window.NaejipcutImjangCore.loadStore(), "32148"))'),
            "3/10 체크",
        )

        # 같은 단지 다른 항목을 눌러도 firstCheck는 다시 오지 않는다(클릭마다 집계 금지)
        res = json.loads(ctx.eval('JSON.stringify(window.NaejipcutImjangCore.applyRating("32148", 0, "good"))'))
        self.assertFalse(res["firstCheck"])
        self.assertEqual(res["count"], 4)

        # 같은 버튼을 다시 누르면 해제(토글)되고 카운트가 줄어든다
        res = json.loads(ctx.eval('JSON.stringify(window.NaejipcutImjangCore.applyRating("32148", 0, "good"))'))
        self.assertTrue(res["changed"])
        self.assertFalse(res["firstCheck"])
        self.assertEqual(res["count"], 3)
        self.assertNotIn("0", res["state"]["ratings"])

        # 잘못된 값은 무시
        res = json.loads(ctx.eval('JSON.stringify(window.NaejipcutImjangCore.applyRating("32148", 1, "meh"))'))
        self.assertFalse(res["changed"])

    def test_persistence_across_reload_renders_saved_progress(self):
        ctx1 = self._ctx()
        ctx1.eval('window.NaejipcutImjangCore.applyRating("32148", 4, "good"); window.NaejipcutImjangCore.applyRating("32148", 5, "bad");')
        saved = json.loads(ctx1.eval("JSON.stringify(JSON.parse(__store['naejipcut_imjang_v1']))"))
        ctx2 = self._ctx(pre_store=saved)
        ctx2.eval("var D = " + json.dumps(self._payload(), ensure_ascii=False) + ";")
        html = ctx2.eval("window.NaejipcutImjangCore.buildSheetHtml(D)")
        self.assertIn("2/10 체크", html)
        self.assertEqual(html.count('class="ij-photo-chip"'), 5)

    def test_build_sheet_html_escapes_complex_name(self):
        ctx = self._ctx()
        payload = self._payload()
        payload["nm"] = '<img src=x onerror=alert(1)>'
        payload["sms"] = "</pre><script>alert(1)</script>"
        ctx.eval("var D = " + json.dumps(payload, ensure_ascii=False) + ";")
        html = ctx.eval("window.NaejipcutImjangCore.buildSheetHtml(D)")
        self.assertNotIn("<img src=x", html)
        self.assertNotIn("</pre><script>", html)
        self.assertIn("&lt;img src=x onerror=alert(1)&gt;", html)


EVENT_SHIM_JS = r'''
function Response(body, init) {
  this._body = typeof body === "string" ? body : String(body);
  this.status = (init && init.status) || 200;
  this.headers = (init && init.headers) || {};
}
function URL(u) {
  var m = String(u).match(/^https?:\/\/([^\/]+)/);
  this.host = m ? m[1] : "";
}
function TextEncoder() {}
TextEncoder.prototype.encode = function (str) {
  var out = [];
  for (var i = 0; i < str.length; i++) {
    var c = str.charCodeAt(i);
    if (c < 0x80) out.push(c);
    else if (c < 0x800) out.push(0xC0 | (c >> 6), 0x80 | (c & 63));
    else out.push(0xE0 | (c >> 12), 0x80 | ((c >> 6) & 63), 0x80 | (c & 63));
  }
  return new Uint8Array(out);
};
var crypto = {
  subtle: { digest: function () { return Promise.resolve(new Uint8Array(12).fill(7)); } }
};
function makeKV() {
  var store = {};
  return {
    get: function (k) { return Promise.resolve(Object.prototype.hasOwnProperty.call(store, k) ? store[k] : null); },
    put: function (k, v) { store[k] = String(v); return Promise.resolve(); },
    _store: store
  };
}
var __env = { RADAR_EVENTS: makeKV() };
var __out = null;
'''


@unittest.skipIf(quickjs is None, "quickjs 없음")
class ImjangEventApiTest(unittest.TestCase):
    def _post(self, payload, origin="https://apt-radar-5gh.pages.dev"):
        with open(EVENT_JS, encoding="utf-8") as f:
            src = re.sub(r"^\s*export\s+", "", f.read(), flags=re.M)
        ctx = quickjs.Context()
        ctx.eval(EVENT_SHIM_JS)
        ctx.eval(src)
        ctx.eval("var __payload = " + json.dumps(payload, ensure_ascii=False) + ";")
        ctx.eval(
            r'''
            var __req = {
              url: "https://apt-radar-5gh.pages.dev/api/event",
              headers: { get: function (k) { return k === "origin" ? %s : null; } },
              text: function () { return Promise.resolve(JSON.stringify(__payload)); }
            };
            onRequestPost({ request: __req, env: __env }).then(function (res) {
              __out = JSON.stringify({ status: res.status, body: JSON.parse(res._body), store: __env.RADAR_EVENTS._store });
            }).catch(function (e) { __out = JSON.stringify({ error: String(e) }); });
            '''
            % json.dumps(origin)
        )
        for _ in range(200):
            if ctx.eval("__out !== null"):
                break
            if not ctx.execute_pending_job():
                break
        out = ctx.eval("__out")
        self.assertTrue(out, "event.js 핸들러가 끝나지 않았습니다")
        return json.loads(out)

    def test_three_imjang_events_are_stored(self):
        today = datetime.now(KST).strftime("%Y-%m-%d")
        cases = [
            ("imjang_open", {"from": "cta"}, {"from": "cta"}),
            ("imjang_check", {}, {}),
            ("imjang_copy_msg", {}, {}),
        ]
        for ev, props, expect in cases:
            res = self._post({"event": ev, "source": "direct", "device": "mobile", "anon": "anon-ij", "props": props})
            self.assertEqual(res["status"], 202, res)
            self.assertTrue(res["body"]["stored"])
            store = res["store"]
            self.assertEqual(store[f"cnt:{today}:{ev}"], "1")
            self.assertEqual(store[f"ucnt:{today}:{ev}"], "1")
            for k, v in expect.items():
                self.assertEqual(store[f"cnt:{today}:{ev}:{k}:{v}"], "1")
            for key in store:
                self.assertNotIn("cash", key)
                self.assertNotIn("income", key)

    def test_amount_props_are_dropped_and_bad_event_rejected(self):
        today = datetime.now(KST).strftime("%Y-%m-%d")
        res = self._post({
            "event": "imjang_open", "source": "direct", "device": "mobile", "anon": "anon-ij2",
            "props": {"from": "hash", "cash": "30000", "income": "6000"},
        })
        self.assertEqual(res["status"], 202)
        store = res["store"]
        self.assertEqual(store[f"cnt:{today}:imjang_open:from:hash"], "1")
        self.assertNotIn(f"cnt:{today}:imjang_open:cash:30000", store)
        self.assertNotIn(f"cnt:{today}:imjang_open:income:6000", store)
        bad = self._post({"event": "imjang_unknown", "source": "direct", "device": "mobile", "anon": "a", "props": {}})
        self.assertEqual(bad["status"], 400)
        self.assertEqual(bad["body"]["reason"], "bad_event")


class _DistHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        path = self.translate_path(self.path.split("?")[0])
        if os.path.isdir(path):
            path = os.path.join(path, "index.html")
        if not os.path.exists(path):
            self.send_error(404)
            return
        ext = os.path.splitext(path)[1].lower()
        ctype = {".html": "text/html; charset=utf-8", ".js": "application/javascript; charset=utf-8",
                 ".css": "text/css; charset=utf-8", ".json": "application/json; charset=utf-8",
                 ".png": "image/png", ".webp": "image/webp", ".xml": "application/xml",
                 ".webmanifest": "application/manifest+json"}.get(ext, "application/octet-stream")
        with open(path, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        # /api/event 같은 계측 요청은 여기서 흡수한다(테스트에서는 브라우저 라우트가 가로챈다)
        length = int(self.headers.get("Content-Length") or 0)
        if length:
            self.rfile.read(length)
        self.send_response(202)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"stored":true}')


class _ThreadingServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    allow_reuse_address = True
    daemon_threads = True


@unittest.skipIf(sync_playwright is None, "playwright 없음")
class ImjangDomTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = _ThreadingServer(("127.0.0.1", 0), functools.partial(_DistHandler, directory=DIST))
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.pw = sync_playwright().start()
        try:
            cls.browser = cls.pw.chromium.launch(args=["--no-sandbox"])
        except Exception as e:  # 브라우저 미설치 환경에서는 DOM 테스트만 건너뛴다
            cls.pw.stop()
            cls.httpd.shutdown()
            cls.httpd.server_close()
            raise unittest.SkipTest(f"chromium 실행 불가: {e}")

    @classmethod
    def tearDownClass(cls):
        try:
            cls.browser.close()
        finally:
            cls.pw.stop()
            cls.httpd.shutdown()
            cls.httpd.server_close()

    def _new_page(self, **kw):
        ctx = self.browser.new_context(
            viewport={"width": 390, "height": 844}, device_scale_factor=1,
            is_mobile=True, service_workers="block", **kw,
        )
        page = ctx.new_page()
        captured = []

        def _route(route):
            try:
                body = json.loads(route.request.post_data or "{}")
            except Exception:
                body = {}
            captured.append(body)
            route.fulfill(status=202, content_type="application/json", body='{"stored":true}')

        page.route("**/api/event", _route)
        return ctx, page, captured

    def test_full_flow_open_check_copy_persist(self):
        ctx, page, captured = self._new_page()
        try:
            page.goto(self.base + "/apt/32148.html", wait_until="networkidle")
            payload = json.loads(page.locator("#imjangData").text_content())
            cta = page.locator("#imjangCta")
            self.assertTrue(cta.is_visible())
            self.assertIn("이 집, 임장 준비하기", cta.inner_text())
            # 가로 넘침 없음
            self.assertEqual(page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth"), 0)

            cta.click()
            page.wait_for_selector("#imjangBackdrop.is-open")
            self.assertTrue(page.locator("#imjangSheet").is_visible())
            opens = [e for e in captured if e.get("event") == "imjang_open"]
            self.assertEqual(len(opens), 1)
            self.assertEqual(opens[0]["props"].get("from"), "cta")
            self.assertTrue(opens[0]["anon"])

            tabs_text = page.locator(".ij-tabs").inner_text()
            self.assertIn("① 임장 전 준비", tabs_text)
            self.assertIn("② 현장 체크 10개", tabs_text)
            sheet_text = page.locator("#ijPanelPrep").inner_text()
            for needle in (payload["nm"], payload["loc"],
                           payload["area"], payload["hh"], payload["built"],
                           payload["saleTxt"], payload["leaseTxt"], payload["rtTxt"],
                           payload["jTxt"], str(payload["score"]) + "점",
                           payload["liveTxt"], payload["taxTxt"], payload["feeTxt"], payload["monthlyTxt"],
                           "이 집에서 꼭 확인할 것 3개", "전세가율", "급매 점수",
                           "추정 실부담", "취득세 추정", "중개보수 추정", "월 원리금", "4.0%·30년",
                           "중개사에게 보낼 문자", "문자 복사", "중개사에게 물어볼 7가지"):
                self.assertIn(needle, sheet_text, needle)
            for title, desc in payload["checks"]:
                self.assertIn(title, sheet_text)
                self.assertIn(desc, sheet_text)

            # 문자 복사: 템플릿 복사 + 버튼 '복사됨!' 피드백 + imjang_copy_msg
            page.evaluate(
                """() => {
                  window.__copied = null;
                  Object.defineProperty(navigator, 'clipboard', {
                    configurable: true,
                    value: { writeText: function (t) { window.__copied = t; return Promise.resolve(); } }
                  });
                }"""
            )
            page.click("#ijCopyBtn")
            page.wait_for_function("document.getElementById('ijCopyLabel').textContent === '복사됨!'")
            copied = page.evaluate("window.__copied")
            self.assertIn(payload["nm"] + " 전용 ", copied)
            self.assertIn("KB 매매 " + payload["saleTxt"], copied)
            self.assertIn("1. " + bs.IMJANG_REALTOR_QUESTIONS[0], copied)
            self.assertEqual(copied, payload["sms"])
            page.wait_for_timeout(120)
            self.assertTrue(any(e.get("event") == "imjang_copy_msg" for e in captured))

            # 현장 체크 탭 + 필수 배지 3개(05·06·09)
            page.click("#ijTabBtnCheck")
            self.assertTrue(page.locator("#ijPanelCheck").is_visible())
            self.assertFalse(page.locator("#ijPanelPrep").is_visible())
            req_rows = page.locator("#ijList .ij-row.is-required")
            self.assertEqual(req_rows.count(), 3)
            self.assertEqual(
                [req_rows.nth(i).locator(".ij-item-label").inner_text() for i in range(3)],
                ["곰팡이·결로", "누수 흔적", "저녁 주차"],
            )
            self.assertEqual(req_rows.locator(".ij-req").all_inner_texts(), ["필수"] * 3)
            self.assertEqual(page.locator("#ijList .ij-row .ij-req").count(), 3)
            self.assertEqual(page.locator("#ijList .ij-row").count(), 10)
            self.assertEqual(page.locator("#ijList .ij-opt").count(), 30)
            check_text = page.locator("#ijPanelCheck").inner_text()
            for needle in ("0/10 체크", "이 기기 브라우저에만 저장돼요", "사진 찍을 자리 5곳",
                           "거실 뷰", "베란다 모서리", "화장실 천장", "복도", "저녁 주차장",
                           "추가 확인·협상 신호"):
                self.assertIn(needle, check_text, needle)

            # 한 손 조작: 필수 3항목 포함 5개 탭
            page.click('.ij-row[data-idx="4"] .ij-opt[data-rating="good"]')
            page.click('.ij-row[data-idx="5"] .ij-opt[data-rating="bad"]')
            page.click('.ij-row[data-idx="8"] .ij-opt[data-rating="mid"]')
            page.click('.ij-row[data-idx="0"] .ij-opt[data-rating="good"]')
            page.click('.ij-row[data-idx="2"] .ij-opt[data-rating="mid"]')
            self.assertEqual(page.locator("#ijProgress").inner_text(), "5/10 체크")
            pressed = page.locator('.ij-row[data-idx="4"] .ij-opt[data-rating="good"]').get_attribute("aria-pressed")
            self.assertEqual(pressed, "true")
            # 필수 행의 is-required 클래스가 체크 후에도 유지된다
            self.assertIn("is-required", page.locator('.ij-row[data-idx="4"]').get_attribute("class"))
            self.assertIn("is-done", page.locator('.ij-row[data-idx="4"]').get_attribute("class"))

            ls = json.loads(page.evaluate("localStorage.getItem('naejipcut_imjang_v1')"))
            self.assertEqual(ls["32148"]["ratings"], {"0": "good", "2": "mid", "4": "good", "5": "bad", "8": "mid"})
            self.assertTrue(ls["32148"]["checkSent"])

            # 클릭 5번에도 imjang_check는 정확히 1번
            page.wait_for_timeout(150)
            checks = [e for e in captured if e.get("event") == "imjang_check"]
            self.assertEqual(len(checks), 1)
            self.assertEqual(checks[0]["props"], {})

            # 새로고침 후에도 저장된 체크가 남아 있고, 추가 클릭은 imjang_check를 다시 보내지 않는다
            page.reload(wait_until="networkidle")
            page.click("#imjangCta")
            page.wait_for_selector("#imjangBackdrop.is-open")
            page.click("#ijTabBtnCheck")
            self.assertEqual(page.locator("#ijProgress").inner_text(), "5/10 체크")
            self.assertEqual(
                page.locator('.ij-row[data-idx="8"] .ij-opt[data-rating="mid"]').get_attribute("aria-pressed"),
                "true",
            )
            page.click('.ij-row[data-idx="1"] .ij-opt[data-rating="bad"]')
            page.wait_for_timeout(150)
            self.assertEqual(page.locator("#ijProgress").inner_text(), "6/10 체크")
            self.assertEqual(len([e for e in captured if e.get("event") == "imjang_check"]), 1)

            # 닫기 + 스크롤 잠금 해제
            page.click("#ijClose")
            page.wait_for_selector("#imjangBackdrop", state="hidden")
            self.assertEqual(page.evaluate("document.documentElement.classList.contains('ij-lock')"), False)
        finally:
            ctx.close()

    def test_hash_imjang_auto_opens_sheet(self):
        ctx, page, captured = self._new_page()
        try:
            page.goto(self.base + "/apt/32148.html#imjang", wait_until="networkidle")
            page.wait_for_selector("#imjangBackdrop.is-open")
            opens = [e for e in captured if e.get("event") == "imjang_open"]
            self.assertEqual(len(opens), 1)
            self.assertEqual(opens[0]["props"].get("from"), "hash")
        finally:
            ctx.close()

    def test_main_app_detail_sheet_link_points_to_imjang(self):
        ctx, page, captured = self._new_page()
        try:
            page.goto(self.base + "/", wait_until="domcontentloaded")
            page.wait_for_function("() => typeof isFullLoaded !== 'undefined' && isFullLoaded === true", timeout=30000)
            page.locator(".apt-card").first.click()
            page.wait_for_selector("#sheetBackdrop.open")
            href = page.locator("#shImjangLink").get_attribute("href")
            self.assertRegex(href, r"^/apt/.+\.html#imjang$")
            link_txt = page.locator("#shImjangLink").inner_text()
            self.assertIn("이 집, 임장 준비하기", link_txt)
            self.assertIn("현장 체크 10개 · 중개사 문자 복사", link_txt)
        finally:
            ctx.close()


if __name__ == "__main__":
    unittest.main()
