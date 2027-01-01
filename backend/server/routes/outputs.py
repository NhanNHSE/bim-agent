"""Kết quả của một phiên bản: mô hình 3D cho trình xem; render riêng một góc ảnh; bảng chi phí, đơn giá và hạng mục
tự thêm của dự án."""

from __future__ import annotations

import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi import APIRouter
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from backend.server.cost_edits import add_item, edit_item, edit_prices, remove_item
from backend.server.costs import cost_view
from backend.server.glb import write_glb
from backend.server.renders import request_render
from backend.server.routes.common import NO_CACHE, ProjectDir, error

router = APIRouter(prefix="/api/du-an/{ma}")
_glb_lock = threading.Lock()  # hai yêu cầu cùng lúc không sinh trùng một file


class RenderBody(BaseModel):
    phien_ban: int
    goc: str
    huong: str


class PricesBody(BaseModel):
    don_gia: dict[str, Any]  # kiểm ở cost_edits.edit_prices để báo lỗi bằng lời


@router.get("/mo-hinh/{n}", response_model=None)
def model_3d(d: ProjectDir, n: int) -> FileResponse | JSONResponse:
    """Mô hình 3D cho trình xem: sinh từ IFC của bản đó lần đầu (vài giây), sau đó đọc file đã sinh."""
    ifc, glb = d / "ifc" / f"v{n:03d}.ifc", d / "xem" / f"v{n:03d}" / "mo-hinh.glb"
    if not glb.exists():
        if not ifc.exists():
            return error("Bản này chưa dựng mô hình.", 404)
        with _glb_lock:
            if not glb.exists():
                write_glb(ifc, glb)
    return FileResponse(glb, media_type="model/gltf-binary", headers=NO_CACHE)


@router.post("/render", response_model=None)
def render_view(d: ProjectDir, body: RenderBody) -> dict | JSONResponse:
    try:
        request_render(d, body.phien_ban, body.goc, body.huong)
    except ValueError as e:
        return error(str(e), 409)
    return {"ok": True}


@router.get("/chi-phi/{n}", response_model=None)
def costs(d: ProjectDir, n: int) -> dict | JSONResponse:
    return cost_view(d, n) or error("Bản này chưa xuất bảng khối lượng.", 404)


def _edited(d: Path, phien_ban: int, edit: Callable[[], list[str]]) -> dict | JSONResponse:
    """Chạy một lần sửa rồi trả bảng chi phí mới của bản đang xem, kèm lời báo file không ghi được."""
    try:
        warnings = edit()
    except ValueError as e:
        return error(str(e), 400)
    return {**(cost_view(d, phien_ban) or {}), "canh_bao": warnings}


@router.put("/don-gia", response_model=None)
def change_prices(d: ProjectDir, body: PricesBody, phien_ban: int) -> dict | JSONResponse:
    return _edited(d, phien_ban, lambda: edit_prices(d, body.don_gia))


@router.post("/hang-muc", response_model=None)
def add_own_item(d: ProjectDir, body: dict[str, Any], phien_ban: int) -> dict | JSONResponse:
    return _edited(d, phien_ban, lambda: add_item(d, body))


@router.put("/hang-muc/{hang_muc}", response_model=None)
def change_own_item(d: ProjectDir, hang_muc: str, body: dict[str, Any], phien_ban: int) -> dict | JSONResponse:
    return _edited(d, phien_ban, lambda: edit_item(d, hang_muc, body))


@router.delete("/hang-muc/{hang_muc}", response_model=None)
def remove_own_item(d: ProjectDir, hang_muc: str, phien_ban: int) -> dict | JSONResponse:
    return _edited(d, phien_ban, lambda: remove_item(d, hang_muc))
