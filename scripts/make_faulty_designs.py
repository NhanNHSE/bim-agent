"""Sinh các căn mẫu cố tình sai designs/<loai>-mau-loi.json từ căn mẫu đã duyệt, để thử bộ luật.

Mỗi căn sai = căn mẫu + một lô thao tác sửa, cùng dạng thao tác agent dùng (backend.agent.tools.apply_ops). Mỗi lỗi
ghi một dòng trong gia_dinh của căn sai. Chạy lại an toàn: cùng căn mẫu thì ra cùng file.

    .venv/Scripts/python scripts/make_faulty_designs.py            # sinh cả 5 căn sai
    .venv/Scripts/python scripts/make_faulty_designs.py --kiem     # chỉ kiểm các file trên đĩa còn khớp, không ghi

Sửa căn mẫu đã duyệt thì chạy lại script này. tests/rules/test_faulty_designs.py khóa danh sách phát hiện của từng
căn sai và kiểm file trên đĩa còn khớp với script. Căn biệt thự sai (designs/biet-thu-mau-loi.json) làm tay từ trước.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from backend.agent.tools import apply_ops

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DESIGNS = ROOT / "designs"


def _sua(muc: str, oid: str, **gia_tri: Any) -> dict[str, Any]:
    return {"lam": "sua", "muc": muc, "id": oid, "gia_tri": gia_tri}


def _xoa(muc: str, oid: str) -> dict[str, Any]:
    return {"lam": "xoa", "muc": muc, "id": oid}


def _them(muc: str, gia_tri: dict[str, Any]) -> dict[str, Any]:
    return {"lam": "them", "muc": muc, "gia_tri": gia_tri}


# Mỗi loại: (tên gọi trong tiêu đề, [(lỗi viết cho người đọc, các thao tác), ...]). Lỗi chọn sao cho mỗi lỗi chỉ gây
# đúng phát hiện của nó, không kéo theo lỗi khác ngoài ý muốn.
LOI: dict[str, tuple[str, list[tuple[str, list[dict[str, Any]]]]]] = {
    "chung-cu": ("Chung cư mẫu", [
        ("Bỏ thang máy: giếng thang máy ở mọi tầng đổi thành kho, nhà 8 tầng không còn thang máy.", [
            _sua("phong", "TMAY-T1", loai="kho", ten="Kho"),
            _sua("phong", "TMAY-T2", loai="kho", ten="Kho"),
            _sua("phong", "TMAY-TUM", loai="kho", ten="Kho"),
            _sua("cua", "D-TMAY-T1", mau="go"),
            _sua("cua", "D-TMAY-T2", mau="go"),
            _them("cua", {"id": "D-TMAY-TUM", "loai": "cua_di", "mau": "go", "phong": "TMAY-TUM", "canh": "truoc",
                          "cach_m": 1.1, "rong_m": 0.9, "cao_m": 2.1}),
        ]),
        ("Ban công căn 4 (BC-C4) không có lan can.", [_sua("ban_cong", "BC-C4", lan_can="khong")]),
        ("Cửa vào căn hộ 1 (D-C1) chỉ rộng 0,7 m.", [_sua("cua", "D-C1", rong_m=0.7)]),
        ("Cửa sổ giữa phòng quản lý (W-QL-2) dời sang trái, đè lên cột.", [_sua("cua", "W-QL-2", cach_m=3.75)]),
    ]),
    "truong-hoc": ("Trường tiểu học mẫu", [
        ("Thêm tầng 4 giống tầng 2: trường tiểu học quá 3 tầng.", [
            _them("tang", {"id": "T4", "ten": "Tầng 4", "cao_m": 3.6, "giong_tang": "T2"}),
            _sua("khoi", "K-A", den_tang="T4"),
            _sua("khoi", "K-B", den_tang="T4"),
            _sua("mai", "MAI-A", tren_tang="T4"),
            _sua("mai", "MAI-B", tren_tang="T4"),
        ]),
        ("Tầng 1 chỉ cao 3,4 m: các phòng tầng 1 cao thông thủy dưới 3,3 m.", [_sua("tang", "T1", cao_m=3.4)]),
        ("Phòng học A1 bỏ cửa cuối lớp (D2-A1-2), chỉ còn một cửa.", [_xoa("cua", "D2-A1-2")]),
        ("Cửa đầu lớp phòng học A2 (D-A2-2) chỉ rộng 0,8 m.", [_sua("cua", "D-A2-2", rong_m=0.8)]),
    ]),
    "van-phong": ("Văn phòng mẫu", [
        ("Bỏ cửa vào cầu thang 2 ở tầng 2 (D-S2-T2): tầng 2 đến tầng 7 chỉ còn một lối ra thoát nạn.",
         [_xoa("cua", "D-S2-T2")]),
        ("Cửa vào cầu thang tầng 8 (D-S-T8) chỉ rộng 0,7 m.", [_sua("cua", "D-S-T8", rong_m=0.7)]),
        ("Cửa từ sảnh vào cầu thang (D-S-SANH) dời sát góc, đè lên cột.", [_sua("cua", "D-S-SANH", cach_m=2.3)]),
    ]),
    "nha-xuong": ("Nhà xưởng mẫu", [
        ("Xưởng chính dài thêm một bước cột thành 104 m, cửa trời mái liền một dải dài 88 m.", [
            _sua("khoi", "XA", hcn={"rong": 104}, nhip_x_m=[8.0] * 13),
            _sua("phong", "P-XA", hcn={"rong": 104}),
            _sua("mai", "M-XA", hcn={"rong": 104}),
        ]),
        ("Cửa cuốn CC3 về chỗ cũ (cach_m = 18), đè lên cột.", [_sua("cua", "CC3", cach_m=18.0)]),
        ("Cửa buồng thang văn phòng (DTH) chỉ rộng 0,7 m.", [_sua("cua", "DTH", rong_m=0.7)]),
        ("Bỏ cửa ra ngoài của hành lang văn phòng (DHL-RA): xuống thang phải đi xuyên qua văn phòng hoặc xưởng.",
         [_xoa("cua", "DHL-RA")]),
    ]),
    "chua": ("Chùa mẫu", [
        ("Gác thờ bỏ hai hàng cột giữa (nhịp 10,2 m mỗi phương): xà gỗ vượt nhịp gần 10 m, ô sàn mái 10,2 × 10,2 m.",
         [_sua("khoi", "K-GAC", nhip_x_m=[10.2], nhip_y_m=[10.2])]),
        ("Gác thờ bỏ cửa sau (BB-GAC-SAU), chỉ còn một lối ra cho khoảng 90 người.", [_xoa("cua", "BB-GAC-SAU")]),
        ("Cửa sau tiền đường (BB-SAU) chỉ cao 1,8 m.", [_sua("cua", "BB-SAU", cao_m=1.8)]),
        ("Cửa bức bàn gian đầu (BB1) dời sang phải, đè lên cột.", [_sua("cua", "BB1", cach_m=1.9)]),
    ]),
}


def make(ten: str) -> dict[str, Any]:
    """Căn sai của loại `ten` (tên file căn mẫu bỏ đuôi -mau), dựng lại từ căn mẫu đã duyệt."""
    tieu_de, loi = LOI[ten]
    base = json.loads((DESIGNS / f"{ten}-mau.json").read_text(encoding="utf-8"))
    d = apply_ops(base, [op for _, ops in loi for op in ops])
    d["ten"] = f"{ten}-mau-loi"
    d["tieu_de"] = f"{tieu_de}, bản cố tình sai để thử bộ luật"
    d["gia_dinh"] = [f"BẢN CỐ TÌNH SAI, chỉ để thử bộ luật. Sai khác so với designs/{ten}-mau.json:",
                     *(f"{i}. {mo_ta}" for i, (mo_ta, _) in enumerate(loi, start=1))]
    return d


def path(ten: str) -> Path:
    return DESIGNS / f"{ten}-mau-loi.json"


def text(d: dict[str, Any]) -> str:
    return json.dumps(d, ensure_ascii=False, indent=1) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--kiem", action="store_true", help="chỉ kiểm file trên đĩa còn khớp, không ghi")
    args = ap.parse_args(argv)
    stale = []
    for ten in LOI:
        new, p = text(make(ten)), path(ten)
        old = p.read_text(encoding="utf-8") if p.exists() else None
        if new == old:
            print(f"{p.relative_to(ROOT)}: đã khớp")
        elif args.kiem:
            stale.append(p)
            print(f"{p.relative_to(ROOT)}: KHÔNG khớp căn mẫu, chạy scripts/make_faulty_designs.py")
        else:
            p.write_text(new, encoding="utf-8", newline="\n")
            print(f"{p.relative_to(ROOT)}: đã ghi")
    return 1 if stale else 0


if __name__ == "__main__":
    raise SystemExit(main())
