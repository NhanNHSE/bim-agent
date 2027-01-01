"""Đặt máy ảnh: phối cảnh từ trên cao, tầm mắt trước nhà, bên trong không gian lớn nhất."""

from __future__ import annotations

import math

import bpy
import numpy as np
from mathutils import Vector
from settings import ARGS
from viewpoints import CUT_PREFIX, corner_azimuth, cut_view_angles, view_angles


def points(objs) -> np.ndarray:
    """Các đỉnh của công trình (toạ độ thế giới; đối tượng không có phép biến đổi), lấy mẫu tối đa ~60 nghìn."""
    arrs = []
    for ob in objs:
        a = np.empty(len(ob.data.vertices) * 3, dtype=np.float64)
        ob.data.vertices.foreach_get("co", a)
        arrs.append(a.reshape(-1, 3))
    pts = np.concatenate(arrs)
    return pts[:: max(1, len(pts) // 60000)]


def view_direction(name: str, lo: Vector, hi: Vector) -> tuple[float, float]:
    """(phương vị, độ cao) của máy ảnh, độ; tham số `corner` chọn góc đứng nhìn."""
    if name == "tam_mat":  # người đứng ở sân trước
        return ARGS.get("eye_azimuth", 25), 0.0
    az, el = (cut_view_angles if is_cut(name) else view_angles)(hi.x - lo.x, hi.y - lo.y)
    return corner_azimuth(ARGS.get("azimuth", az), ARGS.get("corner", "truoc_trai")), ARGS.get("elevation", el)


def is_cut(name: str) -> bool:
    """Ảnh cắt ngang một tầng."""
    return name.startswith(CUT_PREFIX)


def camera_view(name: str, pts: np.ndarray, lo: Vector, hi: Vector, ground_z: float) -> bpy.types.Object:
    """Đặt máy ảnh theo hướng nhìn cố định rồi lùi tới khoảng cách nhỏ nhất mà cả công trình nằm gọn trong khung.

    Căn giữa bằng dịch ống kính (shift) để máy ảnh tầm mắt vẫn giữ thẳng đứng, các cạnh dọc không bị chụm.
    """
    centre = (lo + hi) / 2
    cam = bpy.data.objects.new(f"cam_{name}", bpy.data.cameras.new(f"cam_{name}"))
    bpy.context.scene.collection.objects.link(cam)
    az, el = map(math.radians, view_direction(name, lo, hi))
    target = centre.copy()
    cam.data.lens = 50 if is_cut(name) else 35
    if name == "tam_mat":  # mắt cao 1,6 m, máy ảnh để thẳng
        cam.data.lens = 30
        target = Vector((centre.x, centre.y, ground_z + 1.6))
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
