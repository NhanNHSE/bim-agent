"""Đo hình học từng cấu kiện trong file IFC bằng ifcopenshell.geom (toạ độ thế giới, đã trừ lỗ mở).

Với mỗi cấu kiện: thể tích, diện tích mặt hướng lên / xuống / đứng, diện tích mặt hướng lên theo kiểu bề mặt
(để tách mặt ngói khỏi diềm mái), và với tường: diện tích mặt ngoài và mặt trong.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.placement
import numpy as np

FLAT = 0.1  # |n_z| ≤ FLAT: mặt đứng
SKIP = ("IfcOpeningElement", "IfcSpace")


@dataclass
class Measured:
    tag: str
    ifc_class: str
    predefined: str | None
    name: str
    volume: float = 0.0
    up: float = 0.0  # mặt hướng lên (kể cả mặt dốc)
    down: float = 0.0  # mặt hướng xuống
    side: float = 0.0  # mặt đứng
    zmin: float = 0.0
    zmax: float = 0.0
    up_by_style: dict[str, float] = field(default_factory=dict)
    face_out: float = 0.0  # tường: mặt dài nằm trên đường gốc của tường (tường bao: mặt ngoài)
    face_in: float = 0.0  # tường: các mặt dài còn lại (tường bao: mặt trong; tường ngăn: cả hai mặt)
    face_long: float = 0.0  # tường, dầm: các mặt đứng chạy dọc trục (không tính hai đầu)


def _style_names(f: ifcopenshell.file) -> dict[int, str]:
    """id của IfcSurfaceStyleRendering → tên IfcSurfaceStyle (khoá vật liệu)."""
    out = {}
    for st in f.by_type("IfcSurfaceStyle"):
        for r in st.Styles or ():
            out[r.id()] = st.Name or ""
    return out


def measure_ifc(path: str | Path, threads: int = 2) -> dict[str, Measured]:
    """Đo mọi cấu kiện có hình (trừ lỗ mở, không gian). Khoá là Tag (= id cấu kiện trong bản thiết kế)."""
    f = ifcopenshell.open(str(path))
    styles = _style_names(f)
    s = ifcopenshell.geom.settings()
    s.set("use-world-coords", True)
    products = [e for e in f.by_type("IfcElement") if not any(e.is_a(c) for c in SKIP) and e.Representation]
    out: dict[str, Measured] = {}
    it = ifcopenshell.geom.iterator(s, f, threads, include=products)
    if not it.initialize():
        return out
    while True:
        sh = it.get()
        e = f.by_id(sh.id)
        out[e.Tag or e.GlobalId] = _measure(e, sh.geometry, styles)
        if not it.next():
            break
    order = [e.Tag or e.GlobalId for e in products]  # nhiều luồng trả về lộn xộn: xếp lại cố định
    return {tag: out[tag] for tag in order if tag in out}


def _measure(e, geo, styles: dict[int, str]) -> Measured:
    v = np.asarray(geo.verts, dtype=float).reshape(-1, 3)
    tri = np.asarray(geo.faces, dtype=int).reshape(-1, 3)
    a, b, c = v[tri[:, 0]], v[tri[:, 1]], v[tri[:, 2]]
    cross = np.cross(b - a, c - a)
    dbl = np.linalg.norm(cross, axis=1)
    area = dbl / 2
    n = np.divide(cross, dbl[:, None], out=np.zeros_like(cross), where=dbl[:, None] > 1e-12)
    nz = n[:, 2]
    up, down, side = nz > FLAT, nz < -FLAT, np.abs(nz) <= FLAT
    m = Measured(
        tag=e.Tag or e.GlobalId, ifc_class=e.is_a(), predefined=getattr(e, "PredefinedType", None),
        name=e.Name or "",
        volume=float(abs(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6)),
        up=float(area[up].sum()), down=float(area[down].sum()), side=float(area[side].sum()),
        zmin=float(v[:, 2].min()), zmax=float(v[:, 2].max()),
    )
    mats = [styles.get(_style_id(x.name), "") for x in geo.materials]
    ids = np.asarray(geo.material_ids, dtype=int)
    if len(ids) == len(tri) and mats:
        for k, name in enumerate(mats):
            sel = up & (ids == k)
            if sel.any():
                m.up_by_style[name] = m.up_by_style.get(name, 0.0) + float(area[sel].sum())
    if e.is_a("IfcWall") or e.is_a("IfcBeam"):
        mat = ifcopenshell.util.placement.get_local_placement(e.ObjectPlacement)
        xaxis, yaxis, origin = mat[:3, 0], mat[:3, 1], mat[:3, 3]
        long_face = side & (np.abs(n @ xaxis) < FLAT)
        m.face_long = float(area[long_face].sum())
        if e.is_a("IfcWall"):
            centre = (a + b + c) / 3
            on_base = np.abs((centre - origin) @ yaxis) < 1e-3
            m.face_out = float(area[long_face & on_base].sum())
            m.face_in = float(area[long_face & ~on_base].sum())
    return m


def _style_id(name: str) -> int:
    """'IfcSurfaceStyleRendering-123' → 123."""
    try:
        return int(name.rsplit("-", 1)[1])
    except (IndexError, ValueError):
        return -1
