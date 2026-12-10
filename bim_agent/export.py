"""Xuất trọn bộ từ một bản thiết kế: `python -m bim_agent xuat <ban-thiet-ke.json>`.

Các bước, mỗi bước ghi file vào out/<ten>/ (chạy lại thì ghi đè, kết quả như cũ):

    1. dựng mô hình, ghi model.ifc (IFC4)
    2. đo khối lượng từ IFC, ghi Qto vào model.ifc
    3. kiểm tra bằng bộ luật (cả luật đọc IFC)       → kiem-tra.txt, kiem-tra.json
    4. ước tính chi phí                             → chi-phi.xlsx, chi-phi.csv, khoi-luong.json
    5. bản vẽ 2D                                    → ban-ve.pdf, ban-ve.dxf, ban-ve/KT-xx.{png,pdf,dxf}
    6. render ảnh và glTF (Blender chạy ngầm; bỏ được) → render/*.png, model.glb
    7. báo cáo                                      → bao-cao.md (mở bằng trình xem Markdown), xuat.json

Có lỗi thiết kế thì vẫn xuất đủ để người dùng xem, nhưng mã thoát là 1 và báo cáo ghi rõ lỗi.
"""

from __future__ import annotations

import datetime
import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from bim_agent.build.assemble import Assembly
from bim_agent.build.ifc_writer import write
from bim_agent.cost import DISCLAIMER, UocTinh, estimate, load_prices, write_csv, write_xlsx
from bim_agent.design.check import consistency, floor_area, load
from bim_agent.design.findings import Finding
from bim_agent.design.schema import BanThietKe
from bim_agent.quantities import HangMuc, take_off, write_qto
from bim_agent.rules import NHAN_CHUA_KIEM, check, chua_kiem, load_sources, skipped_text, text_report

ROOT = Path(__file__).resolve().parents[1]
MUC_TEN = {"loi": "lỗi", "canh_bao": "cảnh báo", "goi_y": "gợi ý"}


@dataclass
class KetQua:
    bt: BanThietKe
    out: Path
    findings: list[Finding] = field(default_factory=list)
    items: list[HangMuc] = field(default_factory=list)
    cost: UocTinh | None = None
    sheets: list = field(default_factory=list)  # list[drawings.sheet.Sheet]
    renders: list[Path] = field(default_factory=list)
    files: dict[str, Path] = field(default_factory=dict)
    seconds: dict[str, float] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)  # bước bị bỏ hoặc hỏng, ghi vào báo cáo

    @property
    def counts(self) -> dict[str, int]:
        return {m: sum(f.muc == m for f in self.findings) for m in MUC_TEN}


def floor_area_total(bt: BanThietKe) -> float:
    return round(sum(floor_area(bt, t.id) for t in bt.tang), 2)


def export(design: str | Path, out: str | Path | None = None, render: bool = True,
           prices: str | Path | dict | None = None,
           samples: int = 48, date: str | None = None, log: Callable[[str], None] = print) -> KetQua:
    bt = load(design)
    out_dir = (Path(out) if out else ROOT / "out" / bt.ten).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    r = KetQua(bt, out_dir)
    date = date or datetime.date.today().strftime("%d/%m/%Y")

    def step(name: str, fn: Callable[[], None]) -> None:
        t0 = time.perf_counter()
        log(f"• {name}...")
        fn()
        r.seconds[name] = round(time.perf_counter() - t0, 1)
        log(f"  xong trong {r.seconds[name]} s")

    asm = Assembly(bt)

    def build() -> None:
        asm.run()
        r.files["ifc"] = write(asm.model, out_dir / "model.ifc")

    step("Dựng mô hình IFC", build)
    if asm.model.errors():  # không dựng được thì không có gì để đo, vẽ
        r.findings = [*consistency(bt), *asm.model.findings]
        _write_report(r, date)
        return r

    def quantities() -> None:
        r.items, measured = take_off(asm, r.files["ifc"])
        write_qto(r.files["ifc"], measured)

    step("Đo khối lượng", quantities)

    def rules() -> None:
        r.findings = [*consistency(bt), *check(bt, asm, r.files["ifc"])]
        head = [f"Kiểm tra: {bt.tieu_de}"]
        why = chua_kiem(bt.loai_cong_trinh)
        if why:
            head += [f"{NHAN_CHUA_KIEM}. {why}", skipped_text(bt) or ""]
        (out_dir / "kiem-tra.txt").write_text("\n".join([*head, text_report(r.findings)]) + "\n", encoding="utf-8")
        rows = [{"muc": f.muc, "ma": f.ma, "nhom": f.nhom, "thong_diep": f.thong_diep, "doi_tuong": list(f.doi_tuong),
                 "nguon": f.nguon} for f in r.findings]
        (out_dir / "kiem-tra.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
        r.files["kiem_tra"] = out_dir / "kiem-tra.txt"

    step("Kiểm tra theo bộ luật", rules)

    def cost() -> None:
        # khối lượng đủ độ chính xác: giao diện tính lại chi phí khi người dùng sửa đơn giá, không phải dựng lại
        rows = [{"ma": i.ma, "phan": i.phan, "ten": i.ten, "don_vi": i.don_vi, "khoi_luong": i.khoi_luong,
                 "cach_tinh": i.cach_tinh} for i in r.items]
        (out_dir / "khoi-luong.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        table = prices if isinstance(prices, dict) else load_prices(prices)
        r.cost = estimate(r.items, floor_area_total(bt), bt.tieu_de, table)
        r.files["chi_phi_xlsx"] = write_xlsx(r.cost, out_dir / "chi-phi.xlsx")
        r.files["chi_phi_csv"] = write_csv(r.cost, out_dir / "chi-phi.csv")

    step("Ước tính chi phí", cost)

    def drawings() -> None:
        from bim_agent.drawings import make_drawings

        bo = make_drawings(asm, r.files["ifc"], out_dir, date=date)
        r.sheets = bo.sheets
        r.files["ban_ve_pdf"], r.files["ban_ve_dxf"] = bo.pdf, bo.dxf

    step("Bản vẽ 2D", drawings)

    if render:
        def do_render() -> None:
            from bim_agent.render.runner import RenderError
            from bim_agent.render.runner import render as run_render

            try:
                outs = run_render(r.files["ifc"], samples=samples, out_dir=out_dir / "render")
            except RenderError as e:
                r.notes.append(f"Render hỏng: {e}")
                return
            r.renders = [p for p in outs if p.suffix == ".png"]
            glb = [p for p in outs if p.suffix == ".glb"]
            if glb:
                r.files["glb"] = glb[0]

        step("Render ảnh (Blender)", do_render)
    else:
        r.notes.append("Bỏ bước render (--no-render).")
    _write_report(r, date)
    return r


# ───────────────────────── báo cáo ─────────────────────────


def vnd(x: float) -> str:
    return f"{x:,.0f}".replace(",", ".") + " đ"


def ty(x: float) -> str:
    return f"{x / 1e9:.2f}".replace(".", ",") + " tỷ đồng"


def _num(x: float, d: int = 1) -> str:
    return f"{x:,.{d}f}".replace(",", "_").replace(".", ",").replace("_", ".")


KEY_QUANTITIES = [
    ("Bê tông các loại", ("BT_MONG", "BT_GIANG", "BT_COT", "BT_DAM", "BT_SAN", "BT_THANG"), "m³"),
    ("Cốt thép (ước theo hàm lượng)", ("THEP",), "tấn"),
    ("Xây tường", ("XAY_NGOAI", "XAY_TRONG"), "m³"),
    ("Trát", ("TRAT_NGOAI", "TRAT_TRONG", "TRAT_TRAN"), "m²"),
    ("Lát nền", ("LAT_NEN", "LAT_NGOAI"), "m²"),
    ("Lợp ngói", ("LOP_NGOI",), "m²"),
    ("Cửa đi và cửa sổ", ("CUA_DI_GO", "CUA_DI_KINH", "CUA_SO"), "m²"),
]


def report_markdown(r: KetQua, date: str) -> str:
    bt, n = r.bt, r.counts
    lines = [f"# {bt.tieu_de}", "", f"Xuất ngày {date} bằng bim_agent, từ bản thiết kế `{bt.ten}`.", ""]
    why = chua_kiem(bt.loai_cong_trinh)
    if why:
        lines += [f"> **{NHAN_CHUA_KIEM}.** {why}", ""]
    verdict = ("**Có lỗi phải sửa trước khi dùng.**" if n["loi"] else
               "Không có lỗi." + (" Có cảnh báo nên xem." if n["canh_bao"] else ""))
    lines += ["## Kiểm tra", "", f"{n['loi']} lỗi, {n['canh_bao']} cảnh báo, {n['goi_y']} gợi ý. {verdict}", ""]
    if why:
        lines += [skipped_text(bt) or "", ""]
    sources = load_sources()
    for muc in MUC_TEN:
        for f in (f for f in r.findings if f.muc == muc):
            src = sources.get(f.nguon)
            tail = f" _({src.nhan}{'' if src.xac_nhan else ', chưa xác nhận'})_" if src and src.dieu else ""
            lines.append(f"- **{MUC_TEN[muc].capitalize()}** `{f.ma}`: {f.thong_diep}{tail}")
    if r.findings:
        lines.append("")
    if r.cost is not None:
        u = r.cost
        lines += ["## Chi phí ước tính", "", f"> {DISCLAIMER}", "",
                  f"- Tổng cộng (gồm thuế GTGT {u.vat * 100:.0f} %): **{ty(u.tong)}** ({vnd(u.tong)})",
                  f"- Diện tích sàn: {_num(u.dien_tich_san)} m², bình quân **{_num(u.tren_m2 / 1e6, 2)} triệu đ/m²**"]
        if u.ti_le_doi_chieu is not None:
            lines.append(f"- So với chi phí xây dựng/m² sàn theo {u.doi_chieu.get('van_ban', '')} "
                         f"({_num(u.doi_chieu['chi_phi_xay_dung_dong_m2'] / 1e6, 3)} triệu đ/m²): "
                         f"{u.ti_le_doi_chieu * 100:.0f} %")
        if u.thieu_gia:
            lines.append(f"- Hạng mục chưa có đơn giá: {', '.join(u.thieu_gia)}")
        lines += ["", "| Phần | Thành tiền (trước thuế) |", "|---|---:|"]
        lines += [f"| {k} | {vnd(v)} |" for k, v in u.theo_phan().items()]
        lines += ["", f"Bảng chi tiết có công thức: [chi-phi.xlsx](chi-phi.xlsx). Bảng giá: {u.bang_gia}.", ""]
    if r.items:
        q = {i.ma: i for i in r.items}
        lines += ["## Khối lượng chính", "", "| Hạng mục | Khối lượng |", "|---|---:|"]
        for name, codes, unit in KEY_QUANTITIES:
            if any(c in q for c in codes):
                lines.append(f"| {name} | {_num(sum(q[c].khoi_luong for c in codes if c in q), 2)} {unit} |")
        lines.append("")
    if r.sheets:
        lines += ["## Bản vẽ", "", "[ban-ve.pdf](ban-ve.pdf) (A3) và [ban-ve.dxf](ban-ve.dxf) (mm, 1:1, lớp theo "
                  "loại cấu kiện).", ""]
        for sh in r.sheets:
            lines += [f"### {sh.number}: {sh.title} (1:{sh.denom})", "", f"![{sh.number}](ban-ve/{sh.number}.png)", ""]
    if r.renders:
        lines += ["## Phối cảnh", ""]
        lines += [f"![{p.stem}](render/{p.name})" for p in r.renders]
        lines.append("")
    if r.notes:
        lines += ["## Ghi chú", "", *[f"- {t}" for t in r.notes], ""]
    lines += ["## Các file", ""]
    labels = {"ifc": "mô hình IFC4 (kèm khối lượng Qto)", "kiem_tra": "kết quả kiểm tra",
              "chi_phi_xlsx": "chi phí, Excel có công thức", "chi_phi_csv": "chi phí, CSV",
              "ban_ve_pdf": "bản vẽ PDF", "ban_ve_dxf": "bản vẽ DXF", "glb": "mô hình 3D glTF"}
    lines += [f"- [{p.name}]({p.name}): {labels.get(k, k)}" for k, p in r.files.items() if p is not None]
    return "\n".join(lines) + "\n"


def _write_report(r: KetQua, date: str) -> None:
    (r.out / "bao-cao.md").write_text(report_markdown(r, date), encoding="utf-8")
    manifest = {
        "ten": r.bt.ten, "ngay": date, "kiem_tra": r.counts, "loai_cong_trinh": r.bt.loai_cong_trinh,
        "chi_phi": None if r.cost is None else {"tong": round(r.cost.tong), "tren_m2": round(r.cost.tren_m2),
                                                "dien_tich_san": r.cost.dien_tich_san},
        "ban_ve": [{"so": s.number, "ten": s.title, "ti_le": s.denom} for s in r.sheets],
        "file": {k: Path(p).resolve().relative_to(r.out).as_posix() for k, p in r.files.items()
                 if p is not None},
        "giay": r.seconds, "ghi_chu": r.notes,
    }
    (r.out / "xuat.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
