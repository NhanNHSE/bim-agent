"""Dự án trên giao diện = một phiên agent (khuôn đợt 3) + thông tin dự án + việc nặng + đầu ra từng phiên bản.

    du-an/<mã>/
        du-an.json      {ma, tao_luc}
        mo-ta.txt, state.json, v001.json…, ifc/, xem/, nhat-ky.jsonl   (phiên agent, bim_agent.agent.session)
        viec/001.json…  việc nặng (bim_agent.web.hang_doi)
        xuat/v001/…     đầu ra trọn bộ của từng phiên bản (bim_agent.export)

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

from bim_agent.agent.session import Session, replace_file
from bim_agent.agent.tools import LOAI_MAU_THUAN
from bim_agent.web.cai_dat import doc_cai_dat
from bim_agent.web.chuyen_sau import tom_tat_nhap
from bim_agent.web.hang_doi import HOAT_DONG, danh_sach_viec, them_viec
from bim_agent.web.ket_qua import ban_giao, ket_qua
from bim_agent.web.mo_ban import loi_mo_ta
from bim_agent.web.tien_trinh import MO_TU, anh_xem_truoc, cac_buoc, van_de

MA_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,79}$")
MO_TA_TOI_DA = 6000
FILE_PHAT = ("xuat", "xem", "ifc")  # chỉ phát file đầu ra; trạng thái, nhật ký, lịch sử trò chuyện đi qua API riêng


class KhongCo(LookupError):
    pass


def _slug(text: str, words: int = 5) -> str:
    t = unicodedata.normalize("NFKD", text.replace("đ", "d").replace("Đ", "D")).encode("ascii", "ignore").decode()
    parts = re.findall(r"[a-z0-9]+", t.lower())[:words]
    return "-".join(parts)[:48].strip("-") or "du-an"


def _tieu_de_tu_mo_ta(mo_ta: str) -> str:
    first = re.split(r"(?<=[.!?\n])\s", mo_ta.strip(), maxsplit=1)[0].rstrip(".")
    return first if len(first) <= 70 else first[:67].rsplit(" ", 1)[0] + "…"


def _khi_nao(t: float) -> str:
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


class KhoDuAn:
    def __init__(self, root: Path):
        self.root = Path(root)

    def dir(self, ma: str) -> Path:
        if not MA_RE.match(ma or "") or not (self.root / ma / "du-an.json").exists():
            raise KhongCo(ma)
        return self.root / ma

    def _thu_muc(self, ten: str) -> Path:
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
    def _ghi_du_an(d: Path) -> None:
        (d / "du-an.json").write_text(json.dumps({"ma": d.name, "tao_luc": time.time()}, ensure_ascii=False),
                                      encoding="utf-8")

    def tao(self, mo_ta: str, chay: bool = True) -> str:
        mo_ta = mo_ta.strip()
        d = self._thu_muc(mo_ta)
        Session.at(d, mo_ta)
        self._ghi_du_an(d)
        if chay:
            them_viec(d, "thiet_ke")
        return d.name

    def mo_ban(self, design: dict[str, Any], nguon: str) -> str:
        """Dự án từ một bản thiết kế đã kiểm (mo_ban.kiem_ban): thành phiên bản 1 rồi dựng, không gọi AI.
        nguon: "mau" (căn mẫu) hoặc "file"."""
        ten = str(design.get("tieu_de") or "Bản thiết kế")
        d = self._thu_muc(ten)
        s = Session.at(d, loi_mo_ta(design, nguon))
        n = s.save_version(design)
        s.data["ban_dau"] = {"nguon": nguon, "ten": ten}
        s.data["nguon_ban"] = {str(n): {"ai": "Bạn", "noi_dung": MO_TU[nguon]}}
        s.save()
        self._ghi_du_an(d)
        them_viec(d, "mo_ban")
        return d.name

    def danh_sach(self) -> list[dict[str, Any]]:
        out = []
        for f in self.root.glob("*/du-an.json") if self.root.exists() else []:
            try:
                out.append(tom_tat(f.parent))
            except (OSError, json.JSONDecodeError):
                continue
        return sorted(out, key=lambda d: d["sua_luc_s"], reverse=True)


# ── trạng thái hiển thị ──


def _sua_luc(d: Path) -> float:
    files = [d / "state.json", d / "du-an.json", *(d / "viec").glob("*.json")]
    return max((f.stat().st_mtime for f in files if f.exists()), default=0.0)


def trang_thai(d: Path, s: Session, viec: list[dict[str, Any]]) -> tuple[str, str, str]:
    """(trạng thái, nhãn, mức màu) cho thẻ dự án và đầu trang."""
    active = [v for v in viec if v["trang_thai"] in HOAT_DONG]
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


def _anh(d: Path, s: Session) -> str | None:
    n = (s.data.get("ket_thuc") or {}).get("phien_ban") or s.latest
    for v in range(n or 0, 0, -1):
        for p in (d / "xuat" / f"v{v:03d}" / "render" / "phoi_canh.png", d / "xem" / f"v{v:03d}" / "phoi_canh.png"):
            if p.exists():
                return f"/api/du-an/{d.name}/file/{p.relative_to(d).as_posix()}"
    return None


def _tieu_de(s: Session) -> str:
    n = s.latest
    if n:
        try:
            return s.version(n).get("tieu_de") or _tieu_de_tu_mo_ta(s.mo_ta)
        except (OSError, json.JSONDecodeError):
            pass
    return _tieu_de_tu_mo_ta(s.mo_ta)


def tom_tat(d: Path) -> dict[str, Any]:
    s = Session(d)
    viec = danh_sach_viec(d)
    tt, nhan, muc = trang_thai(d, s, viec)
    t = _sua_luc(d)
    return {"ma": d.name, "tieu_de": _tieu_de(s), "trang_thai": tt, "nhan": nhan, "muc": muc, "phien_ban": s.latest,
            "sua_luc": _khi_nao(t), "sua_luc_s": t, "anh": _anh(d, s)}


def _viec_gon(v: dict[str, Any]) -> dict[str, Any]:
    keys = ("so", "loai", "trang_thai", "tao_luc", "bat_dau", "xong_luc", "thong_diep", "tham_so")
    return {k: v.get(k) for k in keys}


def chi_tiet(d: Path) -> dict[str, Any]:
    """Toàn bộ những gì các màn cần biết về một dự án, đọc từ file."""
    s = Session(d)
    viec = danh_sach_viec(d)
    out = tom_tat(d)
    data = s.data
    end = data.get("ket_thuc")
    n = s.latest
    design = s.version(n) if n else None
    cai = doc_cai_dat(d.parent)
    conflicts = (end or {}).get("mau_thuan", []) if (end or {}).get("ly_do") == "hoi_lai" else []
    out.update(
        mo_ta=s.mo_ta,
        viec=[_viec_gon(v) for v in viec],
        ket_thuc=end,
        mau_thuan=[{**m, "loai_ten": LOAI_MAU_THUAN.get(m.get("loai", ""), "")} for m in conflicts
                   if isinstance(m, dict)],
        tam_dung=data.get("tam_dung"),
        vong=data.get("vong_lap", {}).get("vong", 0),
        vong_toi_da=cai["so_vong"],
        buoc=cac_buoc(d, s, viec, render=os.environ.get("BIM_RENDER") != "0", nguong=cai["diem_anh"]),
        van_de=van_de(d, s),
        anh_xem=anh_xem_truoc(d, s),
        ket_qua=ket_qua(d, s, viec, nguong=cai["diem_anh"]),
        yeu_cau=data.get("yeu_cau", {}),
        gia_dinh=(design or {}).get("gia_dinh", []),
        kiem_tra={k: v["dem"] for k, v in data.get("kiem_tra", {}).items()},
        cham={k: v["diem_chung"] for k, v in data.get("cham", {}).items()},
        lan_sua=[{"thoi_gian": x["thoi_gian"], "noi_dung": x["noi_dung"]} for x in data.get("lan_sua", [])],
        xuat=sorted(int(p.name[1:]) for p in (d / "xuat").glob("v[0-9][0-9][0-9]") if (p / "xuat.json").exists()),
        usage=data.get("usage", {}),
        nhap=tom_tat_nhap(d),
    )
    return out


def nhan_tin(d: Path, noi_dung: str) -> str:
    """Người dùng nhắn: trả lời câu hỏi lại, hoặc sửa bằng lời sau khi đã xong. Trả loại việc đã xếp."""
    s = Session(d)
    end = s.data.get("ket_thuc")
    if any(v["trang_thai"] in HOAT_DONG and v["loai"] != "xuat" for v in danh_sach_viec(d)):
        raise ValueError("Agent đang làm. Đợi xong hoặc bấm Dừng rồi hãy nhắn.")
    if not end:
        raise ValueError("Dự án đang tạm dừng. Bấm Chạy tiếp trước khi nhắn sửa.")
    loai = "tra_loi" if end["ly_do"] == "hoi_lai" else "sua_bang_loi"
    them_viec(d, loai, {"noi_dung": noi_dung.strip()})
    return loai


def sua_mo_ta(d: Path, mo_ta: str) -> None:
    """Màn hỏi lại: người dùng viết lại lời mô tả thay vì chọn cách xử lý. Mô tả cũ giữ trong trạng thái."""
    s = Session(d)
    end = s.data.get("ket_thuc")
    if any(v["trang_thai"] in HOAT_DONG for v in danh_sach_viec(d)):
        raise ValueError("Agent đang làm. Đợi xong hoặc bấm Dừng rồi hãy sửa.")
    if not end or end["ly_do"] != "hoi_lai":
        raise ValueError("Chỉ viết lại mô tả khi agent đang hỏi lại; muốn đổi thiết kế thì nhắn bằng lời.")
    s.data.setdefault("mo_ta_cu", []).append({"thoi_gian": time.strftime("%Y-%m-%d %H:%M:%S"), "mo_ta": s.mo_ta})
    tmp = d / "mo-ta.txt.tmp"
    tmp.write_text(mo_ta.strip(), encoding="utf-8")
    replace_file(tmp, d / "mo-ta.txt")
    s.save()
    them_viec(d, "tra_loi", {"noi_dung": "Tôi đã viết lại lời mô tả (ở trên), thay cho bản cũ. Thiết kế theo lời mô tả "
                                          "mới; các câu hỏi trước không còn cần trả lời."})


def hoan_tac(d: Path, ve_ban: int | None = None) -> int:
    """Quay lại một bản cũ (thành phiên bản mới, không xoá bản nào). Không nói bản nào thì về bản đã giao trước lời
    nhắn gần nhất (nút Hoàn tác); nói rõ thì là "Quay lại bản này" ở lịch sử phiên bản. Trả số bản quay về."""
    s = Session(d)
    viec = danh_sach_viec(d)
    if any(v["trang_thai"] in HOAT_DONG and v["loai"] != "xuat" for v in viec):
        raise ValueError("Agent đang làm. Đợi xong hoặc bấm Dừng rồi hãy hoàn tác.")
    if ve_ban is None:
        k = ket_qua(d, s, viec)
        if not k or not k["hoan_tac"]:
            raise ValueError("Không có lần sửa nào để hoàn tác.")
        them_viec(d, "hoan_tac", {"ve_ban": int(k["hoan_tac"]["ve_ban"])})
        return int(k["hoan_tac"]["ve_ban"])
    if str(ve_ban) not in s.data.get("kiem_tra", {}):
        raise ValueError(f"Bản {ve_ban} chưa dựng được mô hình nên không quay lại được.")
    if ve_ban == ban_giao(s):
        raise ValueError(f"Bản {ve_ban} đang là bản hiện tại.")
    them_viec(d, "hoan_tac", {"ve_ban": ve_ban, "quay_lai": True})
    return ve_ban


def chay_tiep(d: Path) -> None:
    s = Session(d)
    viec = danh_sach_viec(d)
    if any(v["trang_thai"] in HOAT_DONG for v in viec):
        raise ValueError("Đang có việc chạy hoặc đang chờ.")
    if s.data.get("ket_thuc"):
        raise ValueError("Agent đã xong; muốn sửa thì nhắn bằng lời.")
    # dự án mở từ bản có sẵn mà chưa dựng xong: dựng lại bản đó, không giao cho agent thiết kế từ đầu
    them_viec(d, "mo_ban" if s.data.get("ban_dau") and not s.data.get("lan_sua") else "tiep")
