"""Trục định vị: suy từ hàng cột của khung, đánh số 1, 2, 3 theo x (trái sang phải) và chữ A, B, C theo y (từ đường
vào), giống nhau trên mọi tờ. Cột trang trí, cột sảnh khai báo riêng (`cot`) không sinh trục.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from backend.building.assembly.assembler import Assembly
from backend.outputs.drawings.elements import Bubble, Panel, Poly, chain

MERGE_DISTANCE = 0.35  # các hàng cột cách nhau dưới mức này là một trục (cột lùi vào tường nên lệch nửa bề dày tường)
LETTERS = "ABCDEGHKLMNPQRSTUVXY"  # bỏ I, O, F, J, W, Z cho khỏi nhầm số và theo bảng chữ cái tiếng Việt

BUBBLE_R = 3.6  # bán kính vòng tròn tên trục (mm giấy)
BUBBLE_ROW = 2 * BUBBLE_R + 0.8  # trục quá sát nhau thì đẩy vòng tròn ra hàng ngoài


@dataclass(frozen=True)
class Axis:
    ten: str
    pos: float
    tang: frozenset[str]  # các tầng có cột trên trục này


@dataclass(frozen=True)
class AxisGrid:
    x: tuple[Axis, ...]  # trục 1, 2, 3: đường x = pos
    y: tuple[Axis, ...]  # trục A, B, C: đường y = pos

    def on_storey(self, storey: str) -> tuple[list[Axis], list[Axis]]:
        return [t for t in self.x if storey in t.tang], [t for t in self.y if storey in t.tang]


def _letter(i: int) -> str:
    n = len(LETTERS)
    return LETTERS[i] if i < n else LETTERS[i // n - 1] + LETTERS[i % n]


def _merge(vals: list[tuple[float, tuple[str, ...]]]) -> list[tuple[float, frozenset[str]]]:
    """Gộp các hàng cột sát nhau; vị trí trục là hàng có nhiều cột nhất (đếm theo tầng)."""
    groups: list[list[tuple[float, tuple[str, ...]]]] = []
    for v in sorted(vals):
        if groups and v[0] - groups[-1][0][0] <= MERGE_DISTANCE:
            groups[-1].append(v)
        else:
            groups.append([v])
    out = []
    for g in groups:
        votes: Counter[float] = Counter()
        for pos, st in g:
            votes[round(pos, 3)] += len(st)
        best = max(votes, key=lambda p: (votes[p], -p))
        out.append((best, frozenset(s for _, st in g for s in st)))
    return out


def axis_grid(asm: Assembly) -> AxisGrid:
    rieng = {c.id for c in asm.bt.cot}
    cols = [c for c in asm.frame.columns if c.id not in rieng]
    xs, ys = _merge([(c.x, c.storeys) for c in cols]), _merge([(c.y, c.storeys) for c in cols])
    return AxisGrid(tuple(Axis(str(i + 1), p, s) for i, (p, s) in enumerate(xs)),
                    tuple(Axis(_letter(i), p, s) for i, (p, s) in enumerate(ys)))


def stagger_bubbles(pos: list[float], k: float) -> list[int]:
    """Hàng (0 là gần nhà nhất) cho vòng tròn từng trục sao cho không vòng nào đè nhau."""
    last: list[float] = []
    out = []
    for p in pos:
        row = next((r for r, q in enumerate(last) if p - q >= (2 * BUBBLE_R + 0.4) * k), len(last))
        if row == len(last):
            last.append(p)
        else:
            last[row] = p
        out.append(row)
    return out


def draw_axes(p: Panel, truc: list[tuple[str, float]], at: float, xa: float, k: float, horizontal: bool,
              tong: tuple[float, float] | None = None, rows: tuple[float, float, float] | None = None,
              ) -> tuple[float, list[tuple[float, float]]]:
    """Đường trục, chuỗi kích thước giữa các trục, kích thước tổng và vòng tròn tên trục, phía dưới (horizontal) hoặc
    bên trái hình.

    truc: (tên, vị trí theo u hoặc v) xếp tăng dần; at: mép hình; xa: đầu kia của đường trục; k: mét trên 1 mm giấy;
    tong: hai đầu kích thước tổng (mặt ngoài tường), None là giữa hai trục ngoài cùng.
    Trả (toạ độ ngoài cùng đã dùng, [(vị trí, tâm vòng tròn)]).
    """
    # bên trái, chữ số tổng nằm giữa đường kích thước và vòng tròn nên cần rộng hơn
    r_dim, r_tong, r_vong = (r * k for r in rows or (10.0, 17.0, 24.0 if horizontal else 26.0))
    marks = [q for _, q in truc]
    if len(marks) > 1:
        p.dims += chain(marks, at - r_dim, None if tong else at - r_tong, horizontal, k)
    if tong:
        p.dims += chain(list(tong), at - r_tong, None, horizontal, k)
    tam = []
    for (ten, q), row in zip(truc, stagger_bubbles(marks, k), strict=True):
        c = at - r_vong - row * BUBBLE_ROW * k
        a, b = c + BUBBLE_R * k, xa
        line = [(q, a), (q, b)] if horizontal else [(a, q), (b, q)]
        p.polys.append(Poly(line, False, "axis"))
        p.bubbles.append(Bubble((q, c) if horizontal else (c, q), ten, BUBBLE_R))
        tam.append((q, c))
    return min((c for _, c in tam), default=at - r_tong) - BUBBLE_R * k, tam
