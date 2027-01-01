"""Tiến trình con chạy một việc nặng: `python -m backend.server.job_worker <du-an>/<mã>/viec/NNN.json`.

Loại việc:
- thiet_ke, tiep: chạy agent (tiep = làm tiếp phiên tạm dừng);
- sua_bang_loi, tra_loi: người dùng nhắn thêm (sửa bằng lời, trả lời câu hỏi lại) rồi chạy agent;
- xuat: xuất trọn bộ một phiên bản (khối lượng, chi phí, bản vẽ, ảnh, glTF) vào xuat/vNNN/; trước hết sinh mô hình 3D
  cho trình xem (xem/vNNN/mo-hinh.glb) để màn kết quả mở được ngay;
- render_goc: render một góc ảnh của bản đã xuất, khi người dùng bấm ở màn kết quả (backend.server.renders);
- hoan_tac: chép một bản cũ thành phiên bản mới (không ghi đè), dựng và kiểm tra lại, không gọi AI;
- mo_ban: dựng và kiểm tra bản thiết kế có sẵn của dự án mở từ căn mẫu hay từ file (phiên bản 1), không gọi AI;
- sua_tay: lưu bản nháp sửa tay ở màn chuyên sâu (nhap.json) thành phiên bản mới, dựng và kiểm tra, không gọi AI.
Agent xong (hoặc hoàn tác, sửa tay, mở bản xong) mà có bản đã dựng thì tự xếp việc xuat cho bản đó.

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

from backend.server.job_queue import AGENT_JOBS, HEARTBEAT_S, add_job, read_job, requeue_stopped_export, write_job
from backend.server.renders import render_view_job


def _model(loai: str, mo_ta: str):
    from backend import ai

    spec = os.environ.get("BIM_AI", "")
    if spec.startswith("gia:"):
        from backend.ai.fake import from_rules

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
    from backend.agent.tools import render_preview

    return render_preview


def _real_render() -> bool:
    """Xuất hồ sơ có render Blender không (render giả hay tắt render thì không)."""
    spec = os.environ.get("BIM_RENDER", "")
    return spec != "0" and not spec.startswith("gia:")


def run_agent_job(du_an: Path, job: dict[str, Any]) -> dict[str, Any]:
    from backend.agent.loop import follow_up, run_agent
    from backend.agent.session import Session
    from backend.agent.tools import Toolbox
    from backend.server.agent_settings import read_settings

    session = Session.open(du_an)
    if job["loai"] in ("sua_bang_loi", "tra_loi"):
        follow_up(session, job["tham_so"]["noi_dung"])
    model = _model(job["loai"], session.mo_ta)
    cai_dat = read_settings(du_an.parent)
    box = Toolbox(session, model, render=_render(), score_pass=cai_dat["diem_anh"])
    dau = int(session.data.get("usage", {}).get("luot_goi", 0))
    job["luot_dau"] = dau  # nhịp tim ghi ra file: màn cài đặt đếm được lượt gọi AI hôm nay cả khi việc đang chạy
    r = run_agent(session, model, box, max_rounds=cai_dat["so_vong"], log=lambda s: print(s, flush=True))
    luot = {"luot_goi": int(session.data.get("usage", {}).get("luot_goi", 0)) - dau}
    if not r.xong:
        return {"trang_thai": "tam_dung", "thong_diep": r.thong_diep, **luot}
    n = r.phien_ban
    if (r.ly_do != "hoi_lai" and n and str(n) in session.data.get("kiem_tra", {})
            and os.environ.get("BIM_TU_XUAT", "1") != "0"):
        add_job(du_an, "xuat", {"phien_ban": n})
    return {"trang_thai": "xong", "thong_diep": r.thong_diep, **luot}


def _open_turn(session: Any, noi_dung: str, **co: bool) -> dict[str, Any] | None:
    """Mở một lượt không gọi AI (hoàn tác, sửa tay) giống lời nhắn của người dùng: hội thoại và bảng các vòng hiện
    đúng lượt này. Trả kết thúc của lượt trước."""
    d = session.data
    before = d.get("ket_thuc")
    log = session.dir / "nhat-ky.jsonl"
    lines = sum(1 for _ in log.open(encoding="utf-8")) if log.exists() else 0
    d.setdefault("lan_sua", []).append({"thoi_gian": time.strftime("%Y-%m-%d %H:%M:%S"), "noi_dung": noi_dung,
                                        "truoc": before, "tu_dong": lines, **co})
    d["lich_su"] = []
    return before


def revert_job(du_an: Path, job: dict[str, Any]) -> dict[str, Any]:
    from backend.agent.session import Session
    from backend.agent.tools import Toolbox
    from backend.ai import ToolCall

    session = Session.open(du_an)
    m = int(job["tham_so"]["ve_ban"])
    d = session.data
    quay_lai = bool(job["tham_so"].get("quay_lai"))
    loi = f"Quay lại bản v{m:03d}" if quay_lai else f"Hoàn tác về bản v{m:03d}"
    _open_turn(session, loi, hoan_tac=True, **({"quay_lai": True} if quay_lai else {}))
    n = session.save_version(session.version(m))
    d.setdefault("nguon_ban", {})[str(n)] = {"ai": "Bạn, hoàn tác" if not quay_lai else "Bạn, quay lại bản cũ",
                                             "noi_dung": loi}
    # ghi kết thúc trước khi dựng: bị dừng giữa chừng thì dự án vẫn ở trạng thái xong (không rơi vào "chạy tiếp"
    # khiến agent thiết kế lại từ đầu)
    d["ket_thuc"] = {"ly_do": "hoan_tac", "phien_ban": n,
                     "tom_tat": f"Đã quay lại bản v{m:03d}, lưu thành bản mới v{n:03d} (không xoá bản nào)."}
    d["vong_lap"] = {"vong": 0, "luot": 0, "im_lang": 0, "lap_loi": {}, "tu_ban": n}
    if str(m) in d.get("cham", {}):
        d["cham"][str(n)] = dict(d["cham"][str(m)])  # cùng bản thiết kế nên cùng ảnh, cùng điểm
    session.save()
    box = Toolbox(session, model=None, render=None)  # type: ignore[arg-type]  # chỉ dựng và kiểm tra, không gọi AI
    box.run(ToolCall("dung_va_kiem_tra", {}, "hoan-tac"))
    if str(n) in d.get("kiem_tra", {}) and os.environ.get("BIM_TU_XUAT", "1") != "0":
        add_job(du_an, "xuat", {"phien_ban": n})
    return {"trang_thai": "xong", "thong_diep": d["ket_thuc"]["tom_tat"]}


def open_design_job(du_an: Path, job: dict[str, Any]) -> dict[str, Any]:
    """Dựng phiên bản 1 của dự án mở từ căn mẫu hoặc file. Chưa xong thì chưa ghi kết thúc: "Chạy tiếp" dựng lại."""
    from backend.agent.session import Session
    from backend.agent.tools import Toolbox
    from backend.ai import ToolCall
    from backend.server.progress import OPENED_FROM, counts_text

    session = Session.open(du_an)
    d = session.data
    n = session.latest
    box = Toolbox(session, model=None, render=None)  # type: ignore[arg-type]  # chỉ dựng và kiểm tra, không gọi AI
    box.run(ToolCall("dung_va_kiem_tra", {}, "mo-ban"))
    built = d.get("kiem_tra", {}).get(str(n))
    if not built:
        return {"trang_thai": "loi", "thong_diep": "Không dựng được mô hình từ bản thiết kế này."}
    d["ket_thuc"] = {"ly_do": "mo_ban", "phien_ban": n,
                     "tom_tat": f"{OPENED_FROM[d['ban_dau']['nguon']]}, đã dựng xong: {counts_text(built['dem'])}. "
                                "Muốn đổi gì thì bật Chế độ chuyên sâu để tự sửa, hoặc nhắn cho agent."}
    d["vong_lap"] = {"vong": 0, "luot": 0, "im_lang": 0, "lap_loi": {}, "tu_ban": n}
    session.save()
    if os.environ.get("BIM_TU_XUAT", "1") != "0":
        add_job(du_an, "xuat", {"phien_ban": n})
    return {"trang_thai": "xong", "thong_diep": d["ket_thuc"]["tom_tat"]}


def manual_edit_job(du_an: Path, job: dict[str, Any]) -> dict[str, Any]:
    """Bản nháp sửa tay → phiên bản mới, dựng và kiểm tra đầy đủ (không gọi AI, không tự sửa lỗi người dùng để lại).

    Bản nháp chỉ xoá khi đã dựng xong: bị dừng hay gặp lỗi giữa chừng thì bản đã giao không đổi và bấm dựng lại được.
    """
    from backend.agent.session import Session, remove_file
    from backend.agent.tools import Toolbox
    from backend.ai import ToolCall
    from backend.server.draft import DRAFT_FILE, read_draft
    from backend.server.progress import counts_text

    session = Session.open(du_an)
    nhap = read_draft(du_an)
    if not nhap:
        return {"trang_thai": "loi", "thong_diep": "Không còn bản nháp để dựng lại."}
    d = session.data
    changes = [str(x) for x in nhap.get("thay_doi", [])]
    before = _open_turn(session, "Sửa tay: " + "; ".join(changes), sua_tay=True)
    n = session.save_version(nhap["ban_thiet_ke"])
    d.setdefault("nguon_ban", {})[str(n)] = {"ai": "Bạn, sửa tay", "noi_dung": "; ".join(changes)}
    old = (before or {}).get("phien_ban")
    d["ket_thuc"] = {"ly_do": "sua_tay", "phien_ban": old,
                     "tom_tat": f"Chưa dựng xong bản bạn sửa tay (v{n:03d}). Bản nháp vẫn giữ ở chế độ chuyên sâu; "
                                "bấm Kiểm tra đầy đủ và dựng lại để thử lại."}
    d["vong_lap"] = {"vong": 0, "luot": 0, "im_lang": 0, "lap_loi": {}, "tu_ban": n}
    session.save()
    box = Toolbox(session, model=None, render=None)  # type: ignore[arg-type]  # chỉ dựng và kiểm tra, không gọi AI
    box.run(ToolCall("dung_va_kiem_tra", {}, "sua-tay"))
    built = d.get("kiem_tra", {}).get(str(n))
    if not built:
        requeue_stopped_export(du_an, old)
        return {"trang_thai": "loi", "thong_diep": "Không dựng được bản sửa tay; xem báo lỗi ở bản nháp."}
    d["ket_thuc"] = {"ly_do": "sua_tay", "phien_ban": n,
                     "tom_tat": f"Đã dựng lại bản bạn sửa tay thành phiên bản {n}: {counts_text(built['dem'])}."}
    session.save()
    remove_file(du_an / DRAFT_FILE)
    if os.environ.get("BIM_TU_XUAT", "1") != "0":
        add_job(du_an, "xuat", {"phien_ban": n})
    return {"trang_thai": "xong", "thong_diep": d["ket_thuc"]["tom_tat"]}


def export_job(du_an: Path, job: dict[str, Any]) -> dict[str, Any]:
    from backend.outputs.export import export
    from backend.server.costs import price_table, rewrite_cost_files
    from backend.server.glb import write_glb

    n = int(job["tham_so"]["phien_ban"])
    glb = du_an / "xem" / f"v{n:03d}" / "mo-hinh.glb"
    if not glb.exists() and (du_an / "ifc" / f"v{n:03d}.ifc").exists():
        write_glb(du_an / "ifc" / f"v{n:03d}.ifc", glb)
    k = export(du_an / f"v{n:03d}.json", du_an / "xuat" / f"v{n:03d}", render=_real_render(),
               prices=price_table(du_an), log=lambda s: print(s, flush=True))
    for s in rewrite_cost_files(du_an, n):  # người dùng sửa đơn giá trong lúc đang xuất: ghi lại theo giá mới nhất
        print(s, flush=True)
    return {"trang_thai": "xong", "thong_diep": f"Đã xuất hồ sơ bản v{n:03d}.",
            "ket_qua": {"phien_ban": n, "giay": k.seconds}}


def main(argv: list[str]) -> int:
    f = Path(argv[0])
    du_an = f.parent.parent
    job = read_job(f)
    lock = threading.Lock()
    done = threading.Event()

    def nhip() -> None:  # nhịp tim: máy chủ mở lại thấy nhịp còn mới thì biết việc vẫn đang chạy
        while not done.wait(HEARTBEAT_S):
            with lock:
                job["nhip"] = time.time()
                write_job(f, job)

    threading.Thread(target=nhip, daemon=True).start()
    try:
        if job["loai"] in AGENT_JOBS:
            ket = run_agent_job(du_an, job)
        elif job["loai"] == "xuat":
            ket = export_job(du_an, job)
        elif job["loai"] == "render_goc":
            ket = render_view_job(du_an, job)
        elif job["loai"] == "hoan_tac":
            ket = revert_job(du_an, job)
        elif job["loai"] == "sua_tay":
            ket = manual_edit_job(du_an, job)
        elif job["loai"] == "mo_ban":
            ket = open_design_job(du_an, job)
        else:
            raise ValueError(f"không biết loại việc {job['loai']}")
    except Exception as e:
        traceback.print_exc()
        log = f.with_suffix(".log").name
        ket = {"trang_thai": "loi", "thong_diep": f"Gặp lỗi: {e}. Chi tiết kỹ thuật ở {log}. Bấm Chạy tiếp để thử lại."}
    done.set()
    with lock:
        job.update(ket, xong_luc=time.time(), nhip=time.time())
        write_job(f, job)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
