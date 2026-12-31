"""Mô hình 3D cho trình xem trên trình duyệt: IFC → glb (glTF 2.0 nhị phân), không cần Blender.

Mỗi cấu kiện nhìn thấy được là một node: tên node = mã cấu kiện (Tag trong IFC, cũng là id trong bản thiết kế), `extras`
ghi tên, loại, tầng, vật liệu và thông số đã viết sẵn kiểu Việt để giao diện hiện khi người dùng bấm vào. Danh sách tầng
(theo cao độ) nằm ở `scenes[0].extras.tang` để lọc theo tầng.

Bỏ: lỗ mở, khối phòng (IfcSpace) và khung kết cấu tự sinh (nằm khuất trong tường, móng dưới đất), trừ cột, dầm
có `lo_ra = 1` (lộ ra ở hiên, hành lang hở, khung gỗ chùa) — giống luật của ảnh render. Toạ độ đổi từ IFC
(Z lên) sang glTF (Y lên): (x, y, z) → (x, z, −y), nên mặt trước nhà (phía đường, y nhỏ) quay về phía +Z. Không ghi pháp
tuyến: trình xem tô phẳng từng mặt (hợp với nhà cửa) và file nhỏ hơn. Chạy lại cho cùng một file.
"""

from __future__ import annotations

import json
import math
import os
import struct
from pathlib import Path
from typing import Any

import numpy as np

from backend.agent.session import replace_file
from backend.building.ifc_writer import PSET, PSET_STRUCTURE
from backend.number_format import trimmed

CLASS_NAMES = {"IfcWall": "Tường", "IfcSlab": "Sàn", "IfcRoof": "Mái", "IfcDoor": "Cửa đi", "IfcWindow": "Cửa sổ",
               "IfcColumn": "Cột", "IfcBeam": "Dầm", "IfcFooting": "Móng", "IfcStair": "Cầu thang",
               "IfcStairFlight": "Vế thang",
               "IfcRailing": "Lan can", "IfcCovering": "Lớp hoàn thiện", "IfcMember": "Thanh", "IfcPlate": "Tấm",
               "IfcOpeningElement": "Lỗ mở", "IfcSpace": "Phòng", "IfcCurtainWall": "Vách kính",
               "IfcShadingDevice": "Lam che nắng", "IfcGeographicElement": "Cây xanh", "IfcRamp": "Dốc xe",
               "IfcTransportElement": "Cầu trục"}
SKIP = ("IfcOpeningElement", "IfcSpace", "IfcFooting")
ARRAY_BUFFER, ELEMENT_ARRAY_BUFFER = 34962, 34963
FLOAT, USHORT, UINT = 5126, 5123, 5125


def property_rows(props: dict[str, Any]) -> list[list[str]]:
    """Thông số trong bộ thuộc tính của cấu kiện → các dòng [tên, giá trị] đọc được."""
    rows: list[list[str]] = []
    p = dict(props)
    if isinstance(p.get("tiet_dien"), str) and p["tiet_dien"]:  # thép hình: I750×250, C200×70
        rows.append(["Tiết diện", p["tiet_dien"]])
    if "rong_m" in p and "cao_m" in p:
        rows.append(["Rộng × cao", f"{trimmed(p.pop('rong_m'))} × {trimmed(p.pop('cao_m'))} m"])
    labels = [("be_cua_m", "Bệ cửa", " m"), ("rong_m", "Rộng", " m"), ("cao_m", "Cao", " m"), ("day_m", "Dày", " m"),
              ("dai_m", "Dài", " m"), ("duong_kinh_m", "Đường kính", " m"), ("doc_deg", "Độ dốc", "°"),
              ("vuon_m", "Vươn ra", " m"), ("sau_m", "Nhô ra", " m"), ("buoc_m", "Khoảng cách", " m"),
              ("dien_tich_m2", "Diện tích", " m²"), ("lui_m", "Cổ diêm lùi vào", " m"),
              ("co_diem_m", "Cổ diêm cao", " m"), ("dai_bo_m", "Dài bờ nóc, bờ dải", " m"),
              ("doc_phan_tram", "Độ dốc theo %", " %"), ("nhip_m", "Nhịp", " m"), ("kg_m", "Khối lượng", " kg/m"),
              ("cao_do_noc_m", "Cao độ nóc", " m"), ("cua_troi_dai_m", "Cửa trời dài", " m"),
              ("cua_troi_rong_m", "Cửa trời rộng", " m"), ("tai_trong_t", "Sức nâng", " tấn"),
              ("khau_do_m", "Khẩu độ", " m"), ("cao_ray_m", "Cao độ mặt ray", " m")]
    for key, label, unit in labels:
        if isinstance(p.get(key), int | float):
            rows.append([label, f"{trimmed(float(p[key]))}{unit}"])
    for key, label in (("so_lam", "Số lam"), ("so_bon", "Số bồn cây"), ("so_dau_dao", "Số đầu đao"),
                       ("nhip", "Chạy ở nhịp số")):
        if isinstance(p.get(key), int):
            rows.append([label, str(p[key])])
    if isinstance(p.get("khe_ho_m"), int | float):
        rows.append(["Khe hở con tiện", f"{round(float(p['khe_ho_m']) * 1000)} mm"])
    if p.get("chan_tang"):
        rows.append(["Chân cột", "kê chân tảng đá"])
    if isinstance(p.get("mau"), str) and p["mau"]:
        rows.append(["Mẫu", p["mau"].replace("_", " ")])
    return rows


def _material(el: Any) -> str:
    import ifcopenshell.util.element as ue

    mat = ue.get_material(el)
    if mat is None:
        return ""
    if mat.is_a("IfcMaterialConstituentSet"):
        names = [c.Material.Name for c in mat.MaterialConstituents or [] if c.Material]
        return ", ".join(dict.fromkeys(n for n in names if n))
    return getattr(mat, "Name", None) or ""


def _linear(c: float) -> float:
    """Màu sRGB (cách IFC và người thường ghi màu) → tuyến tính (glTF quy định baseColorFactor là tuyến tính)."""
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _color(m: Any) -> tuple[float, float, float, float]:
    d = getattr(m, "diffuse", None)
    rgb = tuple(d.components) if hasattr(d, "components") else tuple(d) if d is not None else (0.7, 0.7, 0.7)
    tr = getattr(m, "transparency", 0.0)
    tr = 0.0 if tr is None or (isinstance(tr, float) and math.isnan(tr)) else float(tr)
    return (*(round(_linear(float(c)), 4) for c in rgb[:3]), round(1.0 - tr, 4))  # type: ignore[return-value]


def _read_ifc(ifc: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Đọc IFC: (các tầng theo cao độ, các cấu kiện kèm lưới tam giác toạ độ thế giới)."""
    import ifcopenshell
    import ifcopenshell.geom
    import ifcopenshell.util.element as ue

    f = ifcopenshell.open(str(ifc))
    storeys = sorted(f.by_type("IfcBuildingStorey"), key=lambda s: float(s.Elevation or 0.0))
    tang = [{"ten": s.Name or "", "cao": round(float(s.Elevation or 0.0), 3)} for s in storeys]
    products = []
    for p in f.by_type("IfcProduct"):
        if p.is_a() in SKIP or not p.Representation or not p.is_a("IfcElement"):
            continue
        frame = ue.get_psets(p).get(PSET_STRUCTURE)
        if frame is not None and not frame.get("lo_ra"):
            continue
        products.append(p)
    out: list[dict[str, Any]] = []
    if not products:
        return tang, out
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    it = ifcopenshell.geom.iterator(settings, f, max(1, min(4, os.cpu_count() or 1)), include=products)
    if it.initialize():
        while True:
            shape = it.get()
            el = f.by_id(shape.id)
            g = shape.geometry
            verts = np.asarray(g.verts, dtype=np.float64).reshape(-1, 3)
            faces = np.asarray(g.faces, dtype=np.uint32).reshape(-1, 3)
            if len(faces):
                st = ue.get_container(el)
                psets = ue.get_psets(el)
                props = psets.get(PSET) or psets.get(PSET_STRUCTURE) or {}
                out.append({
                    "id": el.Tag or el.GlobalId, "ten": el.Name or "",
                            "loai": CLASS_NAMES.get(el.is_a(), el.is_a()[3:]),
                    "tang": st.Name if st is not None and st.is_a("IfcBuildingStorey") else "",
                    "vat_lieu": _material(el), "thong_so": property_rows({k: v for k, v in props.items() if k != "id"}),
                    "verts": verts, "faces": faces, "mat_ids": np.asarray(g.material_ids, dtype=np.int64),
                    "mau": [_color(m) for m in g.materials],
                })
            if not it.next():
                break
    order = {t["ten"]: i for i, t in enumerate(tang)}
    out.sort(key=lambda e: (order.get(e["tang"], -1), e["id"]))
    return tang, out


class _GlbWriter:
    def __init__(self) -> None:
        self.blob = bytearray()
        self.views: list[dict[str, Any]] = []
        self.accessors: list[dict[str, Any]] = []

    def add(self, arr: np.ndarray, target: int, comp: int, kind: str, bounds: bool = False) -> int:
        offset = len(self.blob)
        data = arr.tobytes()
        self.blob += data + b"\x00" * (-len(data) % 4)
        self.views.append({"buffer": 0, "byteOffset": offset, "byteLength": len(data), "target": target})
        acc: dict[str, Any] = {"bufferView": len(self.views) - 1, "componentType": comp, "count": int(arr.shape[0]),
                               "type": kind}
        if bounds:
            acc["min"] = [round(float(x), 4) for x in arr.min(axis=0)]
            acc["max"] = [round(float(x), 4) for x in arr.max(axis=0)]
        self.accessors.append(acc)
        return len(self.accessors) - 1


def write_glb(ifc: str | Path, out: str | Path) -> Path:
    """Ghi file glb cho trình xem 3D (ghi file tạm rồi thay, đọc dở không bao giờ thấy file hỏng)."""
    tang, elements = _read_ifc(Path(ifc))
    grey = (round(_linear(0.7), 4),) * 3 + (1.0,)
    keys = sorted({c for e in elements for c in e["mau"]} | {grey})
    mat_index = {k: i for i, k in enumerate(keys)}
    g = _GlbWriter()
    meshes, nodes = [], []
    for e in elements:
        v = e["verts"]
        pos = np.column_stack([v[:, 0], v[:, 2], -v[:, 1]]).astype(np.float32)  # Z lên → Y lên
        a_pos = g.add(pos, ARRAY_BUFFER, FLOAT, "VEC3", bounds=True)
        prims = []
        for mid in sorted(set(e["mat_ids"].tolist())):
            tris = e["faces"][e["mat_ids"] == mid]
            idx = tris.reshape(-1).astype(np.uint16 if len(pos) < 65536 else np.uint32)
            a_idx = g.add(idx, ELEMENT_ARRAY_BUFFER, USHORT if idx.dtype == np.uint16 else UINT, "SCALAR")
            colour = e["mau"][mid] if 0 <= mid < len(e["mau"]) else grey
            prims.append({"attributes": {"POSITION": a_pos}, "indices": a_idx, "material": mat_index[colour]})
        meshes.append({"primitives": prims})
        extras = {k: e[k] for k in ("id", "ten", "loai", "tang", "vat_lieu", "thong_so")}
        nodes.append({"name": e["id"], "mesh": len(meshes) - 1, "extras": extras})
    materials = []
    for i, (r, gr, b, a) in enumerate(keys):
        m: dict[str, Any] = {"name": f"m{i}", "doubleSided": True, "pbrMetallicRoughness": {
            "baseColorFactor": [r, gr, b, a], "metallicFactor": 0.0, "roughnessFactor": 0.85}}
        if a < 1.0:
            m["alphaMode"] = "BLEND"
        materials.append(m)
    gltf: dict[str, Any] = {
        "asset": {"version": "2.0", "generator": "bim-agent"},
        "scene": 0, "scenes": [{"nodes": list(range(len(nodes))), "extras": {"tang": tang}}],
        "nodes": nodes, "meshes": meshes, "materials": materials, "accessors": g.accessors,
        "bufferViews": g.views, "buffers": [{"byteLength": len(g.blob)}],
    }
    if not nodes:  # glTF không cho mảng rỗng
        for k in ("nodes", "meshes", "accessors", "bufferViews", "buffers"):
            gltf.pop(k)
    js = json.dumps(gltf, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    js += b" " * (-len(js) % 4)
    blob = bytes(g.blob)
    total = 12 + 8 + len(js) + (8 + len(blob) if blob else 0)
    data = struct.pack("<4sII", b"glTF", 2, total) + struct.pack("<I4s", len(js), b"JSON") + js
    if blob:
        data += struct.pack("<I4s", len(blob), b"BIN\x00") + blob
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".glb.tmp")
    tmp.write_bytes(data)
    replace_file(tmp, out)
    return out
