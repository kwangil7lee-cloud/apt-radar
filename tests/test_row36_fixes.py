"""협업보드 작업_보드 36행 결함 3건 회귀 테스트 (2026-12-26).

실행: python3 -m unittest discover -s tests -v  (저장소 루트에서)

1. 크리스마스 배지 잔류 → tests/test_xmas.py 의 XmasOffseasonCleanupTest / SeasonClassRuntimeTest 와 함께
   여기서는 빌드 결과(dist/index.html)에 크리스마스 마크업·CSS가 섞이지 않았는지 교차 확인만 한다.
2. 경기·인천 지역에 서울 서대문구·경북 포항 남구 혼입
   - 원인: classify_region()이 단지명에 '송도·청라·검단·영종'이 들어가면 무조건 METRO로 분류했고,
     인천 신설 구 '서해구'가 경기·인천 접두사 목록에서 빠져 있었다.
   - 서울 서대문구 '송도그린' → SEOUL · 포항시 남구 '송도세잔베르체' → LOCAL ·
     부산 서구 암남동 '송도…' 단지 → BUSAN · 인천 서해구 단지 → METRO 로 고친다.
3. 대출·실부담 표시 200만 원 차이
   - 원인: 상세 페이지·임장 준비팩·상세 CTA 프리필·메인 시트 '임장 대상 담기'가 메인 앱과 다른 옛 공식
     (round(매매가×0.4/0.7) + 부가세·농어촌특별세가 빠진 부대비)을 따로 써서, 예를 들어 헬리오시티 실부담이
     상세 27억 6,400만 vs 메인 27억 6,600만(중개보수 부가세 200만 원 누락)으로 어긋났다.
   - detail_real_cash_info() (메인 앱 calcRealCashInfo 미러) 하나로 맞춘다(SSOT).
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

DIST = os.path.join(REPO_ROOT, "dist")

GYEONGGI_PREFIXES = (
    "수원시", "용인시", "성남시", "화성시", "하남시", "고양시", "안양시", "안산시", "광명시", "부천시",
    "평택시", "남양주시", "김포시", "파주시", "시흥시", "의정부시", "구리시", "군포시", "의왕시", "광주시",
    "오산시", "이천시", "안성시", "양주시", "포천시", "여주시", "동두천시", "과천시", "가평군", "양평군", "연천군",
)
INCHEON_UNIQUE_PREFIXES = (
    "연수구", "남동구", "부평구", "계양구", "미추홀구", "강화군", "옹진군",
    "검단구", "영종구", "제물포구", "서해구",
)


def _has_prefix(sgg, prefixes):
    s = str(sgg or "")
    return any(s.startswith(p) or (" " + p) in s for p in prefixes)


class RegionMixupRegressionTest(unittest.TestCase):
    def test_name_keyword_no_longer_pulls_other_regions_into_metro(self):
        # 서울 서대문구 '송도그린' (단지명에 송도가 있어도 서울)
        self.assertEqual(bs.classify_region({"sgg": "서대문구", "emd": "홍제동", "nm": "송도그린"}, "NAT"), "SEOUL")
        # 경북 포항시 남구 '송도세잔베르체' (포항의 송도동 — 인천 송도가 아니다)
        self.assertEqual(bs.classify_region({"sgg": "포항시 남구", "emd": "송도동", "nm": "송도세잔베르체"}, "NAT"), "LOCAL")
        # 부산 서구 암남동 '송도…' 단지는 부산 (부산 송도해수욕장 권역)
        self.assertEqual(bs.classify_region({"sgg": "서구", "emd": "암남동", "nm": "송도현대"}, "NAT"), "BUSAN")
        self.assertEqual(bs.classify_region({"sgg": "서구", "emd": "암남동", "nm": "송도풍림아이원"}, "NAT"), "BUSAN")
        # 인천 연수구 송도·청라 등은 그대로 경기·인천(METRO)
        self.assertEqual(bs.classify_region({"sgg": "연수구", "emd": "송도동", "nm": "송도더샵퍼스트파크"}, "NAT"), "METRO")
        # 인천 중구(옛 공유 구명)라도 청라 단지면 METRO
        self.assertEqual(bs.classify_region({"sgg": "중구", "emd": "남산동", "nm": "청라센트럴파크"}, "NAT"), "METRO")

    def test_incheon_seohae_gu_is_metro(self):
        # 인천 신설 구 '서해구'(청라·가정·가좌 등)는 단지명에 청라가 없어도 METRO여야 한다
        self.assertEqual(bs.classify_region({"sgg": "서해구", "emd": "가정동", "nm": "루원시티프라디움"}, "NAT"), "METRO")
        self.assertEqual(bs.classify_region({"sgg": "서해구", "emd": "청라동", "nm": "청라자이"}, "NAT"), "METRO")
        self.assertEqual(bs.classify_region({"sgg": "서해구", "emd": "석남동", "nm": "인천석남금호어울림"}, "NAT"), "METRO")

    def test_built_data_has_no_metro_rows_outside_gyeonggi_incheon(self):
        with open(os.path.join(DIST, "data.js"), encoding="utf-8") as f:
            txt = f.read()
        rows, _ = json.JSONDecoder().raw_decode(txt[txt.index("window.FULL_ROWS=") + len("window.FULL_ROWS="):])
        metro_bad = [r[0] for r in rows if r[1] == "METRO"
                     and not _has_prefix(r[2], GYEONGGI_PREFIXES + INCHEON_UNIQUE_PREFIXES
                                         + ("서구", "중구", "동구"))]
        self.assertEqual(metro_bad, [], "경기·인천(METRO)에 다른 시·도 시군구가 섞임")
        # 서울·부산·지방으로 고쳐진 4건
        by_id = {str(r[0]): r for r in rows}
        self.assertEqual(by_id["35906"][1], "SEOUL")   # 서대문구 홍제동 송도그린
        self.assertEqual(by_id["26484"][1], "LOCAL")   # 포항시 남구 송도동 송도세잔베르체
        # 인천 서해구는 전부 METRO, 부산 서구 암남동은 전부 BUSAN
        self.assertTrue(all(r[1] == "METRO" for r in rows if r[2] == "서해구"))
        self.assertTrue(all(r[1] == "BUSAN" for r in rows if r[3] == "암남동"))
        # 경기·인천 전용 시군구가 다른 그룹(LOCAL 등)에 남아 있지 않다
        stray = [r[0] for r in rows if r[1] != "METRO"
                 and _has_prefix(r[2], GYEONGGI_PREFIXES + INCHEON_UNIQUE_PREFIXES)]
        self.assertEqual(stray, [], "경기·인천 시군구가 METRO 밖에 남음")


def _detail_item(sale, area, group, sgg, emd="동", hh=1200, gap=20000):
    return {
        "cid": "1", "nm": "테스트아파트", "sgg": sgg, "emd": emd, "hh": hh,
        "gap_man": gap, "j_ratio": 55.0, "rc": "0", "group": group,
        "rep": {"sale_avg": sale, "lease_avg": sale * 0.5, "area": area},
    }


class LoanSsotRegressionTest(unittest.TestCase):
    def test_detail_ssot_matches_main_app_mirror(self):
        # 상세·임장·상세 CTA가 쓰는 detail_real_cash_info 는 메인 앱 calcRealCashInfo 미러와 같은 값이어야 한다
        cases = [
            (285000, 84.9, "SEOUL", "송파구"),      # 토허제 상한 2억
            (100000, 84.9, "SEOUL", "강남구"),      # 토허제 40% = 4억
            (100000, 101.0, "SEOUL", "강남구"),     # 전용 85㎡ 초과 → 농어촌특별세 0.2% 포함
            (85000, 84.9, "BUSAN", "해운대구"),     # 비규제 70%
            (40000, 101.0, "LOCAL", "강릉시"),      # 비규제 70% + 농특세
        ]
        for sale, area, group, sgg in cases:
            item = _detail_item(sale, area, group, sgg)
            ssot = bs.detail_real_cash_info(item)
            mirror = bs.calc_real_cash_info_man(sale, area, ssot["is_toheo"], group, 1, 0, 0, "LIVE", item["gap_man"])
            self.assertEqual(ssot["loan"], mirror["loan"], (sale, area, group))
            self.assertEqual(ssot["real_cash"], mirror["real_cash"], (sale, area, group))
            self.assertEqual(ssot["tax_total"], mirror["tax"]["total"], (sale, area, group))
            self.assertEqual(ssot["fee_total"], mirror["fee"]["total"], (sale, area, group))
            # 실부담 = 매매가 - 대출 + 취득세 + 중개보수
            self.assertEqual(ssot["real_cash"], sale - ssot["loan"] + ssot["tax_total"] + ssot["fee_total"])

    def test_helliot_200man_gap_is_closed(self):
        # 헬리오시티(28억 5,000만 · 토허제 상한 2억): 취득세 9,405만 + 중개보수 1,995만 + 부가세 200만 = 11,600만
        # → 실부담 27억 6,600만 (예전 상세 페이지는 부가세를 빼고 27억 6,400만으로 200만 원 어긋났다)
        item = _detail_item(285000, 84.9, "SEOUL", "송파구", emd="가락동", hh=9510, gap=147500)
        ssot = bs.detail_real_cash_info(item)
        self.assertEqual(ssot["loan"], 20000)          # LTV 40%지만 시가 25억↑ 상한 2억
        self.assertEqual(ssot["tax_total"], 9405)
        self.assertEqual(ssot["fee_total"], 2195)       # 상한요율 0.7% 1,995 + 부가세 10% 200
        self.assertEqual(ssot["real_cash"], 276600)     # 27억 6,600만
        html = bs.render_detail_html(item)
        self.assertIn('<span>실거주 총 실부담 (LTV 40%+부대비)</span><strong>27억 6,600만</strong>', html)
        self.assertIn("필요 현금 27억 6,600만", html)
        self.assertNotIn("27억 6,400만", html)

    def test_over85_nong_extra_tax_included_matching_main_app(self):
        # 전용 85㎡ 초과: 취득세 3.0% + 지방교육세 0.3% + 농어촌특별세 0.2% = 3.5% (10억 → 3,500만)
        small = bs.detail_real_cash_info(_detail_item(100000, 84.9, "SEOUL", "강남구"))
        large = bs.detail_real_cash_info(_detail_item(100000, 101.0, "SEOUL", "강남구"))
        self.assertEqual(small["tax_total"], 3300)
        self.assertEqual(large["tax_total"], 3500)      # +200만 원(농특세 0.2%)
        self.assertEqual(large["real_cash"] - small["real_cash"], 200)

    def test_detail_cta_prefill_equals_detail_burden_so_landing_is_not_short(self):
        # 상세 CTA가 프리필하는 cash == 상세가 보여 준 필요 현금 → 메인 앱에 도착해도 같은 금액으로 '가능'이어야 한다
        item = _detail_item(85000, 84.9, "BUSAN", "해운대구", emd="중동")
        html = bs.render_detail_html(item)
        cash = int(re.search(r'id="detailTierCta" href="[^"]*cash=(\d+)', html.replace("&amp;", "&")).group(1))
        ssot = bs.detail_real_cash_info(item)
        self.assertEqual(cash, ssot["real_cash"])
        # 메인 앱과 같은 식(매매가 - floor(매매가×70%) + 취득세 + 중개보수+부가세)으로 계산한 금액과 일치
        self.assertEqual(cash, 85000 - int(85000 * 0.70) + 2494 + 374)

    def test_main_app_imjang_meta_uses_same_ssot(self):
        app = bs.APP_JS_CODE
        self.assertIn('rcInfo = calcRealCashInfo(d, "LIVE")', app)
        self.assertIn("var needCash = (rcInfo && !rcInfo.blocked && !rcInfo.nodata) ? Math.round(rcInfo.realCash) : 0;", app)
        # 메인 시트 임장 메타의 옛 단독 계산(round 매매가×0.4/0.7 + 부가세 없는 부대비)은 제거
        self.assertNotIn("Math.min(Math.round(sale * 0.40), cap)", app)
        self.assertNotIn("loan = Math.round(sale * 0.70)", app)

    def test_build_imjang_payload_matches_detail_ssot(self):
        item = _detail_item(285000, 84.9, "SEOUL", "송파구", emd="가락동", hh=9510, gap=147500)
        payload = bs.build_imjang_payload(item)
        ssot = bs.detail_real_cash_info(item)
        self.assertEqual(payload["liveMan"], ssot["real_cash"])
        self.assertEqual(payload["liveMan"], 276600)
        self.assertEqual(payload["monthlyMan"], ssot["monthly"])
        self.assertEqual(payload["ltvPct"], 40)
        self.assertEqual(payload["taxTxt"], bs.fmt_eok(ssot["tax_total"]))
        self.assertEqual(payload["feeTxt"], bs.fmt_eok(ssot["fee_total"]))


class ChristmasResidueCrossCheckTest(unittest.TestCase):
    def test_no_hardcoded_christmas_markup_left_in_built_index(self):
        # 상세한 검증은 test_xmas.py — 여기서는 배지 문구·클래스가 dist/index.html 본문에 없는지만 본다
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            html = f.read()
        if bs.is_xmas_build_day():
            self.skipTest("크리스마스 시즌 중 빌드")
        for needle in ("MERRY XMAS", 'class="xmas-badge', "xmas-snow", "xmas-ornament", "hero-eyebrow-xmas"):
            self.assertNotIn(needle, html)


if __name__ == "__main__":
    unittest.main()
