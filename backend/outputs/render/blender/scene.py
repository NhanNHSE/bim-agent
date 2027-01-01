"""Chạy BÊN TRONG Blender (blender -b --python scene.py -- <tham số JSON>). Không import gì từ `backend`.

IFC → lưới Blender (ifc_import.py) → vật liệu theo tên kiểu bề mặt (materials.py) → nền, trời, nắng (landscape.py)
→ render từng góc nhìn bằng EEVEE (cameras.py; ảnh cắt ngang một tầng: cutaway.py) → xuất glTF.

Không gọi read_factory_settings (xem ARCHITECTURE.md mục 8).
"""

from __future__ import annotations

import sys
import traceback
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))  # Blender không tự thêm thư mục của script
from cameras import camera_view, inside_view, is_cut, points, view_direction  # noqa: E402
from cutaway import Cutaway  # noqa: E402
from ifc_import import bbox, biggest_room, load_ifc, load_inner_columns, site_info, storeys  # noqa: E402
from landscape import clear_trees, ground, sky_and_sun, surroundings  # noqa: E402
from settings import ARGS, log  # noqa: E402
from viewpoints import CUT_PREFIX, image_name  # noqa: E402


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


class Scene:
    """Công trình và phông nền đã nạp; `render(góc nhìn)` đặt máy, chụp rồi trả cảnh về như cũ."""

    def __init__(self, path: str):
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob)
        self.objs = load_ifc(path)
        self.lo, self.hi = bbox(self.objs)
        log(f"khung bao {tuple(round(v, 2) for v in self.lo)} → {tuple(round(v, 2) for v in self.hi)}")
        site = site_info(path)
        self.ground_z = float(site["cot_san_m"]) if site else self.lo.z
        looks_inside = any(v == "ben_trong" or is_cut(v) for v in ARGS["views"])
        self.levels = storeys(path) if looks_inside else []
        self.inner = load_inner_columns(path) if looks_inside else []
        before = set(bpy.data.objects)
        ground(self.lo, self.hi, site, self.objs,
               [r for level in self.levels if level.elevation < self.ground_z - 1 for r in level.rooms])
        if site and ARGS.get("canh_quan", True):
            surroundings(site)
        self.landscape = [ob for ob in bpy.data.objects if ob not in before]
        self.pts = points(self.objs)
        above = self.pts[self.pts[:, 2] >= self.ground_z - 0.1]  # tầng hầm, móng: không tính khi đặt khung hình
        if len(above):
            self.pts = above
            self.lo.z = max(self.lo.z, self.ground_z)

    def render(self, view: str) -> None:
        room = biggest_room(self.levels) if view == "ben_trong" else None
        if is_cut(view):
            path = self._cutaway(view)
        elif room:
            for ob in self.inner:
                ob.hide_render = False
            cam, lights = inside_view((room.lo, room.hi))
            path = _shoot(view, cam)
            for ob in lights:
                bpy.data.objects.remove(ob)
            for ob in self.inner:
                ob.hide_render = True
        else:
            clear_trees(self.landscape, (self.lo + self.hi) / 2)
            path = _shoot(view, camera_view(view, self.pts, self.lo, self.hi, self.ground_z))
        log(f"ảnh {path}")

    def _cutaway(self, view: str) -> Path:
        level = self.levels[int(view.removeprefix(CUT_PREFIX)) - 1]
        cut = Cutaway([*self.objs, *self.inner], self.landscape, level, self.ground_z)
        pts, lo, hi = cut.frame()
        clear_trees(self.landscape, (lo + hi) / 2)
        cut.add_labels(*view_direction(view, lo, hi))
        path = _shoot(view, camera_view(view, pts, lo, hi, self.ground_z))
        cut.remove()
        return path


def _shoot(view: str, cam) -> Path:
    scn = bpy.context.scene
    path = Path(ARGS["out_dir"]) / image_name(view, ARGS.get("corner"))
    scn.camera, scn.render.filepath = cam, str(path)
    bpy.ops.render.render(write_still=True)
    return path


def main() -> None:
    scene = Scene(ARGS["ifc"])
    sky_and_sun()
    setup_render()
    Path(ARGS["out_dir"]).mkdir(parents=True, exist_ok=True)
    for view in ARGS["views"]:
        scene.render(view)
    if ARGS.get("gltf"):
        bpy.ops.object.select_all(action="DESELECT")
        for ob in scene.objs:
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
