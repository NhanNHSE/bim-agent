"""Kết quả của một phiên bản: mô hình 3D cho trình xem, bảng chi phí và đơn giá của dự án."""

from __future__ import annotations

import threading
from typing import Any

from fastapi import APIRouter
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from backend.server.costs import cost_view, edit_prices
from backend.server.glb import write_glb
from backend.server.routes.common import NO_CACHE, ProjectDir, error

router = APIRouter(prefix="/api/du-an/{ma}")
_glb_lock = threading.Lock()  # hai yêu cầu cùng lúc không sinh trùng một file


class PricesBody(BaseModel):
    don_gia: dict[str, Any]  # kiểm ở costs.edit_prices để báo lỗi bằng lời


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


@router.get("/chi-phi/{n}", response_model=None)
def costs(d: ProjectDir, n: int) -> dict | JSONResponse:
    return cost_view(d, n) or error("Bản này chưa xuất bảng khối lượng.", 404)


@router.put("/don-gia", response_model=None)
def change_prices(d: ProjectDir, body: PricesBody, phien_ban: int | None = None) -> dict | JSONResponse:
    try:
        warnings = edit_prices(d, body.don_gia)
    except ValueError as e:
        return error(str(e), 400)
    view = cost_view(d, phien_ban) if phien_ban else None
    return {**(view or {}), "canh_bao": warnings}
