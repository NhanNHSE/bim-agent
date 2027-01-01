"""Căn mẫu cố tình sai của 5 loại công trình không phải nhà ở.

designs/<loai>-mau-loi.json sinh bằng scripts/make_faulty_designs.py từ căn mẫu đã duyệt; mỗi lỗi ghi một dòng trong
gia_dinh. Mỗi lỗi phải bị bộ luật bắt đúng chỗ, và không có phát hiện nào khác so với căn mẫu. Căn biệt thự sai:
tests/rules/test_rules.py::test_deliberately_wrong_villa_is_caught.
"""

from __future__ import annotations

from functools import cache

import make_faulty_designs as gen
import pytest

from backend.design.consistency import consistency
from backend.design.loader import load
from backend.paths import DESIGNS
from backend.rules import check
from backend.rules.base import lower_first

ROOMS_T1 = ("C-1", "B1-1", "GV-1", "HT-1", "PHT-1")  # phòng tầng 1 trường học có yêu cầu chiều cao thông thủy

# (mức, mã luật, đối tượng đầu tiên) của mọi phát hiện mới so với căn mẫu đã duyệt.
EXPECTED: dict[str, set[tuple[str, str, str]]] = {
    "chung-cu": {
        ("loi", "thang_may_chung_cu", ""),
        ("loi", "lan_can_chung_cu", "BC-C4"),
        ("loi", "kich_thuoc_loi_ra", "D-C1"),
        ("loi", "cua_trung_cot", "W-QL-2"),
    },
    "truong-hoc": {
        ("canh_bao", "so_tang_tieu_hoc", ""),
        *(("canh_bao", "cao_thong_thuy_tieu_hoc", r) for r in ROOMS_T1),
        ("canh_bao", "cua_phong_hoc", "A1-2"),
        ("canh_bao", "cua_phong_hoc", "D-A2-2"),
    },
    "van-phong": {
        ("loi", "loi_ra_gian_phong", "VP"),
        ("loi", "so_loi_ra_tang", "S-T2"),
        ("loi", "kich_thuoc_loi_ra", "D-S-T8"),
        ("loi", "cua_trung_cot", "D-S-SANH"),
    },
    "nha-xuong": {
        ("canh_bao", "cua_troi_nha_xuong", "M-XA"),
        ("loi", "cua_trung_cot", "CC3"),
        ("loi", "kich_thuoc_loi_ra", "DTH"),
        ("loi", "thang_ra_ngoai", "P-TH1"),
    },
    "chua": {
        ("loi", "nhip_dam_cong_trinh", "D-T1-21"),
        ("loi", "o_san_cong_trinh", "SAN-MAI-2"),
        ("loi", "loi_ra_gian_phong", "GAC"),
        ("loi", "so_loi_ra_tang", "BB-GAC"),  # gác thờ đứng riêng, 91 người, chỉ có một cửa
        ("loi", "kich_thuoc_loi_ra", "BB-SAU"),
        ("loi", "cua_trung_cot", "BB1"),
    },
}


@cache
def _found(name: str) -> frozenset[tuple[str, str, str]]:
    bt = load(DESIGNS / f"{name}.json")
    assert consistency(bt) == [], name
    return frozenset((f.muc, f.ma, f.doi_tuong[0] if f.doi_tuong else "") for f in check(bt))


def test_every_wrong_sample_has_expected_findings():
    assert set(EXPECTED) == set(gen.LOI)


@pytest.mark.parametrize("ten", sorted(EXPECTED))
def test_wrong_sample_is_caught_exactly(ten: str):
    """Đúng các phát hiện đã định, không thêm không bớt; bản cố tình sai vẫn qua bước kiểm nhất quán."""
    assert _found(f"{ten}-mau-loi") - _found(f"{ten}-mau") == EXPECTED[ten]


@pytest.mark.parametrize("ten", sorted(gen.LOI))
def test_wrong_sample_file_matches_generator(ten: str):
    """Sửa căn mẫu đã duyệt mà quên sinh lại căn sai thì đỏ: chạy scripts/make_faulty_designs.py."""
    assert gen.path(ten).read_text(encoding="utf-8") == gen.text(gen.make(ten))


@pytest.mark.parametrize("ten", sorted(gen.LOI))
def test_wrong_sample_lists_its_errors(ten: str):
    d = gen.make(ten)
    title, loi = gen.LOI[ten]
    assert d["ten"] == f"{ten}-mau-loi" and d["tieu_de"] == f"{title}, bản cố tình sai để thử bộ luật"
    assert d["gia_dinh"][0] == f"BẢN CỐ TÌNH SAI, chỉ để thử bộ luật. Sai khác so với designs/{ten}-mau.json:"
    assert d["gia_dinh"][1:] == [f"{i}. {mo_ta}" for i, (mo_ta, _) in enumerate(loi, start=1)]


def test_names_in_sentences_keep_their_codes():
    """Tên phòng đặt giữa câu chỉ viết thường chữ đầu: 'phòng học A2', không phải 'phòng học a2'."""
    assert lower_first("Phòng học A2") == "phòng học A2"
    assert lower_first("WC nam") == "WC nam"
    assert lower_first("Tầng 1") == "tầng 1"
    assert lower_first("") == ""
    msg = next(f.thong_diep for f in check(load(DESIGNS / "truong-hoc-mau-loi.json")) if f.doi_tuong == ("D-A2-2",))
    assert "của phòng học A2 (A2-2)" in msg
