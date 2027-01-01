"""Các vòng kín của một mặt cắt: vòng nào là mép ngoài, vòng nào là lỗ bên trong nó. Python thuần: cutaway.py (trong
Blender) và test cùng dùng."""

from __future__ import annotations

Point = tuple[float, float]


def contains(ring: list[Point], p: Point) -> bool:
    """Điểm nằm trong đa giác (đếm số lần tia ngang cắt cạnh)."""
    inside = False
    for (ax, ay), (bx, by) in zip(ring, ring[1:] + ring[:1], strict=True):
        if (ay > p[1]) != (by > p[1]) and p[0] < ax + (p[1] - ay) * (bx - ax) / (by - ay):
            inside = not inside
    return inside


def _inside(a: list[Point], b: list[Point]) -> bool:
    """Vòng `a` nằm gọn trong vòng `b`. Hai khối kề nhau chỉ chạm mép, không tính là nằm trong."""
    mid = [((ax + bx) / 2, (ay + by) / 2) for (ax, ay), (bx, by) in zip(a, a[1:] + a[:1], strict=True)]
    return all(contains(b, p) for p in [*a, *mid])


def with_holes(rings: list[list[Point]]) -> list[list[int]]:
    """Từng nhóm vòng phải bịt cùng nhau: [mép ngoài, các lỗ ngay bên trong nó]."""
    around = [[j for j, b in enumerate(rings) if j != i and _inside(a, b)] for i, a in enumerate(rings)]
    groups = {i: [i] for i, outer in enumerate(around) if len(outer) % 2 == 0}
    for i, outer in enumerate(around):
        if len(outer) % 2:  # lỗ thuộc về vòng bao gần nó nhất
            groups[max(outer, key=lambda j: len(around[j]))].append(i)
    return list(groups.values())
