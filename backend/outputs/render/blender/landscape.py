"""Mặt đất, sân trước, đường, vỉa hè, cây, trời và nắng. Phông nền không thuộc thiết kế nên không có trong IFC, glTF."""

from __future__ import annotations

import math

import bpy
import numpy as np
from ifc_import import bbox
from materials import MATERIALS, build_material, material, vary_brightness
from mathutils import Vector
from settings import ARGS
from viewpoints import AZIMUTH, CORNERS, corner_azimuth, tree_spots

ROAD_W, WALK_W, KERB = 7.0, 2.0, 0.12  # đường trước lô đất (y < 0): lòng đường, vỉa hè, bó vỉa


def ground(lo: Vector, hi: Vector, site: dict | None, objs, basement=()) -> None:
    """Mặt cỏ rộng (che hết phần trời phía dưới đường chân trời) và sân lát phía trước nhà trong khu đất.

    Chỗ có dốc xe xuống hầm thì khoét lỗ trên cỏ và sân lát để nhìn thấy bản dốc. Cỏ cũng khoét ở chỗ có sân: hai mặt
    chồng sát nhau thì nhìn từ xa cỏ hiện đè lên sân. `basement`: các phòng hầm, khoét cỏ ở đó thì nhìn qua lỗ thang
    mới thấy hầm.
    """
    z = float(site["cot_san_m"]) if site else lo.z
    holes = [(r.lo.x, r.lo.y, r.hi.x, r.hi.y) for r in basement]
    for ob in objs:
        if ob.get("ifc_class") == "IfcRamp":
            rlo, rhi = bbox([ob])
            holes.append((rlo.x, rlo.y, rhi.x, rhi.y))
    grass_spec = {"mau": "#6F8B4A", "nham": 0.95, "van": "co", "co_van_m": 2.5, "nhuom": 0.0}
    cx, cy = (lo.x + hi.x) / 2, (lo.y + hi.y) / 2
    grass = build_material("co", grass_spec)
    vary_brightness(grass)
    paved = [(cx - 1500, -ROAD_W - 2 * WALK_W, cx + 1500, 0.0)] if site else []  # đường và vỉa hè vẽ ở `surroundings`
    if site:
        walls = [ob for ob in objs if ob.get("ifc_class") == "IfcWall" and bbox([ob])[0].z >= z - 0.05]  # bỏ tường hầm
        wlo, whi = bbox(walls) if walls else (lo, hi)
        x0, x1 = max(0.0, wlo.x - 1.0), min(float(site["rong_m"]), whi.x + 1.0)
        front = wlo.y
        if "san_sau_m" in site:  # có nhà bảo vệ, nhà xe trên sân: sân vẫn lát tới mặt nhà chính
            x0, x1, front = (float(site[k]) for k in ("san_x0_m", "san_x1_m", "san_sau_m"))
        if front > 0.5:
            pave = {"mau": "#CDBFA6", "nham": 0.6, "van": "gach_lat", "co_van_m": 1.2, "nhuom": 0.6, "loi": 0.2}
            key = site.get("san_truoc")  # gói phong cách có vật liệu sân riêng (vd gạch bát sân chùa)
            mat = material(key) if key in MATERIALS else build_material("san_lat", pave)
            plane("san_truoc", (x0, 0.0, x1, front), z - 0.01, mat, holes)
            paved.append((x0, 0.0, x1, front))
    plane("mat_co", (cx - 1500, cy - 1500, cx + 1500, cy + 1500), z - 0.01, grass, [*holes, *paved])


def soil_cut(z: float, rooms) -> list[bpy.types.Object]:
    """Mặt đất bị cắt ngang ở cao độ `z`, chừa chỗ các phòng: nền của ảnh cắt tầng hầm."""
    soil = build_material("dat", {"mau": "#8C7458", "nham": 1.0})
    holes = [(r.lo.x, r.lo.y, r.hi.x, r.hi.y) for r in rooms]
    cx, cy = (holes[0][0] + holes[0][2]) / 2, (holes[0][1] + holes[0][3]) / 2
    return [plane("dat", (cx - 1500, cy - 1500, cx + 1500, cy + 1500), z, soil, holes)]


def surroundings(site: dict) -> None:
    """Phông nền ngoài ranh đất: đường, vỉa hè, cây. Không thuộc thiết kế nên không có trong IFC, glTF."""
    z = float(site["cot_san_m"])
    w, d = float(site["rong_m"]), float(site["dai_m"])
    x0, x1 = w / 2 - 1500, w / 2 + 1500
    walk = build_material("via_he", {"mau": "#B9B4A8", "nham": 0.85, "van": "gach_lat", "co_van_m": 1.6, "nhuom": 0.8,
                                     "loi": 0.1})
    kerb = build_material("bo_via", {"mau": "#BDBBB5", "nham": 0.8})
    asphalt = build_material("nhua_duong", {"mau": "#514C45", "nham": 0.95})
    asphalt.node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = 0.1  # đỡ ám màu trời
    paint = build_material("vach_son", {"mau": "#E6E4DC", "nham": 0.7})
    near, far = -WALK_W, -WALK_W - ROAD_W
    plane("via_he_gan", (x0, near, x1, 0.0), z - 0.01, walk)
    plane("via_he_xa", (x0, far - WALK_W, x1, far), z - 0.01, walk)
    plane("long_duong", (x0, far, x1, near), z - KERB, asphalt)
    for y, side in ((near, 1.0), (far, -1.0)):  # mặt trên và mặt đứng bó vỉa
        plane("bo_via", (x0, min(y, y + side * 0.18), x1, max(y, y + side * 0.18)), z - 0.005, kerb)
        _quad("bo_via_dung", [(x0, y, z - KERB), (x1, y, z - KERB), (x1, y, z - 0.005), (x0, y, z - 0.005)], kerb)
    mid = (near + far) / 2
    for k in range(-20, 21):  # vạch tim đường đứt đoạn
        plane("vach", (w / 2 + k * 6, mid - 0.07, w / 2 + k * 6 + 3, mid + 0.07), z - KERB + 0.004, paint)
    kinds = [_tree_mesh(s) for s in (1, 2, 3)]
    for k, (x, y, size, turn) in enumerate(tree_spots(w, d)):
        ob = bpy.data.objects.new(f"cay_{k}", kinds[k % len(kinds)])
        ob.location, ob.scale, ob.rotation_euler = (x, y, z - 0.02), (size, size, size), (0.0, 0.0, turn)
        bpy.context.scene.collection.objects.link(ob)


def clear_trees(landscape, centre: Vector) -> None:
    """Đứng ở góc khác nhìn lại thì bỏ cây nằm giữa máy ảnh và nhà."""
    corner = ARGS.get("corner", CORNERS[0])
    az = math.radians(corner_azimuth(AZIMUTH, corner))
    for ob in landscape:
        if ob.name.startswith("cay_") and corner != CORNERS[0]:
            ob.hide_render = (ob.location.x - centre.x) * math.sin(az) - (ob.location.y - centre.y) * math.cos(az) > 0


def sky_and_sun() -> None:
    """Trời và nắng. Nắng đi theo góc máy nên phía nào của nhà cũng được chiếu sáng như nhau."""
    scn = bpy.context.scene
    w = bpy.data.worlds.new("troi")
    scn.world = w
    nt = w.node_tree
    bg = nt.nodes.get("Background")
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "MULTIPLE_SCATTERING" if "MULTIPLE_SCATTERING" in [
        e.identifier for e in sky.bl_rna.properties["sky_type"].enum_items] else sky.sky_type
    follow = corner_azimuth(AZIMUTH, ARGS.get("corner", CORNERS[0])) - AZIMUTH
    elev, rot = math.radians(ARGS.get("sun_elevation", 38)), math.radians(ARGS.get("sun_azimuth", 300) + follow)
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


def _tree_mesh(seed: int):
    """Một cây cao khoảng 7 m: thân, vài cành, tán gồm nhiều cụm lá (mỗi lá là một mảnh nhỏ hướng ra ngoài)."""
    rnd = np.random.default_rng(seed)
    verts: list = []
    faces: list = []
    mats: list[int] = []

    def tube(a, b, ra: float, rb: float) -> None:
        a, b = np.array(a, float), np.array(b, float)
        axis = (b - a) / np.linalg.norm(b - a)
        side = np.cross(axis, (0.0, 1.0, 0.0))
        side /= np.linalg.norm(side)
        other = np.cross(axis, side)
        k = len(verts)
        for p, r in ((a, ra), (b, rb)):
            for t in np.linspace(0, 2 * math.pi, 8, endpoint=False):
                verts.append(tuple(p + r * (math.cos(t) * side + math.sin(t) * other)))
        for i in range(8):
            faces.append((k + i, k + (i + 1) % 8, k + 8 + (i + 1) % 8, k + 8 + i))
            mats.append(0)

    fork = 2.2 + rnd.uniform(-0.2, 0.3)
    tube((0, 0, 0), (0.05, 0.0, fork), 0.16, 0.11)
    blobs = []
    for i in range(11):
        t = 2 * math.pi * i / 11 * 2.4 + rnd.uniform(-0.3, 0.3)
        reach = rnd.uniform(0.5, 1.7) if i else 0.0
        c = np.array((reach * math.cos(t), reach * math.sin(t), rnd.uniform(3.4, 5.9) - 0.35 * reach))
        blobs.append((c, rnd.uniform(0.85, 1.25)))
        tube((0.05, 0.0, fork - 0.05), tuple(c), 0.07, 0.02)
    for c, r in blobs:
        n = rnd.normal(size=(420, 3))
        n /= np.linalg.norm(n, axis=1)[:, None]
        for d in n:
            p = c + d * r * rnd.uniform(0.7, 1.05) * np.array((1.0, 1.0, 0.8))
            face = d + rnd.normal(scale=0.45, size=3) + np.array((0.0, 0.0, 0.35))
            face /= np.linalg.norm(face)
            u = np.cross(face, rnd.normal(size=3))
            u /= np.linalg.norm(u)
            v = np.cross(face, u)
            s = rnd.uniform(0.10, 0.19)
            k = len(verts)
            verts.extend(tuple(p + q) for q in (u * s, v * s * 0.6, -u * s, -v * s * 0.6))
            faces.append((k, k + 1, k + 2, k + 3))
            mats.append(1 + int(rnd.integers(0, 3)))
    me = bpy.data.meshes.new(f"cay_{seed}")
    me.from_pydata(verts, [], faces)
    me.materials.append(build_material("vo_cay", {"mau": "#5A4A3A", "nham": 0.95}))
    for shade in ("#4E6B2E", "#5F7F38", "#3F5A27"):
        me.materials.append(build_material("la_cay", {"mau": shade, "nham": 0.75}))
    me.polygons.foreach_set("material_index", mats)
    me.update()
    return me


def plane(name: str, rect, z: float, mat, holes=()) -> bpy.types.Object:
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
    return ob


def _quad(name: str, verts, mat) -> None:
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], [(0, 1, 2, 3)])
    me.materials.append(mat)
    bpy.context.scene.collection.objects.link(bpy.data.objects.new(name, me))
