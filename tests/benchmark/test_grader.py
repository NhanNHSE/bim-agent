"""Máy chấm bộ ca kiểm thử: đo file IFC (số tầng, chiều cao, hình bao mặt bằng, cấu kiện, phòng, vật liệu)
rồi so với `mong_doi` của từng ca trong eval/cases.toml (thiết kế 3.7).
"""

from __future__ import annotations

import unicodedata

import pytest

from backend.benchmark.grader import Measurements, grade, load_cases, measure_ifc, select_cases
from backend.building.assembly.assembler import Assembly
from backend.building.ifc_writer import write as write_ifc
from backend.design.schema import BanThietKe
from tests.helpers.designs import HOUSE


@pytest.fixture(scope="module")
def house_ifc(tmp_path_factory):
    path = tmp_path_factory.mktemp("ifc") / "nha.ifc"
    return write_ifc(Assembly(BanThietKe.model_validate(HOUSE)).run().model, path)


def test_measure_house_ifc(house_ifc):
    d = measure_ifc(house_ifc, lop=["IfcWall", "IfcRoof", "IfcStair", "IfcBridge"])
    assert d.schema == "IFC4" and d.so_tang == 1
    # khối 8 × 6 m, mái vươn mặc định 0,8 m mỗi phía; móng đơn (lòi ra ngoài tường) không tính vào hình bao
    assert d.rong_m == pytest.approx(7.6, abs=0.02) and d.dai_m == pytest.approx(9.6, abs=0.02)
    # tầng cao 3,3 m, đỉnh mái chóp dốc 30° trên nhịp 6 m cao thêm khoảng 1,7–2,2 m
    assert 4.8 < d.cao_m < 5.6
    assert d.dem == {"IfcWall": 5, "IfcRoof": 1, "IfcStair": 0, "IfcBridge": 0}  # lớp không có trong IFC4: 0
    assert sorted(d.phong) == ["Phòng khách", "Phòng ngủ"]
    assert any("Kính" in m for m in d.vat_lieu)


def nha(**kw) -> Measurements:
    base = {"schema": "IFC4", "so_tang": 2, "cao_m": 8.4, "rong_m": 6.2, "dai_m": 12.0,
            "dem": {"IfcWall": 12, "IfcRoof": 1, "IfcDoor": 4},
            "phong": ["Phòng khách", "Phòng ngủ 1", "Phòng ngủ 2", "WC chung", "Bếp"],
            "vat_lieu": ["Ngói đất nung màu nâu đỏ", "Kính trong", "Sơn nước ngoại thất màu trắng"]}
    return Measurements(**{**base, **kw})


CA = {"id": "02-thu", "schema": "IFC4", "mong_doi": {
    "ket_qua": "dung_mo_hinh", "so_tang": [1, 2], "cao_m": [6.0, 9.0], "rong_m": [6.0, 8.0], "dai_m": [10.0, 14.0],
    "cau_kien": {"IfcWall": 8, "IfcRoof": 1}, "phong": {"ngủ": 2, "wc": 1}, "vat_lieu": ["ngói", "kính"]}}
DAT = {"ly_do": "dat", "phien_ban": 3}


def by_name(r):
    return {t.ten: t for t in r.tieu_chi}


def test_all_criteria_pass():
    r = grade(CA, DAT, nha())
    assert r.dat and r.so_dat == r.so_tieu_chi == 12
    t = by_name(r)
    assert list(t) == ["kết quả", "chuẩn IFC", "số tầng", "chiều cao", "cạnh ngắn", "cạnh dài", "IfcWall", "IfcRoof",
                       "phòng 'ngủ'", "phòng 'wc'", "vật liệu 'ngói'", "vật liệu 'kính'"]
    assert t["chiều cao"].mong_doi == "6–9 m" and t["chiều cao"].thuc_te == "8,4 m"
    assert t["IfcWall"].mong_doi == "≥ 8" and t["IfcWall"].thuc_te == "12"


def test_failures_are_named_with_actual_values():
    r = grade(CA, DAT, nha(so_tang=3, dem={"IfcWall": 5, "IfcRoof": 1}, phong=["Phòng ngủ", "Bếp"],
                           vat_lieu=["Kính trong"]))
    assert not r.dat
    failed = {t.ten: t.thuc_te for t in r.tieu_chi if t.dat is False}
    assert failed == {"số tầng": "3", "IfcWall": "5", "phòng 'ngủ'": "1", "phòng 'wc'": "0",
                      "vật liệu 'ngói'": "không có"}
    assert r.so_dat == r.so_tieu_chi - 5


def test_keyword_match_ignores_case_and_unicode_form():
    nfd = unicodedata.normalize("NFD", "PHÒNG NGỦ")
    r = grade(CA, DAT, nha(phong=[nfd + " 1", nfd + " 2", "wc"], vat_lieu=["NGÓI", "kính"]))
    assert r.dat


def test_room_counts_by_head_noun():
    # tiếng Việt đặt danh từ chính lên đầu: "WC phòng ngủ 1" là một WC, "Ban công phòng ngủ" là ban công
    rooms = ["Phòng ngủ 1", "WC phòng ngủ 1", "Ban công phòng ngủ 1", "Bếp ăn", "Sân thượng"]
    t = by_name(grade(CA, DAT, nha(phong=rooms)))
    assert t["phòng 'ngủ'"].thuc_te == "1" and t["phòng 'wc'"].thuc_te == "1"
    # từ đồng nghĩa: "Phòng vệ sinh master" là một WC (lần chạy thật ca 02 bị đếm 0 WC vì tên này)
    t = by_name(grade(CA, DAT, nha(phong=["Phòng vệ sinh master", "Toilet chung", "Phòng ngủ 1"])))
    assert t["phòng 'wc'"].thuc_te == "2"


HAM = {**CA, "mong_doi": {"ket_qua": "dung_mo_hinh", "phong": {"hầm": 2}}}


def test_rooms_on_a_basement_storey_count_as_basement():
    """Ca 07 (2026-12-11): agent dựng tầng hầm với "Khu để xe…" nhưng máy chấm chỉ tìm chữ "hầm" đầu tên phòng."""
    rooms = ["Khu để xe phía trước", "Hầm để xe", "Kho hầm", "Phòng khách"]
    t = by_name(grade(HAM, DAT, nha(phong=rooms, duoi_dat=[True, True, False, False])))
    # khu để xe (dưới đất) + hầm để xe (tên, cũng dưới đất: không đếm hai lần); kho hầm trên mặt đất là kho
    assert t["phòng 'hầm'"].thuc_te == "2" and t["phòng 'hầm'"].dat
    # số đo cũ không có thông tin tầng: chỉ đếm theo tên
    assert by_name(grade(HAM, DAT, nha(phong=rooms)))["phòng 'hầm'"].thuc_te == "1"


def test_agent_stopped_early_still_grades_the_model():
    r = grade(CA, {"ly_do": "het_vong"}, nha())
    t = by_name(r)
    assert not r.dat and t["kết quả"].dat is False and "hết vòng" in t["kết quả"].thuc_te
    assert all(x.dat for x in r.tieu_chi if x.ten != "kết quả")


def test_no_model_fails_every_criterion():
    r = grade(CA, {"ly_do": "be_tac"}, None)
    assert not r.dat and r.so_dat == 0
    assert by_name(r)["số tầng"].thuc_te == "không có mô hình"


def test_schema_and_unmeasurable_criteria():
    road = {"id": "10-duong", "schema": "IFC4X3_ADD2", "mong_doi": {
        "ket_qua": "dung_mo_hinh", "chieu_dai_tuyen_m": [499.0, 501.0], "cau_kien": {"IfcRoad": 1}}}
    r = grade(road, DAT, nha())
    t = by_name(r)
    assert t["chuẩn IFC"].dat is False and t["chuẩn IFC"].thuc_te == "IFC4"
    assert t["chiều dài tuyến"].dat is None and "chưa đo" in t["chiều dài tuyến"].thuc_te
    assert t["IfcRoad"].thuc_te == "0"  # lớp không có trong file: đếm 0
    assert not r.dat  # tiêu chí chưa đo được thì chưa tính là đạt


@pytest.mark.parametrize("ket_thuc, dat", [
    ({"ly_do": "hoi_lai", "mau_thuan": [{"van_de": "a"}, {"van_de": "b"}, {"van_de": "c"}]}, True),
    ({"ly_do": "hoi_lai", "mau_thuan": [{"van_de": "a"}, {"van_de": "b"}]}, False),
    ({"ly_do": "dat", "phien_ban": 1}, False),  # dựng bừa thay vì hỏi lại
])
def test_ask_back_case(ket_thuc, dat):
    trap = {"id": "12-bay", "schema": "IFC4", "mong_doi": {"ket_qua": "hoi_lai", "xung_dot_toi_thieu": 3}}
    r = grade(trap, ket_thuc, None)
    assert r.dat is dat and r.so_tieu_chi == 2


def test_real_cases_file_loads_and_selects():
    cases = load_cases()
    assert len(cases) == 12 and all(c["mo_ta"].strip() for c in cases)
    assert [c["id"] for c in select_cases(cases, "02,12")] == ["02-nha-cap-4-mai-thai", "12-mo-ta-mau-thuan"]
    assert [c["id"] for c in select_cases(cases, "03-biet-thu-tan-co-dien")] == ["03-biet-thu-tan-co-dien"]
    assert len(select_cases(cases, None)) == 12
    with pytest.raises(ValueError, match="99"):
        select_cases(cases, "02,99")


def test_footprint_leaves_out_the_car_ramp(tmp_path):
    """Dốc xe chạy ngoài sân không phải thân nhà: ca 05 đo cạnh ngắn 36 m vì dốc 20 m (thân nhà sâu 17 m)."""
    from tests.helpers.tower import tower

    ifc = write_ifc(Assembly(BanThietKe.model_validate(tower())).run().model, tmp_path / "cc.ifc")
    d = measure_ifc(ifc)
    # thân nhà x 5–29 (24 m), y từ bậc tam cấp 6,5 tới 20 (13,5 m); dốc xe y 20–40 không tính
    assert d.dai_m == pytest.approx(24.0, abs=0.3) and d.rong_m == pytest.approx(13.5, abs=0.3)


def test_measure_marks_rooms_below_ground(tmp_path):
    from tests.helpers.tower import tower

    data = tower()
    for p in data["phong"]:
        if p["ten"] == "Hầm để xe":
            p["ten"] = "Khu để xe phía trước"
    ifc = write_ifc(Assembly(BanThietKe.model_validate(data)).run().model, tmp_path / "cc.ifc")
    d = measure_ifc(ifc)
    assert len(d.duoi_dat) == len(d.phong)
    below = sorted(n for n, b in zip(d.phong, d.duoi_dat, strict=True) if b)
    assert below == sorted(["Khu để xe phía trước", "Sảnh hầm", "Cầu thang", "Thang máy", "Hành lang thang máy"])
    t = by_name(grade(HAM, DAT, d))
    assert t["phòng 'hầm'"].thuc_te == "5"
