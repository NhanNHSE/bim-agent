"""Mô hình trung gian giữa bản thiết kế và file IFC: thuần dữ liệu, không phụ thuộc ifcopenshell.

Toạ độ hình học của mỗi cấu kiện là toạ độ cục bộ: thế giới = origin + xoay(xdir) × cục bộ (trục z luôn hướng lên).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from backend.building.geometry.mesh import P2, V3, Frame, Mesh
from backend.building.library.styles import MaterialDef
from backend.design.findings import Finding

__all__ = ["Finding", "MaterialDef"]


@dataclass
class Extrusion:
    """Đùn đa giác `profile` (có thể có lỗ) trên mặt phẳng `frame` theo pháp tuyến của nó, dài `depth`."""

    profile: list[P2]
    depth: float
    style: str
    frame: Frame = field(default_factory=Frame)
    holes: list[list[P2]] = field(default_factory=list)
    # tiết diện thép tiêu chuẩn, tâm ở gốc mặt phẳng profile; `profile` vẫn là đường bao của nó:
    # ("I", (bề rộng cánh, chiều cao, bề dày bụng, bề dày cánh)) → IfcIShapeProfileDef;
    # ("C", (chiều cao, bề rộng cánh, bề dày, mép gấp)) → IfcCShapeProfileDef
    shape: tuple[str, tuple[float, ...]] | None = None


@dataclass
class MeshItem:
    mesh: Mesh
    style: str


Item = Extrusion | MeshItem


@dataclass
class Opening:
    id: str
    origin: V3
    xdir: P2
    items: list[Extrusion]


@dataclass
class Element:
    id: str
    ifc_class: str
    name: str
    storey: str
    material: str
    items: list[Item]
    origin: V3 = (0.0, 0.0, 0.0)
    xdir: P2 = (1.0, 0.0)
    predefined: str | None = None
    openings: list[Opening] = field(default_factory=list)
    fills: str | None = None  # id của lỗ mở mà cửa này lấp vào
    props: dict[str, float | int | str] = field(default_factory=dict)
    group: str = "kien_truc"  # "kien_truc" | "ket_cau" (khung chịu lực tự sinh, nằm khuất trong tường)
    parent: str | None = None  # id cấu kiện cha (vd đố, tấm kính của một vách kính treo): gộp vào cha, không nằm thẳng
    # trong tầng
    object_type: str | None = None  # bắt buộc khi predefined là USERDEFINED (IFC4)

    def to_world(self, p: V3) -> V3:
        c, s = self.xdir
        x, y, z = p
        ox, oy, oz = self.origin
        return (ox + c * x - s * y, oy + s * x + c * y, oz + z)


@dataclass
class Space:
    id: str
    name: str
    storey: str
    loai: str
    polygon: list[P2]  # toạ độ thế giới
    z0: float
    height: float


@dataclass
class Storey:
    id: str
    name: str
    elevation: float
    height: float


@dataclass
class Model:
    name: str
    title: str
    description: str
    storeys: list[Storey]
    site: tuple[float, float, float] = (0.0, 0.0, 0.0)  # rộng, dài, cốt sân
    paving: str | None = None  # vật liệu sân lát trước nhà khi gói phong cách có (vd gạch bát sân chùa)
    yard: tuple[float, float, float] | None = None  # sân lát (x trái, x phải, sâu từ đường vào) khi có nhà phụ trên sân
    elements: list[Element] = field(default_factory=list)
    spaces: list[Space] = field(default_factory=list)
    materials: dict[str, MaterialDef] = field(default_factory=dict)
    assumptions: list[str] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)

    def by_class(self, ifc_class: str) -> list[Element]:
        return [e for e in self.elements if e.ifc_class == ifc_class]

    def errors(self) -> list[Finding]:
        return [f for f in self.findings if f.muc == "loi"]


def unit(dx: float, dy: float) -> P2:
    length = math.hypot(dx, dy)
    return (round(dx / length, 9), round(dy / length, 9))
