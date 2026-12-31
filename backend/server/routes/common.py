"""Dùng chung cho mọi nhóm route: kho dự án và hàng đợi của máy chủ đang chạy, trả lỗi, thân yêu cầu có lời mô tả."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from fastapi import Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from backend.server.job_queue import JobQueue
from backend.server.projects import MAX_DESCRIPTION, ProjectStore

NO_CACHE = {"Cache-Control": "no-cache"}


def _store(request: Request) -> ProjectStore:
    return request.app.state.store


def _jobs(request: Request) -> JobQueue:
    return request.app.state.jobs


def _project_dir(ma: str, request: Request) -> Path:
    """Thư mục dự án `{ma}` trên đường dẫn; không có thì ProjectNotFound → 404 (app.py)."""
    return request.app.state.store.dir(ma)


Store = Annotated[ProjectStore, Depends(_store)]
Jobs = Annotated[JobQueue, Depends(_jobs)]
ProjectDir = Annotated[Path, Depends(_project_dir)]


class DescriptionBody(BaseModel):
    mo_ta: str


def error(msg: str, code: int) -> JSONResponse:
    return JSONResponse({"loi": msg}, status_code=code)


def description_error(mo_ta: str) -> JSONResponse | None:
    if not mo_ta:
        return error("Cần lời mô tả công trình.", 400)
    if len(mo_ta) > MAX_DESCRIPTION:
        return error(f"Lời mô tả dài quá {MAX_DESCRIPTION} ký tự; viết gọn lại giúp.", 400)
    return None
