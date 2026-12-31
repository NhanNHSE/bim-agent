"""Phạm vi kiểm tra theo loại công trình (backend/rules/coverage.py): nhãn "chưa kiểm đủ quy chuẩn" kèm phần đã kiểm
và chưa kiểm. Phần "đã kiểm" phải khớp hai chiều với các luật thật sự chạy cho loại đó: luật nào chạy thì có mục nói
tới nguồn của nó, mục nào cũng có ít nhất một luật đứng sau."""

from __future__ import annotations

import pytest

from backend.design.schema import UNCHECKED_LABEL
from backend.rules import RULES, load_sources, unchecked_note
from backend.rules.coverage import checked_topics, unchecked_topics

KHAC = ("truong_hoc", "chung_cu", "van_phong", "chua", "nha_xuong")
CAP = {"truong_hoc": (None, "tieu_hoc", "thcs", "thpt")}

# luật trường chỉ ra kết quả khi có đúng cấp học (luật tự bỏ qua, không qua Rule.loai)
CHI_CAP = {"tcvn8793_": {"tieu_hoc"}, "tcvn8794_": {"thcs", "thpt"}}


def cases():
    return [(loai, cap) for loai in KHAC for cap in CAP.get(loai, (None,))]


def running_sources(loai: str, cap: str | None) -> set[str]:
    """Khoá nguồn của các luật chạy (và có thể ra kết quả) cho loại, cấp học này."""
    out = set()
    for r in RULES.values():
        if r.loai is not None and loai not in r.loai:
            continue
        need = next((caps for p, caps in CHI_CAP.items() if r.nguon.startswith(p)), None)
        if need is not None and cap not in need:
            continue
        out.add(r.nguon)
    return out


def test_houses_carry_no_label():
    assert unchecked_note("nha_o") is None and unchecked_note("nha_o", "tieu_hoc") is None
    assert UNCHECKED_LABEL == "Chưa kiểm đủ quy chuẩn"


@pytest.mark.parametrize(("loai", "cap"), cases())
def test_checked_part_matches_the_rules_that_run(loai, cap):
    items = checked_topics(loai, cap)
    srcs = running_sources(loai, cap)
    uncovered = {s for s in srcs if not any(s.startswith(p) for m in items for p in m.nguon)}
    assert uncovered == set(), (loai, cap)
    empty = [m.chu for m in items if not any(s.startswith(p) for s in srcs for p in m.nguon)]
    assert empty == [], (loai, cap)
    known = load_sources()
    assert all(any(k.startswith(p) for k in known) for m in items for p in m.nguon)


@pytest.mark.parametrize(("loai", "cap"), cases())
def test_text_has_both_parts_and_asks_for_professionals(loai, cap):
    text = unchecked_note(loai, cap)
    assert text.startswith("Đã kiểm: ") and text.count(" Chưa kiểm: ") == 1
    assert text.endswith("Cần kiến trúc sư và kỹ sư kiểm phần chưa kiểm.")
    chua = unchecked_topics(loai, cap)
    assert chua[0].startswith("QCVN 06:2022 chương 2, 4, 5, 6: bậc chịu lửa")  # phần chung của mọi loại
    assert all(c in text for c in chua)


def test_each_type_names_its_own_documents_and_gaps():
    assert "nhà chung cư theo QCVN 04:2021" in unchecked_note("chung_cu")
    assert "lan can chắn cửa sổ có bậu thấp hơn 1,4 m" in unchecked_note("chung_cu")
    assert "TCVN 4604:2012" in unchecked_note("nha_xuong") and "giả định hạng C" in unchecked_note("nha_xuong")
    assert "bộ luật chưa có tiêu chuẩn cho loại này" in unchecked_note("van_phong")
    # chùa: không có nhóm nguy hiểm cháy nên không kiểm khoảng cách thoát nạn, chiều cao PCCC (qcvn06_g, qcvn06_h)
    da_chua = unchecked_note("chua").split(" Chưa kiểm: ")[0]
    assert "khoảng cách thoát nạn" not in da_chua and "khoảng cách thoát nạn" in unchecked_note("chua")
    assert {"khoang_cach_thoat_nan", "chieu_cao_pccc"} == {
        r.ma for r in RULES.values() if r.nguon in ("qcvn06_g", "qcvn06_h")}
    assert all("chua" not in RULES[m].loai for m in ("khoang_cach_thoat_nan", "chieu_cao_pccc"))


def test_schools_by_level():
    none, tieu, thcs = unchecked_note("truong_hoc"), unchecked_note("truong_hoc",
                                                                    "tieu_hoc"), unchecked_note("truong_hoc", "thcs")
    assert "chưa ghi cấp học (cap_hoc)" in none and "TCVN 8793:2011:" not in none.split(" Chưa kiểm: ")[0]
    assert "trường tiểu học theo TCVN 8793:2011" in tieu and "phòng học lớp 1 ở tầng trên cùng" in tieu
    assert "số tầng trường trung học (TCVN 8794:2011 mục 4.2.4)" in thcs
    assert "TCVN 8794:2011 mục 5: phòng học, hành lang, cầu thang" in thcs
    assert unchecked_note("truong_hoc", "thpt") == thcs
