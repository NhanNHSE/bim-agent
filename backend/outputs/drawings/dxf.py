"""Xuất bộ bản vẽ ra DXF (ezdxf): đơn vị mm, tỉ lệ 1:1 trong model space, lớp theo loại cấu kiện.

Các hình chiếu đặt cạnh nhau, mỗi tờ một hàng (giống bản PDF). Chữ, kích thước, cao độ đặt với cỡ đã nhân tỉ lệ
của tờ, nên in ra theo tỉ lệ đó sẽ đúng cỡ chữ trên PDF.
"""

from __future__ import annotations

from pathlib import Path

import ezdxf
from ezdxf.enums import TextEntityAlignment

from backend.outputs.drawings.elements import Dim, Panel, merged_fills, text_width
from backend.outputs.drawings.sheet import Sheet

# lớp: (màu ACI, độ dày nét theo 1/100 mm, kiểu nét)
CLASS_LAYER = {
    "IfcWall": "TUONG", "IfcColumn": "COT", "IfcBeam": "DAM", "IfcSlab": "SAN", "IfcStair": "THANG",
    "IfcDoor": "CUA-DI", "IfcWindow": "CUA-SO", "IfcRoof": "MAI", "IfcRailing": "LAN-CAN",
    "IfcCovering": "PHAO-CHI", "IfcFooting": "MONG", "IfcCurtainWall": "VACH-KINH", "IfcMember": "VACH-KINH",
    "IfcPlate": "VACH-KINH", "IfcShadingDevice": "LAM", "IfcGeographicElement": "CAY-XANH", "IfcRamp": "DOC-XE",
}
LAYERS = {
    **{f"CAT-{v}": (7, 50, "CONTINUOUS") for v in CLASS_LAYER.values()},
    "CAT-KHAC": (7, 30, "CONTINUOUS"),
    "CAT-CUA-DI": (4, 30, "CONTINUOUS"),
    "CAT-CUA-SO": (4, 30, "CONTINUOUS"),
    "CAT-PHAO-CHI": (8, 25, "CONTINUOUS"),
    "CAT-VACH-KINH": (4, 25, "CONTINUOUS"),
    "CAT-LAM": (8, 25, "CONTINUOUS"),
    "CAT-CAY-XANH": (3, 18, "CONTINUOUS"),
    "CUA-DI-MO": (4, 18, "CONTINUOUS"),
    "NHIN": (8, 13, "CONTINUOUS"),
    "TO-TUONG": (254, 0, "CONTINUOUS"),
    "TO-BETONG": (8, 0, "CONTINUOUS"),
    "TRUC": (1, 13, "DASHDOT"),
    "KHUAT": (8, 18, "DASHED"),
    "BANG": (7, 18, "CONTINUOUS"),
    "RANH-DAT": (3, 25, "DASHDOT"),
    "MAT-DAT": (7, 70, "CONTINUOUS"),
    "KICH-THUOC": (2, 13, "CONTINUOUS"),
    "CAO-DO": (2, 13, "CONTINUOUS"),
    "CHU": (7, 18, "CONTINUOUS"),
    "KY-HIEU": (1, 50, "CONTINUOUS"),
}
GAP_MM = 6000.0  # khoảng hở giữa các hình chiếu, mm thật


def _layer(style: str, ifc_class: str) -> str:
    if style.startswith("cut"):
        return "CAT-" + CLASS_LAYER.get(ifc_class, "KHAC")
    return {"proj": "NHIN", "site": "RANH-DAT", "ground": "MAT-DAT", "marker": "KY-HIEU", "arrow": "KY-HIEU",
            "door_leaf": "CUA-DI-MO", "door_arc": "CUA-DI-MO", "axis": "TRUC", "hidden": "KHUAT", "table": "BANG",
            "slope": "KY-HIEU", "anno": "CHU", "rail": "NHIN"}.get(style, "NHIN")


def _setup(doc) -> None:
    doc.header["$INSUNITS"] = 4  # mm
    doc.header["$MEASUREMENT"] = 1
    doc.header["$LWDISPLAY"] = 1
    for name, (color, lw, lt) in LAYERS.items():
        lay = doc.layers.add(name, color=color, linetype=lt)
        if lw:
            lay.dxf.lineweight = lw
    if "BIM" not in doc.styles:
        doc.styles.add("BIM", font="arial.ttf")
    ds = doc.dimstyles.new("KT")
    ds.dxf.dimtsz = 1.0  # gạch chéo thay mũi tên
    ds.dxf.dimtxt = 1.8
    ds.dxf.dimexe = 1.4
    ds.dxf.dimexo = 0.0
    ds.dxf.dimdle = 1.4
    ds.dxf.dimgap = 0.8
    ds.dxf.dimdec = 0
    ds.dxf.dimtad = 1  # chữ phía trên đường kích thước
    ds.dxf.dimtih = 0
    ds.dxf.dimtoh = 0
    ds.dxf.dimtxsty = "BIM"
    ds.dxf.dimlfac = 1.0
    ds.dxf.dimclrd = 2
    ds.dxf.dimclre = 2


def _panel(msp, sh: Sheet, p: Panel, off: tuple[float, float]) -> None:
    s = p.denom  # mm giấy → mm thật

    def P(q):
        return (q[0] * 1000 + off[0], q[1] * 1000 + off[1])

    for style, rings in merged_fills(p):
        h = msp.add_hatch(color=256, dxfattribs={"layer": "TO-BETONG" if style == "cut_conc" else "TO-TUONG"})
        if style == "cut_wall":
            h.set_pattern_fill("ANSI31", scale=s * 0.15)
        for i, ring in enumerate(rings):
            h.paths.add_polyline_path([P(q) for q in ring], is_closed=True, flags=1 if i == 0 else 0)
    for poly in p.polys:
        layer = _layer(poly.style, poly.ifc_class)
        pts = [P(q) for q in poly.pts]
        if poly.style == "arrow":
            h = msp.add_hatch(color=256, dxfattribs={"layer": layer})
            h.paths.add_polyline_path(pts, is_closed=True)
            continue
        attribs = {"layer": layer}
        if poly.style == "site":
            attribs["ltscale"] = s * 0.5
        elif poly.style in ("axis", "hidden"):
            attribs["ltscale"] = s * 0.25
        msp.add_lwpolyline(pts, close=poly.closed, dxfattribs=attribs)
    for t in p.texts:
        align = {"left": TextEntityAlignment.MIDDLE_LEFT, "right": TextEntityAlignment.MIDDLE_RIGHT}.get(
            t.ha, TextEntityAlignment.MIDDLE_CENTER)
        msp.add_text(t.text, height=t.size * s, dxfattribs={"layer": "CHU", "style": "BIM"}).set_placement(
            P(t.pos), align=align)
    for d in p.dims:
        _dim(msp, d, P, s)
    for b in p.bubbles:
        msp.add_circle(P(b.pos), b.r * s, dxfattribs={"layer": "TRUC"})
        msp.add_text(b.text, height=(2.4 if len(b.text) < 3 else 1.9) * s,
                     dxfattribs={"layer": "TRUC", "style": "BIM"}).set_placement(
            P(b.pos), align=TextEntityAlignment.MIDDLE_CENTER)
    for lv in p.levels:
        x, y = P((lv.u, lv.v))
        x0, _ = P((lv.u_from, lv.v))
        h = -2 if lv.below else 2
        msp.add_lwpolyline([(x0, y), (x + 13 * s, y)], dxfattribs={"layer": "CAO-DO"})
        msp.add_lwpolyline([(x, y), (x - 1.3 * s, y + h * s), (x + 1.3 * s, y + h * s)], close=True,
                           dxfattribs={"layer": "CAO-DO"})
        msp.add_text(lv.label, height=1.8 * s, dxfattribs={"layer": "CAO-DO", "style": "BIM"}).set_placement(
            (x + 2 * s, y + (-0.7 if lv.below else 0.7) * s),
            align=TextEntityAlignment.TOP_LEFT if lv.below else TextEntityAlignment.BOTTOM_LEFT)


def _dim(msp, d: Dim, P, s: float) -> None:
    reach = 3.2 / 1000 * s  # chân đường gióng: 3,2 mm giấy về phía công trình
    if d.horizontal:
        p1, p2, base, angle = P((d.a, d.at + reach)), P((d.b, d.at + reach)), P((d.a, d.at)), 0
    else:
        p1, p2, base, angle = P((d.at + reach, d.a)), P((d.at + reach, d.b)), P((d.at, d.a)), 90
    loc = None
    if d.dat:  # đoạn ngắn: đặt chữ số như bản PDF (ra ngoài đầu đoạn, hoặc bên kia đường kích thước)
        length = abs(d.b - d.a) * 1000
        shift = d.dat * (length / 2 + (text_width(d.label, 1.8) / 2 + 1.8) * s) if abs(d.dat) == 1 else 0.0
        ben = (-1.7 if d.dat == 2 else 1.7) * s
        mx, my = (p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2
        loc = (mx + shift, base[1] + ben) if d.horizontal else (base[0] - ben, my + shift)
    dim = msp.add_linear_dim(base=base, location=loc, p1=p1, p2=p2, angle=angle, dimstyle="KT", text=d.text or "<>",
                             override={"dimscale": s}, dxfattribs={"layer": "KICH-THUOC"})
    dim.render()


def write_dxf(sheets: list[Sheet], path: str | Path, project: str) -> Path:
    doc = ezdxf.new("R2018", setup=True)
    _setup(doc)
    msp = doc.modelspace()
    y_top = 0.0
    for sh in sheets:
        s = max(p.denom for p in sh.panels)  # chữ tên tờ theo hình thu nhỏ nhiều nhất
        boxes = sh.boxes
        height = max((b[3] - b[1]) * 1000 for b in boxes)
        x = 0.0
        for p, b in zip(sh.panels, boxes, strict=True):
            off = (x - b[0] * 1000, y_top - height - b[1] * 1000)
            _panel(msp, sh, p, off)
            cx = x + (b[2] - b[0]) * 500
            msp.add_text(f"{p.title}  -  TỈ LỆ 1:{p.denom}" if p.co_ti_le else p.title, height=3.0 * p.denom,
                         dxfattribs={"layer": "CHU", "style": "BIM"}).set_placement(
                (cx, y_top - height - 8 * p.denom), align=TextEntityAlignment.TOP_CENTER)
            x += (b[2] - b[0]) * 1000 + GAP_MM
        msp.add_text(f"{sh.number}  {sh.title.upper()}  ({project})", height=4.0 * s,
                     dxfattribs={"layer": "CHU", "style": "BIM"}).set_placement(
            (0, y_top + 4 * s), align=TextEntityAlignment.BOTTOM_LEFT)
        y_top -= height + 30 * s + GAP_MM
    path = Path(path)
    doc.saveas(path, encoding="utf-8")
    return path
