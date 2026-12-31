"""Chọn chỗ đặt hai mặt cắt A-A và B-B.

Mặt cắt nên đi dọc qua một vế cầu thang (thấy rõ bậc và chiếu nghỉ) và không trùng trục tường, dầm, cột (cắt dọc
theo một bức tường hay một cây dầm chỉ ra một mảng tô đen, không đọc được gì). Lõi vẽ tự đặt mặt cắt ở giữa nhà,
mà nhà đối xứng thì giữa nhà thường đúng trục dầm, nên ở đây tự chọn rồi đặt camera (drawings.extract).
"""

from __future__ import annotations

from dataclasses import dataclass

from backend.building.assembly.assembler import Assembly
from backend.design.queries import rect

MARGIN = 0.6  # cách mọi tường, dầm, cột ngần này là đủ, gần giữa nhà hơn thì tốt hơn


@dataclass(frozen=True)
class CutPlane:
    label: str  # "A" | "B"
    axis: str  # "y": mặt phẳng y = pos, nhìn về +y (cắt ngang nhà); "x": x = pos, nhìn về +x (cắt dọc nhà)
    pos: float


def _obstacles(asm: Assembly, axis: str) -> list[tuple[float, float]]:
    """Các dải [lo, hi] mà mặt cắt song song với trục `axis` không nên đi qua."""
    i = 1 if axis == "y" else 0  # toạ độ không đổi dọc theo mặt cắt
    out = []
    for refs in asm.walls.values():
        for w in refs:
            if abs(w.a[i] - w.b[i]) < 1e-6:
                half = w.t if w.kind == "ngoai" else w.t / 2  # tường bao: a, b nằm ở mặt ngoài
                out.append((w.a[i] - half, w.a[i] + half))
    for b in asm.frame.beams:
        if abs(b.a[i] - b.b[i]) < 1e-6:
            out.append((b.a[i] - b.width / 2, b.a[i] + b.width / 2))
    for c in asm.frame.columns:
        v, size = (c.y, c.by) if axis == "y" else (c.x, c.bx)
        out.append((v - size / 2, v + size / 2))
    return out


def clearance(pos: float, obstacles: list[tuple[float, float]]) -> float:
    return min((0.0 if lo <= pos <= hi else min(abs(pos - lo), abs(pos - hi)) for lo, hi in obstacles),
               default=MARGIN)


def best_position(lo: float, hi: float, obstacles: list[tuple[float, float]], prefer: list[float],
                  need: float = MARGIN) -> float:
    """Vị trí trong [lo, hi] cách vật cản ít nhất `need` (hoặc xa nhất có thể), rồi gần một điểm `prefer` nhất."""
    n = max(1, round((hi - lo) / 0.01))
    cands = [lo + (hi - lo) * k / n for k in range(n + 1)]

    def score(c: float) -> tuple[float, float]:
        return min(clearance(c, obstacles), need), -min(abs(c - q) for q in prefer)

    return round(max(cands, key=score), 3)


def _stair_box(asm: Assembly) -> tuple[float, float, float, float] | None:
    """Khung bao (x0, y0, x1, y1) của cầu thang trong nhà thấp nhất (bỏ bậc tam cấp)."""
    from backend.rules.base import element_points

    rooms = {p.id for p in asm.bt.phong if p.loai == "thang"}
    for t in asm.bt.tang:
        for e in asm.model.elements:
            if e.ifc_class != "IfcStair" or e.storey != t.id:
                continue
            pts = list(element_points(e))
            cx = (min(q[0] for q in pts) + max(q[0] for q in pts)) / 2
            cy = (min(q[1] for q in pts) + max(q[1] for q in pts)) / 2
            room = next((p for p in asm.bt.phong if p.tang == t.id and p.id in rooms
                         and rect(p.hcn)[0] < cx < rect(p.hcn)[2] and rect(p.hcn)[1] < cy < rect(p.hcn)[3]), None)
            if room is not None:
                return (min(q[0] for q in pts), min(q[1] for q in pts), max(q[0] for q in pts), max(q[1] for q in pts))
    return None


def choose_cuts(asm: Assembly) -> list[CutPlane]:
    """A-A cắt ngang nhà (y = const), B-B cắt dọc nhà (x = const); một trong hai đi dọc vế thang nếu có thang."""
    rects = [rect(k.hcn) for k in asm.bt.khoi]
    box = (min(r[0] for r in rects), min(r[1] for r in rects), max(r[2] for r in rects), max(r[3] for r in rects))
    pos: dict[str, float] = {}
    stair = _stair_box(asm)
    if stair is not None:
        sx0, sy0, sx1, sy1 = stair
        # vế thang chạy theo cạnh dài của khung bao thang; cắt dọc một vế, gần giữa bề rộng vế (thang chữ U có
        # hai vế cạnh nhau: tâm vế ở 1/4 và 3/4 bề ngang), cách tường, dầm, cột ít nhất 0,2 m
        axis = "x" if sy1 - sy0 >= sx1 - sx0 else "y"
        lo, hi = (sx0, sx1) if axis == "x" else (sy0, sy1)
        flights = [lo + (hi - lo) / 4, lo + 3 * (hi - lo) / 4]
        pos[axis] = best_position(lo, hi, _obstacles(asm, axis), flights, need=0.2)
    for axis, (lo, hi) in (("y", (box[1], box[3])), ("x", (box[0], box[2]))):
        if axis not in pos:
            span = hi - lo
            pos[axis] = best_position(lo + 0.2 * span, hi - 0.2 * span, _obstacles(asm, axis), [(lo + hi) / 2])
    return [CutPlane("A", "y", round(pos["y"], 3)), CutPlane("B", "x", round(pos["x"], 3))]
