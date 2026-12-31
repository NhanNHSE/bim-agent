"""Bản ghi trung gian khi lắp mô hình: tường, tấm tôn ốp, đoạn vách kính, đoạn không xây tường."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from backend.building.geometry.mesh import P2
from backend.building.model import Element, unit


@dataclass
class WallRef:
    element: Element
    kind: str  # "ngoai" | "trong"
    a: P2  # tường bao: đầu đoạn trên mặt ngoài; tường ngăn: đầu đoạn trên tim tường
    b: P2
    t: float
    storey: str
    # tường nhiều lớp theo chiều cao (khung thép: chân gạch rồi tôn ốp): (cấu kiện, cao độ chân, cao độ đỉnh); lỗ cửa
    # khoét mọi lớp mà nó cắt qua
    parts: list[tuple[Element, float, float]] = field(default_factory=list)

    @property
    def u(self) -> P2:
        return unit(self.b[0] - self.a[0], self.b[1] - self.a[1])


@dataclass
class Clad:
    """Một tấm tôn ốp tường (để đặt xà gồ tường, tránh lỗ cửa)."""

    element: Element
    a: P2  # đầu đoạn trên mặt ngoài
    b: P2
    z0: float
    z1: float
    storey: str
    opens: list[tuple[float, float, float, float]] = field(default_factory=list)  # (x0, x1, z0, z1) dọc đoạn

    @property
    def u(self) -> P2:
        return unit(self.b[0] - self.a[0], self.b[1] - self.a[1])


@dataclass
class GlassRun:
    """Đoạn mặt nhà thay tường bằng vách kính treo (trên mép khối, theo chiều đi của đường bao), ở một tầng."""

    vach: str  # id vách kính
    storey: str
    a: P2
    b: P2
    doors: list[tuple[float, float, float]] = field(default_factory=list)  # (x0, x1, đỉnh cửa) dọc đoạn

    @property
    def u(self) -> P2:
        return unit(self.b[0] - self.a[0], self.b[1] - self.a[1])

    @property
    def length(self) -> float:
        return math.dist(self.a, self.b)


@dataclass(frozen=True)
class OpenEdge:
    """Đoạn đường bao không xây tường vì giáp phòng hở `room` (đoạn trên mặt ngoài, theo chiều đi của đường bao)."""

    room: str
    a: P2
    b: P2
    loop: int  # chỉ số đường bao trong tầng
    edge: int  # chỉ số cạnh trong đường bao
    from_corner: bool  # a là góc của đường bao
    to_corner: bool  # b là góc của đường bao
