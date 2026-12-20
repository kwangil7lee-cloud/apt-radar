"""apt-radar PWA 앱 아이콘 생성 스크립트.

디자인: 딥 네이비 배경 위 골드 아파트 하우스 + 시안 레이더 링/스윕(브랜드 컬러 #070B14·#38BDF8·#FBBF24).
결과물은 pwa/ 에 저장되며 build_site.py 가 dist/ 로 복사한다(빌드 런타임에는 Pillow 불필요).

실행: python3 scripts/generate_pwa_icons.py
"""
import math
import os

from PIL import Image, ImageDraw

S = 2048  # 1024 디자인 × 2배 슈퍼샘플링
K = S / 1024.0

NAVY0 = (7, 11, 20, 255)      # #070B14 (theme-color)
NAVY1 = (11, 16, 30, 255)     # #0B101E (background_color)
CYAN = (56, 189, 248, 255)    # #38BDF8
GOLD = (251, 191, 36, 255)    # #FBBF24

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(REPO_ROOT, "pwa")


def px(v):
    return int(round(v * K))


def base_canvas():
    im = Image.new("RGBA", (S, S), NAVY0)
    glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    cx, cy = px(512), px(440)
    for r in range(px(760), 0, -8):
        t = 1 - r / px(760)
        gd.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(30, 58, 110, int(26 * t * t)))
    return Image.alpha_composite(im, glow)


def draw_house(d, cx, cy, w, h, fill, door_fill):
    x0, x1 = cx - w / 2, cx + w / 2
    top = cy - h / 2
    eave = top + h * 0.42
    body_bot = cy + h / 2
    body_l = x0 + w * 0.14
    body_r = x1 - w * 0.14
    d.polygon([(cx, top), (x1, eave + h * 0.02), (x0, eave + h * 0.02)], fill=fill)
    d.rounded_rectangle((body_l, eave - h * 0.02, body_r, body_bot), radius=int(w * 0.06), fill=fill)
    dw, dh = w * 0.22, h * 0.36
    d.rounded_rectangle((cx - dw / 2, body_bot - dh, cx + dw / 2, body_bot + h * 0.03), radius=int(dw * 0.38), fill=door_fill)


def arc_poly(cx, cy, r_out, r_in, a0, a1, steps=96):
    pts = []
    for i in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        pts.append((cx + r_out * math.cos(a), cy + r_out * math.sin(a)))
    for i in range(steps, -1, -1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        pts.append((cx + r_in * math.cos(a), cy + r_in * math.sin(a)))
    return pts


def symbol_layer():
    """투명 배경 위에 레이더 링 + 하우스 심볼 레이어를 그린다."""
    layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer, "RGBA")
    cx, cy = px(512), px(512)
    # 레이더 링 2겹
    for r, width, alpha in [(318, 24, 145), (250, 12, 90)]:
        rr, ww = px(r), px(width)
        d.ellipse((cx - rr - ww / 2, cy - rr - ww / 2, cx + rr + ww / 2, cy + rr + ww / 2),
                  outline=(56, 189, 248, alpha), width=ww)
    # 레이더 스윕(우상단 밝은 시안 호) + 골드 도트
    d.polygon(arc_poly(cx, cy, px(331), px(301), -80, -20), fill=CYAN)
    ang = math.radians(-20)
    dot_x = cx + px(318) * math.cos(ang)
    dot_y = cy + px(318) * math.sin(ang)
    d.ellipse((dot_x - px(26), dot_y - px(26), dot_x + px(26), dot_y + px(26)), fill=GOLD)
    # 골드 하우스
    draw_house(d, cx, cy + px(8), px(300), px(270), GOLD, (11, 16, 30, 255))
    return layer


def rounded_mask(radius_ratio=0.225):
    m = Image.new("L", (S, S), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, S - 1, S - 1), radius=px(1024 * radius_ratio), fill=255)
    return m


def compose(symbol_scale=1.0, rounded=True):
    """배경 + (스케일 조정한) 심볼을 합성한다. 스케일은 중앙 기준."""
    bg = base_canvas()
    sym = symbol_layer()
    if symbol_scale != 1.0:
        side = int(round(S * symbol_scale / 2) * 2)
        sym = sym.resize((side, side), Image.LANCZOS)
        canvas = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        off = (S - side) // 2
        canvas.paste(sym, (off, off), sym)
        sym = canvas
    im = Image.alpha_composite(bg, sym)
    if rounded:
        out = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        out.paste(im, (0, 0), rounded_mask())
        im = out
    return im


def save(im, name, size):
    im.resize((size, size), Image.LANCZOS).save(os.path.join(OUT_DIR, name), optimize=True)


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    standard = compose(symbol_scale=1.0, rounded=True)
    save(standard, "icon-512.png", 512)
    save(standard, "icon-192.png", 192)
    # maskable: 꽉 찬 정사각 배경 + 안전 영역(중앙 80% 원) 안에 들어오도록 심볼 축소
    save(compose(symbol_scale=0.95, rounded=False), "icon-512-maskable.png", 512)
    # iOS 홈 화면 아이콘: 정사각 풀블리드(iOS가 모서리를 알아서 둥글게 자름)
    save(compose(symbol_scale=0.94, rounded=False), "apple-touch-icon.png", 180)
    print("PWA 아이콘 생성 완료:", OUT_DIR)


if __name__ == "__main__":
    main()
