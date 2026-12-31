"""Dữ liệu màn kết quả (màn 3) cho bản agent đã giao: báo cáo kiểm tra theo nhóm, cảnh báo, gợi ý sửa nhanh, điểm ảnh,
ảnh, file tải về, hội thoại theo từng lượt, các vòng đã sửa, hoàn tác.

Đọc từ phiên agent (state.json, nhat-ky.jsonl) và, khi việc xuất đã xong, từ xuat/vNNN/ (kiểm tra đầy đủ cả luật
đọc IFC, bản vẽ, chi phí, ảnh render). Trước khi xuất xong vẫn có mô hình IFC và 3D của bản đó để xem và tải.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from backend.agent.session import Session
from backend.design.schema import UNCHECKED_LABEL
from backend.number_format import compact
from backend.server.job_queue import ACTIVE
from backend.server.progress import MODEL_GROUP, round_count, rounds, turns

GROUPS = ("cong_nang", "quy_chuan", "ket_cau", "mo_hinh")
VIEW_TITLES = {"phoi_canh": "Phối cảnh 3/4", "tam_mat": "Tầm mắt người đứng trước nhà"}
IMAGE_NAMES = {"phoi_canh": "Ảnh phối cảnh", "tam_mat": "Ảnh tầm mắt"}
PAPER_NAME = "A3 ngang"  # khổ giấy ở outputs/drawings/sheet.py


def _read_json(f: Path) -> Any:
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def delivered_version(s: Session) -> int | None:
    """Bản đã giao: bản ghi ở kết thúc (hoặc bản mới nhất), phải đã dựng và kiểm tra. Đang hỏi lại thì chưa có."""
    end = s.data.get("ket_thuc") or {}
    if not end or end.get("ly_do") == "hoi_lai":
        return None
    n = end.get("phien_ban") or s.latest
    return n if n and str(n) in s.data.get("kiem_tra", {}) else None


def _agent_message(end: dict[str, Any]) -> str:
    ly_do = end.get("ly_do")
    if ly_do in ("dat", "hoan_tac", "sua_tay", "mo_ban") and end.get("tom_tat"):
        return str(end["tom_tat"])
    if ly_do == "hoi_lai":
        return f"Tôi hỏi lại {len(end.get('mau_thuan', []))} chỗ mâu thuẫn trong mô tả."
    if ly_do == "dung":
        return "Đã dừng theo yêu cầu của bạn."
    return f"Dừng: {end.get('chi_tiet') or ly_do}."


def conversation(d: Path, s: Session) -> list[dict[str, Any]]:
    """Mô tả, rồi mỗi lượt: lời nhắn của người dùng và câu trả lời của agent (bản đã giao, số vòng)."""
    out: list[dict[str, Any]] = [{"ai": "nguoi", "noi_dung": s.mo_ta.strip()}]
    for start, end, opened, result in turns(s):
        if opened is not None:
            out.append({"ai": "nguoi", "noi_dung": opened.get("noi_dung", "")})
        if result:
            out.append({"ai": "agent", "noi_dung": _agent_message(result), "phien_ban": result.get("phien_ban"),
                        "so_vong": round_count(d, start, end), "ly_do": result.get("ly_do")})
    return out


def _rule_groups(findings: list[dict[str, Any]], s: Session, n: int, nguong: float) -> list[dict[str, Any]]:
    from backend.rules import GROUP_NAMES

    rows = []
    yc = s.data.get("yeu_cau") or {}
    # bỏ phần giải thích trong ngoặc agent hay viết kèm ("… (thư viện hiện chỉ hỗ trợ …)"): giữ dòng báo cáo ngắn
    missing = [re.sub(r"\s*\([^()]*\)", "", str(x)).strip() for x in yc.get("chua_dung_duoc") or []]
    detail = f"Agent ghi {len(yc.get('yeu_cau') or [])} yêu cầu từ mô tả"
    detail += f"; thư viện chưa dựng được: {'; '.join(missing)}" if missing else "; thư viện dựng được tất cả"
    if yc or not s.data.get("ban_dau"):  # mở từ căn mẫu hay file: agent chưa đọc mô tả nên không có gì để báo
        rows.append({"ten": "Yêu cầu trong mô tả", "chi_tiet": detail, "muc": "canh_bao" if missing else "dat"})
    for key in GROUPS:
        part = [f for f in findings if (f.get("nhom") or "mo_hinh") == key and f.get("muc") in ("loi", "canh_bao")]
        loi = [f for f in part if f["muc"] == "loi"]
        cb = [f for f in part if f["muc"] == "canh_bao"]
        if loi:
            text, muc = f"{len(loi)} lỗi: {loi[0]['thong_diep']}", "loi"
        elif cb:
            text, muc = f"{len(cb)} cảnh báo: {cb[0]['thong_diep']}", "canh_bao"
        else:
            text, muc = "Không thấy vấn đề", "dat"
        rows.append({"ten": GROUP_NAMES[key], "chi_tiet": text, "muc": muc})
    score = s.data.get("cham", {}).get(str(n))
    if score:
        crit = ", ".join(f"{t.get('ten')} {compact(float(t.get('diem', 0)))}" for t in score.get("tieu_chi", []))
        x = float(score["diem_chung"])
        head = f"{compact(x)}/10 (cần {compact(nguong)})"
        rows.append({"ten": "Hình ảnh tự chấm", "chi_tiet": f"{head}: {crit}" if crit else head,
                     "muc": "dat" if x >= nguong else "canh_bao"})
    return rows


def _brief(findings: list[dict[str, Any]], muc: str) -> list[dict[str, Any]]:
    from backend.rules import GROUP_NAMES

    return [{"nhom_ten": GROUP_NAMES.get(f.get("nhom") or "", MODEL_GROUP), "noi_dung": f["thong_diep"],
             "doi_tuong": f.get("doi_tuong", [])} for f in findings if f.get("muc") == muc]


def result_view(d: Path, s: Session, viec: list[dict[str, Any]], nguong: float = 7.0) -> dict[str, Any] | None:
    n = delivered_version(s)
    if n is None:
        return None
    base = f"/api/du-an/{d.name}"
    end = s.data.get("ket_thuc") or {}
    built = s.data["kiem_tra"][str(n)]
    try:
        version = s.version(n)
    except (OSError, json.JSONDecodeError):
        version = {}
    loai = str(version.get("loai_cong_trinh") or "nha_o")
    out_dir = d / "xuat" / f"v{n:03d}"
    summary = _read_json(out_dir / "xuat.json")
    exported = isinstance(summary, dict)
    if exported:
        raw = _read_json(out_dir / "kiem-tra.json") or []
        findings = [f for f in raw if isinstance(f, dict)]
        dem = summary.get("kiem_tra", built["dem"])
    else:
        findings = [{**f, "thong_diep": f.get("noi_dung", "")} for f in built.get("phat_hien", [])]
        dem = built["dem"]

    def url(p: Path) -> str:
        return f"{base}/file/{p.relative_to(d).as_posix()}"

    renders = [{"goc": g, "ten": ten, "url": url(out_dir / "render" / f"{g}.png"), "nhe": False}
               for g, ten in VIEW_TITLES.items() if (out_dir / "render" / f"{g}.png").exists()]
    preview = d / "xem" / f"v{n:03d}" / "phoi_canh.png"
    if not renders and preview.exists():
        renders = [{"goc": "phoi_canh", "ten": "Ảnh xem trước nhẹ", "url": url(preview), "nhe": True}]

    files: list[dict[str, str]] = []
    ifc = out_dir / "model.ifc" if (out_dir / "model.ifc").exists() else d / "ifc" / f"v{n:03d}.ifc"
    if ifc.exists():
        files.append({"ten": "Mô hình BIM", "dinh_dang": ".ifc · mở bằng Revit, ArchiCAD", "url": url(ifc)})
    glb = out_dir / "model.glb"
    files.append({"ten": "Mô hình 3D", "dinh_dang": ".glb", "url": url(glb) if glb.exists() else f"{base}/mo-hinh/{n}"})
    if exported:
        sheets = len(summary.get("ban_ve", []))
        extra = [("ban-ve.pdf", "Bản vẽ", f".pdf · {sheets} tờ" if sheets else ".pdf"),
                 ("ban-ve.dxf", "Bản vẽ CAD", ".dxf"), ("chi-phi.xlsx", "Khối lượng, chi phí", ".xlsx")]
        files += [{"ten": ten, "dinh_dang": fmt, "url": url(out_dir / name)} for name, ten, fmt in extra
                  if (out_dir / name).exists()]
        files += [{"ten": IMAGE_NAMES[r["goc"]], "dinh_dang": ".png", "url": r["url"]} for r in renders if not r["nhe"]]
    files.append({"ten": "Bản thiết kế", "dinh_dang": ".json · mở lại ở trang đầu, sửa tiếp được",
                  "url": f"{base}/ban-thiet-ke/ban-v{n:03d}.json"})

    ban_ve = None
    if exported and summary.get("ban_ve"):
        def co(p: Path) -> str | None:
            return url(p) if p.exists() else None

        ban_ve = {"ngay": summary.get("ngay", ""), "kho": PAPER_NAME, "pdf": co(out_dir / "ban-ve.pdf"),
                  "dxf": co(out_dir / "ban-ve.dxf"),
                  "to": [{"so": t["so"], "ten": t.get("ten", ""), "ti_le": t.get("ti_le", 100),
                          **{k: co(out_dir / "ban-ve" / f"{t['so']}.{e}") for k, e in
                             (("anh", "png"), ("pdf", "pdf"), ("dxf", "dxf"))}}
                         for t in summary["ban_ve"] if isinstance(t, dict) and t.get("so")]}

    exporting = any(v.get("loai") == "xuat" and v.get("trang_thai") in ACTIVE
                    and int((v.get("tham_so") or {}).get("phien_ban", 0)) == n for v in viec)
    runs = turns(s)
    start, stop, _, _ = runs[-1]
    lan = s.data.get("lan_sua") or []
    before = (lan[-1].get("truoc") or {}) if lan else {}
    m = before.get("phien_ban")
    undo = {"ve_ban": m} if m and m != n and str(m) in s.data.get("kiem_tra", {}) else None
    from backend.rules import unchecked_note

    score = s.data.get("cham", {}).get(str(n))
    why = unchecked_note(loai, version.get("cap_hoc"))
    return {
        "phien_ban": n,
        "ly_do": end.get("ly_do"),
        "dem": dem,
        "so_vong": round_count(d, start, stop),
        "tu_quyet": len(version.get("gia_dinh", [])),
        "chua_kiem": {"nhan": UNCHECKED_LABEL, "chi_tiet": why} if why else None,
        "nhom": _rule_groups(findings, s, n, nguong),
        "anh": {"diem": float(score["diem_chung"]), "tieu_chi": score.get("tieu_chi", []),
                "can_sua": score.get("can_sua", [])} if score else None,
        "loi": _brief(findings, "loi"),
        "canh_bao": _brief(findings, "canh_bao"),
        "goi_y": [f["thong_diep"] for f in findings if f.get("muc") == "goi_y"][:6],
        "anh_render": renders,
        "tai_ve": files,
        "ban_ve": ban_ve,
        "chi_phi": summary.get("chi_phi") if exported else None,
        "da_xuat": exported,
        "dang_xuat": exporting,
        "mo_hinh_3d": f"{base}/mo-hinh/{n}",
        "hoi_thoai": conversation(d, s),
        "cac_vong": rounds(d, s),
        "hoan_tac": undo,
    }
