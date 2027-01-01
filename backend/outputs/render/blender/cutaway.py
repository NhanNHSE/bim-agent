"""Ảnh cắt ngang một tầng: bỏ hết phần nhà cao hơn mặt cắt, nhìn từ trên xuống thấy phòng, tường, cầu thang, cột.

Chỗ tường, cột bị cắt được bịt lại và tô đậm như trên mặt bằng. Tên phòng nằm ngang ở cao độ mặt cắt nên không bị tường
che. Tầng hầm thì cắt cả mặt đất.
"""

from __future__ import annotations

import math

import bmesh
import bpy
import numpy as np
from ifc_import import Room, Storey, bbox
from labels import fit_label
from landscape import plane, soil_cut
from materials import build_material, tile_material
from mathutils import Vector
from rings import with_holes
from settings import ARGS
from viewpoints import reading_turn

CUT_ABOVE = 1.35  # m trên mặt sàn: qua được cửa đi, cửa sổ; tường còn lại đủ thấp để không che phòng phía sau
BELOW = 4.0  # m: khung hình ôm tầng bị cắt và chừng này nhà ở bên dưới; nhà cao tầng thì phần dưới nữa tràn ra ngoài
CAP = {"mau": "#37383A", "nham": 0.95}
INK = {"mau": "#1E2124", "nham": 1.0}
SOLID = ("IfcWall", "IfcColumn", "IfcSlab", "IfcStair", "IfcRamp")  # bịt và tô đậm; cửa, lan can, đố kính mỏng thì thôi
UNTILED = ("thang", "thang_may", "de_xe", "xuong", "ngoai_troi")  # không lát gạch trong nhà (như bảng khối lượng)
WHITE = 7400  # K: bỏ nắng thẳng thì sàn nhận chủ yếu ánh trời xanh, cân lại cho màu trắng ra trắng


class Cutaway:
    """Cảnh của một ảnh cắt; `remove()` trả lại như cũ để chụp góc khác."""

    def __init__(self, objs, landscape, storey: Storey, ground_z: float):
        self.storey = storey
        self.z = storey.elevation + float(ARGS.get("cut_above", CUT_ABOVE))
        self.ground_z = ground_z
        self._was = {ob: ob.hide_render for ob in [*objs, *landscape]}
        self._added: list[bpy.types.Object] = []
        self._balance(WHITE)
        cap = build_material("mat_cat", CAP)
        for ob in objs:
            lo, hi = bbox([ob])
            ob.hide_render = hi.z > self.z + 1e-4
            if ob.hide_render and lo.z < self.z - 1e-3:
                self._added.append(_cut(ob, self.z, cap))
        if self.z < ground_z:
            for ob in landscape:
                ob.hide_render = True
            self._added += soil_cut(self.z - 0.005, storey.rooms)

        self._tile_floors(objs)

    @staticmethod
    def _balance(kelvin: float | None) -> None:
        view = bpy.context.scene.view_settings
        view.use_white_balance = kelvin is not None
        if kelvin:
            view.white_balance_temperature = kelvin

    def _tile_floors(self, objs) -> None:
        """Sàn bê tông các tầng trên: IFC không có lớp hoàn thiện, vẽ gạch lát mà bảng khối lượng tính cho phòng đó."""
        bare = [bbox([ob]) for ob in objs if ob.get("ifc_class") == "IfcSlab"
                and any(m.name.split(".")[0] == "be_tong" for m in ob.data.materials)]
        tile = tile_material()
        for r in self.storey.rooms:
            x, y = (r.lo.x + r.hi.x) / 2, (r.lo.y + r.hi.y) / 2
            on_bare = any(abs(hi.z - r.lo.z) < 0.03 and lo.x < x < hi.x and lo.y < y < hi.y for lo, hi in bare)
            if on_bare and r.kind not in UNTILED:
                self._added.append(plane("gach", (r.lo.x, r.lo.y, r.hi.x, r.hi.y), r.lo.z + 0.004, tile))

    def frame(self) -> tuple[np.ndarray, Vector, Vector]:
        """(các điểm phải nằm trong khung hình, hai góc khung bao) để đặt máy ảnh."""
        floor = max(self.storey.elevation - BELOW, min(self.ground_z, self.storey.elevation))
        rooms = self.storey.rooms
        lo = Vector((min(r.lo.x for r in rooms) - 0.4, min(r.lo.y for r in rooms) - 0.4, floor))
        hi = Vector((max(r.hi.x for r in rooms) + 0.4, max(r.hi.y for r in rooms) + 0.4, self.z))
        corners = [(x, y, z) for r in rooms for x in (r.lo.x - 0.4, r.hi.x + 0.4) for y in (r.lo.y - 0.4, r.hi.y + 0.4)
                   for z in (floor, self.z)]
        return np.array(corners), lo, hi

    def add_labels(self, azimuth: float, elevation: float) -> None:
        """Tên phòng, xoay cho người đứng ở phía máy ảnh đọc xuôi."""
        ink = build_material("chu_phong", INK)
        font = bpy.data.fonts.load(ARGS["font"], check_existing=True)
        turn = reading_turn(azimuth)
        _, lo, hi = self.frame()
        span = max(hi.x - lo.x, hi.y - lo.y)
        az = math.radians(azimuth)
        # tường phía máy ảnh che một dải sàn rộng bằng ngần này, tính theo hướng nhìn
        reach = Vector((math.sin(az), -math.cos(az))) * (self.z - self.storey.elevation) / math.tan(
            math.radians(elevation))
        for room in self.storey.rooms:
            if room.kind != "thang" and (ob := _label(room, reach, turn, span, font, ink)) is not None:
                ob.location.z = self.z + 0.02
                self._added.append(ob)

    def remove(self) -> None:
        for ob in self._added:
            bpy.data.objects.remove(ob)
        for ob, was in self._was.items():
            ob.hide_render = was
        self._balance(None)


def _cut(ob, z: float, cap) -> bpy.types.Object:
    """Bản sao của `ob` chỉ còn phần dưới cao độ `z`, mặt cắt được bịt kín."""
    me = ob.data.copy()
    me.materials.append(cap)
    bm = bmesh.new()
    bm.from_mesh(me)
    cut = bmesh.ops.bisect_plane(bm, geom=[*bm.verts, *bm.edges, *bm.faces], dist=1e-5, plane_co=(0, 0, z),
                                 plane_no=(0, 0, 1), clear_outer=True)
    if ob.get("ifc_class") in SOLID:
        rings = _rings([e for e in cut["geom_cut"] if isinstance(e, bmesh.types.BMEdge)])
        for group in with_holes([[(v.co.x, v.co.y) for v in verts] for verts, _ in rings]):
            edges = [e for i in group for e in rings[i][1]]
            for face in bmesh.ops.triangle_fill(bm, use_beauty=True, use_dissolve=False, edges=edges)["geom"]:
                if isinstance(face, bmesh.types.BMFace):
                    face.material_index = len(me.materials) - 1
                    face.smooth = False
    bm.to_mesh(me)
    bm.free()
    part = bpy.data.objects.new(f"{ob.name}_cat", me)
    bpy.context.scene.collection.objects.link(part)
    return part


def _rings(edges: list) -> list[tuple[list, list]]:
    """Tách các cạnh của mặt cắt thành từng vòng kín rời nhau: (các đỉnh theo thứ tự, các cạnh)."""
    at: dict = {}
    for e in edges:
        for v in e.verts:
            at.setdefault(v, []).append(e)
    left, out = set(edges), []
    while left:
        edge = left.pop()
        verts, ring = list(edge.verts), [edge]
        while (step := next((e for e in at[verts[-1]] if e in left), None)) is not None:
            left.discard(step)
            ring.append(step)
            verts.append(step.other_vert(verts[-1]))
        if len(ring) >= 3:
            out.append((verts[:-1] if verts[-1] == verts[0] else verts, ring))
    return out


def _label(room: Room, reach: Vector, turn: int, span: float, font, ink) -> bpy.types.Object | None:
    """Tên phòng giữa phần sàn nhìn thấy được. Chữ nằm ở mặt cắt nên phải dịch về phía máy ảnh: dịch trọn `reach` thì
    đúng chỗ trên sàn, trừ nửa `reach` vì phần sàn nhìn thấy bắt đầu từ sau dải bị che."""
    w, d = room.hi.x - room.lo.x, room.hi.y - room.lo.y
    seen_w, seen_d = max(w - abs(reach.x), 0.6 * w), max(d - abs(reach.y), 0.6 * d)
    along, across = (seen_w, seen_d) if turn % 180 == 0 else (seen_d, seen_w)
    upright = across > 1.8 * along  # phòng dài theo hướng nhìn: xoay chữ dọc theo phòng
    fit = fit_label(room.name, across, along, span) if upright else fit_label(room.name, along, across, span)
    if fit is None:
        return None
    lines, size = fit
    text = bpy.data.curves.new("ten_phong", "FONT")
    text.body, text.font, text.size = "\n".join(lines), font, size
    text.align_x, text.align_y = "CENTER", "CENTER"
    text.offset = 0.012 * size  # nét đậm hơn một chút, thu nhỏ ảnh vẫn đọc được
    text.materials.append(ink)
    ob = bpy.data.objects.new("ten_phong", text)
    ob.location = ((room.lo.x + room.hi.x + reach.x) / 2, (room.lo.y + room.hi.y + reach.y) / 2, 0.0)
    ob.rotation_euler = (0.0, 0.0, math.radians(turn + (90 if upright else 0)))
    ob.visible_shadow = False
    bpy.context.scene.collection.objects.link(ob)
    return ob
