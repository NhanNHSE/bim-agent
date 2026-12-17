"""Bộ luật kiểm tra: mỗi luật một trường hợp đạt và một trường hợp vi phạm.

Nhà mẫu NHA: 2 tầng, khối 6 × 12 m, thang chữ U, ban công đua 1 m. Nhà mẫu không vi phạm luật nào;
mỗi test sửa một chỗ để luật cần thử bắt được.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import ifcopenshell
import pytest

from bim_agent.build.assemble import Assembly
from bim_agent.build.ifc_writer import write
from bim_agent.design.check import consistency, load
from bim_agent.design.schema import BanThietKe
from bim_agent.rules import RULES, Context, check, load_sources
from bim_agent.rules.base import run_rules
from bim_agent.rules.quy_chuan import max_density
from bim_agent.structure.frame import Panel

ROOT = Path(__file__).resolve().parents[1]


def H(x, y, w, d):
    return {"x": x, "y": y, "rong": w, "sau": d}


def room(i, ten, tang, loai, x, y, w, d, **kw):
    return {"id": i, "ten": ten, "tang": tang, "loai": loai, "hcn": H(x, y, w, d), **kw}


def door(i, phong, canh, rong=0.9, cao=2.2, **kw):
    return {"id": i, "loai": "cua_di", "mau": "go", "phong": phong, "canh": canh, "rong_m": rong, "cao_m": cao, **kw}


def win(i, phong, canh, rong=1.2, cao=1.6, **kw):
    return {"id": i, "loai": "cua_so", "mau": "chu_nhat", "phong": phong, "canh": canh, "rong_m": rong,
            "cao_m": cao, **kw}


NHA = {
    "khuon": "ban-thiet-ke/1", "ten": "nha-thu", "tieu_de": "Nhà thử",
    "khu_dat": {"rong_m": 12, "dai_m": 20},
    "tang": [{"id": "T1", "ten": "Tầng 1", "cao_m": 3.6}, {"id": "T2", "ten": "Tầng 2", "cao_m": 3.3}],
    "khoi": [{"id": "A", "hcn": H(2, 4, 6, 12), "tu_tang": "T1", "den_tang": "T2"}],
    "phong": [
        room("P1-khach", "Phòng khách", "T1", "khach", 2, 4, 6, 5, mo_thong=["P1-thang"]),
        room("P1-bep", "Bếp", "T1", "bep", 2, 9, 3.4, 4.5),
        room("P1-wc", "WC", "T1", "wc", 2, 13.5, 3.4, 2.5),
        room("P1-thang", "Thang", "T1", "thang", 5.4, 9, 2.6, 7),
        room("P2-ngu", "Phòng ngủ 1", "T2", "ngu", 2, 4, 6, 5),
        room("P2-ngu2", "Phòng ngủ 2", "T2", "ngu", 2, 9, 3.4, 4.5),
        room("P2-wc", "WC", "T2", "wc", 2, 13.5, 3.4, 2.5),
        room("P2-thang", "Thang", "T2", "thang", 5.4, 9, 2.6, 7),
    ],
    "cua": [
        door("D1-chinh", "P1-khach", "truoc", rong=1.2, cao=2.4),
        win("W1-khach", "P1-khach", "truoc", cach_m=1.2),
        door("D1-bep", "P1-bep", "phai"),
        win("W1-bep", "P1-bep", "trai"),
        door("D1-wc", "P1-wc", "phai", rong=0.7),
        door("D2-bc", "P2-ngu", "truoc", cach_m=3.0, rong=1.0),
        win("W2-ngu", "P2-ngu", "truoc", cach_m=1.2),
        door("D2-ngu", "P2-ngu", "sau", cach_m=4.7),
        door("D2-ngu2", "P2-ngu2", "phai"),
        win("W2-ngu2", "P2-ngu2", "trai"),
        door("D2-wc", "P2-wc", "phai", rong=0.7),
    ],
    "ban_cong": [{"id": "BC", "ten": "Ban công", "tang": "T2", "hcn": H(3, 3, 4, 1)}],
    "mai": [{"id": "MAI", "hcn": H(2, 4, 6, 12), "tren_tang": "T2", "vuon_m": 0.6}],
    "bac": [{"id": "BAC", "hcn": H(4.2, 3, 1.6, 1), "huong_xuong": "truoc"}],
}


def nha() -> dict:
    return copy.deepcopy(NHA)


def bt(d: dict) -> BanThietKe:
    return BanThietKe.model_validate(d)


def hits(d: dict | BanThietKe, ma: str, muc: str | None = None, **kw):
    b = d if isinstance(d, BanThietKe) else bt(d)
    return [f for f in check(b, **kw) if f.ma == ma and (muc is None or f.muc == muc)]


def set_room(d: dict, rid: str, **hcn) -> None:
    r = next(p for p in d["phong"] if p["id"] == rid)
    r["hcn"] = {**r["hcn"], **hcn}


def drop(d: dict, coll: str, *ids: str) -> None:
    d[coll] = [x for x in d[coll] if x["id"] not in ids]


def block(khoi: dict, tang=(("T1", 3.6), ("T2", 3.3)), rong=30, dai=30) -> dict:
    """Bản thiết kế đơn giản: mỗi khối một phòng 'khác' ở tầng đầu của nó, không cửa."""
    return {
        "khuon": "ban-thiet-ke/1", "ten": "khoi", "tieu_de": "Khối", "khu_dat": {"rong_m": rong, "dai_m": dai},
        "tang": [{"id": i, "ten": i, "cao_m": h} for i, h in tang],
        "khoi": [{"id": k, "hcn": H(x, y, w, d), "tu_tang": a, "den_tang": b}
                 for k, (x, y, w, d, a, b) in khoi.items()],
        "phong": [room(f"P-{k}", k, a, "khac", x, y, w, d) for k, (x, y, w, d, a, _) in khoi.items()],
    }


# ───────────────────────── chung ─────────────────────────


def test_house_is_consistent_and_clean():
    b = bt(nha())
    assert [f for f in consistency(b) if f.muc == "loi"] == []
    found = check(b)
    assert found == [], "\n".join(map(str, found))


def test_every_rule_has_a_known_source_and_group():
    sources = load_sources()
    assert len(RULES) >= 18
    for r in RULES.values():
        assert r.nguon in sources, r.ma
        assert r.nhom in ("cong_nang", "quy_chuan", "ket_cau", "mo_hinh")
    for s in sources.values():
        assert s.trich and isinstance(s.xac_nhan, bool)
    # luật lấy số từ văn bản chưa đối chiếu bản gốc phải nói rõ
    assert sources["qcvn01_2021_2.8"].xac_nhan is False
    assert sources["so_bo_ket_cau"].xac_nhan is False


def test_findings_carry_group_and_source_and_errors_come_first():
    d = nha()
    set_room(d, "P2-ngu2", sau=2.4)
    set_room(d, "P2-wc", y=11.4, sau=4.6)
    found = check(bt(d))
    assert found and all(f.nhom and f.nguon for f in found)
    order = [{"loi": 0, "canh_bao": 1, "goi_y": 2}[f.muc] for f in found]
    assert order == sorted(order)


def test_villa_has_no_errors_or_warnings():
    found = check(load(ROOT / "designs" / "biet-thu-mau.json"))
    assert [f for f in found if f.muc != "goi_y"] == [], "\n".join(map(str, found))


# ───────────────────────── công năng ─────────────────────────


def test_room_area():
    d = nha()
    set_room(d, "P2-ngu2", sau=2.4)  # lọt lòng 3,125 × 2,29 ≈ 7,2 m² < 9
    set_room(d, "P2-wc", y=11.4, sau=4.6)
    assert [f.doi_tuong for f in hits(d, "dien_tich_phong", "loi")] == [("P2-ngu2",)]
    d = nha()
    set_room(d, "P2-ngu2", sau=3.2)  # ≈ 9,7 m²: đủ giường đơn, chưa đủ giường đôi
    set_room(d, "P2-wc", y=12.2, sau=3.8)
    assert [f.muc for f in hits(d, "dien_tich_phong")] == ["goi_y"]


def test_room_area_against_what_the_user_asked_for():
    """Phòng ghi dt_yeu_cau_m2 (số người dùng nêu) được so với diện tích lọt lòng, lệch quá 15 % thì báo."""
    d = nha()  # P2-ngu: hcn 6 × 5, lọt lòng ≈ 26,3 m²; P1-bep lọt lòng ≈ 13,7 m²
    assert hits(d, "dien_tich_yeu_cau") == []  # không ghi yêu cầu thì không so
    room_of = {p["id"]: p for p in d["phong"]}
    room_of["P2-ngu"]["dt_yeu_cau_m2"] = 28  # thiếu 6 %: trong mức cho phép
    room_of["P1-bep"]["dt_yeu_cau_m2"] = 12  # thừa 14 %: trong mức cho phép
    assert hits(d, "dien_tich_yeu_cau") == []
    room_of["P2-ngu"]["dt_yeu_cau_m2"] = 35  # thiếu 25 %
    room_of["P1-bep"]["dt_yeu_cau_m2"] = 10  # thừa 37 %
    found = {f.doi_tuong[0]: f for f in hits(d, "dien_tich_yeu_cau")}
    assert set(found) == {"P2-ngu", "P1-bep"}
    short, extra = found["P2-ngu"], found["P1-bep"]
    assert short.muc == "canh_bao" and short.nhom == "cong_nang" and short.nguon == "yeu_cau_nguoi_dung"
    assert short.thong_diep == ("Phòng ngủ 1 (P2-ngu) rộng 26,3 m² lọt lòng, người dùng yêu cầu 35,0 m² "
                              "(thiếu 25 %)")
    assert extra.muc == "goi_y" and extra.thong_diep == (
        "Bếp (P1-bep) rộng 13,7 m² lọt lòng, người dùng yêu cầu 10,0 m² (thừa 37 %); có thể nhường chỗ cho phòng "
        "đang thiếu")
    # phòng thông với phòng khác vẫn so riêng phần của nó (người dùng nêu từng phòng)
    room_of["P1-khach"]["dt_yeu_cau_m2"] = 26
    assert [f.doi_tuong for f in hits(d, "dien_tich_yeu_cau") if f.doi_tuong == ("P1-khach",)] == []
    with pytest.raises(ValueError):
        room_of["P1-khach"]["dt_yeu_cau_m2"] = 0
        bt(d)


def test_kitchen_and_dining_together():
    d = nha()
    set_room(d, "P1-bep", sau=3.4)  # 3,125 × 3,29 ≈ 10,3 m² < 12
    set_room(d, "P1-wc", y=12.4, sau=3.6)
    assert hits(d, "dien_tich_phong", "loi")
    d["phong"][2]["loai"] = "an"  # thêm phòng ăn cùng tầng: bếp + ăn đủ 12 m²
    assert hits(d, "dien_tich_phong", "loi") == []


def test_clear_height():
    d = nha()
    d["tang"][1]["cao_m"] = 2.7  # thông thủy 2,58 m < 2,6 cho phòng ngủ; WC cần 2,3 nên vẫn đạt
    found = hits(d, "cao_thong_thuy")
    assert {f.doi_tuong[0] for f in found} == {"P2-ngu", "P2-ngu2"}


def test_unreachable_room():
    d = nha()
    drop(d, "cua", "D2-ngu2")
    found = hits(d, "loi_di", "loi")
    assert [f.doi_tuong for f in found] == [("P2-ngu2",)]


def test_door_into_thin_air():
    d = nha()
    d["cua"].append(door("D2-hong", "P2-ngu2", "trai", cach_m=3.6))
    assert [f.doi_tuong for f in hits(d, "loi_di", "loi")] == [("D2-hong",)]


def test_house_without_entrance():
    d = nha()
    drop(d, "cua", "D1-chinh")
    found = hits(d, "loi_di", "loi")
    assert len(found) == 1 and "không có cửa đi nào ra ngoài" in found[0].thong_diep


def test_balcony_without_door():
    d = nha()
    drop(d, "cua", "D2-bc")
    assert [f.muc for f in hits(d, "loi_di")] == ["canh_bao"]


def test_daylight():
    d = nha()
    drop(d, "cua", "W2-ngu2")
    assert [f.doi_tuong for f in hits(d, "anh_sang_tu_nhien")] == [("P2-ngu2",)]


def test_column_standing_in_open_room():
    d = nha()
    d["khoi"].append({"id": "B", "hcn": H(8, 4, 4, 6), "tu_tang": "T1", "den_tang": "T1"})
    d["phong"].append(room("P1-phong", "Phòng đọc", "T1", "khac", 8, 4, 4, 6, mo_thong=["P1-khach"]))
    found = hits(d, "cot_trong_phong")
    assert found and all("T1" in f.thong_diep for f in found)
    assert any("phòng khách" in f.thong_diep or "phòng đọc" in f.thong_diep for f in found)


# ───────────────────────── quy chuẩn ─────────────────────────


def test_short_stair_room_gives_shallow_treads():
    d = nha()
    for s in ("1", "2"):
        set_room(d, f"P{s}-thang", sau=3.5)
        d["phong"].append(room(f"P{s}-kho", "Kho", f"T{s}", "kho", 5.4, 12.5, 2.6, 3.5))
        d["cua"].append(door(f"D{s}-kho", f"P{s}-kho", "truoc", rong=0.8))
    found = hits(d, "bac_thang", "loi")
    text = " ".join(f.thong_diep for f in found)
    assert "mặt bậc" in text and "2 × cao bậc" in text


def _ctx(d: dict | None = None) -> Context:
    return Context(bt(d or nha()))


def _run(ctx: Context, ma: str):
    return [f for f in run_rules(ctx) if f.ma == ma]


def test_stair_numbers():
    ctx = _ctx()
    stair = ctx.model.by_class("IfcStair")
    stair = next(e for e in stair if "cao_bac_m" in e.props)
    assert _run(ctx, "bac_thang") == [] and _run(ctx, "ve_thang") == []
    stair.props["cao_bac_m"] = 0.2
    assert [f.muc for f in _run(ctx, "bac_thang")] == ["goi_y"]
    stair.props["cao_bac_m"] = 0.23
    assert "loi" in [f.muc for f in _run(ctx, "bac_thang")]
    stair.props["rong_ve_m"] = 0.65
    stair.props["sau_chieu_nghi_m"] = 0.6
    msgs = [f.thong_diep for f in _run(ctx, "ve_thang")]
    assert len(msgs) == 2 and "vế thang" in msgs[0] and "chiếu nghỉ" in msgs[1]
    # sát mức giới hạn thì in thêm số lẻ, không ra câu "rộng 250 mm, nhỏ hơn mức tối thiểu 250 mm"
    stair.props["cao_bac_m"], stair.props["rong_bac_m"] = 0.17, 0.2496
    (tread,) = [f.thong_diep for f in _run(ctx, "bac_thang") if "mặt bậc" in f.thong_diep]
    assert "mặt bậc rộng 249,6 mm, nhỏ hơn mức tối thiểu 250 mm" in tread


def test_railing():
    ctx = _ctx()
    rail = ctx.model.by_class("IfcRailing")[0]
    assert float(rail.props["khe_ho_m"]) <= 0.10 and _run(ctx, "lan_can") == []
    rail.props["cao_m"] = 0.85
    rail.props["khe_ho_m"] = 0.12
    assert len(_run(ctx, "lan_can")) == 2


def test_density_table():
    assert max_density(80) == 100 and max_density(90) == 100
    assert max_density(150) == pytest.approx(80)
    assert max_density(300) == 60 and max_density(2000) == 40
    d = block({"A": (0.5, 0.5, 9, 11.5, "T1", "T1")}, tang=(("T1", 3.6),), rong=10, dai=12)
    # lô 120 m² → tối đa 86 %; khối 103,5 m² = 86,25 %
    assert [f.muc for f in hits(d, "mat_do_xay_dung")] == ["canh_bao"]
    d = block({"A": (0.5, 0.5, 9, 11, "T1", "T1")}, tang=(("T1", 3.6),), rong=10, dai=12)
    assert hits(d, "mat_do_xay_dung") == []


def test_roof_overhang_beyond_site():
    d = nha()
    d["khu_dat"]["dai_m"] = 16.5  # khối tới 16 m, mái vươn 0,6 m ra tới 16,6 m
    found = hits(d, "vuot_ranh_dat")
    assert [f.doi_tuong for f in found] == [("MAI",)] and "sau 0,10 m" in found[0].thong_diep


def test_scope():
    seven = tuple((f"T{i}", 3.3) for i in range(1, 8))
    d = block({"A": (2, 2, 5, 8, "T1", "T7")}, tang=seven)
    assert [f.muc for f in hits(d, "pham_vi_ap_dung")] == ["canh_bao"]
    d = block({"A": (0, 0, 20, 30, "T1", "T3")}, tang=(("T1", 3.6), ("T2", 3.6), ("T3", 3.6)))
    assert "khối tích" in hits(d, "pham_vi_ap_dung")[0].thong_diep
    assert hits(nha(), "pham_vi_ap_dung") == []


# ───────────────────────── kết cấu ─────────────────────────


def test_beam_span():
    assert [f.muc for f in hits(block({"A": (2, 2, 8, 12, "T1", "T2")}), "nhip_dam")][:1] == ["canh_bao"]
    assert "loi" in [f.muc for f in hits(block({"A": (2, 2, 9, 12, "T1", "T2")}), "nhip_dam")]


def test_slab_panel():
    ctx = _ctx()
    assert _run(ctx, "o_san") == []
    ctx.frame.panels.append(Panel("O-thu", "T1", (0.0, 0.0, 5.5, 7.0)))
    ctx.frame.panels.append(Panel("O-thu2", "T1", (0.0, 0.0, 6.5, 7.0)))
    assert [f.muc for f in _run(ctx, "o_san")] == ["loi", "canh_bao"]


def test_column_without_support():
    d = block({"A": (2, 2, 5, 8, "T1", "T2"), "B": (7, 2, 3, 4, "T2", "T2")})
    found = hits(d, "cot_khong_do")
    assert found and all(f.muc == "loi" for f in found)
    assert hits(block({"A": (2, 2, 5, 8, "T1", "T2")}), "cot_khong_do") == []


def test_balcony_cantilever():
    d = nha()
    d["ban_cong"][0]["hcn"] = H(3, 2.6, 4, 1.4)
    assert [f.muc for f in hits(d, "ban_cong_dua")] == ["canh_bao"]
    d["ban_cong"][0]["hcn"] = H(3, 2.2, 4, 1.8)
    assert [f.muc for f in hits(d, "ban_cong_dua")] == ["loi"]
    d["cot"] = [{"id": "C1", "x": 3.3, "y": 2.5, "tang": "T1"}, {"id": "C2", "x": 6.7, "y": 2.5, "tang": "T1"}]
    assert hits(d, "ban_cong_dua") == []


def test_window_cutting_through_beam():
    d = nha()
    w = next(c for c in d["cua"] if c["id"] == "W1-khach")
    w["cao_m"] = 2.4  # bệ 0,9 + 2,4 = 3,3 > đáy dầm 3,1
    found = hits(d, "cua_cat_dam")
    assert len(found) == 1 and found[0].doi_tuong[0] == "W1-khach"


def test_low_beam_headroom():
    d = block({"A": (2, 2, 7.6, 10, "T1", "T1")}, tang=(("T1", 2.6),))
    assert hits(d, "dam_thap") and hits(block({"A": (2, 2, 6, 10, "T1", "T1")}, tang=(("T1", 2.6),)), "dam_thap") == []


# ───────────────────────── mô hình 3D ─────────────────────────


def test_roof_intrusion_into_taller_block():
    base = {"A": (5, 2, 5, 8, "T1", "T2"), "B": (2, 4, 3, 5, "T1", "T1")}
    d = block(base)
    d["mai"] = [{"id": "MAI-B", "hcn": H(2, 4, 3, 5), "tren_tang": "T1", "vuon_m": 0.8}]
    assert hits(d, "mai_xuyen_khoi") == []  # cạnh tựa vào khối cao được cắt đúng mặt tường
    d["mai"][0]["hcn"] = H(2, 4, 4, 5)  # mái phủ lấn 1 m vào khối A
    found = hits(d, "mai_xuyen_khoi")
    assert [f.doi_tuong for f in found] == [("MAI-B", "A")]


def test_ifc_checks_pass_on_written_model(tmp_path):
    b = bt(nha())
    asm = Assembly(b).run()
    path = tmp_path / "nha.ifc"
    write(asm.model, path)
    found = check(b, asm=asm, ifc_path=path)
    assert found == [], "\n".join(map(str, found))
    assert hits(b, "ifc_hop_le") == []  # không có IFC thì không chạy


def test_ifc_checks_catch_bad_files(tmp_path):
    b = bt(nha())
    asm = Assembly(b).run()
    path = tmp_path / "nha.ifc"
    write(asm.model, path)
    f = ifcopenshell.open(str(path))
    storey = f.by_type("IfcBuildingStorey")[0]
    wall = f.createIfcWall(ifcopenshell.guid.new(), None, "Tường thiếu hình", None, None, None, None, "W-X")
    f.createIfcRelContainedInSpatialStructure(ifcopenshell.guid.new(), None, None, None, [wall], storey)
    f.createIfcWall("ngan-qua", None, "Tường sai mã")
    f.write(str(path))
    found = check(b, asm=asm, ifc_path=path, groups=["mo_hinh"])
    assert any(x.ma == "thieu_hinh" and "W-X" in x.doi_tuong for x in found)
    assert any(x.ma == "ifc_hop_le" for x in found)


def test_sources_file_is_valid_json():
    raw = json.loads((ROOT / "bim_agent" / "rules" / "nguon.json").read_text(encoding="utf-8"))
    assert all({"van_ban", "dieu", "trich", "url", "xac_nhan"} <= set(v) for v in raw.values())


def test_deliberately_wrong_villa_is_caught():
    """designs/biet-thu-mau-loi.json sai 8 chỗ (ghi trong gia_dinh); mỗi chỗ phải có lỗi/cảnh báo tương ứng."""
    found = check(load(ROOT / "designs" / "biet-thu-mau-loi.json"))
    got = {(f.ma, f.doi_tuong[0]) for f in found if f.muc != "goi_y"}
    assert got == {
        ("dien_tich_phong", "P2-wc"),
        ("loi_di", "P3-giat"),
        ("anh_sang_tu_nhien", "P1-bep"),
        ("loi_di", "D2-ngu2-hong"),
        ("cua_cat_dam", "W1-thang"),
        ("ban_cong_dua", "BC-ngu2"),
        ("mai_xuyen_khoi", "MAI-trai"),
        ("vuot_ranh_dat", "M-C-04"), ("vuot_ranh_dat", "M-C-10"), ("vuot_ranh_dat", "M-C-14"),
        ("vuot_ranh_dat", "M-C-18"),
    }


# ───────────────────────── loại công trình ─────────────────────────


def test_house_only_rules_do_not_run_for_other_building_types():
    """Luật viết cho nhà ở riêng lẻ không chạy với trường học…; luật chung (lối đi, ranh đất, diện tích người dùng nêu,
    mô hình 3D) vẫn chạy (quyết định 32)."""
    from bim_agent.rules import chua_kiem, skipped_rules, skipped_text

    d = nha()
    set_room(d, "P2-ngu2", sau=2.4)  # phòng ngủ nhỏ hơn mức nhà ở
    set_room(d, "P2-wc", y=11.4, sau=4.6)
    next(p for p in d["phong"] if p["id"] == "P2-ngu")["dt_yeu_cau_m2"] = 35
    assert hits(d, "dien_tich_phong", "loi")
    house = {r.ma for r in RULES.values() if r.loai == {"nha_o"}}
    assert {"dien_tich_phong", "cao_thong_thuy", "nhip_dam", "ban_cong_dua", "pham_vi_ap_dung",
            "mat_do_xay_dung"} <= house
    assert {"dien_tich_yeu_cau", "loi_di", "vuot_ranh_dat", "mai_xuyen_khoi", "ifc_hop_le"}.isdisjoint(house)

    d["loai_cong_trinh"] = "truong_hoc"
    b = bt(d)
    found = check(b)
    assert not any(f.ma in house for f in found), "\n".join(map(str, found))
    assert [f.doi_tuong for f in found if f.ma == "dien_tich_yeu_cau"] == [("P2-ngu",)]
    # luật kết cấu công trình làm thay nhịp dầm, ô sàn, cột không đỡ, dầm thấp (Rule.thay) nên không tính là chưa kiểm
    assert {r.ma for r in skipped_rules(b)} == house - {"nhip_dam", "o_san", "cot_khong_do", "dam_thap"}
    assert skipped_text(b).startswith("Không áp dụng cho trường học (chưa kiểm): ")
    assert "diện tích sử dụng tối thiểu của phòng" in skipped_text(b)
    assert chua_kiem("truong_hoc").startswith("Bộ luật hiện mới có điều khoản cho nhà ở riêng lẻ; với trường học")

    house_bt = bt(nha())
    assert skipped_rules(house_bt) == [] and skipped_text(house_bt) is None and chua_kiem("nha_o") is None
