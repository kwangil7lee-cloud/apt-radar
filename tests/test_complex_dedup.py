# -*- coding: utf-8 -*-
"""동일 단지 표기 중복 전수 제거 회귀 테스트.

실행: python3 -m unittest tests.test_complex_dedup -v  (저장소 루트에서)

- 매칭 규칙 단위: 영문↔한글 음차(S↔에스·SK↔에스케이·IPARK↔아이파크·THESHARP↔더샵…),
  괄호 부가표기((영동한양)·(71,72동)·(도)·(주공)), 로마숫자, 'N차'↔'N', '마을' 유무.
  반대로 서로 다른 괄호 부가표기(파크타운(대림)↔(서안), 향촌(현대4차)↔향촌마을현대5차,
  래미안삼성1차(105번지)↔(102,103번지))는 절대 매칭하지 않는다.
- 증거 규칙 단위: 세대수·준공연월(±10%·동일 연월) 또는 전용면적±0.6㎡·매매시세±20%.
  준공연월이 양쪽 실제 값인데 다르면 즉시 False, 겹치는 타입이 없으면 False.
- dist/data.js 실데이터(2026-12-31 빌드 · 35,182 → 34,998):
  * '사상중흥' 검색 결과 단지가 정확히 1건(49064 사상중흥S-클래스그랜드센트럴)만 남고
    실거래(국토부) 타입·거래일이 KB 행으로 손실 없이 합쳐졌다.
  * 압구정 '한양(1차)'·'현대(5차)', 평촌 '향촌(현대5차)', 원천 '광교중흥S-클래스' 등
    표기만 다르던 RT_ 행이 사라지고 1건만 남는다.
  * 같은 (구, 동) 안에 '이름 호환이고 증거가 맞는' RT↔KB 쌍이 남아있지 않다(증거 후보가
    유일한 RT 행 0건 — 후보가 2개 이상이라 단정할 수 없는 4건은 의도적으로 보류).
"""
import json
import os
import sys
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import build_site as bs  # noqa: E402

DIST_DATA = os.path.join(REPO_ROOT, "dist", "data.js")


def _load_rows():
    with open(DIST_DATA, encoding="utf-8") as f:
        s = f.read()
    i = s.index("window.FULL_ROWS=") + len("window.FULL_ROWS=")
    j = s.index(";if(window.onFullRowsLoaded)")
    return json.loads(s[i:j])


def _row_item(r):
    """dist/data.js 29칸 행 → dedupe_rt_into_kb 내부 아이템과 같은 모양의 최소 딕셔너리."""
    return {
        "cid": r[0], "sgg": r[2], "emd": r[3], "nm": r[4], "hh": r[5], "ym": r[27],
        "types": [{"area": t[0], "sale_avg": t[2]} for t in (r[28] or [])],
    }


class DedupNameMatchUnitTest(unittest.TestCase):
    def _compat(self, a, b):
        return bs._apt_dup_names_compatible(bs._apt_dup_name_parts(a), bs._apt_dup_name_parts(b))

    def test_brand_transliteration_matches(self):
        pairs = [
            ("사상중흥S-클래스그랜드센트럴", "사상중흥에스-클래스그랜드센트럴"),
            ("광교중흥S-클래스", "광교중흥에스클래스"),
            ("용산KCC스위첸", "용산케이씨씨스위첸"),
            ("방배IPARK", "방배아이파크"),
            ("대치삼성(래미안)", "대치삼성"),
            ("더샵판교퍼스트파크", "THESHARP판교퍼스트파크"),
            ("수명산에스케이뷰", "수명산SKVIEW"),
            ("명일GS", "명일지에스아파트"),
            ("연산LG", "연산엘지"),
            ("현대썬앤빌테헤란(도)", "현대썬앤빌테헤란"),
            ("영통에스케이뷰", "영통SKVIEW"),
        ]
        for a, b in pairs:
            self.assertTrue(self._compat(a, b), f"{a} ↔ {b}")

    def test_parenthetical_and_number_variants_match(self):
        pairs = [
            ("한양(1차)", "한양1차(영동한양)"),
            ("현대(5차)", "현대5차(71,72동)"),
            ("향촌(현대5차)", "향촌마을현대5차"),
            ("구서동롯데캐슬골드(1단지)", "구서동롯데캐슬골드1단지(1051)"),
            ("LG메트로시티(1차)", "엘지메트로시티1"),
            ("LG메트로시티4-2차", "엘지메트로시티4-2(230~238)"),
            ("송도아메리칸타운IPARK", "송도아메리칸타운아이파크"),
            ("호반써밋서초파크뷰", "호반써밋서초파크뷰(토지임대부아파트)"),
        ]
        for a, b in pairs:
            self.assertTrue(self._compat(a, b), f"{a} ↔ {b}")

    def test_conflicting_parentheticals_never_match(self):
        pairs = [
            ("파크타운(대림)", "파크타운(서안)"),
            ("탑마을(진덕)", "탑마을(쌍용)"),
            ("향촌(현대4차)", "향촌마을현대5차"),
            ("래미안삼성1차(105번지)", "래미안삼성1차(102,103번지)"),
            ("현대(4차)", "현대(5차)"),
            ("래미안서초에스티지", "래미안서초에스티지S"),
            ("청담2차e-편한세상(204동)", "청담2차e-편한세상(205동)"),
        ]
        for a, b in pairs:
            self.assertFalse(self._compat(a, b), f"{a} ↔ {b}")

    def test_evidence_rules(self):
        def item(hh=0, ym="신축·실거래", types=()):
            return {"hh": hh, "ym": ym, "types": [{"area": a, "sale_avg": s} for a, s in types]}

        # 세대수·준공연월 동일(±10%) → True
        self.assertTrue(bs._apt_dup_evidence(item(1497, "2021.01"), item(1497, "2021.01")))
        # 준공연월이 양쪽 실제 값인데 다르면 즉시 False (청담아이파크 1992.10 vs 청구 2014.02)
        self.assertFalse(bs._apt_dup_evidence(
            item(216, "1992.10", [(110.1, 350000)]), item(108, "2014.02", [(110.1, 325000)])))
        # 전용면적 ±0.6㎡ · 매매시세 ±20% 이내 한 타입 → True
        self.assertTrue(bs._apt_dup_evidence(
            item(1572, "2023.12", [(59.9, 51000), (85.0, 64000)]),
            item(0, "신축·실거래", [(59.9, 50250), (85.0, 64000)])))
        # 면적이 겹치지 않거나 시세 차이가 20% 초과면 False
        self.assertFalse(bs._apt_dup_evidence(
            item(325, "2004.10", [(47.4, 63000)]), item(0, "신축·실거래", [(33.7, 33500)])))
        # 세대수·준공이 다르고 시세 차이가 20%를 넘으면 False (신사아이빌 사례: 145,500 vs 113,500)
        self.assertFalse(bs._apt_dup_evidence(
            item(30, "2006.06", [(84.9, 145500)]), item(19, "2006.06", [(84.9, 113500)])))


class DistComplexDedupTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = _load_rows()

    def _hits(self, keyword):
        return [r for r in self.rows if keyword in str(r[4])]

    def test_sasang_jungheung_single_row_with_rt_merged(self):
        hits = self._hits("사상중흥")
        self.assertEqual(len(hits), 1, "사상중흥 검색 결과는 정확히 1건이어야 한다")
        r = hits[0]
        self.assertEqual(r[0], "49064")
        self.assertEqual(r[4], "사상중흥S-클래스그랜드센트럴")
        # KB 행 정보 유지 + 국토부 실거래 타입(99.9㎡)과 거래일이 손실 없이 합쳐졌다
        self.assertEqual(r[5], 1572)
        self.assertEqual(r[27], "2023.12")
        areas = [round(float(t[0]), 1) for t in r[28]]
        self.assertIn(99.9, areas)
        self.assertEqual(len(areas), 5)
        self.assertTrue(any(t[4] for t in r[28]), "타입별 실거래 거래일이 붙어 있어야 한다")
        self.assertEqual(r[23], "2026.12.05")
        self.assertEqual(r[24], 59500)

    def test_top10_spelling_duplicates_removed(self):
        # 압구정 한양(1차)(영동한양), 현대(5차)(71,72동), 평촌 향촌(현대5차)(향촌마을현대5차),
        # 원천 광교중흥S-클래스, 백현 더샵판교퍼스트파크
        self.assertEqual(self._hits("한양1차(영동한양)"), [])
        self.assertEqual(self._hits("현대5차(71,72동)"), [])
        self.assertEqual(self._hits("향촌마을현대5차"), [])
        self.assertEqual(self._hits("광교중흥에스클래스"), [])
        self.assertEqual(self._hits("THESHARP판교퍼스트파크"), [])
        self.assertEqual(self._hits("명일지에스아파트"), [])
        by_cid = {str(r[0]): r for r in self.rows}
        h96 = by_cid["96"]
        self.assertEqual(h96[4], "한양(1차)")
        self.assertEqual(h96[23], "2026.12.09")  # RT_강남구_한양1차 실거래가 합쳐짐
        h108 = by_cid["108"]
        self.assertEqual(h108[4], "현대(5차)")
        self.assertEqual(h108[24], 540000)
        self.assertEqual(self._hits("향촌(현대5차)")[0][0], "4771")
        self.assertEqual(self._hits("향촌(현대4차)")[0][0], "4768")

    def test_total_count_after_dedup(self):
        # 2026-12-31: 35,182 → 34,998 (표기 차이 RT↔KB 184건 병합)
        self.assertEqual(len(self.rows), 34998)

    def test_no_remaining_unique_evidence_rt_kb_duplicate(self):
        """증거가 유일하게 맞는데도 아직 합쳐지지 않은 RT↔KB 쌍이 0건인지(전수 제거 불변식)."""
        items = [_row_item(r) for r in self.rows]
        by_area = {}
        for it in items:
            gu = str(it["sgg"] or "").split()[-1]
            dong = bs._dong_key(it["emd"])
            by_area.setdefault((gu, dong), []).append(it)
        leftover = []
        ambiguous = 0
        for it in items:
            if not bs._is_rt_item(it):
                continue
            gu = str(it["sgg"] or "").split()[-1]
            dong = bs._dong_key(it["emd"])
            parts = bs._apt_dup_name_parts(it["nm"])
            cands = [
                c for c in by_area.get((gu, dong), [])
                if c is not it and not bs._is_rt_item(c)
                and bs._apt_dup_names_compatible(parts, bs._apt_dup_name_parts(c["nm"]))
                and bs._apt_dup_evidence(c, it)
            ]
            if len(cands) == 1:
                leftover.append((it["cid"], it["nm"], cands[0]["cid"], cands[0]["nm"]))
            elif len(cands) > 1:
                ambiguous += 1
        self.assertEqual(leftover, [], "표기만 다른 RT↔KB 중복이 남아 있다")
        # 후보가 둘 이상이라 단정 보류한 4건(목동성원·관악·상진지오벨리·공작아파트)만 허용
        self.assertEqual(ambiguous, 4)


if __name__ == "__main__":
    unittest.main()
