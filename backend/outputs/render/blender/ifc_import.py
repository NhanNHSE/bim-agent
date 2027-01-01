"""Đọc file IFC: lưới Blender của từng cấu kiện, thông tin khu đất, không gian lớn nhất."""

from __future__ import annotations

import math
from dataclasses import dataclass

import bmesh
import bpy
import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.element
import numpy as np
from materials import MATERIALS, material
from mathutils import Vector
from settings import ARGS, log

SKIP = ("IfcOpeningElement", "IfcSpace", "IfcSite", "IfcBuilding", "IfcBuildingStorey")


def _exposed(pset) -> bool:
    """Cột, dầm khung có thuộc tính lo_ra = 1: lộ ra ở mép phòng hở (hành lang hở, hiên) nên vẫn phải vẽ."""
    return any(p.Name == "lo_ra" and p.NominalValue is not None and p.NominalValue.wrappedValue
               for p in pset.HasProperties)


def _hidden_frame(f) -> list:
    """Khung tự sinh nằm khuất trong tường, trong lòng nhà: nhìn từ ngoài không thấy."""
    return [o for r in f.by_type("IfcRelDefinesByProperties")
            if r.RelatingPropertyDefinition.Name == "BimAgent_KetCau" and not _exposed(r.RelatingPropertyDefinition)
            for o in r.RelatedObjects]


def load_ifc(path: str) -> list[bpy.types.Object]:
    f = ifcopenshell.open(path)
    objs = _load(f, exclude=[*_hidden_frame(f), *(o for c in SKIP for o in f.by_type(c))])
    if not objs:
        raise RuntimeError("ifcopenshell.geom không khởi tạo được (file rỗng?)")
    log(f"nạp {len(objs)} cấu kiện")
    return objs


def load_inner_columns(path: str) -> list[bpy.types.Object]:
    """Cột trong nhà, chỉ hiện ở ảnh nhìn vào trong. Thu nhỏ 2 mm mỗi bên: mặt cột trùng mặt tường thì nằm sau tường,
    chỉ phần cột lồi vào phòng là thấy."""
    f = ifcopenshell.open(path)
    columns = [o for o in _hidden_frame(f) if o.is_a("IfcColumn")]
    objs = _load(f, include=columns) if columns else []
    for ob in objs:
        lo, hi = bbox([ob])
        for axis in (0, 1):
            size, mid = hi[axis] - lo[axis], (lo[axis] + hi[axis]) / 2
            k = (size - 0.004) / size
            for v in ob.data.vertices:
                v.co[axis] = mid + (v.co[axis] - mid) * k
        for slot in ob.material_slots:  # cột bê tông trong nhà thì trát, sơn như tường
            if slot.material.name.split(".")[0] == "be_tong":
                slot.material = material("son_noi_that")
        ob.hide_render = True
    return objs


def _load(f, **which) -> list[bpy.types.Object]:
    s = ifcopenshell.geom.settings()
    s.set("use-world-coords", True)
    it = ifcopenshell.geom.iterator(s, f, int(ARGS.get("threads", 2)), **which)
    col = bpy.data.collections.new("IFC")
    bpy.context.scene.collection.children.link(col)
    objs = []
    if not it.initialize():
        return objs
    while True:
        sh = it.get()
        el = f.by_id(sh.id)
        if not any(el.is_a(c) for c in SKIP):
            objs.append(_make_object(f, el, sh.geometry, col))
        if not it.next():
            break
    return objs


def _make_object(f, el, g, col) -> bpy.types.Object:
    v, fc = g.verts, g.faces
    me = bpy.data.meshes.new(el.Tag or el.GlobalId)
    me.vertices.add(len(v) // 3)
    me.vertices.foreach_set("co", v)
    n = len(fc) // 3
    me.loops.add(n * 3)
    me.loops.foreach_set("vertex_index", fc)
    me.polygons.add(n)
    me.polygons.foreach_set("loop_start", range(0, n * 3, 3))
    names = []
    for mt in g.materials:
        iid = mt.instance_id()
        names.append(f.by_id(iid).Name if iid else mt.name)
    for nm in names:
        me.materials.append(material(nm))
    if names:
        me.polygons.foreach_set("material_index", list(g.material_ids))
    me.update()
    me.validate()
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bm.to_mesh(me)
    bm.free()
    me.shade_smooth()
    if hasattr(me, "set_sharp_from_angle"):
        # mái ngói phẳng: bờ mái dốc dưới 29° chỉ gãy dưới 40°, làm mượt thì vân ngói bị xoè theo pháp tuyến nội suy
        tiled = any(MATERIALS.get(nm, {}).get("anh_xa") == "mai" and MATERIALS[nm].get("van") for nm in names)
        me.set_sharp_from_angle(angle=math.radians(20 if tiled else 40))
    ob = bpy.data.objects.new(me.name, me)
    ob["ifc_class"] = el.is_a()
    col.objects.link(ob)
    return ob


def site_info(path: str) -> dict | None:
    f = ifcopenshell.open(path)
    for site in f.by_type("IfcSite"):
        ps = ifcopenshell.util.element.get_psets(site).get("BimAgent_KhuDat")
        if ps:
            return ps
    return None


@dataclass
class Room:
    name: str
    kind: str  # loại phòng trong bản thiết kế
    lo: Vector
    hi: Vector

    @property
    def volume(self) -> float:
        size = self.hi - self.lo
        return size.x * size.y * size.z


@dataclass
class Storey:
    name: str
    elevation: float
    rooms: list[Room]


def storeys(path: str) -> list[Storey]:
    """Các tầng từ dưới lên, kèm khung bao của từng phòng."""
    f = ifcopenshell.open(path)
    s = ifcopenshell.geom.settings()
    s.set("use-world-coords", True)
    rooms: dict[int, list[Room]] = {}
    for sp in f.by_type("IfcSpace"):
        try:
            v = np.array(ifcopenshell.geom.create_shape(s, sp).geometry.verts).reshape(-1, 3)
        except Exception:  # không gian không có hình học
            continue
        room = Room(sp.Name or "", sp.ObjectType or "", Vector(v.min(axis=0).tolist()), Vector(v.max(axis=0).tolist()))
        rooms.setdefault(ifcopenshell.util.element.get_aggregate(sp).id(), []).append(room)
    levels = sorted(f.by_type("IfcBuildingStorey"), key=lambda e: e.Elevation)
    return [Storey(e.Name or "", float(e.Elevation), rooms.get(e.id(), [])) for e in levels]


def biggest_room(levels: list[Storey]) -> Room | None:
    """Phòng có thể tích lớn nhất: lòng xưởng, sảnh lớn."""
    return max((r for level in levels for r in level.rooms), key=lambda r: r.volume, default=None)


def bbox(objs) -> tuple[Vector, Vector]:
    lo = Vector((1e9, 1e9, 1e9))
    hi = Vector((-1e9, -1e9, -1e9))
    for ob in objs:
        for c in ob.bound_box:
            p = ob.matrix_world @ Vector(c)
            lo = Vector(map(min, lo, p))
            hi = Vector(map(max, hi, p))
    return lo, hi
