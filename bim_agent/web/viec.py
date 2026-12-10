"""Tiến trình con chạy một việc nặng: `python -m bim_agent.web.viec <du-an>/<mã>/viec/NNN.json`.

Loại việc:
- thiet_ke, tiep: chạy agent (tiep = làm tiếp phiên tạm dừng);
- sua_bang_loi, tra_loi: người dùng nhắn thêm (sửa bằng lời, trả lời câu hỏi lại) rồi chạy agent;
- xuat: xuất trọn bộ một phiên bản (khối lượng, chi phí, bản vẽ, ảnh, glTF) vào xuat/vNNN/; trước hết sinh mô hình 3D
  cho trình xem (xem/vNNN/mo-hinh.glb) để màn kết quả mở được ngay;
- hoan_tac: chép một bản cũ thành phiên bản mới (không ghi đè), dựng và kiểm tra lại, không gọi AI.
Agent xong (hoặc hoàn tác xong) mà có bản đã dựng thì tự xếp việc xuat cho bản đó.

Biến môi trường: BIM_AI=gia:<kịch bản.json> dùng model giả (thử giao diện, không tốn lượt Gemini);
BIM_RENDER=0 bỏ render (nhẹ máy, test), BIM_RENDER=gia:<ảnh.png> thay render bằng chép một ảnh có sẵn (demo, e2e);
BIM_TU_XUAT=0 không tự xếp việc xuất.
"""

from __future__ import annotations

import os
import shutil
import sys
import threading
import time
import traceback
from pathlib import Path
from typing import Any

from bim_agent.web.hang_doi import LOAI_AGENT, NHIP_GIAY, doc_viec, ghi_viec, them_viec


def _model(loai: str, mo_ta: str):
    from bim_agent import ai

    spec = os.environ.get("BIM_AI", "")
    if spec.startswith("gia:"):
        from bim_agent.ai.fake import from_rules

        return from_rules(spec[4:], loai, mo_ta)
    return ai.make_model()


def _render():
    spec = os.environ.get("BIM_RENDER", "")
    if spec == "0":
        return None
    if spec.startswith("gia:"):
        src = Path(spec[4:])

        def chep_anh(ifc: Path, out_dir: Path) -> Path:
            out_dir.mkdir(parents=True, exist_ok=True)
            png = out_dir / "phoi_canh.png"
            shutil.copyfile(src, png)
            return png

        return chep_anh
    from bim_agent.agent.tools import render_preview

    return render_preview


def _render_that() -> bool:
    """Xuất hồ sơ có render Blender không (render giả hay tắt render thì không)."""
    spec = os.environ.get("BIM_RENDER", "")
    return spec != "0" and not spec.startswith("gia:")


def chay_agent(du_an: Path, job: dict[str, Any]) -> dict[str, Any]:
    from bim_agent.agent.loop import follow_up, run_agent
    from bim_agent.agent.session import Session
    from bim_agent.agent.tools import Toolbox
    from bim_agent.web.cai_dat import doc_cai_dat

    session = Session.open(du_an)
    if job["loai"] in ("sua_bang_loi", "tra_loi"):
        follow_up(session, job["tham_so"]["noi_dung"])
    model = _model(job["loai"], session.mo_ta)
    cai_dat = doc_cai_dat(du_an.parent)
    box = Toolbox(session, model, render=_render(), score_pass=cai_dat["diem_anh"])
    r = run_agent(session, model, box, max_rounds=cai_dat["so_vong"], log=lambda s: print(s, flush=True))
    if not r.xong:
        return {"trang_thai": "tam_dung", "thong_diep": r.thong_diep}
    n = r.phien_ban
    if (r.ly_do != "hoi_lai" and n and str(n) in session.data.get("kiem_tra", {})
            and os.environ.get("BIM_TU_XUAT", "1") != "0"):
        them_viec(du_an, "xuat", {"phien_ban": n})
    return {"trang_thai": "xong", "thong_diep": r.thong_diep}


def hoan_tac(du_an: Path, job: dict[str, Any]) -> dict[str, Any]:
    from bim_agent.agent.session import Session
    from bim_agent.agent.tools import Toolbox
    from bim_agent.ai import ToolCall

    session = Session.open(du_an)
    m = int(job["tham_so"]["ve_ban"])
    d = session.data
    before = d.get("ket_thuc")
    log = du_an / "nhat-ky.jsonl"
    lines = sum(1 for _ in log.open(encoding="utf-8")) if log.exists() else 0
    d.setdefault("lan_sua", []).append({"thoi_gian": time.strftime("%Y-%m-%d %H:%M:%S"),
                                        "noi_dung": f"Hoàn tác về bản v{m:03d}", "truoc": before, "tu_dong": lines,
                                        "hoan_tac": True})
    n = session.save_version(session.version(m))
    # ghi kết thúc trước khi dựng: bị dừng giữa chừng thì dự án vẫn ở trạng thái xong (không rơi vào "chạy tiếp"
    # khiến agent thiết kế lại từ đầu)
    d["ket_thuc"] = {"ly_do": "hoan_tac", "phien_ban": n,
                     "tom_tat": f"Đã quay lại bản v{m:03d}, lưu thành bản mới v{n:03d} (không xoá bản nào)."}
    d["vong_lap"] = {"vong": 0, "luot": 0, "im_lang": 0, "lap_loi": {}, "tu_ban": n}
    d["lich_su"] = []
    if str(m) in d.get("cham", {}):
        d["cham"][str(n)] = dict(d["cham"][str(m)])  # cùng bản thiết kế nên cùng ảnh, cùng điểm
    session.save()
    box = Toolbox(session, model=None, render=None)  # type: ignore[arg-type]  # chỉ dựng và kiểm tra, không gọi AI
    box.run(ToolCall("dung_va_kiem_tra", {}, "hoan-tac"))
    if str(n) in d.get("kiem_tra", {}) and os.environ.get("BIM_TU_XUAT", "1") != "0":
        them_viec(du_an, "xuat", {"phien_ban": n})
    return {"trang_thai": "xong", "thong_diep": d["ket_thuc"]["tom_tat"]}


def xuat(du_an: Path, job: dict[str, Any]) -> dict[str, Any]:
    from bim_agent.export import export
    from bim_agent.web.chi_phi import bang_gia, ghi_lai
    from bim_agent.web.mo_hinh_3d import tao_glb

    n = int(job["tham_so"]["phien_ban"])
    glb = du_an / "xem" / f"v{n:03d}" / "mo-hinh.glb"
    if not glb.exists() and (du_an / "ifc" / f"v{n:03d}.ifc").exists():
        tao_glb(du_an / "ifc" / f"v{n:03d}.ifc", glb)
    k = export(du_an / f"v{n:03d}.json", du_an / "xuat" / f"v{n:03d}", render=_render_that(),
               prices=bang_gia(du_an), log=lambda s: print(s, flush=True))
    for s in ghi_lai(du_an, n):  # người dùng sửa đơn giá trong lúc đang xuất: ghi lại theo giá mới nhất
        print(s, flush=True)
    return {"trang_thai": "xong", "thong_diep": f"Đã xuất hồ sơ bản v{n:03d}.",
            "ket_qua": {"phien_ban": n, "giay": k.seconds}}


def main(argv: list[str]) -> int:
    f = Path(argv[0])
    du_an = f.parent.parent
    job = doc_viec(f)
    lock = threading.Lock()
    done = threading.Event()

    def nhip() -> None:  # nhịp tim: máy chủ mở lại thấy nhịp còn mới thì biết việc vẫn đang chạy
        while not done.wait(NHIP_GIAY):
            with lock:
                job["nhip"] = time.time()
                ghi_viec(f, job)

    threading.Thread(target=nhip, daemon=True).start()
    try:
        if job["loai"] in LOAI_AGENT:
            ket = chay_agent(du_an, job)
        elif job["loai"] == "xuat":
            ket = xuat(du_an, job)
        elif job["loai"] == "hoan_tac":
            ket = hoan_tac(du_an, job)
        else:
            raise ValueError(f"không biết loại việc {job['loai']}")
    except Exception as e:
        traceback.print_exc()
        log = f.with_suffix(".log").name
        ket = {"trang_thai": "loi", "thong_diep": f"Gặp lỗi: {e}. Chi tiết kỹ thuật ở {log}. Bấm Chạy tiếp để thử lại."}
    done.set()
    with lock:
        job.update(ket, xong_luc=time.time(), nhip=time.time())
        ghi_viec(f, job)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
