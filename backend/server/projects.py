"""Dự án trên giao diện = một phiên agent + thông tin dự án + việc nặng + đầu ra từng phiên bản.

    du-an/<mã>/
        du-an.json      {ma, tao_luc}
        mo-ta.txt, state.json, v001.json…, ifc/, xem/, nhat-ky.jsonl   (phiên agent, backend.agent.session)
        viec/001.json…  việc nặng (backend.server.job_queue)
        xuat/v001/…     đầu ra trọn bộ của từng phiên bản (backend.outputs.export)

Trạng thái hiển thị suy ra từ file, không lưu riêng: file là nguồn sự thật duy nhất.
"""

from __future__ import annotations

import json
import os
import re
import time
import unicodedata
from pathlib import Path
from typing import Any

from backend.agent.session import Session, replace_file
from backend.agent.tools import CONFLICT_KINDS
from backend.server.agent_settings import read_settings
from backend.server.draft import draft_summary
from backend.server.job_queue import ACTIVE, add_job, list_jobs
from backend.server.open_design import description_of
from backend.server.progress import OPENED_FROM, agent_steps, issues, preview_image
from backend.server.results import delivered_version, result_view

ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,79}$")
MAX_DESCRIPTION = 6000
PUBLIC_DIRS = ("xuat", "xem", "ifc")  # chỉ phát file đầu ra; trạng thái, nhật ký, lịch sử trò chuyện đi qua API riêng


class ProjectNotFound(LookupError):
    pass


def _slug(text: str, words: int = 5) -> str:
    t = unicodedata.normalize("NFKD", text.replace("đ", "d").replace("Đ", "D")).encode("ascii", "ignore").decode()
    parts = re.findall(r"[a-z0-9]+", t.lower())[:words]
    return "-".join(parts)[:48].strip("-") or "du-an"


def _title_from_description(mo_ta: str) -> str:
    first = re.split(r"(?<=[.!?\n])\s", mo_ta.strip(), maxsplit=1)[0].rstrip(".")
    return first if len(first) <= 70 else first[:67].rsplit(" ", 1)[0] + "…"


def _when(t: float) -> str:
    now = time.localtime()
    lt = time.localtime(t)
    days = (time.mktime(now[:3] + (0, 0, 0) + now[6:]) - time.mktime(lt[:3] + (0, 0, 0) + lt[6:])) // 86400
    if days <= 0:
        return f"Hôm nay {time.strftime('%H:%M', lt)}"
    if days == 1:
        return f"Hôm qua {time.strftime('%H:%M', lt)}"
    if days < 7:
        return f"{int(days)} ngày trước"
    return time.strftime("%d/%m/%Y", lt)


def _so(x: float) -> str:
    return f"{x:.1f}".rstrip("0").rstrip(".").replace(".", ",")


class ProjectStore:
    def __init__(self, root: Path):
        self.root = Path(root)

    def dir(self, ma: str) -> Path:
        if not ID_RE.match(ma or "") or not (self.root / ma / "du-an.json").exists():
            raise ProjectNotFound(ma)
        return self.root / ma

    def _new_dir(self, ten: str) -> Path:
        """Thư mục mới, trống cho một dự án; chưa hiện trong danh sách tới khi có du-an.json."""
        base = f"{_slug(ten)}-{time.strftime('%y%m%d-%H%M%S')}"
        self.root.mkdir(parents=True, exist_ok=True)
        for k in range(1, 100):
            ma = base if k == 1 else f"{base}-{k}"
            try:
                (self.root / ma).mkdir()
                return self.root / ma
            except FileExistsError:
                continue
        raise OSError(f"không tạo được thư mục dự án {base}")

    @staticmethod
    def _write_marker(d: Path) -> None:
        (d / "du-an.json").write_text(json.dumps({"ma": d.name, "tao_luc": time.time()}, ensure_ascii=False),
                                      encoding="utf-8")

    def create(self, mo_ta: str, chay: bool = True) -> str:
        mo_ta = mo_ta.strip()
        d = self._new_dir(mo_ta)
        Session.at(d, mo_ta)
        self._write_marker(d)
        if chay:
            add_job(d, "thiet_ke")
        return d.name

    def create_from_design(self, design: dict[str, Any], nguon: str) -> str:
        """Dự án từ một bản thiết kế đã kiểm (open_design.check_design): thành phiên bản 1 rồi dựng, không gọi AI.
        nguon: "mau" (căn mẫu) hoặc "file"."""
        ten = str(design.get("tieu_de") or "Bản thiết kế")
        d = self._new_dir(ten)
        s = Session.at(d, description_of(design, nguon))
        n = s.save_version(design)
        s.data["ban_dau"] = {"nguon": nguon, "ten": ten}
        s.data["nguon_ban"] = {str(n): {"ai": "Bạn", "noi_dung": OPENED_FROM[nguon]}}
        s.save()
        self._write_marker(d)
        add_job(d, "mo_ban")
        return d.name

    def all(self) -> list[dict[str, Any]]:
        out = []
        for f in self.root.glob("*/du-an.json") if self.root.exists() else []:
            try:
                out.append(project_summary(f.parent))
            except (OSError, json.JSONDecodeError):
                continue
        return sorted(out, key=lambda d: d["sua_luc_s"], reverse=True)


# ── trạng thái hiển thị ──


def _modified_at(d: Path) -> float:
    files = [d / "state.json", d / "du-an.json", *(d / "viec").glob("*.json")]
    return max((f.stat().st_mtime for f in files if f.exists()), default=0.0)


def project_status(d: Path, s: Session, viec: list[dict[str, Any]]) -> tuple[str, str, str]:
    """(trạng thái, nhãn, mức màu) cho thẻ dự án và đầu trang."""
    active = [v for v in viec if v["trang_thai"] in ACTIVE]
    if active:
        if any(v["loai"] == "xuat" for v in active) and not any(v["loai"] != "xuat" for v in active):
            return "dang_lam", "Đang xuất bản vẽ và chi phí", "trung"
        if active[0]["loai"] == "hoan_tac":
            return "dang_lam", "Đang quay lại bản cũ", "trung"
        if active[0]["loai"] == "sua_tay":
            return "dang_lam", "Đang dựng lại bản sửa tay", "trung"
        if active[0]["loai"] == "mo_ban":
            return "dang_lam", "Đang dựng mô hình", "trung"
        return "dang_lam", "Agent đang làm", "trung"
    end = s.data.get("ket_thuc")
    last = next((v for v in reversed(viec) if v["loai"] != "xuat"), None)
    if not end:
        if last and last["trang_thai"] == "loi":
            return "loi", "Gặp lỗi · chạy tiếp được", "loi"
        if last and last["trang_thai"] in ("tam_dung", "huy") or s.data.get("tam_dung"):
            return "tam_dung", "Tạm dừng · chạy tiếp được", "canh_bao"
        return "moi", "Chưa chạy", "trung"
    ly_do = end["ly_do"]
    if ly_do == "hoi_lai":
        return "hoi_lai", "Agent đang chờ bạn trả lời", "canh_bao"
    if ly_do == "dung":
        return "xong", "Đã dừng", "trung"
    n = end.get("phien_ban") or s.latest
    built = s.data.get("kiem_tra", {}).get(str(n)) if n else None
    if not built:
        return "xong", "Chưa dựng được mô hình", "loi"
    dem = built["dem"]
    if dem["loi"]:
        return "xong", f"Còn {dem['loi']} lỗi", "loi"
    tail = f" · {dem['canh_bao']} cảnh báo" if dem["canh_bao"] else ""
    score = s.data.get("cham", {}).get(str(n))
    if ly_do == "dat" or not score:
        return "xong", f"Đạt{tail}", "dat"
    return "xong", f"Đạt luật · ảnh {_so(float(score['diem_chung']))}/10{tail}", "dat"


def _cover_image(d: Path, s: Session) -> str | None:
    n = (s.data.get("ket_thuc") or {}).get("phien_ban") or s.latest
    for v in range(n or 0, 0, -1):
        for p in (d / "xuat" / f"v{v:03d}" / "render" / "phoi_canh.png", d / "xem" / f"v{v:03d}" / "phoi_canh.png"):
            if p.exists():
                return f"/api/du-an/{d.name}/file/{p.relative_to(d).as_posix()}"
    return None


def _title(s: Session) -> str:
    n = s.latest
    if n:
        try:
            return s.version(n).get("tieu_de") or _title_from_description(s.mo_ta)
        except (OSError, json.JSONDecodeError):
            pass
    return _title_from_description(s.mo_ta)


def _read(d: Path) -> tuple[Session, list[dict[str, Any]]]:
    """Phiên làm việc và danh sách việc, đọc đúng một lần cho cả câu trả lời. Đọc việc trước: việc ghi xong phiên rồi
    mới báo xong, nên thấy việc đã xong thì phiên đọc sau đó chắc chắn đủ."""
    viec = list_jobs(d)
    return Session(d), viec


def project_summary(d: Path) -> dict[str, Any]:
    return _summary(d, *_read(d))


def _summary(d: Path, s: Session, viec: list[dict[str, Any]]) -> dict[str, Any]:
    tt, nhan, muc = project_status(d, s, viec)
    t = _modified_at(d)
    return {"ma": d.name, "tieu_de": _title(s), "trang_thai": tt, "nhan": nhan, "muc": muc, "phien_ban": s.latest,
            "sua_luc": _when(t), "sua_luc_s": t, "anh": _cover_image(d, s)}


def _job_brief(v: dict[str, Any]) -> dict[str, Any]:
    keys = ("so", "loai", "trang_thai", "tao_luc", "bat_dau", "xong_luc", "thong_diep", "tham_so")
    return {k: v.get(k) for k in keys}


def project_detail(d: Path) -> dict[str, Any]:
    """Toàn bộ những gì các màn cần biết về một dự án, đọc từ file."""
    s, viec = _read(d)
    out = _summary(d, s, viec)
    data = s.data
    end = data.get("ket_thuc")
    n = s.latest
    design = s.version(n) if n else None
    cai = read_settings(d.parent)
    conflicts = (end or {}).get("mau_thuan", []) if (end or {}).get("ly_do") == "hoi_lai" else []
    out.update(
        mo_ta=s.mo_ta,
        viec=[_job_brief(v) for v in viec],
        ket_thuc=end,
        mau_thuan=[{**m, "loai_ten": CONFLICT_KINDS.get(m.get("loai", ""), "")} for m in conflicts
                   if isinstance(m, dict)],
        tam_dung=data.get("tam_dung"),
        vong=data.get("vong_lap", {}).get("vong", 0),
        vong_toi_da=cai["so_vong"],
        buoc=agent_steps(d, s, viec, render=os.environ.get("BIM_RENDER") != "0", nguong=cai["diem_anh"]),
        van_de=issues(d, s),
        anh_xem=preview_image(d, s),
        ket_qua=result_view(d, s, viec, nguong=cai["diem_anh"]),
        yeu_cau=data.get("yeu_cau", {}),
        gia_dinh=(design or {}).get("gia_dinh", []),
        kiem_tra={k: v["dem"] for k, v in data.get("kiem_tra", {}).items()},
        cham={k: v["diem_chung"] for k, v in data.get("cham", {}).items()},
        lan_sua=[{"thoi_gian": x["thoi_gian"], "noi_dung": x["noi_dung"]} for x in data.get("lan_sua", [])],
        xuat=sorted(int(p.name[1:]) for p in (d / "xuat").glob("v[0-9][0-9][0-9]") if (p / "xuat.json").exists()),
        usage=data.get("usage", {}),
        nhap=draft_summary(d),
    )
    return out


def send_message(d: Path, noi_dung: str) -> str:
    """Người dùng nhắn: trả lời câu hỏi lại, hoặc sửa bằng lời sau khi đã xong. Trả loại việc đã xếp."""
    s = Session(d)
    end = s.data.get("ket_thuc")
    if any(v["trang_thai"] in ACTIVE and v["loai"] != "xuat" for v in list_jobs(d)):
        raise ValueError("Agent đang làm. Đợi xong hoặc bấm Dừng rồi hãy nhắn.")
    if not end:
        raise ValueError("Dự án đang tạm dừng. Bấm Chạy tiếp trước khi nhắn sửa.")
    loai = "tra_loi" if end["ly_do"] == "hoi_lai" else "sua_bang_loi"
    add_job(d, loai, {"noi_dung": noi_dung.strip()})
    return loai


def edit_description(d: Path, mo_ta: str) -> None:
    """Màn hỏi lại: người dùng viết lại lời mô tả thay vì chọn cách xử lý. Mô tả cũ giữ trong trạng thái."""
    s = Session(d)
    end = s.data.get("ket_thuc")
    if any(v["trang_thai"] in ACTIVE for v in list_jobs(d)):
        raise ValueError("Agent đang làm. Đợi xong hoặc bấm Dừng rồi hãy sửa.")
    if not end or end["ly_do"] != "hoi_lai":
        raise ValueError("Chỉ viết lại mô tả khi agent đang hỏi lại; muốn đổi thiết kế thì nhắn bằng lời.")
    s.data.setdefault("mo_ta_cu", []).append({"thoi_gian": time.strftime("%Y-%m-%d %H:%M:%S"), "mo_ta": s.mo_ta})
    tmp = d / "mo-ta.txt.tmp"
    tmp.write_text(mo_ta.strip(), encoding="utf-8")
    replace_file(tmp, d / "mo-ta.txt")
    s.save()
    add_job(d, "tra_loi", {"noi_dung": "Tôi đã viết lại lời mô tả (ở trên), thay cho bản cũ. Thiết kế theo lời mô tả "
                                        "mới; các câu hỏi trước không còn cần trả lời."})


def revert(d: Path, ve_ban: int | None = None) -> int:
    """Quay lại một bản cũ (thành phiên bản mới, không xoá bản nào). Không nói bản nào thì về bản đã giao trước lời
    nhắn gần nhất (nút Hoàn tác); nói rõ thì là "Quay lại bản này" ở lịch sử phiên bản. Trả số bản quay về."""
    s = Session(d)
    viec = list_jobs(d)
    if any(v["trang_thai"] in ACTIVE and v["loai"] != "xuat" for v in viec):
        raise ValueError("Agent đang làm. Đợi xong hoặc bấm Dừng rồi hãy hoàn tác.")
    if ve_ban is None:
        k = result_view(d, s, viec)
        if not k or not k["hoan_tac"]:
            raise ValueError("Không có lần sửa nào để hoàn tác.")
        add_job(d, "hoan_tac", {"ve_ban": int(k["hoan_tac"]["ve_ban"])})
        return int(k["hoan_tac"]["ve_ban"])
    if str(ve_ban) not in s.data.get("kiem_tra", {}):
        raise ValueError(f"Bản {ve_ban} chưa dựng được mô hình nên không quay lại được.")
    if ve_ban == delivered_version(s):
        raise ValueError(f"Bản {ve_ban} đang là bản hiện tại.")
    add_job(d, "hoan_tac", {"ve_ban": ve_ban, "quay_lai": True})
    return ve_ban


def resume(d: Path) -> None:
    s = Session(d)
    viec = list_jobs(d)
    if any(v["trang_thai"] in ACTIVE for v in viec):
        raise ValueError("Đang có việc chạy hoặc đang chờ.")
    if s.data.get("ket_thuc"):
        raise ValueError("Agent đã xong; muốn sửa thì nhắn bằng lời.")
    # dự án mở từ bản có sẵn mà chưa dựng xong: dựng lại bản đó, không giao cho agent thiết kế từ đầu
    add_job(d, "mo_ban" if s.data.get("ban_dau") and not s.data.get("lan_sua") else "tiep")
