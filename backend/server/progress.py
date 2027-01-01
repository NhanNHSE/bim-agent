"""Tiến trình agent cho màn "đang làm": đổi nhật ký công cụ (nhat-ky.jsonl) thành các bước người thường đọc được, và
gom vấn đề tìm thấy ở từng vòng dựng kèm "đã sửa ở vòng nào".

Chỉ đọc file của phiên agent, không ghi gì. Dòng nhật ký bị cắt bớt (đối số dài quá 4000 ký tự lưu thành chuỗi) hay
hỏng thì vẫn ra bước, chỉ thiếu phần chi tiết.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from backend.agent.session import Session
from backend.number_format import compact
from backend.server.job_queue import ACTIVE, SIDE_JOBS

BUILD_STEP = "Dựng mô hình 3D và kiểm tra"
RENDER_STEP = "Render xem trước và tự chấm"
EXPORT_STEP = "Xuất bản vẽ, khối lượng và chi phí"
RUNNING_LABELS = {  # công cụ đang chạy → nhãn bước đang chạy
    "ghi_yeu_cau": "Đang ghi lại yêu cầu",
    "viet_thiet_ke": "Đang viết bản thiết kế",
    "sua_thiet_ke": "Đang sửa bản thiết kế",
    "xem_thiet_ke": "Đang xem lại bản thiết kế",
    "dung_va_kiem_tra": f"Đang {BUILD_STEP[0].lower()}{BUILD_STEP[1:]}",
    "render_va_cham": f"Đang {RENDER_STEP[0].lower()}{RENDER_STEP[1:]}",
    "hoi_lai": "Đang soạn câu hỏi cho bạn",
    "hoan_tat": "Đang kiểm lại lần cuối",
}
PHASES = {"ghi_yeu_cau": 0, "viet_thiet_ke": 1, "sua_thiet_ke": 1, "xem_thiet_ke": 1, "dung_va_kiem_tra": 2,
          "render_va_cham": 3, "hoi_lai": 4, "hoan_tat": 4}
SECTION_NAMES = {"tang": "tầng", "khoi": "khối", "phong": "phòng", "cua": "cửa", "cot": "cột", "ban_cong": "ban công",
                 "mai": "mái", "bac": "bậc", "ten": "tên", "tieu_de": "tiêu đề", "mo_ta": "mô tả", "khu_dat": "khu đất",
                 "phong_cach": "phong cách", "gia_dinh": "giả định"}
OP_NAMES = {"them": "thêm", "sua": "sửa", "xoa": "bỏ", "thay": "thay"}
OPENED_FROM = {"mau": "Mở từ căn mẫu", "file": "Mở từ file bản thiết kế"}  # nguồn của dự án không do agent thiết kế
NO_AI_JOBS = ("hoan_tac", "sua_tay", "mo_ban")  # việc chỉ dựng và kiểm tra, không gọi AI
MODEL_GROUP = "Mô hình"  # phát hiện không thuộc bộ luật: dữ liệu bản thiết kế, bước lắp mô hình


def read_log(d: Path) -> list[dict[str, Any]]:
    """Các dòng nhật ký đọc được, kèm số dòng (`dong`, đếm cả dòng hỏng) để cắt theo lượt sửa."""
    f = d / "nhat-ky.jsonl"
    rows = []
    if not f.exists():
        return rows
    for i, line in enumerate(f.read_text(encoding="utf-8").splitlines()):
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(row, dict) and "cong_cu" in row:
            rows.append({**row, "dong": i})
    return rows


def as_dict(x: Any) -> dict[str, Any]:
    return x if isinstance(x, dict) else {}


def counts_text(dem: dict[str, int], kieu: str = "") -> str:
    if not dem.get("loi"):
        head = "Không còn lỗi" if kieu == "dung" else "không thấy lỗi"
    else:
        head = f"{dem['loi']} lỗi"
    if dem.get("canh_bao"):
        head += f", {dem['canh_bao']} cảnh báo" if dem.get("loi") else f" · {dem['canh_bao']} cảnh báo"
    return head


def _version_text(d: Path, n: int) -> str:
    try:
        design = json.loads((d / f"v{n:03d}.json").read_text(encoding="utf-8"))
        return f"Bản v{n:03d}: {len(design.get('tang', []))} tầng, {len(design.get('phong', []))} phòng"
    except (OSError, json.JSONDecodeError):
        return f"Bản v{n:03d}"


def ops_text(ops: Any) -> str:
    groups: dict[tuple[str, str], list[str]] = {}
    for op in ops if isinstance(ops, list) else []:
        if isinstance(op, dict):
            key = (OP_NAMES.get(op.get("lam"), str(op.get("lam"))),
                   SECTION_NAMES.get(op.get("muc"), str(op.get("muc"))))
            gid = op.get("id") or as_dict(op.get("gia_tri")).get("id")
            groups.setdefault(key, []).append(str(gid) if gid else "")
    parts = []
    for (lam, muc), ids in groups.items():
        named = [i for i in ids if i]
        parts.append(f"{lam} {len(ids)} {muc}" + (f" ({', '.join(named[:4])}{'…' if len(named) > 4 else ''})"
                                                    if named else ""))
    return "; ".join(parts[:3]) + (f" và {len(parts) - 3} việc khác" if len(parts) > 3 else "")


def _join_sentences(xs: Any, n: int) -> str:
    """Nối vài câu (lời chê của ảnh tự chấm…) bằng dấu chấm phẩy, bỏ dấu chấm cuối từng câu để không ra ".;"."""
    items = [str(x).strip().rstrip(".").strip() for x in (xs if isinstance(xs, list) else [])]
    return "; ".join([x for x in items if x][:n])


def _step(d: Path, row: dict[str, Any], vong: int, first_design: bool, nguong: float) -> tuple[dict[str, Any], int]:
    """Một dòng nhật ký → (bước, vòng sau dòng này). Trả bước None cho công cụ chỉ đọc."""
    tool, args, out = row["cong_cu"], row.get("doi_so"), row.get("ket_qua")
    a, r = as_dict(args), as_dict(out)
    clipped = not isinstance(out, dict)
    ok = clipped or r.get("ok", True) is not False
    title, detail, state, extra = "", "", "xong" if ok else "loi", {}
    if tool == "ghi_yeu_cau":
        title = "Hiểu mô tả"
        if a:
            detail = f"{len(a.get('yeu_cau') or [])} yêu cầu rõ ràng, {len(a.get('tu_quyet') or [])} điều phải tự quyết"
            if a.get("chua_dung_duoc"):
                detail += f", {len(a['chua_dung_duoc'])} điều thư viện chưa dựng được"
    elif tool in ("viet_thiet_ke", "sua_thiet_ke"):
        title = ("Phác khối và mặt bằng" if first_design else "Viết lại bản thiết kế") if tool == "viet_thiet_ke" \
            else "Tự sửa"
        if r.get("loi_khuon_mau"):
            title, vong = "Bản thiết kế sai khuôn mẫu", vong + 1
            detail = f"{len(r['loi_khuon_mau'])} chỗ sai, agent viết lại"
        elif not ok:
            title = "Sửa không được, làm lại" if tool == "sua_thiet_ke" else "Viết bản thiết kế không được"
            detail = str(r.get("loi", ""))
        elif r.get("phien_ban"):
            n = int(r["phien_ban"])
            if tool == "sua_thiet_ke":
                ops = ops_text(a.get("thao_tac"))
                detail = f"{ops} → bản v{n:03d}" if ops else f"bản v{n:03d}"
            else:
                detail = f"{_version_text(d, n)} · kiểm nhanh: {counts_text(r.get('dem', {}))}"
    elif tool == "xem_thiet_ke":
        return {}, vong
    elif tool == "dung_va_kiem_tra":
        if ok and not clipped:
            vong += 1
            title, detail = f"{BUILD_STEP} (vòng {vong})", counts_text(r.get("dem", {}), "dung")
        elif clipped:
            vong += 1
            title = f"{BUILD_STEP} (vòng {vong})"
        else:
            title, detail = "Chưa dựng được mô hình", str(r.get("loi", ""))
    elif tool == "render_va_cham":
        title = RENDER_STEP
        if ok and "diem_chung" in r:
            need = compact(float(r.get("nguong_dat", nguong)))
            detail = f"Ảnh tự chấm {compact(float(r['diem_chung']))}/10 (cần {need})"
            png = d / "xem" / f"v{int(r['phien_ban']):03d}" / "phoi_canh.png"
            if png.exists():
                extra["anh"] = f"/api/du-an/{d.name}/file/{png.relative_to(d).as_posix()}"
        elif not ok:
            detail = str(r.get("loi", ""))
    elif tool == "hoi_lai":
        title = "Dừng lại hỏi bạn"
        if a.get("mau_thuan"):
            detail = f"{len(a['mau_thuan'])} chỗ mâu thuẫn trong mô tả"
    elif tool == "hoan_tat":
        if r.get("dat") or clipped:
            title = "Hoàn tất"
            detail = f"Bản v{int(r['phien_ban']):03d} đạt mọi luật" if r.get("phien_ban") else ""
            state = "xong"
        else:
            title, state = "Kiểm lại trước khi xong", "loi"
            detail = "Chưa đạt: " + "; ".join(str(x) for x in r.get("ly_do", []))
    else:
        title, detail, state = f"Công cụ không có: {tool}", "", "loi"
    t = str(row.get("thoi_gian", ""))
    return {"tieu_de": title, "chi_tiet": detail, "trang_thai": state, "vong": vong, "luc": t[-8:],
            "cong_cu": tool, **extra}, vong


def _current_turn(s: Session) -> tuple[dict[str, Any] | None, int]:
    """Lượt sửa đang xem (lời nhắn gần nhất của người dùng) và dòng nhật ký bắt đầu lượt đó."""
    lan = s.data.get("lan_sua") or []
    if not lan:
        return None, 0
    last = lan[-1]
    return last, int(last.get("tu_dong", 0))


def _pending_step(title: str, state: str, vong: int, detail: str = "", tool: str = "") -> dict[str, Any]:
    """Bước chưa có trong nhật ký: đang chạy hoặc sắp tới."""
    return {"tieu_de": title, "chi_tiet": detail, "trang_thai": state, "vong": vong, "luc": "", "cong_cu": tool}


def agent_steps(d: Path, s: Session, viec: list[dict[str, Any]], render: bool = True,
                nguong: float = 7.0) -> list[dict[str, Any]]:
    """Các bước của lượt agent hiện tại: đã xong (theo nhật ký), đang chạy, và các bước sắp tới khi agent còn làm."""
    lan, tu = _current_turn(s)
    out: list[dict[str, Any]] = []
    if not lan and s.data.get("ban_dau"):
        b = s.data["ban_dau"]
        out.append({"tieu_de": OPENED_FROM[b["nguon"]], "chi_tiet": b.get("ten", ""), "trang_thai": "xong", "vong": 0,
                    "luc": "", "cong_cu": ""})
    if lan:
        answered = (lan.get("truoc") or {}).get("ly_do") == "hoi_lai"
        title = ("Bạn bấm hoàn tác" if lan.get("hoan_tac") else "Bạn sửa tay" if lan.get("sua_tay")
                 else "Bạn trả lời" if answered else "Bạn nhắn")
        out.append({"tieu_de": title, "chi_tiet": lan.get("noi_dung", ""),
                    "trang_thai": "xong", "vong": 0, "luc": str(lan.get("thoi_gian", ""))[-8:], "cong_cu": ""})
    vong, designed = 0, False
    for row in read_log(d):
        if row["dong"] < tu:
            continue
        step, vong = _step(d, row, vong, not designed, nguong)
        if row["cong_cu"] == "viet_thiet_ke":
            designed = True
        if step:
            out.append(step)
    active = [v for v in viec if v.get("trang_thai") in ACTIVE]
    agent = [v for v in active if v.get("loai") not in SIDE_JOBS]
    if agent and agent[0].get("trang_thai") == "dang_chay" and agent[0].get("loai") in NO_AI_JOBS:
        out.append(_pending_step(RUNNING_LABELS["dung_va_kiem_tra"], "chay", vong, tool="dung_va_kiem_tra"))
        out.append(_pending_step(EXPORT_STEP, "cho", vong))
    elif agent and agent[0].get("trang_thai") == "dang_chay":
        tool = (s.data.get("dang_goi") or {}).get("cong_cu")
        title = RUNNING_LABELS.get(tool, "Agent đang nghĩ bước tiếp theo")
        out.append(_pending_step(title, "chay", vong, tool=tool or ""))
        prev = out[-2]["cong_cu"] if len(out) > 1 else ""
        reached = PHASES.get(tool or prev, -1)  # đang nghĩ: dự báo từ bước vừa xong
        done = {0: bool(s.data.get("yeu_cau")), 1: s.latest is not None, 2: False, 3: not render}
        for stage, label in ((0, "Hiểu mô tả"), (1, "Phác khối và mặt bằng"), (2, BUILD_STEP), (3, RENDER_STEP)):
            if stage > reached and not done[stage]:
                out.append(_pending_step(label, "cho", vong))
        out.append(_pending_step(EXPORT_STEP, "cho", vong))
    elif agent:
        out.append(_pending_step("Đang chờ tới lượt chạy", "cho", vong, "Mỗi lúc chỉ chạy một việc nặng"))
    elif any(v.get("loai") == "xuat" for v in active):
        running = any(v.get("loai") == "xuat" and v.get("trang_thai") == "dang_chay" for v in active)
        out.append(_pending_step(f"Đang {EXPORT_STEP[0].lower()}{EXPORT_STEP[1:]}" if running else EXPORT_STEP,
                                 "chay" if running else "cho", vong))
    return out


@lru_cache(maxsize=1)
def _source_names() -> dict[str, str]:
    from backend.rules import load_sources

    return {k: (v.label if v.dieu else "") + ("" if v.xac_nhan or not v.dieu else " (chưa xác nhận)")
            for k, v in load_sources().items()}


def _source_label(f: dict[str, Any]) -> str:
    return f"{f.get('ma')}|{','.join(f.get('doi_tuong') or [])}"


def issues(d: Path, s: Session) -> list[dict[str, Any]]:
    """Vấn đề tìm thấy ở từng vòng dựng của lượt hiện tại (lỗi và cảnh báo), kèm vòng nào đã sửa hết vấn đề đó."""
    from backend.rules import GROUP_NAMES

    _, tu = _current_turn(s)
    built = s.data.get("kiem_tra", {})
    rounds: list[dict[str, Any]] = []
    vong = 0
    for row in read_log(d):
        if row["dong"] < tu:
            continue
        if row["cong_cu"] in ("viet_thiet_ke", "sua_thiet_ke") and as_dict(row.get("ket_qua")).get("loi_khuon_mau"):
            vong += 1
        if row["cong_cu"] != "dung_va_kiem_tra":
            continue
        r = row.get("ket_qua")
        if isinstance(r, dict) and not r.get("ok"):
            continue
        vong += 1
        n = as_dict(r).get("phien_ban")
        if n is None or str(n) not in built:
            continue
        saved = built[str(n)]
        found = saved.get("phat_hien")
        if found is None:  # phiên cũ chưa lưu phát hiện vào trạng thái: lấy từ nhật ký
            found = [f for f in as_dict(r).get("phat_hien", []) if f.get("muc") != "goi_y"]
        rounds.append({"vong": vong, "phien_ban": int(n), "dem": saved["dem"], "phat_hien": [
            {"muc": f["muc"], "ma": f["ma"], "noi_dung": f.get("noi_dung", ""), "doi_tuong": f.get("doi_tuong", []),
             "nhom_ten": GROUP_NAMES.get(f.get("nhom", ""), MODEL_GROUP),
             "nguon": _source_names().get(f.get("nguon", ""), ""), "da_sua": None} for f in found]})
    for i, rd in enumerate(rounds):
        for f in rd["phat_hien"]:
            key = _source_label(f)
            for later in rounds[i + 1:]:
                if key not in {_source_label(x) for x in later["phat_hien"]}:
                    f["da_sua"] = {"vong": later["vong"], "phien_ban": later["phien_ban"]}
                    break
    return rounds


def preview_image(d: Path, s: Session) -> str | None:
    """Ảnh xem trước mới nhất của lượt hiện tại (để màn đang làm hiện khối nhà)."""
    for k in sorted(s.data.get("cham", {}), key=int, reverse=True):
        png = d / "xem" / f"v{int(k):03d}" / "phoi_canh.png"
        if png.exists():
            return f"/api/du-an/{d.name}/file/{png.relative_to(d).as_posix()}"
    return None



def turns(s: Session) -> list[tuple[int, int, dict[str, Any] | None, dict[str, Any] | None]]:
    """Các lượt agent: (dòng nhật ký đầu, dòng sau cuối, lời nhắn mở lượt, kết thúc của lượt)."""
    lan = s.data.get("lan_sua") or []
    starts = [0] + [int(x.get("tu_dong", 0)) for x in lan]
    ends = starts[1:] + [1 << 62]
    opens: list[dict[str, Any] | None] = [None, *lan]
    results = [x.get("truoc") for x in lan] + [s.data.get("ket_thuc")]
    return list(zip(starts, ends, opens, results, strict=True))


def _stop_text(end: dict[str, Any] | None) -> str:
    if not end:
        return ""
    ly_do = end.get("ly_do")
    if ly_do == "dat":
        return "Dừng: đạt mọi luật và ngưỡng ảnh"
    if ly_do == "hoi_lai":
        return "Dừng: hỏi lại bạn"
    if ly_do == "dung":
        return "Dừng: bạn bấm dừng"
    if ly_do == "hoan_tac":
        return "Quay lại bản trước"
    if ly_do == "sua_tay":
        return "Dựng lại bản bạn sửa tay"
    if ly_do == "mo_ban":
        return "Dựng bản thiết kế có sẵn"
    return f"Dừng: {end.get('chi_tiet') or ly_do}"


def _clip(text: str, n: int = 80) -> str:
    return text if len(text) <= n else text[: n - 1].rsplit(" ", 1)[0] + "…"


def turn_title(opened: dict[str, Any] | None) -> str:
    """Tên một lượt agent theo lời mở lượt: thiết kế ban đầu, lời nhắn, câu trả lời, hoàn tác, sửa tay."""
    if opened is None:
        return "Thiết kế ban đầu"
    if opened.get("hoan_tac"):
        return "Hoàn tác" if not opened.get("quay_lai") else _clip(opened.get("noi_dung", ""))
    if opened.get("sua_tay"):
        return f"Bạn sửa tay: {_clip(str(opened.get('noi_dung', '')).removeprefix('Sửa tay: '))}"
    if (opened.get("truoc") or {}).get("ly_do") == "hoi_lai":
        return f"Bạn trả lời: {_clip(opened.get('noi_dung', ''))}"
    return f"Bạn nhắn: {_clip(opened.get('noi_dung', ''))}"


def rounds(d: Path, s: Session) -> list[dict[str, Any]]:
    """Bảng "agent đã sửa gì qua từng vòng", mỗi lượt (thiết kế ban đầu, mỗi lời nhắn) một nhóm."""
    rows_all = read_log(d)
    out = []
    for start, end, opened, result in turns(s):
        title = turn_title(opened)
        rows: list[dict[str, Any]] = []
        cur: dict[str, Any] | None = None
        vong = 0
        for row in rows_all:
            if not start <= row["dong"] < end:
                continue
            tool, r, a = row["cong_cu"], as_dict(row.get("ket_qua")), as_dict(row.get("doi_so"))
            clipped = not isinstance(row.get("ket_qua"), dict)
            ok = clipped or r.get("ok", True) is not False
            if tool in ("viet_thiet_ke", "sua_thiet_ke") and r.get("loi_khuon_mau"):
                vong += 1
                cur = {"vong": vong, "tim_thay": f"Sai khuôn mẫu: {len(r['loi_khuon_mau'])} chỗ", "da_sua": []}
                rows.append(cur)
            elif tool == "dung_va_kiem_tra" and ok:
                vong += 1
                dem = r.get("dem", {})
                if dem.get("loi"):
                    first = next((f.get("noi_dung", "") for f in r.get("phat_hien", []) if f.get("muc") == "loi"), "")
                    found = f"{dem['loi']} lỗi: {first}" if first else f"{dem['loi']} lỗi"
                    if dem.get("canh_bao"):
                        found += f"; {dem['canh_bao']} cảnh báo"
                else:
                    found = "Đạt kiểm tra" + (f" ({dem['canh_bao']} cảnh báo)" if dem.get("canh_bao") else "")
                cur = {"vong": vong, "tim_thay": found, "da_sua": []}
                rows.append(cur)
            elif tool == "render_va_cham" and ok and cur is not None and "diem_chung" in r:
                cur["tim_thay"] += f". Ảnh tự chấm {compact(float(r['diem_chung']))}/10"
                if _join_sentences(r.get("can_sua"), 2):
                    cur["tim_thay"] += ": " + _join_sentences(r.get("can_sua"), 2)
            elif tool in ("viet_thiet_ke", "sua_thiet_ke") and ok and not clipped and r.get("phien_ban"):
                if cur is None:
                    if tool == "viet_thiet_ke":
                        continue  # bản thiết kế đầu tiên, chưa phải sửa
                    cur = {"vong": 0, "tim_thay": "Lời nhắn của bạn" if opened else "Trước khi dựng", "da_sua": []}
                    rows.append(cur)
                ops = ops_text(a.get("thao_tac")) if tool == "sua_thiet_ke" else "viết lại cả bản thiết kế"
                cur["da_sua"].append(ops or "sửa bản thiết kế")
        if rows and not rows[-1]["da_sua"]:
            rows[-1]["da_sua"].append(_stop_text(result))
        for x in rows:
            x["da_sua"] = "; ".join(t for t in x["da_sua"] if t)
        out.append({"tieu_de": title, "vong": rows})
    return out


def round_count(d: Path, start: int, end: int) -> int:
    """Số vòng của một lượt (mỗi lần dựng và kiểm tra, hoặc mỗi bản sai khuôn mẫu)."""
    n = 0
    for row in read_log(d):
        if not start <= row["dong"] < end:
            continue
        r = row.get("ket_qua")
        if row["cong_cu"] in ("viet_thiet_ke", "sua_thiet_ke") and as_dict(r).get("loi_khuon_mau"):
            n += 1
        elif row["cong_cu"] == "dung_va_kiem_tra" and (not isinstance(r, dict) or r.get("ok")):
            n += 1
    return n
