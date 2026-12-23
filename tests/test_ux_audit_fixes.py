"""2026-12-23 반짝이 UX 점검 실측 검증에서 확인한 실결함 수정 회귀 테스트.

- 상세 시트 평형 칩: 대표 전용면적과 가장 가까운(정확히 같은) 타입이 활성화된다 (84.7㎡ 칩 vs 84.6㎡ 칩 불일치)
- 상세 시트 실부담금: 바깥쪽 중복 줄(취득세 추정·중개수수료 추정·필요 총 실부담 현금)을 제거하고 '진짜 필요 현금' 박스만 남긴다
- 보유 현금 직접 입력: 숫자칸·슬라이더 범위 0~300000 통일 + 음수/초과 입력 보정·경고
- 단지 검색 기본 목록: '인기 대단지 TOP 30'은 1,000세대 이상을 세대수순으로 (56세대 등 소형 단지 제외)

실행: python3 -m unittest discover -s tests -v  (저장소 루트에서)
"""
import os
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(REPO_ROOT, "dist")


class UxAuditFixTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(REPO_ROOT, "build_site.py"), encoding="utf-8-sig") as f:
            cls.source = f.read()
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            cls.app = f.read()
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.index = f.read()

    def test_sheet_type_chip_picks_nearest_area(self):
        for text in (self.source, self.app):
            self.assertIn("var bestAreaDiff = Infinity;", text)
            self.assertIn("if (areaDiff < 0.2 && areaDiff < bestAreaDiff) { bestAreaDiff = areaDiff; curIdx = ti; }", text)

    def test_sheet_burden_block_not_duplicated(self):
        for text in (self.source, self.app):
            self.assertNotIn('id="shTax"', text)
            self.assertNotIn('id="shTotal"', text)
            self.assertNotIn("shTaxLbl", text)
        self.assertIn('id="shRealCash"', self.index)
        self.assertIn('id="shRealTax"', self.index)
        self.assertIn('id="shRealFee"', self.index)

    def test_cash_input_range_unified_and_clamped(self):
        for text in (self.source, self.index):
            self.assertIn('id="cashNum" value="30000" min="0" max="300000" step="1000"', text)
            self.assertIn('id="cashRange" min="0" max="300000" step="1000"', text)
        self.assertIn("var CASH_INPUT_MIN = 0;", self.app)
        self.assertIn("var CASH_INPUT_MAX = 300000;", self.app)
        self.assertIn("function clampCashValue(v)", self.app)
        self.assertNotIn("Math.min(150000, Math.max(5000, curCash))", self.app)
        self.assertIn("보유 현금은 음수로 입력할 수 없어요", self.app)
        self.assertIn("보유 현금은 최대 30억 원까지 입력할 수 있어요", self.app)

    def test_search_default_is_large_complexes_top30(self):
        self.assertIn("list = ROWS.filter(function(d) { return Number(d[5]) >= 1000; })", self.app)
        self.assertIn("isPopularDefault = true;", self.app)
        self.assertIn("인기 대단지 TOP 30 (1,000세대+)", self.app)
        self.assertNotIn("list = ROWS.slice(0, 30);", self.app)


if __name__ == "__main__":
    unittest.main()
