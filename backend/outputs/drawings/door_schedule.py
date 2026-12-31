"""Tên loại cửa và tờ thống kê cửa.

Cửa cùng mẫu và cùng kích thước là một loại, mang một tên: D1, D2… (cửa đi), S1, S2… (cửa sổ), VK1… (vách kính khổ
lớn), đánh số theo thứ tự gặp từ tầng dưới lên. Tên đó in cạnh cửa trên mặt bằng. Tờ thống kê vẽ hình từng loại (chiếu
thẳng từ hình 3D của cửa, nhìn từ ngoài) và bảng số lượng theo tầng.
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field

from backend.building.assembly.assembler import Assembly
from backend.building.geometry.mesh import Mesh
from backend.building.model import Element, MeshItem
from backend.number_format import fixed
from backend.outputs.drawings.elements import Bubble, Dim, Panel, Poly, Text, text_width, wrap_text

LEAF_NAMES = {
    ("cua_so", "vom"): "Cửa sổ kính, đỉnh vòm bán nguyệt", ("cua_so", "vom_thap"): "Cửa sổ kính, đỉnh vòm thấp",
    ("cua_so", "chu_nhat"): "Cửa sổ kính", ("cua_so", "mat_kinh"): "Vách kính khổ lớn",
    ("cua_di", "vom_go"): "Cửa đi gỗ 2 cánh, ô kính vòm", ("cua_di", "go"): "Cửa đi gỗ pano",
    ("cua_di", "kinh"): "Cửa đi kính, khung nhôm", ("cua_di", "vom_kinh"): "Cửa đi kính, đỉnh vòm",
    ("cua_di", "thang_may"): "Cửa tầng thang máy", ("cua_di", "buc_ban"): "Cửa bức bàn gỗ",
    ("cua_di", "cuon"): "Cửa cuốn thép",
}


@dataclass
class DoorType:
    ten: str  # D1, S2, VK1
    mo_ta: str
    rong: float
    cao: float
    be: list[float] = field(default_factory=list)  # các cao bệ gặp trong nhà
    so: Counter[str] = field(default_factory=Counter)  # id tầng → số bộ
    mau: Element | None = None  # một cửa của loại này, để vẽ hình

    @property
    def tong(self) -> int:
        return sum(self.so.values())

    @property
    def dien_tich(self) -> float:
        """Rộng × cao × số bộ (phần vòm tính đủ hình chữ nhật, như bảng khối lượng)."""
        return self.rong * self.cao * self.tong


def door_types(asm: Assembly) -> tuple[list[DoorType], dict[str, str]]:
    """(các loại cửa đi, rồi cửa sổ, rồi vách kính; id cửa → tên loại). Chỉ gồm cửa đã dựng được trong mô hình."""
    els = {e.id: e for e in asm.model.elements if e.ifc_class in ("IfcDoor", "IfcWindow")}
    kinds: dict[tuple, DoorType] = {}
    ten: dict[str, str] = {}
    n: Counter[str] = Counter()
    for t in asm.bt.tang:
        for c in asm.bt.cua:
            e = els.get(c.id)
            if e is None or asm.rooms[c.phong].tang != t.id:
                continue
            key = (c.loai, c.mau, round(c.rong_m, 3), round(c.cao_m, 3), "vach_kinh" in e.props)
            if key not in kinds:
                dau = "D" if c.loai == "cua_di" else "VK" if c.mau == "mat_kinh" else "S"
                n[dau] += 1
                mo_ta = LEAF_NAMES.get((c.loai, c.mau), e.name)
                if "vach_kinh" in e.props:
                    mo_ta = "Cửa đi kính lắp trong vách kính"
                kinds[key] = DoorType(f"{dau}{n[dau]}", mo_ta, c.rong_m, c.cao_m, mau=e)
            k = kinds[key]
            k.so[t.id] += 1
            if round(c.sill, 3) not in k.be:
                k.be.append(round(c.sill, 3))
            ten[c.id] = k.ten
    order = {"D": 0, "S": 1, "V": 2}
    return sorted(kinds.values(), key=lambda k: (order[k.ten[0]], int(k.ten.lstrip("DSVK")))), ten


# ───────────────────────── hình cửa ─────────────────────────


def _normal(m: Mesh, f) -> tuple[float, float, float]:
    x = y = z = 0.0
    pts = [m.verts[i] for i in f]
    for a, b in zip(pts, pts[1:] + pts[:1], strict=True):
        x += (a[1] - b[1]) * (a[2] + b[2])
        y += (a[2] - b[2]) * (a[0] + b[0])
        z += (a[0] - b[0]) * (a[1] + b[1])
    n = math.sqrt(x * x + y * y + z * z)
    return (x / n, y / n, z / n) if n > 1e-12 else (0.0, 0.0, 0.0)


def door_figure(e: Element) -> list[Poly]:
    """Nét thấy của cửa nhìn thẳng từ phía ngoài (trục y của cửa đi vào nhà), toạ độ: x từ tâm cửa, y từ chân cửa."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    groups: dict[tuple[float, str], list[Polygon]] = {}
    for it in e.items:
        if not isinstance(it, MeshItem):
            continue
        for f in it.mesh.faces:
            if _normal(it.mesh, f)[1] > -0.05:  # chỉ mặt quay ra ngoài
                continue
            pts = [it.mesh.verts[i] for i in f]
            g = Polygon([(p[0], p[2]) for p in pts])
            if not g.is_valid:
                g = g.buffer(0)
            if g.area > 1e-8:
                groups.setdefault((round(sum(p[1] for p in pts) / len(pts), 3), it.style), []).append(g)
    out: list[Poly] = []
    che = Polygon()
    for key in sorted(groups):  # từ gần tới xa: phần sau bị phần trước che thì bỏ
        g = unary_union(groups[key]).buffer(1e-5)
        thay = g.difference(che)
        che = che.union(g)
        for part in getattr(thay, "geoms", [thay]):
            if part.geom_type != "Polygon" or part.buffer(-0.002).is_empty:
                continue
            part = part.simplify(5e-4)
            out += [Poly([(x, y) for x, y in r.coords[:-1]], True, "cut" if r is part.exterior else "proj", e.ifc_class)
                    for r in (part.exterior, *part.interiors)]
    return out


# ───────────────────────── tờ thống kê ─────────────────────────

AREA_W, AREA_H = 312.0, 246.0  # vùng dùng được trên tờ A3 (mm)
ROW_H = 6.6  # chiều cao một dòng bảng
GAP = 10.0
CELL_TOP, CELL_BOTTOM = 4.0, 25.0  # chỗ quanh hình cửa: trên; dưới (kích thước, tên, số bộ)
CELL_LEFT, CELL_RIGHT = 15.0, 5.0


def _storey_label(ten: str, tid: str) -> str:
    w = ten.split()
    if len(w) == 2 and w[0].lower() == "tầng":
        return f"T{w[1]}"
    if w and w[0].lower() == "tum":
        return "Tum"
    return tid if len(tid) <= 6 else tid[:6]


def _figure_rows(ds: list[DoorType], denom: int) -> list[tuple[list[tuple[DoorType, float]], float, float]]:
    """Xếp hình cửa thành hàng: [(các (loại, bề rộng ô mm)), tổng rộng, cao]."""
    mm = 1000 / denom
    rows: list[tuple[list[tuple[DoorType, float]], float, float]] = []
    for k in ds:
        w = max(k.rong * mm, 14.0) + CELL_LEFT + CELL_RIGHT
        h = k.cao * mm + CELL_TOP + CELL_BOTTOM
        if rows and rows[-1][1] + w <= AREA_W:
            items, rw, rh = rows[-1]
            rows[-1] = ([*items, (k, w)], rw + w, max(rh, h))
        else:
            rows.append(([(k, w)], w, h))
    return rows


def _draw_row(p: Panel, row, y_tren: float, k: float) -> None:
    items, rw, rh = row
    x = (AREA_W - rw) / 2
    chan = y_tren - rh + CELL_BOTTOM  # chân cửa thẳng hàng
    for loai, w in items:
        cx, y0 = (x + CELL_LEFT + (w - CELL_LEFT - CELL_RIGHT) / 2) * k, chan * k
        p.polys += [Poly([(cx + a, y0 + b) for a, b in q.pts], q.closed, q.style, q.ifc_class)
                    for q in door_figure(loai.mau)]
        x0, x1 = cx - loai.rong / 2, cx + loai.rong / 2
        p.dims += [Dim(x0, x1, y0 - 7 * k, True), Dim(y0, y0 + loai.cao, x0 - 7 * k, False)]
        p.bubbles.append(Bubble((cx, y0 - 14.5 * k), loai.ten, 4.0))
        p.texts.append(Text((cx, y0 - 21 * k), f"{loai.tong} bộ", 1.8))
        x += w


def _table(p: Panel, ds: list[DoorType], tang: list[tuple[str, str]], y_tren: float, k: float, tong: bool,
           tat_ca: list[DoorType]) -> None:
    """Bảng thống kê; `tong` thêm dòng cộng của mọi loại (`tat_ca`) ở cuối."""
    w_t = min(13.0, 104.0 / max(len(tang), 1))
    cols = [("KÝ HIỆU", 18.0), ("LOẠI CỬA", 74.0), ("RỘNG × CAO (mm)", 32.0), ("BỆ CỬA (mm)", 28.0),
            *[(ten, w_t) for _, ten in tang], ("TỔNG", 16.0), ("DIỆN TÍCH (m²)", 28.0)]
    rong = sum(w for _, w in cols)
    x0 = (AREA_W - rong) / 2
    rows: list[tuple[list[str], bool]] = [([c for c, _ in cols], True)]
    for d in ds:
        be = " / ".join(f"{round(b * 1000)}" for b in sorted(d.be))
        so = [str(d.so[t]) if d.so[t] else "–" for t, _ in tang]
        rows.append(([d.ten, d.mo_ta, f"{round(d.rong * 1000)} × {round(d.cao * 1000)}", be, *so, str(d.tong),
                      fixed(d.dien_tich, 2)], False))
    if tong:
        rows.append((["", "Cộng", "", "", *[str(sum(d.so[t] for d in tat_ca) or "–") for t, _ in tang],
                      str(sum(d.tong for d in tat_ca)), fixed(sum(d.dien_tich for d in tat_ca), 2)], True))
    n = len(rows)

    def line(a, b) -> None:
        p.polys.append(Poly([(a[0] * k, a[1] * k), (b[0] * k, b[1] * k)], False, "table"))

    for r in range(n + 1):
        line((x0, y_tren - r * ROW_H), (x0 + rong, y_tren - r * ROW_H))
    x = x0
    line((x0, y_tren), (x0, y_tren - n * ROW_H))
    for j, (_, w) in enumerate(cols):
        for r, (cells, dam) in enumerate(rows):
            y = y_tren - (r + 0.5) * ROW_H
            size = 1.7
            while text_width(cells[j], size, dam) > w - 1.6 and size > 1.0:
                size -= 0.1
            trai = j == 1
            p.texts.append(Text(((x + (2.0 if trai else w / 2)) * k, y * k), cells[j], round(size, 2),
                                ha="left" if trai else "center", bold=dam or j == 0))
        x += w
        line((x, y_tren), (x, y_tren - n * ROW_H))


FOOTNOTE = ("Kích thước là lỗ mở của cửa trên tường. Hình vẽ nhìn từ phía ngoài. Diện tích tính rộng × cao, phần vòm "
            "tính đủ hình chữ nhật. Chiều mở và phụ kiện do bên làm cửa chốt lại.")


def door_sheets(ds: list[DoorType], asm: Assembly) -> list[tuple[str, Panel]]:
    """[(tên tờ, hình)]: các hàng hình cửa rồi tới bảng; bảng nằm chung tờ cuối nếu còn chỗ."""
    if not ds:
        return []
    vua = max(d.cao for d in ds) <= 3.6 and max(d.rong for d in ds) <= 5.0
    denom = 50 if vua else 100
    k = denom / 1000
    tang = [(t.id, _storey_label(t.ten, t.id)) for t in asm.bt.tang if any(d.so[t.id] for d in ds)]
    trang: list[list] = []
    for row in _figure_rows(ds, denom):
        if trang and sum(r[2] for r in trang[-1]) + row[2] <= AREA_H:
            trang[-1].append(row)
        else:
            trang.append([row])

    def panel(title: str, ti_le: bool) -> Panel:
        return Panel("cua", title, None, scales=(denom,), co_ti_le=ti_le)

    out: list[tuple[str, Panel]] = []
    con = 0.0
    for rows in trang:
        p = panel("HÌNH CÁC LOẠI CỬA", True)
        y = AREA_H
        for row in rows:
            _draw_row(p, row, y, k)
            y -= row[2]
        con = y
        out.append(("Hình các loại cửa", p))
    lines = wrap_text(FOOTNOTE, 1.7, False, 260.0)
    ghi = 4.0 + 3.2 * len(lines)

    def ghi_chu(p: Panel, y: float) -> None:
        for i, t in enumerate(lines):
            p.texts.append(Text((AREA_W / 2 * k, (y - 5.0 - 3.2 * i) * k), t, 1.7))

    if con - GAP - (len(ds) + 2) * ROW_H - ghi >= 0:
        _, p = out[-1]
        p.title = "BẢNG THỐNG KÊ CỬA"
        _table(p, ds, tang, con - GAP, k, True, ds)
        ghi_chu(p, con - GAP - (len(ds) + 2) * ROW_H)
        out[-1] = ("Thống kê cửa", p)
        return out
    moi = int((AREA_H - ghi) // ROW_H) - 2
    for i in range(0, len(ds), moi):
        phan, cuoi = ds[i:i + moi], i + moi >= len(ds)
        p = panel("BẢNG THỐNG KÊ CỬA", False)
        _table(p, phan, tang, AREA_H, k, cuoi, ds)
        if cuoi:
            ghi_chu(p, AREA_H - (len(phan) + 2) * ROW_H)
        out.append(("Thống kê cửa", p))
    return out
