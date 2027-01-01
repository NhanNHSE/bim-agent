"""Chia dòng, cỡ chữ của tên phòng trên ảnh cắt ngang. Python thuần: cutaway.py (trong Blender) và test cùng dùng."""

from __future__ import annotations

CHAR_W = 0.6  # bề rộng trung bình một chữ so với cỡ chữ
LINE_H = 1.15
BIGGEST, SMALLEST = 0.038, 0.013  # cỡ chữ so với bề rộng phần nhà trong khung ảnh: nhà lớn thì chữ lớn theo
MAX_LINES = 3


def wrap(words: list[str], n: int) -> list[str]:
    """Chia các từ thành `n` dòng sao cho dòng dài nhất ngắn nhất có thể."""
    if n <= 1 or len(words) <= 1:
        return [" ".join(words)]
    options = [[" ".join(words[:k]), *wrap(words[k:], n - 1)] for k in range(1, len(words) - n + 2)]
    return min(options, key=lambda lines: max(map(len, lines)))


def fit_label(name: str, width: float, depth: float, span: float) -> tuple[list[str], float] | None:
    """(các dòng, cỡ chữ) vừa khung `width` × `depth` (m), ít dòng nhất nếu cỡ chữ gần như nhau; None khi khung quá
    nhỏ, chữ không đọc được. `span`: bề rộng phần nhà trong khung ảnh (m)."""
    words = name.split()
    best: tuple[list[str], float] | None = None
    for n in range(1, min(MAX_LINES, len(words)) + 1):
        lines = wrap(words, n)
        size = min(0.84 * width / (CHAR_W * max(map(len, lines))), 0.8 * depth / (LINE_H * n), BIGGEST * span)
        if best is None or size > best[1] * 1.15:
            best = lines, size
    return best if best and best[1] >= SMALLEST * span else None
