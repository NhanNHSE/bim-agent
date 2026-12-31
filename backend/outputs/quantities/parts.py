"""Phân loại cấu kiện theo vai trò (móng, cột, dầm, tường ngoài, tường hầm…) để lập bảng khối lượng.

Mỗi nhóm là danh sách số đo từ IFC (measure.py) hoặc cấu kiện của mô hình. Phân loại một lần, các phần của boq.py dùng
chung.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable

from shapely.geometry import Polygon

from backend.building.assembly.assembler import Assembly
from backend.building.model import Element, Extrusion
from backend.outputs.quantities.measure import Measured

PURLIN_KINDS = ("xa_go", "xa_go_tuong")


class Parts:
    def __init__(self, asm: Assembly, measured: dict[str, Measured]):
        self.asm, self.bt, self.model, self.frame = asm, asm.bt, asm.model, asm.frame
        self.measured = measured
        self.els = {e.id: e for e in asm.model.elements}
        self.basements = {t.id for t in self.bt.tang if t.ham}
        self.site_level = self.bt.khu_dat.cot_san_m
        self._concrete()
        self._steel_and_timber()
        self._walls()
        self.roofs = self.of("IfcRoof")
        self.embedded = embedded_volume(asm.model.elements)
        self.rooms_clear = {p.id: rect_area(asm.clear_rect(p)) for p in self.bt.phong}  # diện tích lọt lòng

    # ── chọn cấu kiện ──

    def of(self, cls: str, pred: Callable[[Measured], bool] = lambda m: True) -> list[Measured]:
        return [m for m in self.measured.values() if m.ifc_class == cls and pred(m)]

    def props(self, m: Measured) -> dict:
        return self.els[m.tag].props if m.tag in self.els else {}

    def structural(self, m: Measured) -> bool:
        e = self.els.get(m.tag)
        return e is not None and e.group == "ket_cau"

    def timber(self, m: Measured) -> bool:
        """Khung gỗ (gói truyền thống): không tính bê tông, cốp pha, thép."""
        return bool(self.props(m).get("go") or self.props(m).get("chan_tang"))

    def metal(self, m: Measured) -> bool:
        """Khung thép (gói công nghiệp): tính theo tấn, không vào bê tông, cốp pha."""
        return bool(self.props(m).get("thep"))

    def net_volume(self, walls: Iterable[Measured]) -> float:
        """Thể tích tường trừ phần cột, dầm nằm trong tường."""
        walls = list(walls)
        return volume(walls) - sum(self.embedded.get(m.tag, 0.0) for m in walls)

    # ── các nhóm ──

    def _concrete(self) -> None:
        def cast(m: Measured) -> bool:
            return self.structural(m) and not self.timber(m) and not self.metal(m)

        def tie(m: Measured) -> bool:
            return self.props(m).get("loai") == "giang"

        def in_basement(m: Measured) -> bool:
            return m.predefined == "BASESLAB" and self.els[m.tag].storey in self.basements

        ground = self.site_level + 0.01
        self.footings = self.of("IfcFooting")
        self.ties = self.of("IfcBeam", lambda m: self.structural(m) and tie(m))
        self.beams = self.of("IfcBeam", lambda m: cast(m) and not tie(m))
        self.columns = self.of("IfcColumn", cast)
        self.basement_base = self.of("IfcSlab", in_basement)
        self.on_ground = self.of("IfcSlab", lambda m: not in_basement(m)
                                 and (m.predefined == "BASESLAB" or m.zmin <= ground))
        self.slabs = self.of("IfcSlab", lambda m: m.predefined != "BASESLAB" and m.zmin > ground)
        self.stairs = self.of("IfcStair", lambda m: "cao_bac_m" in self.props(m))
        self.entrance_steps = self.of("IfcStair", lambda m: "cao_bac_m" not in self.props(m))

    def _steel_and_timber(self) -> None:
        metal = [m for m in self.measured.values() if self.metal(m)]
        self.frame_steel = [m for m in metal if self.props(m).get("loai") not in PURLIN_KINDS]
        self.purlins = [m for m in metal if self.props(m).get("loai") in PURLIN_KINDS]
        self.wood_beams = self.of("IfcBeam", lambda m: self.structural(m) and self.timber(m))
        self.wood_columns = [e for e in self.model.by_class("IfcColumn") if e.props.get("chan_tang")]

    def _walls(self) -> None:
        def solid(m: Measured, basement: bool) -> bool:
            return m.predefined == "SOLIDWALL" and (self.els[m.tag].storey in self.basements) == basement

        self.basement_walls = self.of("IfcWall", lambda m: solid(m, True))
        self.outer_walls = self.of("IfcWall", lambda m: solid(m, False))
        self.partitions = self.of("IfcWall", lambda m: m.predefined == "PARTITIONING")


def volume(ms: Iterable[Measured]) -> float:
    return sum(m.volume for m in ms)


def rect_area(r: tuple[float, float, float, float]) -> float:
    return (r[2] - r[0]) * (r[3] - r[1])


def _plan_prism(e: Element) -> tuple[Polygon, float, float] | None:
    """Lăng trụ đứng của cấu kiện một khối đùn (tường, cột, dầm): đa giác mặt bằng + khoảng cao độ."""
    if len(e.items) != 1 or not isinstance(e.items[0], Extrusion):
        return None
    it = e.items[0]
    if it.frame.n != (0.0, 0.0, 1.0) or it.holes:
        return None
    pts = [e.to_world(it.frame.at(u, v))[:2] for u, v in it.profile]
    z0 = e.origin[2] + it.frame.origin[2]
    return Polygon(pts), z0, z0 + it.depth


def embedded_volume(elements: list[Element]) -> dict[str, float]:
    """Thể tích bê tông (cột, dầm khung) nằm trong từng tường, theo id tường."""
    walls = [(e.id, _plan_prism(e)) for e in elements if e.ifc_class == "IfcWall"]
    frame = [_plan_prism(e) for e in elements if e.group == "ket_cau" and e.ifc_class in ("IfcColumn", "IfcBeam")]
    out: dict[str, float] = {}
    for wid, w in walls:
        if w is None:
            continue
        wp, wz0, wz1 = w
        total = 0.0
        for k in frame:
            if k is None:
                continue
            kp, kz0, kz1 = k
            dz = min(wz1, kz1) - max(wz0, kz0)
            if dz <= 0 or not wp.intersects(kp):
                continue
            total += wp.intersection(kp).area * dz
        out[wid] = total
    return out
