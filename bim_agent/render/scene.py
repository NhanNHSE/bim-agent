"""Chạy BÊN TRONG Blender (blender -b --python scene.py -- <tham số JSON>). Không import bim_agent.

IFC → lưới Blender (ifcopenshell.geom, toạ độ thế giới) → vật liệu theo tên kiểu bề mặt → nền, trời, nắng
→ render từng góc nhìn (EEVEE) → xuất glTF.

Không gọi read_factory_settings (xem ARCHITECTURE.md mục 8).
"""

from __future__ import annotations

import json
import math
import sys
import time
from pathlib import Path

import bmesh
import bpy
import ifcopenshell
import ifcopenshell.geom
import numpy as np
from mathutils import Vector

ARGS = json.loads(sys.argv[sys.argv.index("--") + 1])
T0 = time.time()
SKIP = ("IfcOpeningElement", "IfcSpace", "IfcSite", "IfcBuilding", "IfcBuildingStorey")


def log(msg: str) -> None:
    print(f"SCENE {time.time() - T0:6.1f}s {msg}", flush=True)


def srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_rgb(h: str) -> tuple[float, float, float]:
    h = h.lstrip("#")
    return tuple(srgb_to_linear(int(h[i : i + 2], 16) / 255) for i in (0, 2, 4))


# ───────────────────────── vật liệu ─────────────────────────

MATS: dict = json.loads(Path(ARGS["materials"]).read_text(encoding="utf-8"))
TEX_DIR = Path(ARGS["textures"]) if ARGS.get("textures") else None
_cache: dict[str, bpy.types.Material] = {}


def material(key: str) -> bpy.types.Material:
    if key in _cache:
        return _cache[key]
    spec = MATS.get(key, {"mau": "#CCCCCC", "nham": 0.8})
    _cache[key] = build_material(key, spec)
    return _cache[key]


def build_material(name: str, spec: dict) -> bpy.types.Material:
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    rgb = hex_rgb(spec["mau"])
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = spec.get("nham", 0.8)
    tr = spec.get("trong_suot", 0.0)
    if tr > 0:  # kính ban ngày: tối, phản chiếu trời, chỉ hơi thấy bên trong
        bsdf.inputs["IOR"].default_value = 1.52
        bsdf.inputs["Alpha"].default_value = 1.0 - tr * 0.35
        if hasattr(m, "surface_render_method"):
            m.surface_render_method = "BLENDED"
        if tr >= 1.0 and hasattr(m, "use_transparent_shadow"):  # vách kính: nắng lọt vào, thấy sàn và cột bên trong
            m.use_transparent_shadow = True
    tex = TEX_DIR / spec["van"] if TEX_DIR and spec.get("van") else None
    if tex is not None and (tex / "Color.jpg").exists():
        textured(nt, bsdf, tex, spec, rgb)
    elif spec.get("song_m"):
        corrugate(nt, bsdf, float(spec["song_m"]))
    return m


def corrugate(nt, bsdf, pitch: float) -> None:
    """Tôn sóng không cần ảnh: gồ ghề hình sin theo phương ngang trên mặt tấm (trục cắt giữa mặt tấm và mặt phẳng
    ngang). Mái dốc: sóng chạy xuôi dốc; tường đứng: sóng chạy dọc chiều cao."""
    N = nt.nodes
    L = nt.links
    geo = N.new("ShaderNodeNewGeometry")
    flat = N.new("ShaderNodeVectorMath")
    flat.operation = "MULTIPLY"
    flat.inputs[1].default_value = (1.0, 1.0, 0.0)
    L.new(geo.outputs["Normal"], flat.inputs[0])
    d = N.new("ShaderNodeVectorMath")
    d.operation = "NORMALIZE"
    L.new(flat.outputs[0], d.inputs[0])
    side = N.new("ShaderNodeVectorMath")
    side.operation = "CROSS_PRODUCT"
    L.new(d.outputs[0], side.inputs[0])
    side.inputs[1].default_value = (0.0, 0.0, 1.0)
    u = N.new("ShaderNodeVectorMath")
    u.operation = "DOT_PRODUCT"
    L.new(geo.outputs["Position"], u.inputs[0])
    L.new(side.outputs[0], u.inputs[1])
    k = N.new("ShaderNodeMath")
    k.operation = "MULTIPLY"
    L.new(u.outputs["Value"], k.inputs[0])
    k.inputs[1].default_value = 2 * math.pi / pitch
    sine = N.new("ShaderNodeMath")
    sine.operation = "SINE"
    L.new(k.outputs[0], sine.inputs[0])
    sharp = N.new("ShaderNodeMath")  # sóng vuông vức hơn hình sin: nhân rồi kẹp
    sharp.operation = "MULTIPLY"
    sharp.use_clamp = False
    L.new(sine.outputs[0], sharp.inputs[0])
    sharp.inputs[1].default_value = 2.0
    clamp = N.new("ShaderNodeClamp")
    clamp.inputs["Min"].default_value = -1.0
    clamp.inputs["Max"].default_value = 1.0
    L.new(sharp.outputs[0], clamp.inputs["Value"])
    bump = N.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.6
    bump.inputs["Distance"].default_value = 0.015
    L.new(clamp.outputs[0], bump.inputs["Height"])
    L.new(bump.outputs["Normal"], bsdf.inputs["Normal"])


def textured(nt, bsdf, tex: Path, spec: dict, rgb) -> None:
    """Ảnh vân PBR không cần UV: chiếu hộp theo toạ độ thế giới, hoặc trải dọc dốc mái."""
    N = nt.nodes
    L = nt.links
    geo = N.new("ShaderNodeNewGeometry")
    size = float(spec.get("co_van_m", 1.0))
    if spec.get("anh_xa") == "mai":
        flat = N.new("ShaderNodeVectorMath")
        flat.operation = "MULTIPLY"
        flat.inputs[1].default_value = (1.0, 1.0, 0.0)
        L.new(geo.outputs["Normal"], flat.inputs[0])
        d = N.new("ShaderNodeVectorMath")
        d.operation = "NORMALIZE"
        L.new(flat.outputs[0], d.inputs[0])
        side = N.new("ShaderNodeVectorMath")
        side.operation = "CROSS_PRODUCT"
        L.new(d.outputs[0], side.inputs[0])
        side.inputs[1].default_value = (0.0, 0.0, 1.0)
        u = N.new("ShaderNodeVectorMath")
        u.operation = "DOT_PRODUCT"
        L.new(geo.outputs["Position"], u.inputs[0])
        L.new(side.outputs[0], u.inputs[1])
        vh = N.new("ShaderNodeVectorMath")
        vh.operation = "DOT_PRODUCT"
        L.new(geo.outputs["Position"], vh.inputs[0])
        L.new(d.outputs[0], vh.inputs[1])
        nz = N.new("ShaderNodeSeparateXYZ")
        L.new(geo.outputs["Normal"], nz.inputs[0])
        clamp = N.new("ShaderNodeMath")
        clamp.operation = "MAXIMUM"
        L.new(nz.outputs["Z"], clamp.inputs[0])
        clamp.inputs[1].default_value = 0.2
        v = N.new("ShaderNodeMath")
        v.operation = "DIVIDE"
        L.new(vh.outputs["Value"], v.inputs[0])
        L.new(clamp.outputs[0], v.inputs[1])
        comb = N.new("ShaderNodeCombineXYZ")
        L.new(u.outputs["Value"], comb.inputs["X"])
        L.new(v.outputs[0], comb.inputs["Y"])
        coords, projection = comb.outputs[0], "FLAT"
    else:
        coords, projection = geo.outputs["Position"], "BOX"
    scale = N.new("ShaderNodeVectorMath")
    scale.operation = "SCALE"
    scale.inputs["Scale"].default_value = 1.0 / size
    L.new(coords, scale.inputs[0])

    def image(kind: str, colour: bool):
        node = N.new("ShaderNodeTexImage")
        node.image = bpy.data.images.load(str(tex / f"{kind}.jpg"), check_existing=True)
        if not colour:
            node.image.colorspace_settings.name = "Non-Color"
        node.projection = projection
        node.projection_blend = 0.3
        L.new(scale.outputs[0], node.inputs["Vector"])
        return node

    col = image("Color", True)
    mix = N.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = float(spec.get("nhuom", 0.0))
    L.new(col.outputs["Color"], mix.inputs["A"])
    mix.inputs["B"].default_value = (*rgb, 1.0)
    L.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    rough = image("Roughness", False)
    rmix = N.new("ShaderNodeMix")
    rmix.data_type = "FLOAT"
    rmix.inputs["Factor"].default_value = 0.5
    L.new(rough.outputs["Color"], rmix.inputs["A"])
    rmix.inputs["B"].default_value = float(spec.get("nham", 0.8))
    L.new(rmix.outputs["Result"], bsdf.inputs["Roughness"])
    if spec.get("loi", 0) > 0 and (tex / "Displacement.jpg").exists():
        disp = image("Displacement", False)
        bump = N.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = float(spec["loi"])
        bump.inputs["Distance"].default_value = 0.02
        L.new(disp.outputs["Color"], bump.inputs["Height"])
        L.new(bump.outputs["Normal"], bsdf.inputs["Normal"])


# ───────────────────────── nạp IFC ─────────────────────────


def _exposed(pset) -> bool:
    """Cột, dầm khung có thuộc tính lo_ra = 1: lộ ra ở mép phòng hở (hành lang hở, hiên) nên vẫn phải vẽ."""
    return any(p.Name == "lo_ra" and p.NominalValue is not None and p.NominalValue.wrappedValue
               for p in pset.HasProperties)


def load_ifc(path: str) -> list[bpy.types.Object]:
    f = ifcopenshell.open(path)
    s = ifcopenshell.geom.settings()
    s.set("use-world-coords", True)
    hidden = [o for r in f.by_type("IfcRelDefinesByProperties")
              if r.RelatingPropertyDefinition.Name == "BimAgent_KetCau" and not _exposed(r.RelatingPropertyDefinition)
              for o in r.RelatedObjects]
    hidden += [o for c in SKIP for o in f.by_type(c)]
    it = ifcopenshell.geom.iterator(s, f, int(ARGS.get("threads", 2)), exclude=hidden)  # khung nằm khuất trong tường
    col = bpy.data.collections.new("IFC")
    bpy.context.scene.collection.children.link(col)
    objs = []
    if not it.initialize():
        raise RuntimeError("ifcopenshell.geom không khởi tạo được (file rỗng?)")
    while True:
        sh = it.get()
        el = f.by_id(sh.id)
        if not any(el.is_a(c) for c in SKIP):
            objs.append(make_object(f, el, sh.geometry, col))
        if not it.next():
            break
    log(f"nạp {len(objs)} cấu kiện")
    return objs


def make_object(f, el, g, col) -> bpy.types.Object:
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
        me.set_sharp_from_angle(angle=math.radians(40))
    ob = bpy.data.objects.new(me.name, me)
    ob["ifc_class"] = el.is_a()
    col.objects.link(ob)
    return ob


# ───────────────────────── cảnh ─────────────────────────


def bbox(objs) -> tuple[Vector, Vector]:
    lo = Vector((1e9, 1e9, 1e9))
    hi = Vector((-1e9, -1e9, -1e9))
    for ob in objs:
        for c in ob.bound_box:
            p = ob.matrix_world @ Vector(c)
            lo = Vector(map(min, lo, p))
            hi = Vector(map(max, hi, p))
    return lo, hi


def ground(lo: Vector, hi: Vector, site: dict | None, objs) -> None:
    """Mặt cỏ rộng (che hết phần trời phía dưới đường chân trời) và sân lát phía trước nhà trong khu đất.

    Chỗ có dốc xe xuống hầm thì khoét lỗ trên cỏ và sân lát để nhìn thấy bản dốc.
    """
    z = float(site["cot_san_m"]) if site else lo.z
    holes = []
    for ob in objs:
        if ob.get("ifc_class") == "IfcRamp":
            rlo, rhi = bbox([ob])
            holes.append((rlo.x, rlo.y, rhi.x, rhi.y))
    grass_spec = {"mau": "#6F8B4A", "nham": 0.95, "van": "co", "co_van_m": 2.5, "nhuom": 0.0}
    cx, cy = (lo.x + hi.x) / 2, (lo.y + hi.y) / 2
    plane("mat_co", (cx - 1500, cy - 1500, cx + 1500, cy + 1500), z - 0.01, build_material("co", grass_spec), holes)
    if site:
        walls = [ob for ob in objs if ob.get("ifc_class") == "IfcWall" and bbox([ob])[0].z >= z - 0.05]  # bỏ tường hầm
        wlo, whi = bbox(walls) if walls else (lo, hi)
        front = wlo.y
        if front > 0.5:
            pave = {"mau": "#CDBFA6", "nham": 0.6, "van": "gach_lat", "co_van_m": 1.2, "nhuom": 0.6, "loi": 0.2}
            key = site.get("san_truoc")  # gói phong cách có vật liệu sân riêng (vd gạch bát sân chùa)
            mat = material(key) if key in MATS else build_material("san_lat", pave)
            x0, x1 = max(0.0, wlo.x - 1.0), min(float(site["rong_m"]), whi.x + 1.0)
            plane("san_truoc", (x0, 0.0, x1, front), z - 0.005, mat, holes)


def plane(name: str, rect, z: float, mat, holes=()) -> None:
    """Mặt phẳng ngang rect = (x0, y0, x1, y1) ở cao độ z, bỏ các ô nằm trong lỗ (hình chữ nhật cùng dạng)."""
    x0, y0, x1, y1 = rect
    xs = sorted({x0, x1, *(min(max(v, x0), x1) for h in holes for v in (h[0], h[2]))})
    ys = sorted({y0, y1, *(min(max(v, y0), y1) for h in holes for v in (h[1], h[3]))})
    verts, faces = [], []
    for xa, xb in zip(xs, xs[1:], strict=False):
        for ya, yb in zip(ys, ys[1:], strict=False):
            mx, my = (xa + xb) / 2, (ya + yb) / 2
            if any(h[0] < mx < h[2] and h[1] < my < h[3] for h in holes):
                continue
            k = len(verts)
            verts += [(xa, ya, z), (xb, ya, z), (xb, yb, z), (xa, yb, z)]
            faces.append((k, k + 1, k + 2, k + 3))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)


def site_info(path: str) -> dict | None:
    import ifcopenshell.util.element as U

    f = ifcopenshell.open(path)
    for site in f.by_type("IfcSite"):
        ps = U.get_psets(site).get("BimAgent_KhuDat")
        if ps:
            return ps
    return None


def sky_and_sun() -> None:
    scn = bpy.context.scene
    w = bpy.data.worlds.new("troi")
    scn.world = w
    nt = w.node_tree
    bg = nt.nodes.get("Background")
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "MULTIPLE_SCATTERING" if "MULTIPLE_SCATTERING" in [
        e.identifier for e in sky.bl_rna.properties["sky_type"].enum_items] else sky.sky_type
    elev, rot = math.radians(ARGS.get("sun_elevation", 38)), math.radians(ARGS.get("sun_azimuth", 300))
    if hasattr(sky, "sun_elevation"):
        sky.sun_elevation = elev
        sky.sun_rotation = rot
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = ARGS.get("sky_strength", 0.2)
    sun = bpy.data.objects.new("nang", bpy.data.lights.new("nang", "SUN"))
    sun.data.energy = ARGS.get("sun_strength", 4.5)
    sun.data.angle = math.radians(2.0)
    # hướng chiếu của đèn SUN là −Z cục bộ: xoay để trùng hướng mặt trời
    sun.rotation_euler = (math.pi / 2 - elev, 0.0, rot + math.pi / 2)
    scn.collection.objects.link(sun)


def points(objs) -> np.ndarray:
    """Các đỉnh của công trình (toạ độ thế giới; đối tượng không có phép biến đổi), lấy mẫu tối đa ~60 nghìn."""
    arrs = []
    for ob in objs:
        a = np.empty(len(ob.data.vertices) * 3, dtype=np.float64)
        ob.data.vertices.foreach_get("co", a)
        arrs.append(a.reshape(-1, 3))
    pts = np.concatenate(arrs)
    return pts[:: max(1, len(pts) // 60000)]


def camera_view(name: str, pts: np.ndarray, lo: Vector, hi: Vector, ground_z: float) -> bpy.types.Object:
    """Đặt máy ảnh theo hướng nhìn cố định rồi lùi tới khoảng cách nhỏ nhất mà cả công trình nằm gọn trong khung.

    Căn giữa bằng dịch ống kính (shift) để máy ảnh tầm mắt vẫn giữ thẳng đứng, các cạnh dọc không bị chụm.
    """
    centre = (lo + hi) / 2
    cam = bpy.data.objects.new(f"cam_{name}", bpy.data.cameras.new(f"cam_{name}"))
    bpy.context.scene.collection.objects.link(cam)
    if name == "tam_mat":  # người đứng ở sân trước, mắt cao 1,6 m, máy ảnh để thẳng
        cam.data.lens = 30
        az, el = math.radians(ARGS.get("eye_azimuth", 25)), 0.0
        target = Vector((centre.x, centre.y, ground_z + 1.6))
    else:  # phối cảnh 3/4 từ trên cao, phía trước bên trái
        cam.data.lens = 35
        az, el = math.radians(ARGS.get("azimuth", -38)), math.radians(ARGS.get("elevation", 26))
        target = centre.copy()
    back = Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))
    rot = (-back).to_track_quat("-Z", "Y")
    m = np.array(rot.to_matrix())  # cột: phải, lên, sau
    q = (pts - np.array(target)) @ m
    scn = bpy.context.scene
    aspect = scn.render.resolution_x / scn.render.resolution_y
    half_w = 18.0 / cam.data.lens  # cảm biến 36 mm, khớp theo chiều ngang
    fill = float(ARGS.get("fill", 0.9))
    kx, ky = half_w * fill, half_w / aspect * fill

    def spans(d: float):
        depth = d - q[:, 2]
        x, y = q[:, 0] / depth, q[:, 1] / depth
        return x.min(), x.max(), y.min(), y.max()

    near = float(q[:, 2].max()) + 1.0
    a, b = near, 2000.0
    for _ in range(50):  # tìm nhị phân khoảng cách nhỏ nhất vừa khung
        d = (a + b) / 2
        x0, x1, y0, y1 = spans(d)
        if (x1 - x0) / 2 <= kx and (y1 - y0) / 2 <= ky:
            b = d
        else:
            a = d
    x0, x1, y0, y1 = spans(b)
    cam.location = target + back * b
    cam.rotation_euler = rot.to_euler()
    cam.data.shift_x = (x0 + x1) / 2 / (2 * half_w)
    cam.data.shift_y = (y0 + y1) / 2 / (2 * half_w)
    cam.data.clip_start = 0.1
    cam.data.clip_end = 5000
    return cam


def biggest_space(path: str) -> tuple[Vector, Vector] | None:
    """Khung bao của không gian (IfcSpace) có thể tích lớn nhất: lòng xưởng, sảnh lớn."""
    f = ifcopenshell.open(path)
    s = ifcopenshell.geom.settings()
    s.set("use-world-coords", True)
    best = None
    for sp in f.by_type("IfcSpace"):
        try:
            v = np.array(ifcopenshell.geom.create_shape(s, sp).geometry.verts).reshape(-1, 3)
        except Exception:  # không gian không có hình học
            continue
        lo, hi = v.min(axis=0), v.max(axis=0)
        vol = float(np.prod(hi - lo))
        if best is None or vol > best[0]:
            best = (vol, Vector(lo.tolist()), Vector(hi.tolist()))
    return (best[1], best[2]) if best else None


def inside_view(box: tuple[Vector, Vector]) -> tuple[bpy.types.Object, list[bpy.types.Object]]:
    """Người đứng ở một đầu không gian lớn nhất, nhìn dọc theo chiều dài; khung hình dịch lên để thấy khung mái.

    Thêm đèn vùng sát mái (như đèn nhà xưởng) vì nắng không lọt vào trong; trả về cả đèn để gỡ sau khi chụp.
    """
    lo, hi = box
    size = hi - lo
    along_x = size.x >= size.y
    length, width = (size.x, size.y) if along_x else (size.y, size.x)

    def world(s: float, t: float, z: float) -> Vector:
        return Vector((lo.x + s, lo.y + t, z)) if along_x else Vector((lo.x + t, lo.y + s, z))

    eye = world(0.04 * length, 0.3 * width, lo.z + 1.6)
    target = world(length, 0.55 * width, eye.z)  # máy để thẳng (cột không chụm), dịch ống kính lên để thấy khung mái
    cam = bpy.data.objects.new("cam_ben_trong", bpy.data.cameras.new("cam_ben_trong"))
    bpy.context.scene.collection.objects.link(cam)
    cam.data.lens = float(ARGS.get("lens_in", 16))
    cam.data.clip_start, cam.data.clip_end = 0.1, 5000
    cam.location = eye
    cam.rotation_euler = (target - eye).to_track_quat("-Z", "Y").to_euler()
    cam.data.shift_y = float(ARGS.get("shift_in", 0.17))
    lights = []
    n = max(1, round(length / 12))
    for k in range(n):  # một dãy đèn vùng dưới mái, mỗi đèn phủ một đoạn dài
        lamp = bpy.data.lights.new(f"den_{k}", "AREA")
        lamp.shape = "RECTANGLE"
        sx, sy = (length / n, width) if along_x else (width, length / n)
        lamp.size, lamp.size_y = sx * 0.9, sy * 0.9
        lamp.energy = float(ARGS.get("in_power", 4.0)) * sx * sy
        lamp.use_shadow = False  # đèn lớn đổ bóng bị loang thành mảng trên cột thép; bóng đã có nắng và AO lo
        ob = bpy.data.objects.new(f"den_{k}", lamp)
        ob.location = world((k + 0.5) * length / n, width / 2, hi.z - 0.3)
        bpy.context.scene.collection.objects.link(ob)
        lights.append(ob)
    return cam, lights


def setup_render() -> None:
    scn = bpy.context.scene
    scn.render.engine = "BLENDER_EEVEE"
    ee = scn.eevee
    ee.taa_render_samples = int(ARGS.get("samples", 48))
    for attr, val in (("use_raytracing", True), ("use_shadows", True), ("shadow_ray_count", 2),
                      ("shadow_step_count", 8), ("use_gtao", True)):
        if hasattr(ee, attr):
            setattr(ee, attr, val)
    scn.render.resolution_x = int(ARGS["width"])
    scn.render.resolution_y = int(ARGS["height"])
    scn.render.resolution_percentage = 100
    scn.render.image_settings.file_format = "PNG"
    scn.view_settings.view_transform = "AgX"
    try:
        scn.view_settings.look = ARGS.get("look", "AgX - Medium High Contrast")
    except TypeError:
        pass
    scn.view_settings.exposure = ARGS.get("exposure", 0.0)


def main() -> None:
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    objs = load_ifc(ARGS["ifc"])
    lo, hi = bbox(objs)
    log(f"khung bao {tuple(round(v, 2) for v in lo)} → {tuple(round(v, 2) for v in hi)}")
    site = site_info(ARGS["ifc"])
    ground_z = float(site["cot_san_m"]) if site else lo.z
    ground(lo, hi, site, objs)
    pts = points(objs)
    above = pts[pts[:, 2] >= ground_z - 0.1]  # tầng hầm, móng nằm dưới đất: không tính khi đặt khung hình
    if len(above):
        pts = above
        lo = Vector((lo.x, lo.y, max(lo.z, ground_z)))
    sky_and_sun()
    setup_render()
    out = Path(ARGS["out_dir"])
    out.mkdir(parents=True, exist_ok=True)
    for view in ARGS["views"]:
        lights: list[bpy.types.Object] = []
        box = biggest_space(ARGS["ifc"]) if view == "ben_trong" else None
        if box:
            cam, lights = inside_view(box)
        else:
            cam = camera_view(view, pts, lo, hi, ground_z)
        bpy.context.scene.camera = cam
        path = out / f"{view}.png"
        bpy.context.scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        for ob in lights:
            bpy.data.objects.remove(ob)
        log(f"ảnh {path}")
    if ARGS.get("gltf"):
        bpy.ops.object.select_all(action="DESELECT")
        for ob in objs:
            ob.select_set(True)
        glb = Path(ARGS["gltf"])
        bpy.ops.export_scene.gltf(filepath=str(glb), use_selection=True, export_format="GLB", export_apply=True)
        log(f"gltf {glb}")
    log("XONG")


try:
    main()
except Exception as exc:  # báo lỗi rõ cho runner rồi thoát mã khác 0
    import traceback

    traceback.print_exc()
    print(f"SCENE_ERROR {type(exc).__name__}: {exc}", flush=True)
    sys.exit(2)
