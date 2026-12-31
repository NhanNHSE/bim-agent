"""Máy chủ web: API dưới `/api` (các nhóm route ở routes/), còn lại là bản build React (frontend/dist).

Đường dẫn màn hình (`/du-an/<mã>/ban-ve`…) không phải file nên trả index.html để React tự chọn màn. File tĩnh chỉ được
đọc trong thư mục build. Chỉ chạy ở 127.0.0.1 (lệnh `python -m backend web`), không đăng nhập: máy một người dùng.

Việc nặng (agent, xuất hồ sơ) chạy nền qua hàng đợi (job_queue.py); giao diện theo dõi bằng Server-Sent Events
(`/api/du-an/<mã>/su-kien`), đọc thẳng từ file nên đóng trang hay khởi động lại máy chủ không mất gì.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

from backend.paths import FRONTEND_DIST, PROJECTS
from backend.server.job_queue import JobQueue
from backend.server.projects import ProjectNotFound, ProjectStore
from backend.server.routes import editor, outputs, projects
from backend.server.routes.common import NO_CACHE, error

NOT_BUILT_PAGE = """<!doctype html><meta charset="utf-8"><title>BIM Agent</title>
<p>Chưa có bản build giao diện. Chạy một lần:</p><pre>cd frontend
npm ci
npm run build</pre><p>rồi tải lại trang.</p>"""


def create_app(du_an: Path = PROJECTS, dist: Path = FRONTEND_DIST, chay_nen: bool = True) -> FastAPI:
    """`du_an`: thư mục chứa các dự án; `chay_nen`: có chạy hàng đợi việc nặng không (test giao diện thì không)."""
    jobs = JobQueue(du_an)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if chay_nen:
            jobs.start()
        yield
        if chay_nen:
            jobs.shutdown()

    app = FastAPI(title="BIM Agent", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.store, app.state.jobs = ProjectStore(du_an), jobs

    @app.exception_handler(ProjectNotFound)
    def project_not_found(request: Request, exc: ProjectNotFound) -> JSONResponse:
        return error("Không có dự án này.", 404)

    @app.get("/api/suc-khoe")
    def health() -> dict:
        return {"ok": True}

    for group in (projects, outputs, editor):
        app.include_router(group.router)
    _serve_frontend(app, dist.resolve())
    return app


def _serve_frontend(app: FastAPI, dist: Path) -> None:
    """Đăng ký sau cùng: hai đường dẫn này nhận mọi thứ còn lại."""

    @app.get("/api/{rest:path}")
    def unknown_api(rest: str) -> JSONResponse:
        return error("Không có đường dẫn này.", 404)

    @app.get("/{rest:path}", response_model=None)
    def frontend(rest: str) -> FileResponse | HTMLResponse | JSONResponse:
        index = dist / "index.html"
        if not index.exists():
            return HTMLResponse(NOT_BUILT_PAGE, status_code=503)
        if rest:
            f = (dist / rest).resolve()
            if f.is_relative_to(dist) and f.is_file():
                return FileResponse(f, headers={"Cache-Control": "public, max-age=31536000, immutable"}
                                    if f.parent.name == "assets" else None)
            if "." in Path(rest).name or not f.is_relative_to(dist):
                return error("Không có file này.", 404)
        return FileResponse(index, headers=NO_CACHE)
