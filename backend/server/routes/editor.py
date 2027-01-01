"""Chế độ chuyên sâu: khuôn ô nhập, bản nháp sửa tay, so sánh và quay lại phiên bản, cài đặt agent."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from backend.agent.session import Session
from backend.server import agent_settings, draft, projects
from backend.server.design_diff import compare_designs
from backend.server.editor_form import editor_form
from backend.server.history import tool_log, version_history
from backend.server.routes.common import Jobs, ProjectDir, Store, error

router = APIRouter(prefix="/api")


class EditsBody(BaseModel):
    thao_tac: list[dict[str, Any]]  # đúng dạng của công cụ sua_thiet_ke; kiểm ở draft.edit_draft
    keo: list[str] = []  # mã các cửa được tự dời khi đè lên cột: cửa vừa kéo, hay cửa cả nhà khi kéo tường ngoài


class VersionBody(BaseModel):
    phien_ban: int


@router.get("/khuon-mau")
def form() -> dict:
    return editor_form()


@router.get("/du-an/{ma}/chuyen-sau")
def editor(d: ProjectDir) -> dict:
    s = Session(d)
    return {"thiet_ke": draft.editor_view(d), "lich_su": version_history(d, s), "nhat_ky": tool_log(d, s)}


@router.put("/du-an/{ma}/nhap", response_model=None)
def edit_draft(d: ProjectDir, body: EditsBody) -> dict | JSONResponse:
    try:
        return draft.edit_draft(d, body.thao_tac, body.keo)
    except draft.SchemaError as e:
        return JSONResponse({"loi": str(e), "loi_truong": e.loi_truong}, status_code=400)
    except ValueError as e:
        return error(str(e), 409)


@router.delete("/du-an/{ma}/nhap")
def discard_draft(d: ProjectDir) -> dict:
    return draft.discard_draft(d)


@router.post("/du-an/{ma}/nhap/dung", response_model=None)
def build_draft(d: ProjectDir, jobs: Jobs) -> dict | JSONResponse:
    try:
        so = draft.build_draft(d)
    except ValueError as e:
        return error(str(e), 409)
    jobs.stop_export(d)
    return {"viec": so}


@router.get("/du-an/{ma}/so-sanh/{a}/{b}", response_model=None)
def compare(d: ProjectDir, a: int, b: int) -> dict | JSONResponse:
    old, new = d / f"v{a:03d}.json", d / f"v{b:03d}.json"
    if a < 1 or b < 1 or not old.exists() or not new.exists():
        return error("Không có phiên bản này.", 404)
    return {"thay_doi": compare_designs(json.loads(old.read_text(encoding="utf-8")),
                                        json.loads(new.read_text(encoding="utf-8")))}


@router.post("/du-an/{ma}/quay-lai", response_model=None)
def restore_version(d: ProjectDir, body: VersionBody) -> dict | JSONResponse:
    try:
        return {"ve_ban": projects.revert(d, body.phien_ban)}
    except ValueError as e:
        return error(str(e), 409)


@router.get("/cai-dat")
def settings(store: Store) -> dict:
    return agent_settings.settings_view(store.root)


@router.put("/cai-dat", response_model=None)
def save_settings(body: dict[str, Any], store: Store) -> dict | JSONResponse:
    try:
        return agent_settings.save_settings(store.root, body)
    except ValueError as e:
        return error(str(e), 400)
