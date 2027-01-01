"""Kết quả một lần xuất và báo cáo bao-cao.md, xuat.json."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from backend.design.findings import Finding
from backend.design.schema import BanThietKe
from backend.number_format import thousands
from backend.outputs.cost.estimate import DISCLAIMER, Estimate
from backend.outputs.quantities.boq import BillItem
from backend.outputs.render.blender.viewpoints import image_name
from backend.outputs.render.views import views_of
from backend.rules import UNCHECKED_LABEL, load_sources, unchecked_note_for

SEVERITY_NAMES = {"loi": "lỗi", "canh_bao": "cảnh báo", "goi_y": "gợi ý"}


@dataclass
class ExportResult:
    bt: BanThietKe
    out: Path
    findings: list[Finding] = field(default_factory=list)
    items: list[BillItem] = field(default_factory=list)
    cost: Estimate | None = None
    sheets: list = field(default_factory=list)  # list[sheet.Sheet]
    renders: list[Path] = field(default_factory=list)
    files: dict[str, Path] = field(default_factory=dict)
    seconds: dict[str, float] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)  # bước bị bỏ hoặc hỏng, ghi vào báo cáo

    @property
    def counts(self) -> dict[str, int]:
        return {m: sum(f.muc == m for f in self.findings) for m in SEVERITY_NAMES}


# ───────────────────────── báo cáo ─────────────────────────


def fmt_dong(x: float) -> str:
    return f"{x:,.0f}".replace(",", ".") + " đ"


def fmt_billion(x: float) -> str:
    return f"{x / 1e9:.2f}".replace(".", ",") + " tỷ đồng"


KEY_QUANTITIES = [
    ("Bê tông các loại", ("BT_MONG", "BT_GIANG", "BT_COT", "BT_DAM", "BT_SAN", "BT_THANG"), "m³"),
    ("Cốt thép (ước theo hàm lượng)", ("THEP",), "tấn"),
    ("Xây tường", ("XAY_NGOAI", "XAY_TRONG"), "m³"),
    ("Trát", ("TRAT_NGOAI", "TRAT_TRONG", "TRAT_TRAN"), "m²"),
    ("Lát nền", ("LAT_NEN", "LAT_NGOAI"), "m²"),
    ("Lợp ngói", ("LOP_NGOI",), "m²"),
    ("Cửa đi và cửa sổ", ("CUA_DI_GO", "CUA_DI_KINH", "CUA_SO"), "m²"),
]


def report_markdown(r: ExportResult, date: str) -> str:
    bt, n = r.bt, r.counts
    lines = [f"# {bt.tieu_de}", "", f"Xuất ngày {date} bằng bim_agent, từ bản thiết kế `{bt.ten}`.", ""]
    why = unchecked_note_for(bt)
    if why:
        lines += [f"> **{UNCHECKED_LABEL}.** {why}", ""]
    verdict = ("**Có lỗi phải sửa trước khi dùng.**" if n["loi"] else
               "Không có lỗi." + (" Có cảnh báo nên xem." if n["canh_bao"] else ""))
    lines += ["## Kiểm tra", "", f"{n['loi']} lỗi, {n['canh_bao']} cảnh báo, {n['goi_y']} gợi ý. {verdict}", ""]
    sources = load_sources()
    for muc in SEVERITY_NAMES:
        for f in (f for f in r.findings if f.muc == muc):
            src = sources.get(f.nguon)
            tail = f" _({src.label}{'' if src.xac_nhan else ', chưa xác nhận'})_" if src and src.dieu else ""
            lines.append(f"- **{SEVERITY_NAMES[muc].capitalize()}** `{f.ma}`: {f.thong_diep}{tail}")
    if r.findings:
        lines.append("")
    if r.cost is not None:
        u = r.cost
        lines += ["## Chi phí ước tính", "", f"> {DISCLAIMER}", "",
                  f"- Tổng cộng (gồm thuế GTGT {u.vat * 100:.0f} %): **{fmt_billion(u.tong)}** ({fmt_dong(u.tong)})",
                  f"- Diện tích sàn: {thousands(u.dien_tich_san)} m², bình quân **{thousands(u.tren_m2 / 1e6, 2)} "
                  f"triệu đ/m²**{' (không gồm hạng mục tự thêm)' if u.tu_them else ''}"]
        if u.ti_le_doi_chieu is not None:
            lines.append(f"- So với chi phí xây dựng/m² sàn theo {u.doi_chieu.get('van_ban', '')} "
                         f"({thousands(u.doi_chieu['chi_phi_xay_dung_dong_m2'] / 1e6, 3)} triệu đ/m²): "
                         f"{u.ti_le_doi_chieu * 100:.0f} %")
        if u.thieu_gia:
            missing = [d.hang_muc.ten for d in u.dong if d.don_gia is None]
            lines.append(f"- Hạng mục chưa có đơn giá, chưa tính vào tổng: {', '.join(missing)}")
        lines += ["", "| Phần | Thành tiền (trước thuế) |", "|---|---:|"]
        lines += [f"| {k} | {fmt_dong(v)} |" for k, v in u.theo_phan().items()]
        lines += ["", f"Bảng chi tiết có công thức: [chi-phi.xlsx](chi-phi.xlsx). Bảng giá: {u.bang_gia}.", ""]
    if r.items:
        q = {i.ma: i for i in r.items}
        lines += ["## Khối lượng chính", "", "| Hạng mục | Khối lượng |", "|---|---:|"]
        for name, codes, unit in KEY_QUANTITIES:
            if any(c in q for c in codes):
                lines.append(f"| {name} | {thousands(sum(q[c].khoi_luong for c in codes if c in q), 2)} {unit} |")
        lines.append("")
    if r.sheets:
        lines += ["## Bản vẽ", "", "[ban-ve.pdf](ban-ve.pdf) (A3) và [ban-ve.dxf](ban-ve.dxf) (mm, 1:1, lớp theo "
                  "loại cấu kiện).", ""]
        for sh in r.sheets:
            lines += [f"### {sh.number}: {sh.title} ({sh.scale_text})", "", f"![{sh.number}](ban-ve/{sh.number}.png)",
                      ""]
    if r.renders:
        lines += ["## Ảnh render", ""]
        views = {image_name(v.key): v for v in views_of(r.bt)}
        for v, name in ((views[p.name], p.name) for p in r.renders):
            lines += [f"### {v.title}", "", *([v.note, ""] if v.note else []), f"![{v.title}](render/{name})", ""]
    if r.notes:
        lines += ["## Ghi chú", "", *[f"- {t}" for t in r.notes], ""]
    lines += ["## Các file", ""]
    labels = {"ifc": "mô hình IFC4 (kèm khối lượng Qto)", "kiem_tra": "kết quả kiểm tra",
              "chi_phi_xlsx": "chi phí, Excel có công thức", "chi_phi_csv": "chi phí, CSV",
              "ban_ve_pdf": "bản vẽ PDF", "ban_ve_dxf": "bản vẽ DXF", "glb": "mô hình 3D glTF"}
    lines += [f"- [{p.name}]({p.name}): {labels.get(k, k)}" for k, p in r.files.items() if p is not None]
    return "\n".join(lines) + "\n"


def write_report(r: ExportResult, date: str) -> None:
    (r.out / "bao-cao.md").write_text(report_markdown(r, date), encoding="utf-8")
    manifest = {
        "ten": r.bt.ten, "ngay": date, "kiem_tra": r.counts, "loai_cong_trinh": r.bt.loai_cong_trinh,
        "chi_phi": None if r.cost is None else {"tong": round(r.cost.tong), "tren_m2": round(r.cost.tren_m2),
                                                "dien_tich_san": r.cost.dien_tich_san},
        "ban_ve": [{"so": s.number, "ten": s.title, "ti_le": s.denom if s.scale_text.startswith("1:") else 0}
                   for s in r.sheets],
        "file": {k: Path(p).resolve().relative_to(r.out).as_posix() for k, p in r.files.items()
                 if p is not None},
        "giay": r.seconds, "ghi_chu": r.notes,
    }
    (r.out / "xuat.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
