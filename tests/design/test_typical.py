"""Tầng điển hình (quyết định 30): tầng ghi `giong_tang` nhận lại phòng, cửa, cột, ban công của tầng mẫu."""

from __future__ import annotations

import copy
from collections import Counter

import ifcopenshell
import ifcopenshell.util.element
import pytest

from backend.building.assembly.assembler import Assembly, assemble
from backend.building.ifc_writer import write
from backend.design.consistency import consistency
from backend.design.findings import Finding
from backend.design.loader import load
from backend.design.schema import BanThietKe
from backend.design.typical import expand, merge_copies, origin, storey_of
from backend.paths import ROOT

VILLA = ROOT / "designs" / "biet-thu-mau.json"
TYPICAL = [f"T{i}" for i in range(3, 10)]  # T3…T9 giống T2


def _hcn(x, y, rong, sau):
    return {"x": x, "y": y, "rong": rong, "sau": sau}


def nine_storeys() -> dict:
    """Khối 20 × 10 m, 9 tầng: tầng 1 là sảnh, tầng 2 là tầng mẫu, tầng 3–9 giống tầng 2."""
    return {
        "ten": "khoi-9-tang", "tieu_de": "Khối 9 tầng thử", "loai_cong_trinh": "van_phong",
        "khu_dat": {"rong_m": 30, "dai_m": 24},
        "tang": [{"id": "T1", "ten": "Tầng 1", "cao_m": 3.9}, {"id": "T2", "ten": "Tầng 2", "cao_m": 3.3}]
        + [{"id": t, "ten": f"Tầng {t[1:]}", "cao_m": 3.3, "giong_tang": "T2"} for t in TYPICAL],
        "khoi": [{"id": "K", "hcn": _hcn(5, 5, 20, 10), "tu_tang": "T1", "den_tang": "T9"}],
        "phong": [
            {"id": "P1-sanh", "ten": "Sảnh", "tang": "T1", "loai": "sanh", "hcn": _hcn(5, 5, 20, 10)},
            {"id": "P2-a", "ten": "Phòng A", "tang": "T2", "loai": "lam_viec", "hcn": _hcn(5, 5, 8, 10)},
            {"id": "P2-hl", "ten": "Hành lang", "tang": "T2", "loai": "hanh_lang", "hcn": _hcn(13, 5, 4, 10),
             "mo_thong": ["P2-b"]},
            {"id": "P2-b", "ten": "Phòng B", "tang": "T2", "loai": "lam_viec", "hcn": _hcn(17, 5, 8, 10)},
        ],
        "cua": [
            {"id": "D1", "loai": "cua_di", "mau": "go", "phong": "P1-sanh", "canh": "truoc", "rong_m": 1.6,
             "cao_m": 2.6},
            {"id": "W-a", "loai": "cua_so", "mau": "chu_nhat", "phong": "P2-a", "canh": "truoc", "rong_m": 1.4,
             "cao_m": 1.6},
            {"id": "W-b", "loai": "cua_so", "mau": "chu_nhat", "phong": "P2-b", "canh": "truoc", "rong_m": 1.4,
             "cao_m": 1.6},
            {"id": "D-a", "loai": "cua_di", "mau": "go", "phong": "P2-a", "canh": "phai", "rong_m": 0.9,
             "cao_m": 2.2},
        ],
        "cot": [{"id": "C2", "x": 5.2, "y": 5.2, "tang": "T2"}],
        "ban_cong": [{"id": "BC", "ten": "Ban công", "tang": "T2", "hcn": _hcn(19, 3.8, 4, 1.2)}],
        "mai": [{"id": "MAI", "hcn": _hcn(5, 5, 20, 10), "tren_tang": "T9"}],
    }


def bt_of(raw: dict) -> BanThietKe:
    return BanThietKe.model_validate(raw)


def codes(found: list[Finding], muc: str = "loi") -> set[str]:
    return {f.ma for f in found if f.muc == muc}


# ───────────────────────── nở bản thiết kế ─────────────────────────


def test_expand_copies_rooms_doors_columns_balconies_to_every_typical_storey():
    bt = expand(bt_of(nine_storeys()))
    assert all(t.giong_tang is None for t in bt.tang)
    rooms = Counter(p.tang for p in bt.phong)
    assert rooms == {"T1": 1, **{t: 3 for t in ["T2", *TYPICAL]}}
    by_id = {p.id: p for p in bt.phong}
    assert by_id["P2-hl~T5"].mo_thong == ["P2-b~T5"]  # mở thông trỏ sang bản sao cùng tầng
    assert by_id["P2-a~T9"].hcn == by_id["P2-a"].hcn
    doors = {c.id: c for c in bt.cua}
    assert doors["W-a~T7"].phong == "P2-a~T7" and doors["D-a~T3"].phong == "P2-a~T3"
    assert len(bt.cua) == 1 + 3 * 8
    assert sorted(c.tang for c in bt.cot) == sorted(["T2", *TYPICAL])
    assert {b.id for b in bt.ban_cong} == {"BC", *(f"BC~{t}" for t in TYPICAL)}
    assert expand(bt) is bt  # nở lại bản đã nở không đổi gì


def test_villa_without_typical_storeys_is_untouched():
    bt = load(VILLA)
    assert expand(bt) is bt  # cùng đối tượng → dựng ra IFC giống từng byte như trước khi có tầng điển hình
    assert Assembly(bt).bt is bt


def test_nine_storey_ifc_has_eight_identical_storeys(tmp_path):
    bt = bt_of(nine_storeys())
    assert codes(consistency(bt)) == set()
    model = assemble(bt)
    assert model.errors() == []
    ifc = ifcopenshell.open(str(write(model, tmp_path / "model.ifc")))
    storeys = {s.Name: s for s in ifc.by_type("IfcBuildingStorey")}
    assert len(storeys) == 9

    def per_storey(cls: str) -> Counter:  # IfcSpace gộp vào tầng (aggregate), cửa nằm trong tầng (contained)
        util = ifcopenshell.util.element
        return Counter((util.get_container(e) or util.get_aggregate(e)).Name for e in ifc.by_type(cls))

    spaces, doors, windows = per_storey("IfcSpace"), per_storey("IfcDoor"), per_storey("IfcWindow")
    typical = [n for n in storeys if n != "Tầng 1"]
    assert len(typical) == 8
    assert {spaces[n] for n in typical} == {4}  # 3 phòng + ban công
    assert {doors[n] for n in typical} == {1} and {windows[n] for n in typical} == {2}
    assert spaces["Tầng 1"] == 1 and doors["Tầng 1"] == 1
    tags = {e.Tag for e in ifc.by_type("IfcDoor") + ifc.by_type("IfcWindow")}
    assert {"D-a", "D-a~T3", "W-b~T9"} <= tags  # bản sao lần ngược được về mục gốc
    assert {origin(t) for t in tags} == {"D1", "D-a", "W-a", "W-b"}


def test_compact_design_stays_compact():
    """Bản lưu (và agent đọc) chỉ có tầng mẫu; chỉ bước dựng mới nở."""
    raw = nine_storeys()
    bt = bt_of(raw)
    asm = Assembly(bt)
    assert len(bt.phong) == 4 and len(asm.bt.phong) == 1 + 3 * 8
    assert bt.model_dump(exclude_defaults=True)["tang"][2]["giong_tang"] == "T2"


# ───────────────────────── khai báo sai ─────────────────────────


def _self(r):
    r["tang"][2]["giong_tang"] = "T3"


def _missing(r):
    r["tang"][2]["giong_tang"] = "T99"


def _chain(r):
    r["tang"][3]["giong_tang"] = "T3"  # T4 giống T3, mà T3 lại giống T2


def _own_room(r):
    r["phong"].append({"id": "P5-x", "ten": "Phòng riêng", "tang": "T5", "loai": "kho", "hcn": _hcn(5, 5, 2, 2)})


def _empty_template(r):
    r["phong"] = [p for p in r["phong"] if p["tang"] != "T2"]
    r["cua"] = [c for c in r["cua"] if c["phong"] == "P1-sanh"]
    r["cot"], r["ban_cong"] = [], []


def _other_block(r):
    r["khoi"].append({"id": "K-nho", "hcn": _hcn(25, 5, 3, 3), "tu_tang": "T9", "den_tang": "T9"})


@pytest.mark.parametrize("mutate,code", [
    (_self, "giong_tang_chuoi"),
    (_missing, "tham_chieu"),
    (_chain, "giong_tang_chuoi"),
    (_own_room, "tang_giong_co_muc_rieng"),
    (_empty_template, "tang_mau_trong"),
    (_other_block, "giong_tang_khac_khoi"),
])
def test_bad_template_declarations_are_data_errors(mutate, code):
    raw = copy.deepcopy(nine_storeys())
    mutate(raw)
    assert code in codes(consistency(bt_of(raw)))


# ───────────────────────── gộp phát hiện lặp lại ─────────────────────────


def test_template_problem_is_reported_once_not_eight_times():
    raw = nine_storeys()
    raw["cua"][3]["cao_m"] = 3.4  # cửa D-a cao hơn tầng 3,3 m: sai ở tầng mẫu thì sai ở cả 8 tầng
    found = [f for f in consistency(bt_of(raw)) if f.ma == "cua_qua_cao"]
    assert len(found) == 1 and found[0].doi_tuong == ("D-a",)


def test_problem_only_on_some_copies_is_kept_once_with_the_other_storeys():
    raw = nine_storeys()
    for t in raw["tang"]:
        if t["id"] in ("T5", "T7"):
            t["cao_m"] = 3.0  # hai tầng thấp hơn tầng mẫu: cửa đi cao 2,9 m lọt tầng 3,3 m, không lọt tầng 3 m
    raw["cua"][3]["cao_m"] = 2.9
    found = [f for f in consistency(bt_of(raw)) if f.ma == "cua_qua_cao"]
    assert len(found) == 1
    assert found[0].doi_tuong == ("D-a~T5",) and "(lặp lại ở tầng T7)" in found[0].thong_diep


def test_merge_copies_reads_storey_from_derived_element_ids():
    found = [Finding("canh_bao", "x", "ban công đua xa", ("BC~T5-san",)),
             Finding("canh_bao", "x", "ban công đua xa", ("BC~T6-san",)),
             Finding("canh_bao", "x", "ban công đua xa", ("BC~T6-lan-can",))]
    (f,) = merge_copies(found, ["T5", "T6"])
    assert f.thong_diep == "ban công đua xa (lặp lại ở tầng T6)"
    assert storey_of("P2~T10-san", ["T1", "T10"]) == "T10"


def test_merge_copies_keeps_findings_about_originals_untouched():
    a = Finding("loi", "y", "sai ở tầng mẫu", ("P2-a",))
    b = Finding("loi", "y", "sai ở tầng mẫu", ("P2-a~T3",))
    c = Finding("goi_y", "z", "chung", ())
    assert merge_copies([a, b, c], ["T2", "T3"]) == [a, c]
