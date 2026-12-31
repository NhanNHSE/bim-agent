"""Ước tính chi phí: khối lượng (backend.outputs.quantities.qto) × bảng đơn giá JSON, kèm đối chiếu suất vốn đầu tư.

Kết quả là ước tính để định hướng, không thay dự toán. Bảng Excel ghi công thức (thành tiền = khối lượng × đơn
giá, các dòng cộng), nên người dùng sửa đơn giá ngay trong Excel cũng được.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from backend.outputs.quantities.boq import SECTIONS, BillItem

PRICES_FILE = Path(__file__).with_name("prices_tphcm_2026.json")
DISCLAIMER = ("Ước tính, không thay dự toán. Khối lượng đo từ mô hình sơ bộ; đơn giá tham khảo, chưa xác nhận. "
              "Cần kỹ sư có chứng chỉ lập dự toán chính thức.")


def load_prices(path: str | Path | None = None) -> dict:
    return json.loads(Path(path or PRICES_FILE).read_text(encoding="utf-8"))


@dataclass(frozen=True)
class CostLine:
    hang_muc: BillItem
    don_gia: float | None
    nguon: str

    @property
    def thanh_tien(self) -> float:
        return 0.0 if self.don_gia is None else self.hang_muc.khoi_luong * self.don_gia


@dataclass
class Estimate:
    ten: str
    dong: list[CostLine]
    dien_tich_san: float
    vat: float
    doi_chieu: dict = field(default_factory=dict)
    thi_truong: dict = field(default_factory=dict)
    bang_gia: str = ""

    @property
    def thieu_gia(self) -> list[str]:
        return [d.hang_muc.ma for d in self.dong if d.don_gia is None]

    def theo_phan(self) -> dict[str, float]:
        out = {p: 0.0 for p in SECTIONS}
        for d in self.dong:
            out[d.hang_muc.phan] += d.thanh_tien
        return {k: v for k, v in out.items() if v > 0}

    @property
    def truoc_thue(self) -> float:
        return sum(d.thanh_tien for d in self.dong)

    @property
    def thue(self) -> float:
        return self.truoc_thue * self.vat

    @property
    def tong(self) -> float:
        return self.truoc_thue + self.thue

    @property
    def tren_m2(self) -> float:
        return self.tong / self.dien_tich_san if self.dien_tich_san else 0.0

    @property
    def ti_le_doi_chieu(self) -> float | None:
        ref = self.doi_chieu.get("chi_phi_xay_dung_dong_m2")
        return self.tren_m2 / ref if ref else None


def estimate(items: list[BillItem], dien_tich_san: float, ten: str = "", prices: dict | None = None) -> Estimate:
    prices = prices or load_prices()
    table = prices["don_gia"]
    lines = []
    for it in items:
        p = table.get(it.ma)
        if p is None:
            lines.append(CostLine(it, None, "chưa có đơn giá"))
            continue
        if p["don_vi"] != it.don_vi:
            raise ValueError(f"đơn giá {it.ma} tính theo {p['don_vi']}, khối lượng tính theo {it.don_vi}")
        lines.append(CostLine(it, float(p["don_gia"]), p.get("nguon", "")))
    return Estimate(ten, lines, dien_tich_san, float(prices.get("vat", 0.0)), prices.get("doi_chieu", {}),
                    prices.get("thi_truong", {}), prices.get("ten", ""))
