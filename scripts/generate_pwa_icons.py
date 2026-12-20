"""내집컷(naejipcut, 구 apt-radar) PWA 앱 아이콘 생성 스크립트.

디자인(v3, 2026-12-21): 직노20퍼센트 브랜드(딥 네이비 #070B14 + 시안→퍼플 네온 리본)를
내집컷 하우스·골드 체크·컷 라인 심볼로 잇는 고해상도 원본(scripts/assets/pwa-icon-master.png,
scripts/render_naejipcut_icon.py 로 생성)을 Pillow LANCZOS 로 리사이즈해 pwa/ 에 4종 아이콘을 만든다.
결과물은 build_site.py 가 dist/ 로 복사한다(빌드 런타임에는 Pillow 불필요).

- icon-512.png / icon-192.png : 모서리 둥근(약 22.5%) 'any' 아이콘
- icon-512-maskable.png      : 딥 네이비 풀블리드 + 심볼 축소(안드로이드 안전 영역 80% 원 안)
- apple-touch-icon.png       : 풀블리드 180px(iOS 가 모서리를 둥글게 자름)

실행: python3 scripts/generate_pwa_icons.py
"""
import os

from PIL import Image, ImageDraw

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MASTER = os.path.join(REPO_ROOT, "scripts", "assets", "pwa-icon-master.png")
OUT_DIR = os.path.join(REPO_ROOT, "pwa")
BG = (7, 11, 20, 255)     # #070B14 (theme-color)
ROUND_RATIO = 0.225
STANDARD_SCALE = 0.94     # 'any' 아이콘: 둥근 모서리 안쪽 여유
MASKABLE_SCALE = 0.86     # maskable: 심볼이 중앙 80% 안전 원 안에 들어오도록
APPLE_SCALE = 0.96        # iOS 홈 화면 아이콘


def _scaled(im, scale):
    """정사각 캔버스 중앙 기준으로 축소하고 남는 여백은 #070B14 로 채운다."""
    if scale == 1.0:
        return im.copy()
    side = int(round(im.width * scale)) // 2 * 2
    small = im.resize((side, side), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", im.size, BG)
    off = (im.width - side) // 2
    canvas.paste(small, (off, off))
    return canvas


def _rounded(im, ratio=ROUND_RATIO):
    """모서리 둥근 'any' 아이콘(바깥은 투명)."""
    ss = 4  # 슈퍼샘플링으로 둥근 모서리 계단 현상 제거
    w = im.width * ss
    mask = Image.new("L", (w, w), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, w - 1), radius=int(w * ratio), fill=255)
    mask = mask.resize(im.size, Image.Resampling.LANCZOS)
    out = Image.new("RGBA", im.size, (0, 0, 0, 0))
    out.paste(im, (0, 0), mask)
    return out


def save(im, name, size):
    im.resize((size, size), Image.Resampling.LANCZOS).save(os.path.join(OUT_DIR, name), optimize=True)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    master = Image.open(MASTER).convert("RGBA")
    if master.width != master.height:
        raise SystemExit("마스터 아이콘은 1:1 정사각형이어야 합니다: " + MASTER)

    # 'any' 아이콘: 모서리 둥글게, 풀사이즈 심볼
    standard = _rounded(_scaled(master, STANDARD_SCALE))
    save(standard, "icon-512.png", 512)
    save(standard, "icon-192.png", 192)
    # maskable: 꽉 찬 #070B14 배경 + 안전 영역(중앙 80% 원) 안으로 심볼 축소
    save(_scaled(master, MASKABLE_SCALE), "icon-512-maskable.png", 512)
    # iOS 홈 화면 아이콘: 정사각 풀블리드(iOS 가 모서리를 알아서 둥글게 자름)
    save(_scaled(master, APPLE_SCALE), "apple-touch-icon.png", 180)
    print("PWA 아이콘 생성 완료:", OUT_DIR)


if __name__ == "__main__":
    main()
