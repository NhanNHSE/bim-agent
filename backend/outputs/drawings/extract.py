"""Chạy lõi vẽ ifcopenshell.draw trên file IFC và đổi SVG của nó về nét vẽ theo toạ độ mét của từng hình chiếu.

Mỗi hình một lượt (`DrawingPass`), mỗi lượt một tiến trình riêng, chạy vài lượt cùng lúc: mặt bằng mọi tầng (lõi vẽ
tự cắt), 4 mặt đứng, mặt bằng mái nhìn từ trên, mặt cắt đặt ở chỗ do planes.py chọn, và mặt cắt dọc từng thang do
stair_groups.py đặt (chỉ giữ các cấu kiện quanh buồng thang). Trừ mặt bằng, các hình đều vẽ
bằng "camera" (IfcAnnotation ObjectType DRAWING, thân là hộp kéo theo hướng nhìn) thêm vào bản sao IFC trong bộ nhớ;
bản 0.9.0.post1 không cho gọi addDrawing từ Python. Mỗi lượt chỉ một camera: khi có nhiều camera, cấu kiện nằm trước
mặt phẳng của camera này cũng mất khỏi hình của camera kia.

Mỗi nhóm hình chiếu trong SVG có `ifc:plane` (trục và gốc của mặt phẳng nhìn, toạ độ mô hình) và `ifc:matrix3` (mét →
mm trên giấy). Ở đây đổi ngược mm giấy về mét trên mặt phẳng nhìn: u sang phải, v lên trên. Ghi chú, dàn trang và
xuất file làm ở các module khác, trên toạ độ mét này.

Bỏ móng (IfcFooting): mặt bằng không có mặt đất nên móng lộ ra quanh nhà.

Lỗi đã biết của bản 0.9.0.post1: `cells=True` (tô vùng cắt) văng AttributeError, nên tắt và tự tô vòng kín.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path

import ifcopenshell

from backend.paths import ROOT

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
    tag: str  # id cấu kiện trong bản thiết kế (Tag), "" nếu không có


@dataclass
class View:
    key: str  # "mb_T1", "md_truoc", "mc_a", "mai", "ct_1"
    kind: str  # "plan" | "elevation" | "section" | "roof" | "stair"
    name: str  # tên do ifcopenshell.draw đặt
    origin: tuple[float, float, float]
    u_axis: tuple[float, float, float]
    v_axis: tuple[float, float, float]
    strokes: list[Stroke] = field(default_factory=list)
    storey: str | None = None  # id tầng (mặt bằng)
    label: str = ""  # "A", "B" với mặt cắt nhà, "1", "2" với mặt cắt thang

    def to_view(self, p: tuple[float, float, float]) -> V2:
        d = [p[i] - self.origin[i] for i in range(3)]
        return (sum(d[i] * self.u_axis[i] for i in range(3)), sum(d[i] * self.v_axis[i] for i in range(3)))

    def bounds(self, cut_only: bool = False) -> tuple[float, float, float, float]:
        pts = [p for s in self.strokes if s.cut or not cut_only for p in s.pts]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return min(xs), min(ys), max(xs), max(ys)


EXCLUDE = "IfcOpeningElement,IfcSpace,IfcFooting"
# nhìn từ trên xuống: bỏ cấu kiện luôn nằm dưới sàn, dưới mái để vẽ nhanh hơn
EXCLUDE_ROOF = EXCLUDE + ",IfcDoor,IfcWindow,IfcBeam,IfcStair"
CAMERA_TYPE = "DRAWING"
MAX_PARALLEL = max(1, min(4, (os.cpu_count() or 4) // 3))  # số lượt chạy cùng lúc; chừa máy cho việc khác
Bounds = tuple[float, float, float, float, float, float]  # x0, y0, z0, x1, y1, z1
V3 = tuple[float, float, float]


class DrawingError(RuntimeError):
    """Một lượt lõi vẽ hỏng."""


@dataclass(frozen=True)
class Camera:
    """Gốc nằm trên mặt phẳng nhìn, trục z ngược hướng nhìn, trục x sang phải; nhìn thấy hộp rộng × cao × sâu."""

    goc: V3
    z: V3
    x: V3
    rong: float
    cao: float
    sau: float


@dataclass(frozen=True)
class DrawingPass:
    ten: str  # "mb" (mặt bằng mọi tầng) | "md-truoc"... | "mc-A"... | "mai" | "ct-1"...
    camera: Camera | None = None
    giu: tuple[str, ...] | None = None  # chỉ vẽ các cấu kiện (Tag) này; None là vẽ hết

    @staticmethod
    def from_dict(d: dict) -> DrawingPass:
        cam = d.get("camera")
        giu = d.get("giu")
        return DrawingPass(d["ten"], Camera(**{k: tuple(v) if isinstance(v, list) else v for k, v in cam.items()})
                           if cam else None, None if giu is None else tuple(giu))


def drawing_passes(cuts, bounds: Bounds, roof: bool = True) -> list[DrawingPass]:
    """Các lượt vẽ, lượt lâu xếp trước để các tiến trình xong gần cùng lúc."""
    x0, y0, z0, x1, y1, z1 = bounds
    xc, yc, zc, w, d, h = (x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2, x1 - x0, y1 - y0, z1 - z0
    out = [
        DrawingPass("md-truoc", Camera((xc, y0, zc), (0.0, -1.0, 0.0), (1.0, 0.0, 0.0), w, h, d)),
        DrawingPass("md-phai", Camera((x1, yc, zc), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), d, h, w)),
        DrawingPass("md-trai", Camera((x0, yc, zc), (-1.0, 0.0, 0.0), (0.0, -1.0, 0.0), d, h, w)),
        DrawingPass("md-sau", Camera((xc, y1, zc), (0.0, 1.0, 0.0), (-1.0, 0.0, 0.0), w, h, d)),
        DrawingPass("mb"),
    ]
    for cut in cuts:
        if cut.axis == "y":  # nhìn về +y, bên phải là +x
            cam = Camera((xc, cut.pos, zc), (0.0, -1.0, 0.0), (1.0, 0.0, 0.0), w, h, y1 - cut.pos)
        else:  # nhìn về +x, bên phải là −y
            cam = Camera((cut.pos, yc, zc), (-1.0, 0.0, 0.0), (0.0, -1.0, 0.0), d, h, x1 - cut.pos)
        out.append(DrawingPass(f"mc-{cut.label}", cam))
    if roof:
        out.append(DrawingPass("mai", Camera((xc, yc, z1), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0), w, d, h)))
    return out


def _draw(f: ifcopenshell.file, exclude: str = EXCLUDE, **kw) -> bytes:
    import ifcopenshell.draw as draw

    s = draw.draw_settings(scale=1 / 100, cells=False, exclude_entities=exclude, **kw)
    svg = draw.main(s, [f])
    return svg if isinstance(svg, bytes) else svg.encode("utf-8")


def add_camera(f: ifcopenshell.file, ten: str, cam: Camera) -> None:
    import ifcopenshell.guid

    ctx = next(c for c in f.by_type("IfcGeometricRepresentationSubContext") if c.ContextIdentifier == "Body")
    storey = f.by_type("IfcBuildingStorey")[0]
    profile = f.createIfcRectangleProfileDef("AREA", None, f.createIfcAxis2Placement2D(
        f.createIfcCartesianPoint((0.0, 0.0)), None), cam.rong, cam.cao)
    solid = f.createIfcExtrudedAreaSolid(profile, f.createIfcAxis2Placement3D(
        f.createIfcCartesianPoint((0.0, 0.0, 0.0)), None, None), f.createIfcDirection((0.0, 0.0, -1.0)), cam.sau)
    rep = f.createIfcShapeRepresentation(ctx, "Body", "SweptSolid", [solid])
    placement = f.createIfcLocalPlacement(None, f.createIfcAxis2Placement3D(
        f.createIfcCartesianPoint(cam.goc), f.createIfcDirection(cam.z), f.createIfcDirection(cam.x)))
    e = f.createIfcAnnotation(ifcopenshell.guid.new(), None, f"CAM-{ten}", None, CAMERA_TYPE, placement,
                              f.createIfcProductDefinitionShape(None, None, [rep]))
    f.createIfcRelContainedInSpatialStructure(ifcopenshell.guid.new(), None, None, None, [e], storey)


def draw_pass(ifc_path: str | Path, luot: DrawingPass) -> bytes:
    """SVG thô của một lượt (chạy trong tiến trình này)."""
    f = ifcopenshell.open(str(ifc_path))
    if luot.giu is not None:
        giu = set(luot.giu)
        for e in f.by_type("IfcElement"):
            if (e.Tag or "") not in giu:
                e.Representation = None
    if luot.camera is None:
        return _draw(f, auto_floorplan=True, door_arcs=True)
    add_camera(f, luot.ten, luot.camera)
    return _draw(f, EXCLUDE_ROOF if luot.ten == "mai" else EXCLUDE, auto_floorplan=False,
                 drawing_object_type=CAMERA_TYPE)


def _run_pass(ifc_path: str | Path, out: Path, luot: DrawingPass) -> None:
    flags = subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS if sys.platform == "win32" else 0
    r = subprocess.run([sys.executable, "-m", "backend.outputs.drawings.extract_pass", str(Path(ifc_path).resolve()),
                        str(out.resolve()), json.dumps(asdict(luot))], cwd=ROOT, creationflags=flags,
                       env={**os.environ, "PYTHONIOENCODING": "utf-8"}, stdin=subprocess.DEVNULL,
                       capture_output=True, encoding="utf-8", errors="replace")
    if r.returncode != 0 or not out.exists():
        raise DrawingError(f"lõi vẽ hỏng ở lượt {luot.ten} (mã {r.returncode}): {r.stderr.strip()[-800:]}")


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
        else:  # camera (add_camera)
            ten = name.split("CAM-", 1)[-1]
            storey = None
            if ten.startswith("mc-"):
                kind, label = "section", ten.removeprefix("mc-")
            elif ten.startswith("ct-"):
                kind, label = "stair", ten.removeprefix("ct-")
            else:
                kind = "roof" if ten == "mai" else "elevation"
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
    if v.kind == "roof":
        return "mai"
    if v.kind == "stair":
        return f"ct_{v.label}"
    u = v.u_axis
    side = {(1, 0): "truoc", (-1, 0): "sau", (0, 1): "phai", (0, -1): "trai"}[(round(u[0]), round(u[1]))]
    if v.kind == "elevation":
        return f"md_{side}"
    return f"mc_{v.label.lower()}"


def extract(ifc_path: str | Path, cuts, bounds: Bounds, storey_ids: dict[str, str] | None = None,
            svg_cache: str | Path | None = None, roof: bool = True,
            more: list[DrawingPass] | None = None) -> list[View]:
    """Chạy các lượt vẽ (vài tiến trình cùng lúc) rồi tách hình chiếu; `more`: lượt vẽ thêm (mặt cắt thang). Có thư mục
    `svg_cache` thì lưu SVG từng lượt ở đó và lần sau đọc lại thay vì vẽ lại (chỉ để thử nhanh; xoá thư mục khi mô hình
    hoặc chỗ cắt đổi)."""
    luots = drawing_passes(cuts, bounds, roof) + (more or [])
    with tempfile.TemporaryDirectory(prefix="bim-ve-") as tmp:
        d = Path(svg_cache) if svg_cache else Path(tmp)
        d.mkdir(parents=True, exist_ok=True)
        files = {lu.ten: d / f"{lu.ten}.svg" for lu in luots}
        with ThreadPoolExecutor(MAX_PARALLEL) as pool:
            jobs = [pool.submit(_run_pass, ifc_path, files[lu.ten], lu) for lu in luots if not files[lu.ten].exists()]
            try:
                for j in jobs:
                    j.result()
            except DrawingError:
                pool.shutdown(wait=True, cancel_futures=True)
                raise
        return [v for f in files.values() for v in parse_svg(f.read_bytes(), ifc_path, storey_ids)]
