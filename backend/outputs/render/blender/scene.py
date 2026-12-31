"""Chạy BÊN TRONG Blender (blender -b --python scene.py -- <tham số JSON>). Không import gì từ `backend`.

IFC → lưới Blender (ifc_import.py) → vật liệu theo tên kiểu bề mặt (materials.py) → nền, trời, nắng (landscape.py)
→ render từng góc nhìn bằng EEVEE (cameras.py) → xuất glTF.

Không gọi read_factory_settings (xem ARCHITECTURE.md mục 8).
"""

from __future__ import annotations

import sys
import traceback
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))  # Blender không tự thêm thư mục của script
from cameras import camera_view, inside_view, points  # noqa: E402
from ifc_import import bbox, biggest_space, load_ifc, site_info  # noqa: E402
from landscape import ground, sky_and_sun, surroundings  # noqa: E402
from settings import ARGS, log  # noqa: E402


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
    if site and ARGS.get("canh_quan", True):
        surroundings(site)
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
    traceback.print_exc()
    print(f"SCENE_ERROR {type(exc).__name__}: {exc}", flush=True)
    sys.exit(2)
