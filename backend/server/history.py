"""Lịch sử phiên bản và nhật ký công cụ agent đã gọi, viết bằng lời cho màn chuyên sâu."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from backend.agent.session import Session
from backend.server.editor_form import number_text
from backend.server.progress import as_dict, counts_text, ops_text, read_log, turn_title, turns
from backend.server.results import delivered_version

# ───────────────────────── lịch sử phiên bản, nhật ký công cụ ─────────────────────────


def _time_text(t: float | str) -> str:
    """Giờ:phút nếu là hôm nay, không thì ngày/tháng giờ:phút. Nhận số giây hoặc chuỗi giờ của nhật ký."""
    if isinstance(t, str):
        try:
            lt = time.strptime(t, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return ""
    else:
        lt = time.localtime(t)
    return time.strftime("%H:%M" if lt[:3] == time.localtime()[:3] else "%d/%m %H:%M", lt)


def version_history(d: Path, s: Session) -> list[dict[str, Any]]:
    """Mọi phiên bản, mới nhất trước: ai làm, làm gì, kiểm tra ra sao, đã giao chưa, quay lại được không."""
    luot = turns(s)
    current = delivered_version(s)
    delivered = {int(r["phien_ban"]) for *_, r in luot if r and r.get("phien_ban")}
    info: dict[int, tuple[str, str]] = {}
    when: dict[int, str] = {}  # giờ tạo bản theo nhật ký (chép dự án sang máy khác thì giờ sửa file không còn đúng)
    for _, _, opened, result in luot:
        if opened and (opened.get("hoan_tac") or opened.get("sua_tay")) and result and result.get("phien_ban"):
            n = int(result["phien_ban"])
            when.setdefault(n, str(opened.get("thoi_gian", "")))
            if opened.get("sua_tay"):
                info[n] = ("Bạn, sửa tay", str(opened.get("noi_dung", "")).removeprefix("Sửa tay: "))
            else:
                info[n] = ("Bạn, hoàn tác", str(opened.get("noi_dung", "")))
    for n, x in (s.data.get("nguon_ban") or {}).items():
        info[int(n)] = (x.get("ai", ""), x.get("noi_dung", ""))
    first = True
    for row in read_log(d):
        r, a = as_dict(row.get("ket_qua")), as_dict(row.get("doi_so"))
        if row["cong_cu"] not in ("viet_thiet_ke", "sua_thiet_ke") or not r.get("ok") or not r.get("phien_ban"):
            continue
        n = int(r["phien_ban"])
        when.setdefault(n, str(row.get("thoi_gian", "")))
        opened = next((o for st, en, o, _ in luot if st <= row["dong"] < en), None)
        ai = "Agent" if opened is None else ("Agent, theo câu trả lời của bạn"
                                            if (opened.get("truoc") or {}).get("ly_do") == "hoi_lai"
                                            else "Agent, theo lời nhắn của bạn")
        if row["cong_cu"] == "viet_thiet_ke":
            what = "Bản phác đầu tiên từ mô tả" if first else "Viết lại cả bản thiết kế"
            first = False
        else:
            ops = ops_text(a.get("thao_tac"))
            what = ops[:1].upper() + ops[1:] if ops else "Sửa bản thiết kế"
        info.setdefault(n, (ai, what))
    built = s.data.get("kiem_tra", {})
    scores = s.data.get("cham", {})
    out = []
    for n in range(s.latest or 0, 0, -1):
        f = d / f"v{n:03d}.json"
        if not f.exists():
            continue
        ai, what = info.get(n, ("", ""))
        b = built.get(str(n))
        res = counts_text(b["dem"]) if b else "chưa dựng"
        if str(n) in scores:
            res += f" · ảnh {number_text(scores[str(n)]['diem_chung'])}/10"
        luc = _time_text(when[n]) if when.get(n) else _time_text(f.stat().st_mtime)
        out.append({"so": n, "luc": luc, "ai": ai, "noi_dung": what, "ket_qua": res,
                    "da_giao": n in delivered, "hien_tai": n == current,
                    "quay_lai_duoc": bool(b) and n != current})
    return out


def _tool_summary(row: dict[str, Any]) -> tuple[str, bool]:
    tool, out = row["cong_cu"], row.get("ket_qua")
    r, a = as_dict(out), as_dict(row.get("doi_so"))
    if not isinstance(out, dict):
        return "kết quả dài, nhật ký đã cắt bớt", False
    if r.get("ok") is False:
        if r.get("loi_khuon_mau"):
            return f"sai khuôn mẫu: {len(r['loi_khuon_mau'])} chỗ, chưa lưu", True
        return str(r.get("loi", "lỗi"))[:160], True
    quick = f" · kiểm nhanh: {counts_text(r['dem'])}" if isinstance(r.get("dem"), dict) else ""
    if tool == "ghi_yeu_cau":
        text = f"{len(a.get('yeu_cau') or [])} yêu cầu, {len(a.get('tu_quyet') or [])} điều tự quyết"
        if a.get("chua_dung_duoc"):
            text += f", {len(a['chua_dung_duoc'])} điều chưa dựng được"
        return text, False
    if tool == "viet_thiet_ke":
        return f"viết cả bản → v{int(r.get('phien_ban', 0)):03d}{quick}", False
    if tool == "sua_thiet_ke":
        return f"{ops_text(a.get('thao_tac')) or 'sửa'} → v{int(r.get('phien_ban', 0)):03d}{quick}", False
    if tool == "xem_thiet_ke":
        return f"đọc {a.get('muc') or 'cả bản'} của v{int(r.get('phien_ban', 0)):03d}", False
    if tool == "dung_va_kiem_tra":
        return f"v{int(r.get('phien_ban', 0)):03d}: {counts_text(r.get('dem', {}))}", False
    if tool == "render_va_cham":
        return f"v{int(r.get('phien_ban', 0)):03d}: ảnh {number_text(r.get('diem_chung', 0))}/10", False
    if tool == "hoi_lai":
        return f"hỏi lại {len(a.get('mau_thuan') or [])} chỗ mâu thuẫn", False
    if tool == "hoan_tat":
        if r.get("dat"):
            return f"đạt, giao v{int(r.get('phien_ban', 0)):03d}", False
        return "chưa đạt: " + "; ".join(str(x) for x in r.get("ly_do") or []), True
    return json.dumps(r, ensure_ascii=False)[:160], False


def tool_log(d: Path, s: Session) -> list[dict[str, Any]]:
    """Nhật ký công cụ theo từng lượt (lượt mới nhất trước), mỗi lần gọi một dòng ngắn."""
    rows = read_log(d)
    out = []
    for start, end, opened, _ in turns(s):
        lines = []
        for row in rows:
            if start <= row["dong"] < end:
                text, err = _tool_summary(row)
                lines.append({"gio": str(row.get("thoi_gian", ""))[-8:], "cong_cu": row["cong_cu"], "tom_tat": text,
                              "loi": err})
        out.append({"tieu_de": turn_title(opened), "dong": lines})
    return out[::-1]
