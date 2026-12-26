"""상세 페이지 SEO·등급 체크 CTA 검증.

실행: python3 -m unittest discover -s tests -v  (저장소 루트에서)

- 상세 페이지: title·description·OG 메타에 단지명·지역·전용면적·필요 현금·실부담·대출·월 원리금·내집컷 반영
- 골드/다크글래스 CTA('내 현금·연봉으로 이 집 등급 체크 (10초)') — 클릭 시 지역(reg)·필요 실부담(cash)을
  미리 채운 메인 화면 + utm_source=apt_detail&utm_campaign=detail_to_tier로 이동
- 월 원리금은 앱과 같은 LTV 대출·4.0%·30년 원리금균등 공식, hh300은 단지 세대수에 맞춰 0/1
"""
import html as html_lib
import os
import re
import sys
import unittest
from urllib.parse import parse_qs, urlparse

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import build_site as bs  # noqa: E402

DIST = os.path.join(REPO_ROOT, "dist")


def sample_item(**over):
    item = {
        "cid": "32148",
        "nm": "해운대힐스테이트위브",
        "sgg": "해운대구",
        "emd": "중동",
        "hh": 1200,
        "gap_man": 20000,
        "j_ratio": 65.0,
        "rc": "0",
        "group": "BUSAN",
        "rep": {"sale_avg": 85000, "lease_avg": 55250, "area": 84.9},
        "rt": {"deal_amt": 83000, "deal_date": "2026-12-01", "diff_avg": -2.0, "sig_type": "RT_NORM"},
    }
    item.update(over)
    return item


def parse_meta(html, pattern):
    m = re.search(pattern, html, re.S)
    return m.group(1) if m else None


class DetailSeoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.item = sample_item()
        cls.html = bs.render_detail_html(cls.item)

    def test_title_description_and_og_cover_search_keywords(self):
        title = parse_meta(self.html, r"<title>(.*?)</title>")
        desc = parse_meta(self.html, r'<meta name="description" content="(.*?)">')
        og_title = parse_meta(self.html, r'<meta property="og:title" content="(.*?)">')
        og_desc = parse_meta(self.html, r'<meta property="og:description" content="(.*?)">')
        og_alt = parse_meta(self.html, r'<meta property="og:image:alt" content="(.*?)">')
        self.assertTrue(title and title.endswith("| 내집컷"), title)
        self.assertEqual(og_title, title)
        self.assertEqual(og_desc, desc)
        for text, label in ((title, "title"), (desc, "description")):
            for kw in ("해운대힐스테이트위브", "해운대구 중동", "전용 84.9㎡", "필요 현금",
                       "실부담", "대출", "월 원리금", "내집컷"):
                self.assertIn(kw, text, f"{label}에 '{kw}' 키워드가 있어야 합니다: {text}")
        self.assertEqual(og_alt, "해운대힐스테이트위브 해운대구 중동 필요 현금·실부담 분석 · 내집컷")
        # 과도한 키워드 도배 금지 — 같은 키워드 반복으로 채우지 않는다
        self.assertLessEqual(desc.count("내집컷"), 2)

    def test_detail_page_current_amount_and_monthly_row(self):
        # 실부담·대출·월 원리금은 메인 앱과 같은 SSOT 공식(calcRealCashInfo 미러) —
        # LTV 70% 대출 59,499만(floor) + 취득세·교육세 2,494만 + 중개보수(VAT) 374만 = 필요 현금 2억 8,369만
        self.assertEqual(bs._calc_pmt_man(59499, 4.0, 30), 284)
        self.assertIn('<span>월 원리금 (4.0%·30년)</span><strong>284만</strong>', self.html)
        self.assertIn('<span>실거주 총 실부담 (LTV 70%+부대비)</span><strong>2억 8,369만</strong>', self.html)

    def test_cta_button_and_prefilled_link_with_utm(self):
        self.assertIn('<a class="btn-cta" id="detailTierCta" href="', self.html)
        self.assertIn("내 현금·연봉으로 이 집 등급 체크 (10초)", self.html)
        href = re.search(r'id="detailTierCta" href="([^"]+)"', self.html).group(1)
        href = html_lib.unescape(href)
        self.assertEqual(href, bs.build_detail_tier_cta_url(self.item, 28369))
        self.assertTrue(href.startswith("/?"))
        qs = parse_qs(urlparse(href).query)
        self.assertEqual(qs["mode"], ["LIVE"])
        self.assertEqual(qs["reg"], ["BUSAN"])
        self.assertEqual(qs["cash"], ["28369"])  # 이 단지의 필요 실부담 프리필(메인 앱 SSOT와 같은 값)
        self.assertEqual(qs["goal"], ["MAX"])
        self.assertEqual(qs["hh300"], ["1"])
        self.assertEqual(qs["utm_source"], ["apt_detail"])
        self.assertEqual(qs["utm_campaign"], ["detail_to_tier"])
        # 사용자의 연소득·월소득 등 개인 입력값은 프리필하지 않는다
        for forbidden in ("inc", "net"):
            self.assertNotIn(forbidden, qs)

    def test_cta_sits_right_below_top_price_card_before_amount_card(self):
        self.assertLess(self.html.index('<div class="cta-card">'), self.html.index('<div class="card">'))

    def test_cta_region_code_covers_all_group_types_and_fallback(self):
        cases = [
            ("SEOUL", "강남구", "역삼동", "SEOUL"),
            ("METRO", "수원시 영통구", "영통동", "METRO"),
            ("BUSAN", "해운대구", "중동", "BUSAN"),
            ("DAEGU", "수성구", "범어동", "DAEGU"),
            ("DAEJEON", "유성구", "둔산동", "DAEJEON"),
            ("GWANGJU", "광산구", "수완동", "GWANGJU"),
            ("ULSAN", "울주군", "삼남읍", "ULSAN"),
            ("LOCAL", "창원시", "의창구", "LOCAL"),
            ("NAT", "해운대구", "중동", "BUSAN"),  # 분류되지 않은 값은 지역 분류로 보완
        ]
        for grp, sgg, emd, expect in cases:
            it = sample_item(group=grp, sgg=sgg, emd=emd)
            self.assertEqual(bs.detail_region_code(it), expect, f"{grp}/{sgg}")
            qs = parse_qs(urlparse(bs.build_detail_tier_cta_url(it, 12345)).query)
            self.assertEqual(qs["reg"], [expect])

    def test_cta_hh300_flag_follows_complex_household_count(self):
        small = sample_item(hh=180)
        big = sample_item(hh=300)
        self.assertEqual(parse_qs(urlparse(bs.build_detail_tier_cta_url(small, 10000)).query)["hh300"], ["0"])
        self.assertEqual(parse_qs(urlparse(bs.build_detail_tier_cta_url(big, 10000)).query)["hh300"], ["1"])

    def test_title_extra_keeps_duplicate_titles_unique(self):
        html = bs.render_detail_html(sample_item(), "전용 84.9㎡ 32148")
        title = parse_meta(html, r"<title>(.*?)</title>")
        self.assertIn("전용 84.9㎡ 32148", title)
        self.assertTrue(title.endswith("| 내집컷"))

    def test_built_sample_detail_page_has_seo_and_cta(self):
        # 빌드 산출물(실제 15,000개 상세 페이지 중 샘플 32148 — 헬리오시티)
        with open(os.path.join(DIST, "apt", "32148.html"), encoding="utf-8") as f:
            built = f.read()
        title = parse_meta(built, r"<title>(.*?)</title>")
        desc = parse_meta(built, r'<meta name="description" content="(.*?)">')
        self.assertIn("헬리오시티", title)
        self.assertIn("필요 현금", title)
        self.assertTrue(title.endswith("| 내집컷"))
        for kw in ("전용", "필요 현금", "실부담", "대출", "월 원리금"):
            self.assertIn(kw, desc)
        self.assertIn('id="detailTierCta"', built)
        self.assertIn("내 현금·연봉으로 이 집 등급 체크 (10초)", built)
        self.assertIn("utm_source=apt_detail", html_lib.unescape(built))
        self.assertIn("utm_campaign=detail_to_tier", html_lib.unescape(built))


if __name__ == "__main__":
    unittest.main()
