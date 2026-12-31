"""Máy chủ web: API dưới `/api`, còn lại là bản build React (web/dist).

Đường dẫn màn hình (`/du-an/<mã>/ban-ve`…) không phải file nên trả index.html để React tự chọn màn. File tĩnh chỉ được
đọc trong thư mục build. Chỉ chạy ở 127.0.0.1 (lệnh `python -m bim_agent web`), không đăng nhập: máy một người dùng.

Việc nặng (agent, xuất hồ sơ) chạy nền qua hàng đợi một luồng (hang_doi.py); giao diện theo dõi bằng Server-Sent Events
(`/api/du-an/<mã>/su-kien`), đọc thẳng từ file nên đóng trang hay khởi động lại máy chủ không mất gì.
"""

from __future__ import annotations

import asyncio
import json
import re
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel

from bim_agent.eval.grader import load_cases
from bim_agent.web import chuyen_sau as cs
from bim_agent.web import du_an as da
from bim_agent.web import mo_ban as mb
from bim_agent.web.chi_phi import chi_phi, sua_don_gia
from bim_agent.web.hang_doi import HangDoi
from bim_agent.web.mo_hinh_3d import tao_glb

ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "web" / "dist"
DU_AN = ROOT / "du-an"
MAU = ("03-biet-thu-tan-co-dien", "01-nha-pho-3-tang", "02-nha-cap-4-mai-thai", "04-villa-nghi-duong")
PING_GIAY = 15

CHUA_BUILD = """<!doctype html><meta charset="utf-8"><title>BIM Agent</title>
<p>Chưa có bản build giao diện. Chạy một lần:</p><pre>cd web
npm ci
npm run build</pre><p>rồi tải lại trang.</p>"""


class MoTa(BaseModel):
    mo_ta: str


class CanMau(BaseModel):
    ma: str


class LoiNhan(BaseModel):
    noi_dung: str


class DonGia(BaseModel):
    don_gia: dict[str, Any]  # kiểm ở chi_phi.sua_don_gia để báo lỗi bằng lời


class ThaoTac(BaseModel):
    thao_tac: list[dict[str, Any]]  # đúng dạng của công cụ sua_thiet_ke; kiểm ở chuyen_sau.sua_nhap
    keo: list[str] = []  # mã cửa vừa kéo trên mặt bằng: đè lên cột thì được tự dời


class QuayLai(BaseModel):
    phien_ban: int


def _loi(msg: str, code: int) -> JSONResponse:
    return JSONResponse({"loi": msg}, status_code=code)


def _chu_ky(d: Path) -> tuple:
    """Dấu thay đổi của dự án: đổi thì gửi ảnh chụp mới cho giao diện."""
    files = [d / "state.json", d / "nhat-ky.jsonl", d / "don_gia.json", d / cs.NHAP,
             *sorted((d / "viec").glob("*.json")),
             *sorted((d / "xuat").glob("v*/xuat.json"))]
    return tuple((f.name, f.stat().st_mtime_ns, f.stat().st_size) for f in files if f.exists())


def create_app(du_an: Path = DU_AN, dist: Path = DIST, chay_nen: bool = True) -> FastAPI:
    kho = da.KhoDuAn(du_an)
    hang_doi = HangDoi(du_an)
    khoa_glb = threading.Lock()  # hai yêu cầu cùng lúc không sinh trùng một file
    dist = dist.resolve()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if chay_nen:
            hang_doi.khoi_dong()
        yield
        if chay_nen:
            hang_doi.tat()

    app = FastAPI(title="BIM Agent", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.kho, app.state.hang_doi = kho, hang_doi

    @app.exception_handler(da.KhongCo)
    def khong_co(request: Request, exc: da.KhongCo) -> JSONResponse:
        return _loi("Không có dự án này.", 404)

    @app.get("/api/suc-khoe")
    def suc_khoe() -> dict:
        return {"ok": True}

    @app.get("/api/mo-ta-mau")
    def mo_ta_mau() -> list[dict]:
        """Mô tả mẫu cho người chưa biết viết gì: lấy từ các ca nhà ở của bộ chấm (một nguồn duy nhất)."""
        cases = {c["id"]: c for c in load_cases()}
        return [{"nhan": re.sub(r"\s*\(.*?\)", "", cases[i]["ten"].split(",")[0]), "mo_ta": cases[i]["mo_ta"].strip()}
                for i in MAU if i in cases]

    # ── dự án ──

    @app.get("/api/du-an")
    def danh_sach_du_an() -> list[dict]:
        return kho.danh_sach()

    @app.post("/api/du-an", response_model=None)
    def tao_du_an(body: MoTa) -> dict | JSONResponse:
        mo_ta = body.mo_ta.strip()
        if not mo_ta:
            return _loi("Cần lời mô tả công trình.", 400)
        if len(mo_ta) > da.MO_TA_TOI_DA:
            return _loi(f"Lời mô tả dài quá {da.MO_TA_TOI_DA} ký tự; viết gọn lại giúp.", 400)
        return {"ma": kho.tao(mo_ta)}

    @app.get("/api/can-mau")
    def can_mau() -> list[dict]:
        """Các căn mẫu đã duyệt để bắt đầu mà không cần agent."""
        return mb.ds_can_mau()

    @app.get("/api/can-mau/{ma}/anh", response_model=None)
    def anh_can_mau(ma: str) -> FileResponse | JSONResponse:
        if ma not in mb.CAN_MAU:
            return _loi("Không có căn mẫu này.", 404)
        return FileResponse(mb.anh_can_mau(ma), headers={"Cache-Control": "no-cache"})

    @app.post("/api/du-an/tu-mau", response_model=None)
    def tao_tu_mau(body: CanMau) -> dict | JSONResponse:
        if body.ma not in mb.CAN_MAU:
            return _loi("Không có căn mẫu này.", 404)
        return {"ma": kho.mo_ban(mb.doc_can_mau(body.ma), "mau")}

    @app.post("/api/du-an/tu-file", response_model=None)
    async def tao_tu_file(request: Request) -> dict | JSONResponse:
        """Thân yêu cầu là chính nội dung file bản thiết kế (JSON)."""
        raw = b""
        async for part in request.stream():
            raw += part
            if len(raw) > mb.FILE_TOI_DA:
                return _loi("File lớn quá 2 MB, không phải file bản thiết kế.", 400)
        try:
            design = json.loads(raw.decode("utf-8-sig"))
        except (ValueError, RecursionError):
            return _loi("Không đọc được file: đây không phải file .json của BIM Agent.", 400)
        try:
            return {"ma": await asyncio.to_thread(lambda: kho.mo_ban(mb.kiem_ban(design), "file"))}
        except ValueError as e:
            return _loi(str(e), 400)

    @app.get("/api/du-an/{ma}/ban-thiet-ke/{ten}", response_model=None)
    def tai_ban_thiet_ke(ma: str, ten: str) -> FileResponse | JSONResponse:
        """File bản thiết kế của một phiên bản (ban-v003.json) để cất hay chép sang máy khác."""
        d = kho.dir(ma)
        m = re.fullmatch(r"ban-(v[0-9]{3,6}[.]json)", ten)
        if not m or not (d / m[1]).is_file():
            return _loi("Không có phiên bản này.", 404)
        return FileResponse(d / m[1], media_type="application/json", headers={"Cache-Control": "no-cache"})

    @app.get("/api/du-an/{ma}")
    def xem_du_an(ma: str) -> dict:
        return da.chi_tiet(kho.dir(ma))

    @app.post("/api/du-an/{ma}/dung")
    def dung(ma: str) -> dict:
        return {"thong_diep": hang_doi.dung(kho.dir(ma))}

    @app.post("/api/du-an/{ma}/chay-tiep", response_model=None)
    def chay_tiep(ma: str) -> dict | JSONResponse:
        try:
            da.chay_tiep(kho.dir(ma))
        except ValueError as e:
            return _loi(str(e), 409)
        return {"ok": True}

    @app.post("/api/du-an/{ma}/nhan", response_model=None)
    def nhan(ma: str, body: LoiNhan) -> dict | JSONResponse:
        d = kho.dir(ma)
        if not body.noi_dung.strip():
            return _loi("Cần nội dung lời nhắn.", 400)
        if len(body.noi_dung) > da.MO_TA_TOI_DA:
            return _loi("Lời nhắn dài quá; viết gọn lại giúp.", 400)
        try:
            return {"loai": da.nhan_tin(d, body.noi_dung)}
        except ValueError as e:
            return _loi(str(e), 409)

    @app.post("/api/du-an/{ma}/mo-ta", response_model=None)
    def sua_mo_ta(ma: str, body: MoTa) -> dict | JSONResponse:
        d = kho.dir(ma)
        mo_ta = body.mo_ta.strip()
        if not mo_ta:
            return _loi("Cần lời mô tả công trình.", 400)
        if len(mo_ta) > da.MO_TA_TOI_DA:
            return _loi(f"Lời mô tả dài quá {da.MO_TA_TOI_DA} ký tự; viết gọn lại giúp.", 400)
        try:
            da.sua_mo_ta(d, mo_ta)
        except ValueError as e:
            return _loi(str(e), 409)
        return {"ok": True}

    @app.post("/api/du-an/{ma}/hoan-tac", response_model=None)
    def hoan_tac(ma: str) -> dict | JSONResponse:
        try:
            return {"ve_ban": da.hoan_tac(kho.dir(ma))}
        except ValueError as e:
            return _loi(str(e), 409)

    @app.get("/api/du-an/{ma}/mo-hinh/{n}", response_model=None)
    def mo_hinh(ma: str, n: int) -> FileResponse | JSONResponse:
        """Mô hình 3D cho trình xem: sinh từ IFC của bản đó lần đầu (vài giây), sau đó đọc file đã sinh."""
        d = kho.dir(ma)
        ifc, glb = d / "ifc" / f"v{n:03d}.ifc", d / "xem" / f"v{n:03d}" / "mo-hinh.glb"
        if not glb.exists():
            if not ifc.exists():
                return _loi("Bản này chưa dựng mô hình.", 404)
            with khoa_glb:
                if not glb.exists():
                    tao_glb(ifc, glb)
        return FileResponse(glb, media_type="model/gltf-binary", headers={"Cache-Control": "no-cache"})

    @app.get("/api/du-an/{ma}/chi-phi/{n}", response_model=None)
    def xem_chi_phi(ma: str, n: int) -> dict | JSONResponse:
        k = chi_phi(kho.dir(ma), n)
        return k if k else _loi("Bản này chưa xuất bảng khối lượng.", 404)

    @app.put("/api/du-an/{ma}/don-gia", response_model=None)
    def sua_gia(ma: str, body: DonGia, phien_ban: int | None = None) -> dict | JSONResponse:
        d = kho.dir(ma)
        try:
            canh_bao = sua_don_gia(d, body.don_gia)
        except ValueError as e:
            return _loi(str(e), 400)
        return {**(chi_phi(d, phien_ban) or {} if phien_ban else {}), "canh_bao": canh_bao}

    # ── chế độ chuyên sâu ──

    @app.get("/api/khuon-mau")
    def khuon_mau() -> dict:
        return cs.khuon_mau()

    @app.get("/api/du-an/{ma}/chuyen-sau")
    def chuyen_sau(ma: str) -> dict:
        from bim_agent.agent.session import Session

        d = kho.dir(ma)
        s = Session(d)
        return {"thiet_ke": cs.thiet_ke(d), "lich_su": cs.lich_su(d, s), "nhat_ky": cs.nhat_ky(d, s)}

    @app.put("/api/du-an/{ma}/nhap", response_model=None)
    def sua_nhap(ma: str, body: ThaoTac) -> dict | JSONResponse:
        try:
            return cs.sua_nhap(kho.dir(ma), body.thao_tac, body.keo)
        except cs.LoiKhuon as e:
            return JSONResponse({"loi": str(e), "loi_truong": e.loi_truong}, status_code=400)
        except ValueError as e:
            return _loi(str(e), 409)

    @app.delete("/api/du-an/{ma}/nhap")
    def bo_nhap(ma: str) -> dict:
        return cs.bo_nhap(kho.dir(ma))

    @app.post("/api/du-an/{ma}/nhap/dung", response_model=None)
    def dung_nhap(ma: str) -> dict | JSONResponse:
        d = kho.dir(ma)
        try:
            so = cs.dung_nhap(d)
        except ValueError as e:
            return _loi(str(e), 409)
        hang_doi.ngung_xuat(d)
        return {"viec": so}

    @app.get("/api/du-an/{ma}/so-sanh/{a}/{b}", response_model=None)
    def so_sanh(ma: str, a: int, b: int) -> dict | JSONResponse:
        d = kho.dir(ma)
        fa, fb = d / f"v{a:03d}.json", d / f"v{b:03d}.json"
        if a < 1 or b < 1 or not fa.exists() or not fb.exists():
            return _loi("Không có phiên bản này.", 404)
        return {"thay_doi": cs.so_sanh(json.loads(fa.read_text(encoding="utf-8")),
                                       json.loads(fb.read_text(encoding="utf-8")))}

    @app.post("/api/du-an/{ma}/quay-lai", response_model=None)
    def quay_lai(ma: str, body: QuayLai) -> dict | JSONResponse:
        try:
            return {"ve_ban": da.hoan_tac(kho.dir(ma), body.phien_ban)}
        except ValueError as e:
            return _loi(str(e), 409)

    @app.get("/api/cai-dat")
    def xem_cai_dat() -> dict:
        return cs.cai_dat_xem(du_an)

    @app.put("/api/cai-dat", response_model=None)
    def luu_cai_dat(body: dict[str, Any]) -> dict | JSONResponse:
        try:
            return cs.luu_cai_dat(du_an, body)
        except ValueError as e:
            return _loi(str(e), 400)

    @app.get("/api/du-an/{ma}/su-kien")
    async def su_kien(ma: str, request: Request) -> StreamingResponse:
        d = kho.dir(ma)

        async def gen():
            last, sent, ping = None, "", time.monotonic()
            while not await request.is_disconnected():
                sig = _chu_ky(d)
                if sig != last:  # file đổi (kể cả nhịp tim của việc nặng): đọc lại, chỉ gửi khi nội dung khác
                    last = sig
                    body = await asyncio.to_thread(da.chi_tiet, d)
                    snap = json.dumps(body, ensure_ascii=False)
                    key = json.dumps({k: v for k, v in body.items() if k != "sua_luc_s"}, ensure_ascii=False)
                    if key != sent:
                        sent = key
                        yield f"event: du-an\ndata: {snap}\n\n"
                        ping = time.monotonic()
                if time.monotonic() - ping > PING_GIAY:
                    yield ": ping\n\n"
                    ping = time.monotonic()
                await asyncio.sleep(0.5)

        return StreamingResponse(gen(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @app.get("/api/du-an/{ma}/file/{rest:path}", response_model=None)
    def file_du_an(ma: str, rest: str) -> FileResponse | JSONResponse:
        d = kho.dir(ma).resolve()
        f = (d / rest).resolve()
        if not f.is_relative_to(d) or not f.is_file() or f.relative_to(d).parts[0] not in da.FILE_PHAT:
            return _loi("Không có file này.", 404)
        return FileResponse(f, headers={"Cache-Control": "no-cache"})

    # ── giao diện ──

    @app.get("/api/{rest:path}")
    def api_404(rest: str) -> JSONResponse:
        return _loi("Không có đường dẫn này.", 404)

    @app.get("/{rest:path}", response_model=None)
    def giao_dien(rest: str) -> FileResponse | HTMLResponse | JSONResponse:
        index = dist / "index.html"
        if not index.exists():
            return HTMLResponse(CHUA_BUILD, status_code=503)
        if rest:
            f = (dist / rest).resolve()
            if f.is_relative_to(dist) and f.is_file():
                return FileResponse(f, headers={"Cache-Control": "public, max-age=31536000, immutable"}
                                    if f.parent.name == "assets" else None)
            if "." in Path(rest).name or not f.is_relative_to(dist):
                return _loi("Không có file này.", 404)
        return FileResponse(index, headers={"Cache-Control": "no-cache"})

    return app
