"""Dự án: tạo từ lời mô tả, căn mẫu hay file; xem, nhắn agent, dừng, chạy tiếp, hoàn tác, theo dõi, tải file."""

from __future__ import annotations

import asyncio
import json
import re
import time
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel

from backend.benchmark.grader import load_cases
from backend.server import open_design, projects
from backend.server.draft import DRAFT_FILE
from backend.server.routes.common import (
    NO_CACHE,
    DescriptionBody,
    Jobs,
    ProjectDir,
    Store,
    description_error,
    error,
)

SAMPLE_CASES = ("03-biet-thu-tan-co-dien", "01-nha-pho-3-tang", "02-nha-cap-4-mai-thai", "04-villa-nghi-duong")
PING_S = 15

router = APIRouter(prefix="/api")


class SampleBody(BaseModel):
    ma: str


class MessageBody(BaseModel):
    noi_dung: str


# ───────────────────────── tạo dự án ─────────────────────────


@router.get("/mo-ta-mau")
def sample_descriptions() -> list[dict]:
    """Mô tả mẫu cho người chưa biết viết gì: lấy từ các ca nhà ở của bộ chấm (một nguồn duy nhất)."""
    cases = {c["id"]: c for c in load_cases()}
    return [{"nhan": re.sub(r"\s*\(.*?\)", "", cases[i]["ten"].split(",")[0]), "mo_ta": cases[i]["mo_ta"].strip()}
            for i in SAMPLE_CASES if i in cases]


@router.get("/du-an")
def list_projects(store: Store) -> list[dict]:
    return store.all()


@router.post("/du-an", response_model=None)
def create_project(body: DescriptionBody, store: Store) -> dict | JSONResponse:
    mo_ta = body.mo_ta.strip()
    return description_error(mo_ta) or {"ma": store.create(mo_ta)}


@router.get("/can-mau")
def list_samples() -> list[dict]:
    """Các căn mẫu đã duyệt để bắt đầu mà không cần agent."""
    return open_design.list_samples()


@router.get("/can-mau/{ma}/anh", response_model=None)
def sample_image(ma: str) -> FileResponse | JSONResponse:
    if ma not in open_design.SAMPLES:
        return error("Không có căn mẫu này.", 404)
    return FileResponse(open_design.sample_image(ma), headers=NO_CACHE)


@router.post("/du-an/tu-mau", response_model=None)
def create_from_sample(body: SampleBody, store: Store) -> dict | JSONResponse:
    if body.ma not in open_design.SAMPLES:
        return error("Không có căn mẫu này.", 404)
    return {"ma": store.create_from_design(open_design.read_sample(body.ma), "mau")}


@router.post("/du-an/tu-file", response_model=None)
async def create_from_file(request: Request, store: Store) -> dict | JSONResponse:
    """Thân yêu cầu là chính nội dung file bản thiết kế (JSON)."""
    raw = b""
    async for part in request.stream():
        raw += part
        if len(raw) > open_design.MAX_FILE:
            return error("File lớn quá 2 MB, không phải file bản thiết kế.", 400)
    try:
        design = json.loads(raw.decode("utf-8-sig"))
    except (ValueError, RecursionError):
        return error("Không đọc được file: đây không phải file .json của BIM Agent.", 400)
    try:
        return {"ma": await asyncio.to_thread(
            lambda: store.create_from_design(open_design.check_design(design), "file"))}
    except ValueError as e:
        return error(str(e), 400)


# ───────────────────────── xem và điều khiển ─────────────────────────


@router.get("/du-an/{ma}")
def project_detail(d: ProjectDir) -> dict:
    return projects.project_detail(d)


@router.post("/du-an/{ma}/dung")
def stop(d: ProjectDir, jobs: Jobs) -> dict:
    return {"thong_diep": jobs.stop(d)}


@router.post("/du-an/{ma}/chay-tiep", response_model=None)
def resume(d: ProjectDir) -> dict | JSONResponse:
    try:
        projects.resume(d)
    except ValueError as e:
        return error(str(e), 409)
    return {"ok": True}


@router.post("/du-an/{ma}/nhan", response_model=None)
def send_message(d: ProjectDir, body: MessageBody) -> dict | JSONResponse:
    if not body.noi_dung.strip():
        return error("Cần nội dung lời nhắn.", 400)
    if len(body.noi_dung) > projects.MAX_DESCRIPTION:
        return error("Lời nhắn dài quá; viết gọn lại giúp.", 400)
    try:
        return {"loai": projects.send_message(d, body.noi_dung)}
    except ValueError as e:
        return error(str(e), 409)


@router.post("/du-an/{ma}/mo-ta", response_model=None)
def edit_description(d: ProjectDir, body: DescriptionBody) -> dict | JSONResponse:
    mo_ta = body.mo_ta.strip()
    if bad := description_error(mo_ta):
        return bad
    try:
        projects.edit_description(d, mo_ta)
    except ValueError as e:
        return error(str(e), 409)
    return {"ok": True}


@router.post("/du-an/{ma}/hoan-tac", response_model=None)
def undo(d: ProjectDir) -> dict | JSONResponse:
    try:
        return {"ve_ban": projects.revert(d)}
    except ValueError as e:
        return error(str(e), 409)


def _stamp(d: Path) -> tuple:
    """Dấu thay đổi của dự án: đổi thì gửi ảnh chụp mới cho giao diện."""
    files = [d / "state.json", d / "nhat-ky.jsonl", d / "don_gia.json", d / DRAFT_FILE,
             *sorted((d / "viec").glob("*.json")),
             *sorted((d / "xuat").glob("v*/xuat.json"))]
    return tuple((f.name, f.stat().st_mtime_ns, f.stat().st_size) for f in files if f.exists())


@router.get("/du-an/{ma}/su-kien")
async def events(d: ProjectDir, request: Request) -> StreamingResponse:
    """Server-Sent Events: gửi toàn bộ trạng thái dự án mỗi khi nội dung đổi."""

    async def gen():
        last, sent, ping = None, "", time.monotonic()
        while not await request.is_disconnected():
            stamp = _stamp(d)
            if stamp != last:  # file đổi (kể cả nhịp tim của việc nặng): đọc lại, chỉ gửi khi nội dung khác
                last = stamp
                body = await asyncio.to_thread(projects.project_detail, d)
                key = json.dumps({k: v for k, v in body.items() if k != "sua_luc_s"}, ensure_ascii=False)
                if key != sent:
                    sent = key
                    yield f"event: du-an\ndata: {json.dumps(body, ensure_ascii=False)}\n\n"
                    ping = time.monotonic()
            if time.monotonic() - ping > PING_S:
                yield ": ping\n\n"
                ping = time.monotonic()
            await asyncio.sleep(0.5)

    return StreamingResponse(gen(), media_type="text/event-stream", headers={**NO_CACHE, "X-Accel-Buffering": "no"})


# ───────────────────────── file ─────────────────────────


@router.get("/du-an/{ma}/ban-thiet-ke/{ten}", response_model=None)
def download_design(d: ProjectDir, ten: str) -> FileResponse | JSONResponse:
    """File bản thiết kế của một phiên bản (ban-v003.json) để cất hay chép sang máy khác."""
    m = re.fullmatch(r"ban-(v[0-9]{3,6}[.]json)", ten)
    if not m or not (d / m[1]).is_file():
        return error("Không có phiên bản này.", 404)
    return FileResponse(d / m[1], media_type="application/json", headers=NO_CACHE)


@router.get("/du-an/{ma}/file/{rest:path}", response_model=None)
def project_file(d: ProjectDir, rest: str) -> FileResponse | JSONResponse:
    """File đầu ra của dự án; chỉ các thư mục trong PUBLIC_DIRS, không thoát ra ngoài thư mục dự án."""
    d = d.resolve()
    f = (d / rest).resolve()
    if not f.is_relative_to(d) or not f.is_file() or f.relative_to(d).parts[0] not in projects.PUBLIC_DIRS:
        return error("Không có file này.", 404)
    return FileResponse(f, headers=NO_CACHE)
