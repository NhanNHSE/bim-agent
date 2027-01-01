"""Xuất trọn bộ từ một bản thiết kế: `python -m backend xuat <ban-thiet-ke.json>`.

Các bước, mỗi bước ghi file vào out/<ten>/ (chạy lại thì ghi đè, kết quả như cũ):

    1. dựng mô hình, ghi model.ifc (IFC4)
    2. đo khối lượng từ IFC, ghi Qto vào model.ifc
    3. kiểm tra bằng bộ luật (cả luật đọc IFC)       → kiem-tra.txt, kiem-tra.json
    4. ước tính chi phí                             → chi-phi.xlsx, chi-phi.csv, khoi-luong.json
    5. bản vẽ 2D                                    → ban-ve.pdf, ban-ve.dxf, ban-ve/KT-xx.{png,pdf,dxf}
    6. render mọi góc ảnh và glTF (Blender chạy ngầm; bỏ được) → render/*.png, model.glb
    7. báo cáo                                      → bao-cao.md (mở bằng trình xem Markdown), xuat.json

Có lỗi thiết kế thì vẫn xuất đủ để người dùng xem, nhưng mã thoát là 1 và báo cáo ghi rõ lỗi.
"""

from __future__ import annotations

import datetime
import json
import time
from collections.abc import Callable
from pathlib import Path

from backend.building.assembly.assembler import Assembly
from backend.building.ifc_writer import write
from backend.design.consistency import consistency
from backend.design.loader import load
from backend.design.queries import floor_area
from backend.design.schema import BanThietKe
from backend.outputs.cost.estimate import estimate, load_prices
from backend.outputs.cost.workbook import write_csv, write_xlsx
from backend.outputs.drawings.drawing_set import make_drawings
from backend.outputs.quantities.qto import take_off, write_qto
from backend.outputs.render.runner import RenderError
from backend.outputs.render.runner import render as run_render
from backend.outputs.render.views import views_of
from backend.outputs.report import ExportResult, write_report
from backend.paths import OUT
from backend.rules import UNCHECKED_LABEL, check, text_report, unchecked_note_for


def floor_area_total(bt: BanThietKe) -> float:
    return round(sum(floor_area(bt, t.id) for t in bt.tang), 2)


def export(design: str | Path, out: str | Path | None = None, render: bool = True,
           prices: str | Path | dict | None = None,
           samples: int = 48, date: str | None = None, log: Callable[[str], None] = print) -> ExportResult:
    return _Exporter(design, out, prices, samples, date, log).run(render)


class _Exporter:
    """Chạy lần lượt các bước; mỗi bước ghi file vào `out_dir` và ghi kết quả vào `result`."""

    def __init__(self, design: str | Path, out: str | Path | None, prices: str | Path | dict | None, samples: int,
                 date: str | None, log: Callable[[str], None]):
        self.bt = load(design)
        self.out_dir = (Path(out) if out else OUT / self.bt.ten).resolve()
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.prices, self.samples, self.log = prices, samples, log
        self.date = date or datetime.date.today().strftime("%d/%m/%Y")
        self.asm = Assembly(self.bt)
        self.result = ExportResult(self.bt, self.out_dir)

    def run(self, render: bool) -> ExportResult:
        self._step("Dựng mô hình IFC", self.build_model)
        if self.asm.model.errors():  # không dựng được thì không có gì để đo, vẽ
            self.result.findings = [*consistency(self.bt), *self.asm.model.findings]
        else:
            self._step("Đo khối lượng", self.measure)
            self._step("Kiểm tra theo bộ luật", self.check_rules)
            self._step("Ước tính chi phí", self.estimate_cost)
            self._step("Bản vẽ 2D", self.draw)
            if render:
                self._step("Render ảnh (Blender)", self.render)
            else:
                self.result.notes.append("Bỏ bước render (--no-render).")
        write_report(self.result, self.date)
        return self.result

    def _step(self, name: str, fn: Callable[[], None]) -> None:
        t0 = time.perf_counter()
        self.log(f"• {name}...")
        fn()
        seconds = self.result.seconds[name] = round(time.perf_counter() - t0, 1)
        self.log(f"  xong trong {seconds} s")

    def _write_json(self, name: str, data: list[dict], indent: int) -> None:
        (self.out_dir / name).write_text(json.dumps(data, ensure_ascii=False, indent=indent), encoding="utf-8")

    def build_model(self) -> None:
        self.asm.run()
        self.result.files["ifc"] = write(self.asm.model, self.out_dir / "model.ifc")

    def measure(self) -> None:
        self.result.items, measured = take_off(self.asm, self.result.files["ifc"])
        write_qto(self.result.files["ifc"], measured)

    def check_rules(self) -> None:
        findings = self.result.findings = [*consistency(self.bt), *check(self.bt, self.asm, self.result.files["ifc"])]
        lines = [f"Kiểm tra: {self.bt.tieu_de}"]
        why = unchecked_note_for(self.bt)
        if why:
            lines.append(f"{UNCHECKED_LABEL}. {why}")
        text = self.result.files["kiem_tra"] = self.out_dir / "kiem-tra.txt"
        text.write_text("\n".join([*lines, text_report(findings)]) + "\n", encoding="utf-8")
        self._write_json("kiem-tra.json", [
            {"muc": f.muc, "ma": f.ma, "nhom": f.nhom, "thong_diep": f.thong_diep, "doi_tuong": list(f.doi_tuong),
             "nguon": f.nguon} for f in findings], indent=2)

    def estimate_cost(self) -> None:
        r = self.result
        # khối lượng đủ độ chính xác: giao diện tính lại chi phí khi người dùng sửa đơn giá, không phải dựng lại
        self._write_json("khoi-luong.json", [
            {"ma": i.ma, "phan": i.phan, "ten": i.ten, "don_vi": i.don_vi, "khoi_luong": i.khoi_luong,
             "cach_tinh": i.cach_tinh} for i in r.items], indent=1)
        table = self.prices if isinstance(self.prices, dict) else load_prices(self.prices)
        r.cost = estimate(r.items, floor_area_total(self.bt), self.bt.tieu_de, table)
        r.files["chi_phi_xlsx"] = write_xlsx(r.cost, self.out_dir / "chi-phi.xlsx")
        r.files["chi_phi_csv"] = write_csv(r.cost, self.out_dir / "chi-phi.csv")

    def draw(self) -> None:
        r = self.result
        drawings = make_drawings(self.asm, r.files["ifc"], self.out_dir, date=self.date)
        r.sheets = drawings.sheets
        r.files["ban_ve_pdf"], r.files["ban_ve_dxf"] = drawings.pdf, drawings.dxf

    def render(self) -> None:
        r = self.result
        try:
            files = run_render(r.files["ifc"], [v.key for v in views_of(self.bt)], samples=self.samples,
                               out_dir=self.out_dir / "render")
        except RenderError as e:
            r.notes.append(f"Render hỏng: {e}")
            return
        r.renders = [p for p in files if p.suffix == ".png"]
        for glb in (p for p in files if p.suffix == ".glb"):
            r.files["glb"] = glb
