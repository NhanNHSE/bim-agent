"""Hình cột: cột cổ điển có đế và mũ, cột gỗ trên chân tảng, cột vuông."""

from __future__ import annotations

from backend.building.geometry.mesh import box, revolve
from backend.building.library.shape_base import Parts

# ───────────────────────────── cột, con tiện, lan can ─────────────────────────────


def classical_column(diameter: float, height: float, segments: int = 24) -> Parts:
    """Cột tròn tân cổ điển: đế vuông, chân tròn, thân thu nhỏ dần, cổ cột, mũ loe, tấm đỉnh vuông."""
    d, h = diameter, height
    base, top = 0.12, 0.1
    prof = [
        (0.0, base), (0.6 * d, base), (0.6 * d, base + 0.04), (0.56 * d, base + 0.08), (0.52 * d, base + 0.11),
        (0.5 * d, base + 0.13), (0.49 * d, h * 0.35), (0.43 * d, h - top - 0.22), (0.47 * d, h - top - 0.21),
        (0.47 * d, h - top - 0.18), (0.43 * d, h - top - 0.17), (0.44 * d, h - top - 0.12), (0.52 * d, h - top - 0.07),
        (0.6 * d, h - top - 0.02), (0.6 * d, h - top), (0.0, h - top),
    ]
    s = 0.65 * d
    return [
        (box(-s, -s, 0.0, s, s, base), "cot"),
        (revolve(prof, segments).rounded(), "cot"),
        (box(-s, -s, h - top, s, s, h), "cot"),
    ]


CHAN_TANG = 1.7  # cạnh chân tảng / đường kính cột
CHAN_TANG_H = 0.16


def wood_column(diameter: float, height: float, segments: int = 20) -> Parts:
    """Cột gỗ tròn kê chân tảng đá: chân tảng vuông có mặt tròn nổi, thân cột phình nhẹ ở 1/3 dưới, thu nhỏ lên
    đỉnh."""
    d, h = diameter, height
    s = CHAN_TANG * d / 2
    z0 = CHAN_TANG_H + 0.05
    prof = [(0.0, CHAN_TANG_H), (0.62 * d, CHAN_TANG_H), (0.6 * d, z0 - 0.02), (0.52 * d, z0), (0.0, z0)]
    shaft = [(0.0, z0), (0.47 * d, z0), (0.5 * d, z0 + 0.3 * (h - z0)), (0.46 * d, z0 + 0.75 * (h - z0)),
             (0.42 * d, h), (0.0, h)]
    return [
        (box(-s, -s, 0.0, s, s, CHAN_TANG_H), "chan_tang"),
        (revolve(prof, segments).rounded(), "chan_tang"),
        (revolve(shaft, segments).rounded(), "khung_go"),
    ]


def square_column(width: float, height: float) -> Parts:
    """Cột vuông: đế hai cấp, thân vuông, mũ hai cấp (trang trí giản dị cho trường học, nhà công cộng)."""
    w, h = width, height
    base, step = 0.1, 0.06
    a, b = 0.65 * w, 0.58 * w
    return [
        (box(-a, -a, 0.0, a, a, base), "cot"),
        (box(-b, -b, base, b, b, base + step), "cot"),
        (box(-w / 2, -w / 2, base + step, w / 2, w / 2, h - base - step), "cot"),
        (box(-b, -b, h - base - step, b, b, h - base), "cot"),
        (box(-a, -a, h - base, a, a, h), "cot"),
    ]
