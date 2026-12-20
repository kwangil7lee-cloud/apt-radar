"""내집컷(naejipcut) 리브랜딩·앱 아이콘 검증 테스트.

실행: python3 -m unittest discover -s tests -v  (저장소 루트에서)

- 기존 서비스명(아파트 레이더/아파트레이더/APT RADAR)이 사용자 노출 산출물에 남아 있지 않은지
- 내집컷 이름이 타이틀·헤더 로고·매니페스트·상세 페이지·공유 문구·설치 가이드에 반영됐는지
- 새 PWA 아이콘 4종 + 1024 마스터가 존재하고, 딥 네이비·시안/퍼플·샴페인 골드 팔레트를 담았는지
- OG 공유 커버(1200x630)와 내부 계약(도메인·API 경로·KV 이름·테마 색)은 그대로인지
"""
import json
import os
import re
import struct
import sys
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import build_site as bs  # noqa: E402

try:
    from PIL import Image  # type: ignore
except Exception:  # pragma: no cover
    Image = None

DIST = os.path.join(REPO_ROOT, "dist")
OLD_BRAND_STRINGS = ["아파트 레이더", "아파트레이더", "APT RADAR"]
ICON_SIZES = {
    "icon-192.png": 192,
    "icon-512.png": 512,
    "icon-512-maskable.png": 512,
    "apple-touch-icon.png": 180,
}


def png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
        raise AssertionError("PNG 시그니처가 아닙니다: " + path)
    return struct.unpack(">II", head[16:24])


class RebrandCopyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(DIST, "index.html"), encoding="utf-8") as f:
            cls.index = f.read()
        with open(os.path.join(DIST, "app.js"), encoding="utf-8") as f:
            cls.app = f.read()
        with open(os.path.join(DIST, bs.PWA_MANIFEST_FILE), encoding="utf-8") as f:
            cls.manifest = json.load(f)
        with open(os.path.join(DIST, "apt", "32148.html"), encoding="utf-8") as f:
            cls.detail = f.read()
        with open(os.path.join(REPO_ROOT, "build_site.py"), encoding="utf-8-sig") as f:
            cls.source = f.read()

    def test_old_brand_removed_from_user_facing_output(self):
        for name, text in (("index.html", self.index), ("app.js", self.app),
                           ("detail", self.detail), ("build_site.py", self.source)):
            for old in OLD_BRAND_STRINGS:
                self.assertNotIn(old, text, f"{name} 에 옛 서비스명이 남아 있음: {old}")
        manifest_txt = json.dumps(self.manifest, ensure_ascii=False)
        for old in OLD_BRAND_STRINGS:
            self.assertNotIn(old, manifest_txt)

    def test_new_brand_in_index_meta_header_hero(self):
        self.assertIn("<title>내집컷 | 내 예산·월급 컷에 딱 들어오는 집", self.index)
        self.assertIn('property="og:site_name" content="직노20퍼센트 내집컷"', self.index)
        self.assertIn('property="og:image:alt" content="내집컷 · 실부담금 역산 · 직노20퍼센트 리서치"', self.index)
        # 상단 헤더 로고: 새 아이콘 + 내집컷
        self.assertRegex(
            self.index,
            r'<span class="logo"><img class="logo-mark" src="/icon-192\.png" width="23" height="23" alt="">내집컷</span>',
        )
        # 히어로 브랜드 아이브로우 + 태그라인
        self.assertIn("NAEJIPCUT · 직노20퍼센트 RESEARCH", self.index)
        self.assertIn("내 현금·월급 컷에 딱 드는 집", self.index)

    def test_manifest_rebranded_with_contracts_kept(self):
        m = self.manifest
        self.assertEqual(m["name"], "내집컷 | 내 예산·월급 컷에 딱 들어오는 집")
        self.assertEqual(m["short_name"], "내집컷")
        # 계약 유지: 딥 네이비 테마·시작 경로·표시 방식
        self.assertEqual(m["theme_color"], "#070B14")
        self.assertEqual(m["background_color"], "#0B101E")
        self.assertEqual(m["start_url"], "/")
        self.assertEqual(m["scope"], "/")
        self.assertEqual(m["display"], "standalone")

    def test_detail_page_rebranded(self):
        self.assertRegex(self.detail, r"<title>[^<]*\| 내집컷</title>")
        self.assertIn('<meta property="og:site_name" content="직노20퍼센트 내집컷">', self.detail)
        self.assertIn('<a href="/">← 내집컷</a>', self.detail)
        self.assertIn('<meta name="apple-mobile-web-app-title" content="내집컷">', self.detail)

    def test_install_guide_modal_rebranded(self):
        for text in (self.index, self.source):
            self.assertIn('alt="내집컷 앱 아이콘"', text)
            self.assertIn('<strong class="pwa-guide-name">내집컷</strong>', text)
            self.assertIn("내 예산·월급 컷에 딱 들어오는 집 · 홈 화면 앱", text)
        # 안내 단계 문구는 APP_JS_CODE 에 있다
        self.assertIn("바탕화면·시작 메뉴에 내집컷 아이콘이 생겨요.", self.source)

    def test_share_copy_and_card_rebranded(self):
        self.assertIn('var title = shareTitle || "내집컷";', self.app)
        self.assertIn('shareOrCopyLink(buildConditionLink(), "내집컷 · " + buildFilterSummary())', self.app)
        self.assertIn('"내집컷 · " + summary', self.app)
        self.assertIn('ctx.fillText("내집컷 · 내 예산·월급 컷에 딱 들어오는 집", 162, 116);', self.app)
        self.assertIn('var fileName = "직노20퍼센트_내집컷_"', self.app)
        self.assertNotIn("내 조건 레이더", self.app)
        self.assertIn("내 조건 알림", self.app)

    def test_internal_contracts_untouched(self):
        # 도메인·API 경로·KV 이름·테마 색은 그대로 (봇·이벤트 집계 연동 유지)
        self.assertEqual(bs.SITE_BASE_URL, "https://apt-radar-5gh.pages.dev")
        self.assertEqual(bs.PWA_THEME_COLOR, "#070B14")
        self.assertEqual(bs.TELEGRAM_URL, "https://t.me/jikno20_radar")
        self.assertIn('"/api/event"', self.source)
        self.assertIn('"/api/feedback"', self.source)
        self.assertIn('var APT_RADAR_STATIC_CACHE = "apt-radar-static-v2";', self.source)
        self.assertIn("var APT_RADAR_PRECACHE_PATHS", self.source)
        for rel in ("functions/api/event.js", "functions/api/feedback.js"):
            with open(os.path.join(REPO_ROOT, rel), encoding="utf-8") as f:
                self.assertIn("RADAR_EVENTS", f.read())


class RebrandIconTest(unittest.TestCase):
    def test_master_exists_and_is_square_1024(self):
        master = os.path.join(REPO_ROOT, "scripts", "assets", "pwa-icon-master.png")
        self.assertTrue(os.path.exists(master), master + " 누락")
        self.assertEqual(png_size(master), (1024, 1024))
        self.assertTrue(os.path.exists(os.path.join(REPO_ROOT, "scripts", "render_naejipcut_icon.py")))
        self.assertTrue(os.path.exists(os.path.join(REPO_ROOT, "pwa", "icon-512-maskable.png")))

    def test_pwa_icons_in_repo_and_dist(self):
        for name, size in ICON_SIZES.items():
            for base in (os.path.join(REPO_ROOT, "pwa"), DIST):
                path = os.path.join(base, name)
                self.assertTrue(os.path.exists(path), path + " 누락")
                self.assertEqual(png_size(path), (size, size), path)

    @unittest.skipIf(Image is None, "Pillow 없음")
    def test_master_uses_deep_navy_neon_and_champagne_gold_palette(self):
        master = os.path.join(REPO_ROOT, "scripts", "assets", "pwa-icon-master.png")
        im = Image.open(master).convert("RGB")
        px = list(im.getdata())

        def near(c, target, tol):
            return all(abs(c[i] - target[i]) <= tol for i in range(3))

        # 바탕: 딥 네이비 (#070B14) 계열이 대부분
        dark = sum(1 for c in px if c[0] < 40 and c[1] < 48 and c[2] < 70)
        self.assertGreater(dark / len(px), 0.55)
        # 네온 하우스: 시안·퍼플 계열의 밝은 픽셀
        neon = sum(1 for c in px if c[2] > 190 and (c[0] < 170 or c[1] < 170) and c[2] > c[0] + 40)
        self.assertGreater(neon, 12000)
        # 샴페인 골드 체크·컷 라인
        gold = sum(1 for c in px if c[0] > 210 and c[1] > 165 and c[2] < 170 and c[0] > c[2] + 60)
        self.assertGreater(gold, 8000)
        # 모서리(둥근 아이콘 바깥 여백)는 딥 네이비
        self.assertTrue(near(im.getpixel((8, 8)), (7, 11, 20), 18) or near(im.getpixel((8, 8)), (9, 16, 30), 22))

    @unittest.skipIf(Image is None, "Pillow 없음")
    def test_dist_rounded_icon_has_transparent_corners(self):
        im = Image.open(os.path.join(DIST, "icon-512.png")).convert("RGBA")
        self.assertEqual(im.getpixel((0, 0))[3], 0)
        self.assertEqual(im.getpixel((256, 256))[3], 255)
        # maskable 은 풀블리드(모서리 불투명)
        mk = Image.open(os.path.join(DIST, "icon-512-maskable.png")).convert("RGBA")
        self.assertEqual(mk.getpixel((0, 0))[3], 255)


class OgCoverTest(unittest.TestCase):
    def test_og_cover_size_and_rebranded(self):
        path = os.path.join(DIST, "og-cover.png")
        self.assertTrue(os.path.exists(path), path + " 누락")
        self.assertEqual(png_size(path), (bs.OG_IMAGE_W, bs.OG_IMAGE_H))
        self.assertEqual((bs.OG_IMAGE_W, bs.OG_IMAGE_H), (1200, 630))
        with open(os.path.join(REPO_ROOT, "build_site.py"), encoding="utf-8-sig") as f:
            src = f.read()
        self.assertIn('draw_text(tx, 212, "NAEJI", 11', src)
        self.assertIn('draw_text(tx + 5 * 66, 212, "CUT", 11', src)
        self.assertIn("NAEJIPCUT · APT-RADAR-5GH.PAGES.DEV", src)
        self.assertNotIn('"APT", 11', src)
        self.assertNotIn('"RADAR", 11', src)


if __name__ == "__main__":
    unittest.main()
