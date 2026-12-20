"""내집컷(naejipcut) 앱 아이콘 고해상도 원본(scripts/assets/pwa-icon-master.png) 렌더러.

디자인 2026-12-21:
  - 딥 네이비(#070B14) 바탕에 시안→퍼플 네온 그라데이션의 미니멀 하우스 라인
    (직노20퍼센트 브랜드 리본 톤 계승)
  - 하우스 안쪽 샴페인 골드 체크 라인 + 하단 골드 컷 라인 브래킷
    ("내 현금·월급 컷에 딱 들어오는 집" = 예산 컷 라인 위에 놓인 집 + 체크)
  - 텍스트·과한 장식 없이 192px·48px에서도 또렷하게 읽히는 굵은 선 중심

numpy + Pillow(가우시안 글로우)만으로 1024x1024 마스터를 만든다.
이후 scripts/generate_pwa_icons.py 가 pwa/ 의 4종 아이콘으로 리사이즈한다.

실행: python3 scripts/render_naejipcut_icon.py
"""
import os

import numpy as np
from PIL import Image, ImageFilter

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_PATH = os.path.join(REPO_ROOT, "scripts", "assets", "pwa-icon-master.png")

S = 1024
YY, XX = np.mgrid[0:S, 0:S].astype(np.float64)


def _hex_rgb(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], dtype=np.float64)


def _seg_dist(ax, ay, bx, by):
    vx, vy = bx - ax, by - ay
    wx, wy = XX - ax, YY - ay
    l2 = vx * vx + vy * vy
    t = np.clip((wx * vx + wy * vy) / l2, 0.0, 1.0) if l2 > 0 else 0.0
    return np.hypot(XX - (ax + t * vx), YY - (ay + t * vy))


def _polyline_dist(pts):
    d = np.full((S, S), 1e9)
    for (ax, ay), (bx, by) in zip(pts[:-1], pts[1:]):
        d = np.minimum(d, _seg_dist(ax, ay, bx, by))
    return d


def _stroke_alpha(pts, width):
    d = _polyline_dist(pts)
    # 거리장 기반 안티에일리어싱 (1px 폭 소프트 엣지)
    return np.clip(width / 2.0 - d + 0.5, 0.0, 1.0)


def _blur(mask, radius):
    im = Image.fromarray(np.clip(mask * 255.0, 0, 255).astype(np.uint8), "L")
    im = im.filter(ImageFilter.GaussianBlur(radius))
    return np.asarray(im, dtype=np.float64) / 255.0


def _blend(base, color, alpha):
    col = np.asarray(color, dtype=np.float64)
    if col.ndim == 1:
        col = col[None, None, :]
    return base * (1.0 - alpha[..., None]) + col * alpha[..., None]


def _gradient(colors, stops, t):
    t = np.clip(t, 0.0, 1.0)
    cols = [_hex_rgb(c) for c in colors]
    out = np.zeros((S, S, 3))
    for i in range(len(cols) - 1):
        a, b = stops[i], stops[i + 1]
        m = (t >= a) & (t <= b)
        f = np.clip((t - a) / max(1e-9, b - a), 0.0, 1.0)
        f = f * f * (3.0 - 2.0 * f)
        for c in range(3):
            out[..., c] = np.where(m, cols[i][c] * (1.0 - f) + cols[i + 1][c] * f, out[..., c])
    out[t < stops[0]] = cols[0]
    out[t > stops[-1]] = cols[-1]
    return out


def render():
    # 1) 딥 네이비 배경 + 은은한 시안·퍼플 글로우 + 비네트
    bg = np.zeros((S, S, 3))
    bg[..., 0], bg[..., 1], bg[..., 2] = 7, 11, 20
    for cx, cy, rad, col, strength in (
        (210, 170, 640, (56, 189, 248), 0.16),
        (840, 860, 700, (147, 51, 234), 0.18),
        (512, 560, 460, (99, 102, 241), 0.08),
    ):
        a = np.clip(1.0 - np.hypot(XX - cx, YY - cy) / rad, 0.0, 1.0) ** 2 * strength
        bg = _blend(bg, col, a)
    vignette = np.clip((np.hypot((XX - 512) / 720.0, (YY - 512) / 720.0) - 0.55) / 0.75, 0.0, 1.0) * 0.35
    bg = bg * (1.0 - vignette[..., None])

    # 2) 하우스 라인 (시안 → 블루 → 퍼플 → 마젠타)
    house = [(286, 676), (286, 486), (512, 292), (738, 486), (738, 676)]
    house_a = _stroke_alpha(house, 70)
    t_house = np.clip(((XX * 0.55 + YY * 0.45) / S - 0.16) / 0.64, 0.0, 1.0)
    house_grad = _gradient(
        ["#38BDF8", "#60A5FA", "#818CF8", "#A855F7", "#E879F9"],
        [0.0, 0.28, 0.52, 0.78, 1.0],
        t_house,
    )
    # 네온 글로우
    glow_a = np.clip(_blur(house_a, 42) * 0.55, 0.0, 0.6)
    bg = _blend(bg, np.array([124, 108, 255], dtype=np.float64), glow_a)
    bg = _blend(bg, house_grad, house_a)

    # 유리관 하이라이트 (안쪽 좌상단 얇은 광택선)
    hi_a = _stroke_alpha([(x - 6, y - 8) for x, y in house], 20) * 0.55
    bg = _blend(bg, np.array([255, 255, 255], dtype=np.float64), hi_a * 0.5)

    def gold(canvas, pts, width, glow=0.45):
        a = _stroke_alpha(pts, width)
        t = np.clip(((XX + YY * 0.25) / S - 0.15) / 0.7, 0.0, 1.0)
        g = _gradient(
            ["#FFF3C8", "#F6DFA0", "#E8C56A", "#C9963A"],
            [0.0, 0.35, 0.72, 1.0],
            t,
        )
        canvas = _blend(canvas, np.array([246, 223, 160], dtype=np.float64),
                        np.clip(_blur(a, 24) * glow, 0.0, 0.55))
        canvas = _blend(canvas, g, a)
        h = _stroke_alpha([(x - 2, y - 3) for x, y in pts], max(4, int(width * 0.28))) * 0.45
        canvas = _blend(canvas, np.array([255, 255, 255], dtype=np.float64), h)
        return canvas

    # 3) 샴페인 골드 체크 라인 (하우스 안)
    out = gold(bg.copy(), [(432, 506), (494, 568), (606, 438)], 60, glow=0.45)

    # 4) 골드 컷 라인 브래킷 (예산 컷 라인 위에 딱 놓인 집)
    out = gold(out, [(212, 744), (812, 744)], 22, glow=0.35)
    out = gold(out, [(212, 744), (212, 700)], 22, glow=0.25)
    out = gold(out, [(812, 744), (812, 700)], 22, glow=0.25)

    img = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGB")
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    img.save(OUT_PATH, optimize=True)
    print("내집컷 아이콘 원본 생성 완료:", OUT_PATH)


if __name__ == "__main__":
    render()
