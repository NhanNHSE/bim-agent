"""Chạy lõi vẽ ifcopenshell.draw trên file IFC và đổi SVG của nó về nét vẽ theo toạ độ mét của từng hình chiếu.

Lượt 1: ifcopenshell.draw tự cắt mặt bằng từng tầng và dựng 4 mặt đứng, loại nét khuất. Lượt 2: mặt cắt đặt ở chỗ
do drawings.planes chọn, bằng "camera" (IfcAnnotation ObjectType DRAWING, thân là hộp kéo theo hướng nhìn) thêm vào
bản sao IFC trong bộ nhớ; bản 0.9.0.post1 không cho gọi addDrawing từ Python. Mỗi nhóm hình
chiếu trong SVG có `ifc:plane` (trục và gốc của mặt phẳng nhìn, toạ độ mô hình) và `ifc:matrix3` (mét → mm trên
giấy). Ở đây đổi ngược mm giấy về mét trên mặt phẳng nhìn: u sang phải, v lên trên. Ghi chú, dàn trang và xuất
file làm ở các module khác, trên toạ độ mét này.

Bỏ móng (IfcFooting): mặt bằng không có mặt đất nên móng lộ ra quanh nhà.

Lỗi đã biết của bản 0.9.0.post1: `cells=True` (tô vùng cắt) văng AttributeError, nên tắt và tự tô vòng kín.
"""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

import ifcopenshell

NS = "{http://www.w3.org/2000/svg}"
IFC = "{http://www.ifcopenshell.org/ns}"
TOKEN = re.compile(r"[MLZ]|-?\d+(?:\.\d+)?(?:e-?\d+)?")
V2 = tuple[float, float]


@dataclass
class Stroke:
    pts: list[V2]
    closed: bool
    cut: bool  # nét cắt (đậm, tô) hay nét nhìn thấy phía sau mặt cắt
    ifc_class: str
    tag: str  # id cấu kiện trong bim_agent (Tag), "" nếu không có


@dataclass
class View:
    key: str  # "mb_T1", "md_truoc", "mc_ngang"...
    kind: str  # "plan" | "elevation" | "section"
    name: str  # tên do ifcopenshell.draw đặt
    origin: tuple[float, float, float]
    u_axis: tuple[float, float, float]
    v_axis: tuple[float, float, float]
    strokes: list[Stroke] = field(default_factory=list)
    storey: str | None = None  # id tầng (mặt bằng)
    label: str = ""  # "A", "B" với mặt cắt đặt bằng camera

    def to_view(self, p: tuple[float, float, float]) -> V2:
        d = [p[i] - self.origin[i] for i in range(3)]
        return (sum(d[i] * self.u_axis[i] for i in range(3)), sum(d[i] * self.v_axis[i] for i in range(3)))

    def bounds(self, cut_only: bool = False) -> tuple[float, float, float, float]:
        pts = [p for s in self.strokes if s.cut or not cut_only for p in s.pts]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return min(xs), min(ys), max(xs), max(ys)


EXCLUDE = "IfcOpeningElement,IfcSpace,IfcFooting"
CAMERA_TYPE = "DRAWING"
Bounds = tuple[float, float, float, float, float, float]  # x0, y0, z0, x1, y1, z1


def _draw(f: ifcopenshell.file, **kw) -> bytes:
    import ifcopenshell.draw as draw

    s = draw.draw_settings(scale=1 / 100, cells=False, exclude_entities=EXCLUDE, **kw)
    svg = draw.main(s, [f])
    return svg if isinstance(svg, bytes) else svg.encode("utf-8")


def add_cameras(f: ifcopenshell.file, cuts, bounds: Bounds) -> None:
    """Thêm camera cho từng mặt cắt: gốc nằm trên mặt phẳng cắt, trục Z ngược hướng nhìn, hộp kéo về phía nhìn."""
    import ifcopenshell.guid

    x0, y0, z0, x1, y1, z1 = bounds
    ctx = next(c for c in f.by_type("IfcGeometricRepresentationSubContext") if c.ContextIdentifier == "Body")
    storey = f.by_type("IfcBuildingStorey")[0]
    zc, h = (z0 + z1) / 2, z1 - z0
    cams = []
    for cut in cuts:
        if cut.axis == "y":  # nhìn về +y, bên phải là +x
            loc, z, x = ((x0 + x1) / 2, cut.pos, zc), (0.0, -1.0, 0.0), (1.0, 0.0, 0.0)
            w, depth = x1 - x0, y1 - cut.pos
        else:  # nhìn về +x, bên phải là −y
            loc, z, x = (cut.pos, (y0 + y1) / 2, zc), (-1.0, 0.0, 0.0), (0.0, -1.0, 0.0)
            w, depth = y1 - y0, x1 - cut.pos
        profile = f.createIfcRectangleProfileDef("AREA", None, f.createIfcAxis2Placement2D(
            f.createIfcCartesianPoint((0.0, 0.0)), None), w, h)
        solid = f.createIfcExtrudedAreaSolid(profile, f.createIfcAxis2Placement3D(
            f.createIfcCartesianPoint((0.0, 0.0, 0.0)), None, None), f.createIfcDirection((0.0, 0.0, -1.0)), depth)
        rep = f.createIfcShapeRepresentation(ctx, "Body", "SweptSolid", [solid])
        placement = f.createIfcLocalPlacement(None, f.createIfcAxis2Placement3D(
            f.createIfcCartesianPoint(loc), f.createIfcDirection(z), f.createIfcDirection(x)))
        cams.append(f.createIfcAnnotation(ifcopenshell.guid.new(), None, f"MC-{cut.label}", None, CAMERA_TYPE,
                                          placement, f.createIfcProductDefinitionShape(None, None, [rep])))
    f.createIfcRelContainedInSpatialStructure(ifcopenshell.guid.new(), None, None, None, cams, storey)


def run_draw(ifc_path: str | Path, cuts=(), bounds: Bounds | None = None) -> list[bytes]:
    """SVG thô: [mặt bằng mọi tầng + 4 mặt đứng, rồi mỗi mặt cắt một SVG]. Khoảng 1–2 phút cho biệt thự 3 tầng.

    Mỗi mặt cắt một lượt riêng: khi có nhiều camera, cấu kiện nằm trước mặt phẳng của camera này cũng mất khỏi
    hình của camera kia (gặp ở bản 0.9.0.post1).
    """
    out = [_draw(ifcopenshell.open(str(ifc_path)), auto_floorplan=True, auto_elevation=True, door_arcs=True)]
    for cut in cuts if bounds is not None else ():
        f = ifcopenshell.open(str(ifc_path))
        add_cameras(f, [cut], bounds)
        out.append(_draw(f, auto_floorplan=False, drawing_object_type=CAMERA_TYPE))
    return out


def _polylines(d: str) -> list[tuple[list[V2], bool]]:
    out: list[tuple[list[V2], bool]] = []
    cur: list[V2] = []
    toks = TOKEN.findall(d)
    i = 0
    while i < len(toks):
        t = toks[i]
        if t == "M":
            if len(cur) > 1:
                out.append((cur, False))
            cur = [(float(toks[i + 1]), float(toks[i + 2]))]
            i += 3
        elif t == "L":
            cur.append((float(toks[i + 1]), float(toks[i + 2])))
            i += 3
        elif t == "Z":
            if len(cur) > 2:
                out.append((cur, True))
            cur = []
            i += 1
        else:  # toạ độ tiếp theo không có chữ lệnh: coi như L
            cur.append((float(t), float(toks[i + 1])))
            i += 2
    if len(cur) > 1:
        out.append((cur, False))
    # vòng kín viết bằng cách quay về điểm đầu (không có Z)
    fixed = []
    for pts, closed in out:
        if not closed and len(pts) > 3 and abs(pts[0][0] - pts[-1][0]) < 1e-6 and abs(pts[0][1] - pts[-1][1]) < 1e-6:
            fixed.append((pts[:-1], True))
        else:
            fixed.append((pts, closed))
    return fixed


def _matrix(text: str) -> list[list[float]]:
    return json.loads(text)


def parse_svg(svg: bytes, ifc_path: str | Path, storey_ids: dict[str, str] | None = None) -> list[View]:
    """Tách SVG thành các hình chiếu; toạ độ nét đổi về mét trên mặt phẳng nhìn.

    storey_ids: GlobalId tầng → id tầng trong bản thiết kế (mặc định dùng tên tầng).
    """
    f = ifcopenshell.open(str(ifc_path))
    tag_of = {e.GlobalId: (e.Tag or "") for e in f.by_type("IfcElement")}
    storeys = {s.GlobalId: (storey_ids or {}).get(s.GlobalId, s.Name) for s in f.by_type("IfcBuildingStorey")}
    root = ET.fromstring(svg)
    views: list[View] = []
    for g in root.iter(NS + "g"):
        cls = g.get("class", "")
        if cls not in ("IfcBuildingStorey", "section"):
            continue
        plane = _matrix(g.get(IFC + "plane"))
        m3 = _matrix(g.get(IFC + "matrix3"))
        u_axis = tuple(plane[r][0] for r in range(3))
        v_axis = tuple(plane[r][1] for r in range(3))
        origin = tuple(plane[r][3] for r in range(3))
        name = g.get(IFC + "name") or ""
        label = ""
        if cls == "IfcBuildingStorey":
            kind, storey = "plan", storeys.get(g.get(IFC + "guid", ""))
        elif name.startswith("Elevation MC-"):  # camera mặt cắt (add_cameras)
            kind, storey, label = "section", None, name.removeprefix("Elevation MC-")
        else:
            kind, storey = ("elevation" if name.startswith("Elevation") else "section"), None
        view = View(key="", kind=kind, name=name, origin=origin, u_axis=u_axis, v_axis=v_axis, storey=storey,
                    label=label)
        _collect(g, view, _paper_to_m(m3), tag_of, projection=False, ifc_class="", tag="")
        view.key = _key(view)
        views.append(view)
    return views


def _paper_to_m(m3: list[list[float]]):
    """mm trên giấy (y hướng xuống) → mét trên mặt phẳng nhìn (v hướng lên)."""
    sx, ox, sy, oy = m3[0][0], m3[0][2], m3[1][1], m3[1][2]

    def to_m(p: V2) -> V2:
        return (round((p[0] - ox) / sx, 5), round((oy - p[1]) / sy, 5))

    return to_m


def _collect(el, view: View, to_m, tag_of, projection: bool, ifc_class: str, tag: str) -> None:
    cls = el.get("class", "")
    if cls == "projection":
        projection = True
    elif cls.startswith("Ifc") and cls != "IfcBuildingStorey":
        ifc_class = cls
        tag = tag_of.get(el.get(IFC + "guid", ""), "")
    if el.tag == NS + "path":
        for pts, closed in _polylines(el.get("d", "")):
            view.strokes.append(Stroke([to_m(p) for p in pts], closed, not projection, ifc_class, tag))
    for ch in el:
        if ch.tag == NS + "g" and ch.get("class", "") in ("IfcBuildingStorey", "section"):
            continue
        _collect(ch, view, to_m, tag_of, projection, ifc_class, tag)


def _key(v: View) -> str:
    if v.kind == "plan":
        return f"mb_{v.storey}"
    u = v.u_axis
    side = {(1, 0): "truoc", (-1, 0): "sau", (0, 1): "phai", (0, -1): "trai"}[(round(u[0]), round(u[1]))]
    if v.kind == "elevation":
        return f"md_{side}"
    if v.label:
        return f"mc_{v.label.lower()}"
    # mặt cắt: u dọc theo x là cắt ngang nhà (mặt phẳng y = const), dọc theo y là cắt dọc nhà
    return "mc_ngang" if abs(u[0]) > 0.5 else "mc_doc"


def extract(ifc_path: str | Path, svg_cache: str | Path | None = None, storey_ids: dict[str, str] | None = None,
            cuts=(), bounds: Bounds | None = None) -> list[View]:
    """Chạy lõi vẽ rồi tách hình chiếu. Có `svg_cache` thì lưu SVG ở đó (mặt cắt X ở `<tên>-mc-X.svg`) và lần sau
    đọc lại thay vì vẽ lại (chỉ để thử nhanh; xoá file khi mô hình hoặc chỗ cắt đổi)."""
    cache = Path(svg_cache) if svg_cache else None
    files = [cache] + [cache.with_name(f"{cache.stem}-mc-{c.label}.svg") for c in cuts] if cache else []
    if files and all(p.exists() for p in files):
        svgs = [p.read_bytes() for p in files]
    else:
        svgs = run_draw(ifc_path, cuts, bounds)
        for p, svg in zip(files, svgs, strict=False):
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(svg)
    return [v for svg in svgs for v in parse_svg(svg, ifc_path, storey_ids)]
