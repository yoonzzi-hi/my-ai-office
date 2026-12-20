#!/usr/bin/env python3
"""MY AI OFFICE v9.0 — 책상용 키보드 파츠 keyboard-sw.png 생성 (2026-12-20 3사 취합안).

8개 책상(AI 6 + 대표실 2)이 공용으로 쓰는 아이소메트릭 키보드 파츠.
  - 32×20px RGBA (상판 투영 약 26×13px), anchorPx [16,9] (상판 중심)
  - 2:1 축: 장축은 +x 방향(화면 오른쪽 아래 ↘, 기울기 +0.5), 단축은 +y 방향
  - 4배 슈퍼샘플링 후 축소, 본체 #EDE6DA / 측면 #C8BEB0 / 키캡 #F4EDE0 / 홈 #B9AB94
  - 접촉 그림자 rgba(107,74,43,0.25) (+1,+2)px

Usage: python3 tools/make_keyboard_sw.py
"""
import os

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets/v9/furniture/keyboard-sw.png")

W, H = 32, 20
CX, CY = 16.0, 9.0
SS = 4                       # 슈퍼샘플 배율
HL = 12.0                    # 장축 반길이(px)
HD = 5.0                     # 단축 반깊이(px)
THICK = 2.2                  # 앞면 두께(px, 아래로)


def main():
    S = SS
    im = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    def P(u, v, z=0.0):
        """상판 로컬 (u: 장축 -1..1, v: 단축 -1..1) → 픽셀 (슈퍼샘플)"""
        ux, uy = 0.8944, 0.4472      # +x 축 화면 방향 (↘)
        vx, vy = -0.8944, 0.4472     # +y 축 화면 방향 (↙)
        x = CX + (u * HL) * ux + (v * HD) * vx
        y = CY + (u * HL) * uy + (v * HD) * vy + z
        return (x * S, y * S)

    def poly(pts, fill):
        d.polygon([(x, y) for x, y in pts], fill=fill)

    # 접촉 그림자 (+1,+2)
    sh = [P(-1.02, -1.05, THICK + 2.0), P(1.02, -1.05, THICK + 2.0),
          P(1.02, 1.05, THICK + 2.0), P(-1.02, 1.05, THICK + 2.0)]
    sh = [(x + 1 * S, y + 1.2 * S) for x, y in sh]
    poly(sh, (107, 74, 43, 64))

    # 측면(두께) — 앞쪽(+y) 두 면과 오른쪽(+x) 끝 면
    top = [P(-1, -1), P(1, -1), P(1, 1), P(-1, 1)]
    side_front = [P(-1, 1), P(1, 1), P(1, 1, THICK), P(-1, 1, THICK)]
    side_right = [P(1, -1), P(1, 1), P(1, 1, THICK), P(1, -1, THICK)]
    dk = (200, 190, 176, 255)
    poly(side_front, dk)
    poly(side_right, (180, 170, 156, 255))
    # 상판
    poly(top, (237, 230, 218, 255))
    # 상판 외곽선(얇게)
    d.line([tuple(top[i]) + tuple(top[(i + 1) % 4]) for i in range(4)] and [top[i] for i in range(4)] + [top[0]],
           fill=(142, 125, 104, 255), width=max(1, S // 2))

    # 키캡 4줄 — 상판 안쪽에 얇은 홈
    def inset(u0, u1, v0, v1):
        return [P(u0, v0), P(u1, v0), P(u1, v1), P(u0, v1)]

    rows = [(-0.86, -0.50), (-0.42, -0.06), (0.02, 0.38), (0.46, 0.84)]
    cols = 10
    for ri, (v0, v1) in enumerate(rows):
        for ci in range(cols):
            u0 = -0.88 + ci * (1.76 / cols) + 0.035
            u1 = -0.88 + (ci + 1) * (1.76 / cols) - 0.035
            if ri == 3 and 3 <= ci <= 6:
                continue
            if ri == 3 and ci in (4, 5):
                continue
            # 키 사이 홈(짙은 테두리) → 키캡 밝은 면
            poly(inset(u0 - 0.02, u1 + 0.02, v0 - 0.035, v1 + 0.035), (185, 171, 148, 255))
            poly(inset(u0, u1, v0, v1), (244, 237, 224, 255))
        if ri == 3:
            # 스페이스바 (가운데 넓게)
            u0, u1 = -0.44, 0.44
            poly(inset(u0 - 0.02, u1 + 0.02, v0 - 0.035, v1 + 0.035), (185, 171, 148, 255))
            poly(inset(u0, u1, v0, v1), (244, 237, 224, 255))

    out = im.resize((W, H), Image.LANCZOS)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    out.save(OUT, optimize=True)
    print("wrote", OUT, out.size)


if __name__ == "__main__":
    main()
