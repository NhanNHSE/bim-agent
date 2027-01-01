"""Ảnh render của một phiên bản ở màn kết quả: các góc ảnh, góc nào đã có ảnh, và việc render riêng một góc khi người
dùng bấm.

Việc `xuat` chụp mọi góc từ phía mặc định. Các phía khác, hay ảnh còn thiếu của bản xuất từ trước khi có góc đó, thì
chụp khi cần bằng việc `render_goc`, từ model.ifc đã xuất.
"""

from __future__ import annotations

import os
import shutil
from functools import lru_cache
from pathlib import Path
from typing import Any

from backend.agent.session import replace_file
from backend.design.loader import DesignError, load
from backend.outputs.render.blender.viewpoints import CORNERS, image_name
from backend.outputs.render.views import COMMON_VIEWS, CORNER_NAMES, View, views_of
from backend.server.job_queue import ACTIVE, add_job, list_jobs


def render_enabled() -> bool:
    return os.environ.get("BIM_RENDER") != "0"


@lru_cache(maxsize=64)
def _views(design: Path) -> tuple[View, ...]:
    """File phiên bản ghi một lần rồi không đổi nên nhớ được; trang hỏi trạng thái vài giây một lần."""
    return tuple(views_of(load(design)))


def _views_of_version(d: Path, n: int) -> tuple[View, ...]:
    try:
        return _views(d / f"v{n:03d}.json")
    except (OSError, ValueError, DesignError):  # bản cũ không qua được khuôn mẫu hiện tại: vẫn xem được ảnh đã có
        return COMMON_VIEWS


def _last_jobs(viec: list[dict[str, Any]], n: int) -> dict[tuple[str, str], dict[str, Any]]:
    """(góc, hướng) → lần render riêng gần nhất của bản `n`."""
    out = {}
    for v in viec:
        p = v.get("tham_so") or {}
        if v.get("loai") == "render_goc" and p.get("phien_ban") == n:
            out[(p.get("goc"), p.get("huong"))] = v
    return out


def gallery(d: Path, n: int, viec: list[dict[str, Any]], exported: bool) -> list[dict[str, Any]]:
    """Các ảnh của bản `n`. Đã xuất thì đủ mọi góc, kể cả góc chưa có ảnh (bấm để render); chưa xuất thì chỉ ảnh xem
    trước, vì Blender có thể đang ghi dở ảnh đầy đủ."""
    views = _full_views(d, n, viec) if exported else []
    preview = d / "xem" / f"v{n:03d}" / "phoi_canh.png"
    first = next((v for v in views if v["goc"] == "phoi_canh"), None)
    if not preview.exists() or (first and first["huong"][0]["url"]):
        return views
    if first is None:
        first = {"goc": "phoi_canh", "ten": "Phối cảnh 3/4", "ghi_chu": "", "huong": []}
        views = [first, *views]
    first["nhe"] = _url(d, preview)
    return views


def _full_views(d: Path, n: int, viec: list[dict[str, Any]]) -> list[dict[str, Any]]:
    folder = d / "xuat" / f"v{n:03d}" / "render"
    jobs = _last_jobs(viec, n)

    def shot(view: View, corner: str) -> dict[str, Any]:
        png = folder / image_name(view.key, corner)
        job = jobs.get((view.key, corner)) or {}
        state = job.get("trang_thai")
        return {"ma": corner, "ten": CORNER_NAMES[corner],
                # ảnh chụp lại vẫn tên cũ: kèm giờ ghi để trình duyệt tải ảnh mới
                "url": f"{_url(d, png)}?t={int(png.stat().st_mtime)}" if png.exists() else None,
                "dang_render": state in ACTIVE, "loi": job.get("thong_diep") or "Không render được." if state == "loi"
                else None}

    out = []
    for view in _views_of_version(d, n):
        shots = [s for c in view.corners if (s := shot(view, c))["url"] or render_enabled()]
        if shots:
            out.append({"goc": view.key, "ten": view.title, "ghi_chu": view.note, "nhe": None, "huong": shots})
    return out


def _url(d: Path, p: Path) -> str:
    return f"/api/du-an/{d.name}/file/{p.relative_to(d).as_posix()}"


def request_render(d: Path, n: int, goc: str, huong: str) -> None:
    """Xếp việc render một góc của bản đã xuất. Góc đó đang chờ hoặc đang chạy rồi thì thôi."""
    if not render_enabled():
        raise ValueError("Máy chủ đang tắt phần render ảnh.")
    if not (d / "xuat" / f"v{n:03d}" / "xuat.json").exists():
        raise ValueError("Bản này chưa xuất xong hồ sơ nên chưa render thêm được.")
    view = next((v for v in _views_of_version(d, n) if v.key == goc), None)
    if view is None or huong not in view.corners:
        raise ValueError("Công trình này không có góc ảnh đó.")
    last = _last_jobs(list_jobs(d), n).get((goc, huong))
    if last is None or last["trang_thai"] not in ACTIVE:
        add_job(d, "render_goc", {"phien_ban": n, "goc": goc, "huong": huong})


def render_view_job(du_an: Path, job: dict[str, Any]) -> dict[str, Any]:
    """Chạy trong tiến trình việc (job_worker)."""
    from backend.outputs.render.runner import RenderError, render

    p = job["tham_so"]
    n, goc, huong = int(p["phien_ban"]), str(p["goc"]), str(p.get("huong") or CORNERS[0])
    out = du_an / "xuat" / f"v{n:03d}"
    draft = out / "render" / "dang-chup"  # chụp xong mới chép vào chỗ: trang đang mở không tải phải ảnh ghi dở
    draft.mkdir(parents=True, exist_ok=True)
    png = draft / image_name(goc, huong)
    spec = os.environ.get("BIM_RENDER", "")
    if spec.startswith("gia:"):
        shutil.copyfile(spec[4:], png)
    else:
        try:
            render(out / "model.ifc", [goc], gltf=False, out_dir=draft, corner=huong)
        except RenderError as e:
            print(e, flush=True)
            return {"trang_thai": "loi", "thong_diep": f"Không render được: {str(e).splitlines()[0]}"}
    replace_file(png, out / "render" / png.name)
    return {"trang_thai": "xong", "thong_diep": f"Đã render ảnh {png.name}."}
