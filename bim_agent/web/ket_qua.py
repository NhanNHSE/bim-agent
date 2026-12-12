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

from bim_agent.agent.session import Session
from bim_agent.design.schema import NHAN_CHUA_KIEM, TEN_LOAI_CONG_TRINH
from bim_agent.web.hang_doi import HOAT_DONG
from bim_agent.web.tien_trinh import NHOM_TEN_MO_HINH, cac_luot, cac_vong, so_vong

NHOM = ("cong_nang", "quy_chuan", "ket_cau", "mo_hinh")
# loại khác nhà ở: nhóm luật chỉ còn vài luật chung (thiết kế mục 1, kế hoạch đợt 5) → báo "chưa kiểm", không báo "đạt"
CHUA_KIEM_NHOM = {"quy_chuan": "Chỉ kiểm ranh đất; quy chuẩn riêng của {loai} chưa kiểm",
                  "ket_cau": "Chưa kiểm kết cấu: bộ luật mới có khung bê tông của nhà ở thấp tầng"}
GOC = {"phoi_canh": "Phối cảnh 3/4", "tam_mat": "Tầm mắt người đứng trước nhà"}
ANH_TAI = {"phoi_canh": "Ảnh phối cảnh", "tam_mat": "Ảnh tầm mắt"}
KHO_GIAY = "A3 ngang"  # bim_agent.drawings.sheet.PAPER


def _so(x: float) -> str:
    return f"{x:g}".replace(".", ",")


def _doc_json(f: Path) -> Any:
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def ban_giao(s: Session) -> int | None:
    """Bản đã giao: bản ghi ở kết thúc (hoặc bản mới nhất), phải đã dựng và kiểm tra. Đang hỏi lại thì chưa có."""
    end = s.data.get("ket_thuc") or {}
    if not end or end.get("ly_do") == "hoi_lai":
        return None
    n = end.get("phien_ban") or s.latest
    return n if n and str(n) in s.data.get("kiem_tra", {}) else None


def _tin_agent(end: dict[str, Any]) -> str:
    ly_do = end.get("ly_do")
    if ly_do in ("dat", "hoan_tac", "sua_tay") and end.get("tom_tat"):
        return str(end["tom_tat"])
    if ly_do == "hoi_lai":
        return f"Tôi hỏi lại {len(end.get('mau_thuan', []))} chỗ mâu thuẫn trong mô tả."
    if ly_do == "dung":
        return "Đã dừng theo yêu cầu của bạn."
    return f"Dừng: {end.get('chi_tiet') or ly_do}."


def hoi_thoai(d: Path, s: Session) -> list[dict[str, Any]]:
    """Mô tả, rồi mỗi lượt: lời nhắn của người dùng và câu trả lời của agent (bản đã giao, số vòng)."""
    out: list[dict[str, Any]] = [{"ai": "nguoi", "noi_dung": s.mo_ta.strip()}]
    for start, end, opened, result in cac_luot(s):
        if opened is not None:
            out.append({"ai": "nguoi", "noi_dung": opened.get("noi_dung", "")})
        if result:
            out.append({"ai": "agent", "noi_dung": _tin_agent(result), "phien_ban": result.get("phien_ban"),
                        "so_vong": so_vong(d, start, end), "ly_do": result.get("ly_do")})
    return out


def _nhom(findings: list[dict[str, Any]], s: Session, n: int, nguong: float,
          loai: str = "nha_o") -> list[dict[str, Any]]:
    from bim_agent.rules import NHOM_TEN

    rows = []
    yc = s.data.get("yeu_cau") or {}
    # bỏ phần giải thích trong ngoặc agent hay viết kèm ("… (thư viện hiện chỉ hỗ trợ …)"): giữ dòng báo cáo ngắn
    missing = [re.sub(r"\s*\([^()]*\)", "", str(x)).strip() for x in yc.get("chua_dung_duoc") or []]
    detail = f"Agent ghi {len(yc.get('yeu_cau') or [])} yêu cầu từ mô tả"
    detail += f"; thư viện chưa dựng được: {'; '.join(missing)}" if missing else "; thư viện dựng được tất cả"
    rows.append({"ten": "Yêu cầu trong mô tả", "chi_tiet": detail, "muc": "canh_bao" if missing else "dat"})
    for key in NHOM:
        part = [f for f in findings if (f.get("nhom") or "mo_hinh") == key and f.get("muc") in ("loi", "canh_bao")]
        loi = [f for f in part if f["muc"] == "loi"]
        cb = [f for f in part if f["muc"] == "canh_bao"]
        if loi:
            text, muc = f"{len(loi)} lỗi: {loi[0]['thong_diep']}", "loi"
        elif cb:
            text, muc = f"{len(cb)} cảnh báo: {cb[0]['thong_diep']}", "canh_bao"
        elif loai != "nha_o" and key in CHUA_KIEM_NHOM:
            text, muc = CHUA_KIEM_NHOM[key].format(loai=TEN_LOAI_CONG_TRINH.get(loai, loai)), "chua_kiem"
        else:
            text, muc = "Không thấy vấn đề", "dat"
        rows.append({"ten": NHOM_TEN[key], "chi_tiet": text, "muc": muc})
    score = s.data.get("cham", {}).get(str(n))
    if score:
        crit = ", ".join(f"{t.get('ten')} {_so(float(t.get('diem', 0)))}" for t in score.get("tieu_chi", []))
        x = float(score["diem_chung"])
        head = f"{_so(x)}/10 (cần {_so(nguong)})"
        rows.append({"ten": "Hình ảnh tự chấm", "chi_tiet": f"{head}: {crit}" if crit else head,
                     "muc": "dat" if x >= nguong else "canh_bao"})
    return rows


def _ds(findings: list[dict[str, Any]], muc: str) -> list[dict[str, Any]]:
    from bim_agent.rules import NHOM_TEN

    return [{"nhom_ten": NHOM_TEN.get(f.get("nhom") or "", NHOM_TEN_MO_HINH), "noi_dung": f["thong_diep"],
             "doi_tuong": f.get("doi_tuong", [])} for f in findings if f.get("muc") == muc]


def ket_qua(d: Path, s: Session, viec: list[dict[str, Any]], nguong: float = 7.0) -> dict[str, Any] | None:
    n = ban_giao(s)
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
    summary = _doc_json(out_dir / "xuat.json")
    exported = isinstance(summary, dict)
    if exported:
        raw = _doc_json(out_dir / "kiem-tra.json") or []
        findings = [f for f in raw if isinstance(f, dict)]
        dem = summary.get("kiem_tra", built["dem"])
    else:
        findings = [{**f, "thong_diep": f.get("noi_dung", "")} for f in built.get("phat_hien", [])]
        dem = built["dem"]

    def url(p: Path) -> str:
        return f"{base}/file/{p.relative_to(d).as_posix()}"

    renders = [{"goc": g, "ten": ten, "url": url(out_dir / "render" / f"{g}.png"), "nhe": False}
               for g, ten in GOC.items() if (out_dir / "render" / f"{g}.png").exists()]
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
        files += [{"ten": ANH_TAI[r["goc"]], "dinh_dang": ".png", "url": r["url"]} for r in renders if not r["nhe"]]

    ban_ve = None
    if exported and summary.get("ban_ve"):
        def co(p: Path) -> str | None:
            return url(p) if p.exists() else None

        ban_ve = {"ngay": summary.get("ngay", ""), "kho": KHO_GIAY, "pdf": co(out_dir / "ban-ve.pdf"),
                  "dxf": co(out_dir / "ban-ve.dxf"),
                  "to": [{"so": t["so"], "ten": t.get("ten", ""), "ti_le": t.get("ti_le", 100),
                          **{k: co(out_dir / "ban-ve" / f"{t['so']}.{e}") for k, e in
                             (("anh", "png"), ("pdf", "pdf"), ("dxf", "dxf"))}}
                         for t in summary["ban_ve"] if isinstance(t, dict) and t.get("so")]}

    exporting = any(v.get("loai") == "xuat" and v.get("trang_thai") in HOAT_DONG
                    and int((v.get("tham_so") or {}).get("phien_ban", 0)) == n for v in viec)
    runs = cac_luot(s)
    start, stop, _, _ = runs[-1]
    lan = s.data.get("lan_sua") or []
    before = (lan[-1].get("truoc") or {}) if lan else {}
    m = before.get("phien_ban")
    undo = {"ve_ban": m} if m and m != n and str(m) in s.data.get("kiem_tra", {}) else None
    from bim_agent.rules import chua_kiem

    score = s.data.get("cham", {}).get(str(n))
    why = chua_kiem(loai)
    return {
        "phien_ban": n,
        "ly_do": end.get("ly_do"),
        "dem": dem,
        "so_vong": so_vong(d, start, stop),
        "tu_quyet": len(version.get("gia_dinh", [])),
        "chua_kiem": {"nhan": NHAN_CHUA_KIEM, "chi_tiet": why} if why else None,
        "nhom": _nhom(findings, s, n, nguong, loai),
        "anh": {"diem": float(score["diem_chung"]), "tieu_chi": score.get("tieu_chi", []),
                "can_sua": score.get("can_sua", [])} if score else None,
        "loi": _ds(findings, "loi"),
        "canh_bao": _ds(findings, "canh_bao"),
        "goi_y": [f["thong_diep"] for f in findings if f.get("muc") == "goi_y"][:6],
        "anh_render": renders,
        "tai_ve": files,
        "ban_ve": ban_ve,
        "chi_phi": summary.get("chi_phi") if exported else None,
        "da_xuat": exported,
        "dang_xuat": exporting,
        "mo_hinh_3d": f"{base}/mo-hinh/{n}",
        "hoi_thoai": hoi_thoai(d, s),
        "cac_vong": cac_vong(d, s),
        "hoan_tac": undo,
    }
