"""Mặt dựng: bố trí vách kính treo (đố dọc, đố ngang, tấm kính, băng kính mờ che đầu sàn) và lam nhôm dọc.

Hàm ở đây chỉ tính toán trên một đoạn mặt nhà, theo toạ độ cục bộ của đoạn: x chạy dọc đoạn từ đầu đoạn, y hướng vào
trong nhà (mặt ngoài là y âm), z tính từ mặt sàn của tầng. Assembly biến chúng thành cấu kiện.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

CW_OUT = 0.17  # mặt ngoài đố cách mép khối (mép sàn) ra ngoài
CW_IN = 0.01  # mặt trong đố cách mép khối
GLASS = (0.076, 0.10)  # mặt kính: từ 7,6 tới 10 cm ngoài mép khối (kính hộp 24 mm)
MULLION = 0.06  # bề rộng đố dọc
TRANSOM = 0.06  # bề cao đố ngang
SPANDREL = 0.6  # băng kính mờ ở đỉnh mỗi tầng, che đầu sàn và dầm biên
MID_TRANSOM_MIN_H = 4.2  # tầng cao hơn mức này (sảnh) thì thêm một đố ngang giữa
MID_TRANSOM_Z = 3.0
DOOR_SETBACK = 0.13  # khung cửa đi lắp trong vách: mặt ngoài khung cách mép khối
MIN_PIECE = 0.05
FIN_T = 0.05  # bề dày lam nhôm dọc


@dataclass(frozen=True)
class Piece:
    kind: str  # "doc" (đố dọc) | "ngang" (đố ngang) | "kinh" (tấm kính nhìn) | "bang" (băng kính mờ)
    x0: float
    x1: float
    z0: float
    z1: float


def bay_edges(length: float, pane: float) -> list[float]:
    """Vị trí các đố dọc: chia đều đoạn sao cho ô rộng không quá `pane`, kể cả hai đầu."""
    n = max(1, math.ceil(length / pane - 1e-9))
    return [round(length * i / n, 6) for i in range(n + 1)]


def curtain_layout(length: float, height: float, pane: float,
                   doors: list[tuple[float, float, float]] = ()) -> list[Piece]:
    """Các mảnh của vách kính trên một đoạn dài `length`, tầng cao `height` (sàn tới sàn).

    doors: (x0, x1, đỉnh cửa) của các cửa đi lắp vào vách; dưới đỉnh cửa, đố và kính nhường chỗ cho cửa, trên đỉnh cửa
    có đố ngang đỡ phần kính phía trên.
    """
    xs = bay_edges(length, pane)
    n = len(xs) - 1
    z_sp = round(height - SPANDREL, 6)
    rails = [0.0]
    if height > MID_TRANSOM_MIN_H and z_sp - TRANSOM - (MID_TRANSOM_Z + TRANSOM) > 0.5:
        rails.append(MID_TRANSOM_Z)
    rails.append(round(z_sp - TRANSOM, 6))
    out: list[Piece] = []

    def door_at(x: float) -> tuple[float, float, float] | None:
        return next((d for d in doors if d[0] - MULLION / 2 < x < d[1] + MULLION / 2), None)

    for i, x in enumerate(xs):  # đố dọc chạy suốt tầng, trừ đoạn dưới đỉnh cửa
        a = 0.0 if i == 0 else (length - MULLION if i == n else x - MULLION / 2)
        d = door_at(x)
        z0 = d[2] if d else 0.0
        if height - z0 > MIN_PIECE:
            out.append(Piece("doc", round(a, 6), round(a + MULLION, 6), round(z0, 6), round(height, 6)))
    for z in rails:  # đố ngang, nhường chỗ cho cửa
        spans = [(0.0, length)]
        for d0, d1, top in doors:
            if z < top - 1e-6:
                spans = _cut(spans, d0, d1)
        out += [Piece("ngang", a, b, z, round(z + TRANSOM, 6)) for a, b in spans if b - a > MIN_PIECE]
    for d0, d1, top in doors:  # đố ngang trên đầu cửa (khi không trùng đố ngang sẵn có)
        if top < z_sp - TRANSOM - 1e-6 and not any(abs(z - top) < 0.1 for z in rails):
            out.append(Piece("ngang", d0, d1, top, round(top + TRANSOM, 6)))
    bands = [(round(lo + TRANSOM, 6), hi) for lo, hi in zip(rails, [*rails[1:]], strict=False)]
    for i in range(n):
        left = xs[i] + (MULLION if i == 0 else MULLION / 2)
        right = xs[i + 1] - (MULLION if i == n - 1 else MULLION / 2)
        for lo, hi in bands:
            out += _vision(left, right, lo, hi, doors)
        out.append(Piece("bang", round(left, 6), round(right, 6), z_sp, round(height, 6)))
    return out


def _vision(left: float, right: float, lo: float, hi: float, doors) -> list[Piece]:
    hit = [d for d in doors if d[0] < right - 1e-6 and d[1] > left + 1e-6 and d[2] > lo + 1e-6]
    if not hit:
        return [Piece("kinh", round(left, 6), round(right, 6), lo, hi)]
    out = []
    top = max(d[2] for d in hit)
    spans = [(left, right)]
    for d0, d1, _ in hit:
        spans = _cut(spans, d0, d1)
    low_hi = min(top, hi)
    out += [Piece("kinh", round(a, 6), round(b, 6), lo, round(low_hi, 6)) for a, b in spans
            if b - a > MIN_PIECE and low_hi - lo > MIN_PIECE]
    up = round(top + TRANSOM, 6)
    if hi - up > MIN_PIECE:
        out.append(Piece("kinh", round(left, 6), round(right, 6), up, hi))
    return out


def _cut(spans: list[tuple[float, float]], a: float, b: float) -> list[tuple[float, float]]:
    out = []
    for s0, s1 in spans:
        if b <= s0 or a >= s1:
            out.append((s0, s1))
            continue
        if a > s0:
            out.append((s0, a))
        if b < s1:
            out.append((b, s1))
    return out


def piece_profile(p: Piece) -> list[tuple[float, float]]:
    """Mặt cắt bằng (x, y cục bộ) của một mảnh: đố chiếm cả bề sâu khung, kính và băng mờ nằm trên mặt kính."""
    y0, y1 = (-CW_OUT, -CW_IN) if p.kind in ("doc", "ngang") else (-GLASS[1], -GLASS[0])
    return [(p.x0, y0), (p.x1, y0), (p.x1, y1), (p.x0, y1)]


def fin_positions(length: float, step: float, thickness: float) -> list[float]:
    """Tâm các lam dọc trên một đoạn: cách đều, lam đầu và cuối cách hai đầu đoạn nửa bước."""
    n = max(1, round(length / step))
    s = length / n
    return [round(s * (i + 0.5), 6) for i in range(n) if thickness / 2 <= s * (i + 0.5) <= length - thickness / 2]


def fin_profile(x: float, y0: float, depth: float) -> list[tuple[float, float]]:
    """Mặt cắt bằng của một lam có tâm ở x: từ y0 (mặt nhà, hay mặt ngoài đố vách kính) nhô ra ngoài `depth`."""
    t = FIN_T / 2
    return [(round(x - t, 6), round(y0 - depth, 6)), (round(x + t, 6), round(y0 - depth, 6)), (round(x + t, 6), y0),
            (round(x - t, 6), y0)]
