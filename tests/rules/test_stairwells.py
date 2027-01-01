"""Luật buồng thang (quyết định 93): chỗ đứng trước bậc đầu, cửa vào buồng thang, khoảng trống trên đầu.

Nhà thử: khối 8 m rộng (x 1–9), hành lang H ở trước (y 1–3), sau nó là phòng thang P rộng 2,7 m (x 1–3,7) và phòng K.
Phòng thang sâu `sau` m, lọt lòng 2,425 × (sau − 0,275) m, nên vế rộng (2,425 − 0,1) / 2 = 1,1625 m, chiếu nghỉ 1,17 m.
Tầng cao 3,3 m: 20 bậc cao 165, mỗi vế 10 × 280 = 2,8 m. Mọi số kỳ vọng tính tay từ đó.
"""

from __future__ import annotations

import copy
import json

import pytest

from backend.building.assembly.assembler import Assembly
from backend.design.loader import load
from backend.design.schema import BanThietKe
from backend.paths import DESIGNS
from backend.rules import check
from backend.rules.base import RULES, Context, applies
from backend.rules.egress_exits import required_flight

HOUSE = ("chieu_toi_thang", "loi_vao_thang", "tren_dau_thang")
OTHERS = ("chieu_toi_thoat_nan", "loi_vao_thang", "canh_cua_thang", "tren_dau_thoat_nan")


def _hcn(x, y, rong, sau):
    return {"x": x, "y": y, "rong": rong, "sau": sau}


def _door(oid, phong, canh, cach, rong=0.9, **more):
    return {"id": oid, "loai": "cua_di", "mau": "go", "phong": phong, "canh": canh, "cach_m": cach, "rong_m": rong,
            "cao_m": 2.1, **more}


def design(sau: float = 6.0, cao=(3.3, 3.3), mo: bool = False, cua=(), loai: str = "nha_o") -> dict:
    """`mo`: phòng thang thông với hành lang (không tường ở chân thang)."""
    ids = [f"T{i + 1}" for i in range(len(cao))]
    phong = []
    for s in ids:
        phong += [{"id": f"H{s}", "ten": "Hành lang", "tang": s, "loai": "hanh_lang", "hcn": _hcn(1, 1, 8, 2),
                   **({"mo_thong": [f"P{s}"]} if mo else {})},
                  {"id": f"P{s}", "ten": "Cầu thang", "tang": s, "loai": "thang", "hcn": _hcn(1, 3, 2.7, sau),
                   **({"mo_thong": [f"H{s}"]} if mo else {})},
                  {"id": f"K{s}", "ten": "Phòng lớn", "tang": s, "loai": "lam_viec", "hcn": _hcn(3.7, 3, 5.3, sau)}]
    khoi = [{"id": "KH", "hcn": _hcn(1, 1, 8, 2), "tu_tang": "T1", "den_tang": ids[-1]},
            {"id": "KS", "hcn": _hcn(1, 3, 8, sau), "tu_tang": "T1", "den_tang": ids[-1]}]
    return {
        "ten": "nha-thang", "tieu_de": "Nhà thử buồng thang", "loai_cong_trinh": loai,
        "khu_dat": {"rong_m": 10, "dai_m": 12},
        "tang": [{"id": s, "ten": f"Tầng {i + 1}", "cao_m": cao[i]} for i, s in enumerate(ids)],
        "khoi": khoi, "phong": phong, "cua": list(cua),
        "mai": [{"id": "MAI", "kieu": "bang", "hcn": _hcn(1, 1, 8, 2 + sau), "tren_tang": ids[-1]}],
    }


def found(raw: dict, *codes: str) -> list:
    """Phát hiện của các luật buồng thang, dạng (mức, mã, đối tượng đầu, lời báo)."""
    ctx = Context(BanThietKe.model_validate(copy.deepcopy(raw)))
    return [(muc, ma, ids[0], msg) for ma in codes or dict.fromkeys(HOUSE + OTHERS)
            if applies(RULES[ma], ctx.bt) for muc, msg, ids in RULES[ma].check(ctx)]


def test_houses_and_public_buildings_run_their_own_version():
    house, office = (BanThietKe.model_validate(design(loai=x)) for x in ("nha_o", "van_phong"))
    codes = dict.fromkeys(HOUSE + OTHERS)
    assert [m for m in codes if applies(RULES[m], house)] == list(HOUSE)
    assert {m for m in codes if applies(RULES[m], office)} == set(OTHERS)


# ───────────────────────── chiếu tới ─────────────────────────


def test_a_deep_enough_landing_is_fine():
    # 5,725 − 2,8 − 1,17 = 1,755 → chiếu tới 1,75 m, rộng hơn vế 1,1625 m
    assert found(design(sau=6.0, cua=[_door("D1", "HT1", "sau", 1.35), _door("D2", "HT2", "sau", 1.35)])) == []


def test_a_short_landing_behind_a_wall_is_an_error():
    # sâu 5 m: 4,725 − 2,8 − 1,17 = 0,755 → 0,75 m. Dài thêm 0,45 thì còn 1,20; hẹp bớt 0,45: vế 0,9375 → 0,94, chiếu
    # nghỉ 0,94, chiếu tới 4,725 − 2,8 − 0,94 = 0,985 → 0,98
    doors = [_door("D1", "HT1", "sau", 1.35), _door("D2", "HT2", "sau", 1.35)]
    ((muc, ma, oid, msg),) = found(design(sau=5.0, cua=doors))
    assert (muc, ma, oid) == ("loi", "chieu_toi_thang", "CT-PT1")
    assert "sâu 0,75 m ở tầng 1 và tầng 2, hẹp hơn vế thang 1,16 m" in msg
    assert "kéo dài phòng thang thêm 0,45 m" in msg and "thu hẹp bề ngang bớt 0,45 m (vế còn 0,94 m)" in msg
    assert "mo_thong" in msg  # nhà ở: mở thông với hành lang phía trước cũng được
    ((muc, ma, _, msg),) = found(design(sau=5.0, cua=doors, loai="van_phong"), "chieu_toi_thoat_nan")
    assert muc == "loi" and "mục 3.4.3" in msg and "mo_thong" not in msg


def test_floor_in_front_counts_when_there_is_no_wall():
    # chiếu tới 0,75 m nhưng chân thang thông với hành lang sâu gần 2 m
    assert found(design(sau=5.0, mo=True)) == []


def test_each_end_of_the_stair_is_checked():
    # tầng 1 cao 4,2 m: 24 bậc, vế 3,36 m → chiếu tới 5,725 − 3,36 − 1,17 = 1,195 → 1,19 m, đủ; tầng 2 cao 3,9 m: 24 bậc
    # (3,9 / 0,175 = 22,3 → 23 → 12 mỗi vế), cũng 1,19 m; tầng 3 cao 4,3 m: 26 bậc, vế 3,64 → 0,915 → 0,91 m, thiếu
    out = found(design(cao=(4.2, 3.9, 4.3, 3.0)), "chieu_toi_thang")
    assert [(o[2], "sâu 0,91 m ở tầng 3 và tầng 4" in o[3]) for o in out] == [("CT-PT3", True)]


# ───────────────────────── cửa ─────────────────────────


def test_a_door_into_the_flight_has_no_floor_behind_it():
    # cửa phòng K, cạnh trái (y 3 + cach). Tầng 1, chiếu tới 1,75 m, chiếu nghỉ từ s = 4,55: gầm vế 2 cao từ 2 m tới
    # s = 4,55 − (2 + 0,139 − 1,65) / 0,589 = 3,72 m. Cửa ở s 0,9–1,8 đứng được, ở s 4,0–4,9 thì đụng gầm thang.
    ok = _door("D-OK", "KT1", "trai", 1.4)
    low = _door("D-GAM", "KT1", "trai", 4.5)
    # tầng 2: cùng chỗ là lỗ sàn của thang đi lên từ tầng 1, bắt đầu từ s = 1,75
    hole = _door("D-LO", "KT2", "trai", 2.6)
    fine = _door("D-OK2", "KT2", "trai", 1.0)
    front = [_door("D1", "HT1", "sau", 1.35), _door("D2", "HT2", "sau", 1.35)]
    out = found(design(cua=[ok, low, hole, fine, *front]))
    assert [(o[0], o[1], o[2]) for o in out] == [("loi", "loi_vao_thang", "D-GAM"), ("loi", "loi_vao_thang", "D-LO")]
    assert "gầm thang" in out[0][3] and "không có sàn" in out[1][3]


def test_a_door_beside_the_steps_going_up_is_caught():
    # tường trái nhà (x = 1), cạnh vế 1: bậc đầu ở s = 1,75, tức y = 4,805. Cửa phòng K ở bên kia, dưới vế 2 (còn cao)
    # thì được; đổi bên hai vế thì tới lượt cửa này vướng nên giữ cách xếp thường
    other = _door("D-K", "KT1", "trai", 2.6)
    ((muc, ma, oid, msg),) = found(design(mo=True, cua=[_door("D-SAN", "PT1", "trai", 2.6), other]))
    assert (muc, ma, oid) == ("loi", "loi_vao_thang", "D-SAN") and "bậc thang" in msg


def test_a_leaf_that_sweeps_over_the_steps_should_open_the_other_way():
    # chiếu tới 0,75 m, hai cánh mỗi cánh dài 0,8 m chắn cả hai vế; hành lang bắt đầu từ x = 1 nên cửa đổi chiều vẫn ở
    # cach 1,35
    raw = design(sau=5.0, cua=[_door("D1", "PT1", "truoc", 1.35, 1.6), _door("D2", "HT2", "sau", 1.35)])
    ((muc, ma, oid, msg),) = found(raw, "loi_vao_thang")
    assert (muc, ma, oid) == ("loi", "loi_vao_thang", "D1")
    assert "dài 0,8 m" in msg and "0,75 m" in msg
    assert "phong = HT1, canh = sau, cach_m = 1,35" in msg
    raw["cua"][0] = _door("D1", "HT1", "sau", 1.35, 1.6)
    assert found(raw, "loi_vao_thang") == []


def test_a_roller_shutter_has_no_leaf():
    raw = design(sau=5.0, cua=[_door("D1", "PT1", "truoc", 1.35, mau="cuon"), _door("D2", "HT2", "sau", 1.35)])
    assert found(raw, "loi_vao_thang") == []


def test_an_open_leaf_must_leave_the_landing_wide_enough():
    # chiếu tới 5,525 − 2,8 − 1,17 = 1,555 → 1,55 m. Hai cánh 1 m chắn trước cả hai vế: mở 90° còn 0,55 m, dưới 0,7 m
    # của nhà thấp, ít người
    def office(rong):
        doors = [_door("D1", "PT1", "truoc", 1.35, rong), _door("D2", "HT2", "sau", 1.35)]
        return design(sau=5.8, cua=doors, loai="van_phong")

    assert required_flight(Context(BanThietKe.model_validate(office(2.0)))) == 0.7
    ((muc, ma, oid, msg),) = found(office(2.0), "loi_vao_thang", "canh_cua_thang")
    assert (muc, ma, oid) == ("canh_bao", "canh_cua_thang", "D1")
    assert "còn 0,55 m" in msg and "0,7 m" in msg and "mục 3.4.3" in msg
    assert found(office(1.6), "canh_cua_thang") == []  # cánh 0,8 m: còn 0,75 m


def test_the_flights_trade_places_when_a_door_is_in_the_way():
    # tầng 1 chỉ có vế đi lên: cửa một cánh 1,1 m ở x 1,45–2,55, bản lề trái, chắn trước vế bên trái, nên vế đi lên dời
    # sang phải; cửa ở gần góc phải thì để nguyên
    def lanes(cach):
        raw = design(cua=[_door("D1", "PT1", "truoc", cach, 1.1), _door("D2", "HT2", "sau", 1.35)], loai="van_phong")
        assert found(raw, "loi_vao_thang", "canh_cua_thang") == []
        return Assembly(BanThietKe.model_validate(raw)).run().stairs["PT1"].lay.swap

    assert (lanes(1.0), lanes(2.05)) == (True, False)


def test_a_stairwell_entered_at_opposite_ends_cannot_be_climbed():
    # thêm hành lang S phía sau: tầng 1, tầng 3 vào thang từ đó nên chân thang ở phía sau; tầng 2 vào từ phía trước
    raw = design(sau=6.0, cao=(3.3, 3.3, 3.3), mo=True)
    raw["khoi"].append({"id": "KX", "hcn": _hcn(1, 9, 8, 2), "tu_tang": "T1", "den_tang": "T3"})
    for p in [p for p in raw["phong"] if p["loai"] == "thang"]:
        raw["phong"].append({"id": f"S{p['tang']}", "ten": "Hành lang sau", "tang": p["tang"], "loai": "hanh_lang",
                             "hcn": _hcn(1, 9, 8, 2)})
        if p["tang"] != "T2":
            p["mo_thong"] = [f"S{p['tang']}"]
    for p in raw["phong"]:
        if p["id"] in ("HT1", "HT3"):
            p["mo_thong"] = []
    ((muc, _, oid, msg),) = [o for o in found(raw) if o[1] == "loi_vao_thang"]
    assert (muc, oid) == ("loi", "PT2")
    assert "chỉ thông ra ở cạnh trước" in msg and "chân thang nằm sát tường cạnh sau" in msg


# ───────────────────────── khoảng trống trên đầu ─────────────────────────


def test_a_beam_across_the_well_is_reported_with_the_clearance():
    # khối chỉ có ô thang và phòng khách, sâu 6 m: thêm hàng cột giữa ở y = 4, dầm ngang không dời được ra mép ô
    raw = design(cao=(3.6, 3.3))
    raw["phong"] = [{"id": f"{r}{s}", "ten": ten, "tang": s, "loai": loai, "hcn": h} for s in ("T1", "T2")
                    for r, ten, loai, h in (("P", "Cầu thang", "thang", _hcn(1, 1, 2.7, 6)),
                                            ("K", "Khách", "khach", _hcn(3.7, 1, 2.6, 6)))]
    raw["khoi"] = [{"id": "K", "hcn": _hcn(1, 1, 5.3, 6), "tu_tang": "T1", "den_tang": "T2"}]
    raw["mai"][0]["hcn"] = _hcn(1, 1, 5.3, 6)
    asm = Assembly(BanThietKe.model_validate(copy.deepcopy(raw))).run()
    (beam,) = [b for b in asm.frame.beams if b.level == "T1" and b.a[1] == b.b[1] == 4.0]
    # đáy dầm: 3,6 − sàn 0,12 − 0,33 = 3,15. Vế 2 lùi từ s = 4,39 (y 5,61), mỗi bậc 0,28 × 0,1636 m; bậc thứ 7 (y
    # 3,65–3,93) cao 1,8 + 7 × 0,1636 = 2,945 và còn nằm dưới mép dầm (y 3,89–4,11) → còn 0,205 m
    ((muc, ma, oid, msg),) = found(raw, "tren_dau_thang")
    assert (muc, ma, oid) == ("loi", "tren_dau_thang", "CT-PT1")
    assert "chỉ còn 0,20 m" in msg and beam.id in msg and "2,00 m" in msg
    raw["loai_cong_trinh"] = "van_phong"
    assert [o[:3] for o in found(raw, "tren_dau_thoat_nan")] == [("loi", "tren_dau_thoat_nan", "CT-PT1")]


def _factory(rong: float) -> Assembly:
    """Nhà xưởng mẫu với phòng thang rộng `rong`: lọt lòng rong − 0,255, vế = (lọt lòng − 0,1) / 2."""
    raw = json.loads((DESIGNS / "nha-xuong-mau.json").read_text(encoding="utf-8"))
    for p in raw["phong"]:
        if p["loai"] == "thang":
            p["hcn"]["rong"] = rong
    return Assembly(BanThietKe.model_validate(raw)).run()


def _headroom(asm: Assembly) -> list:
    return list(RULES["tren_dau_thoat_nan"].check(Context(asm.bt, asm)))


def test_a_column_in_the_flight_only_counts_when_it_narrows_the_way_too_much():
    # cột thép chữ H rộng 0,25 m đứng sát tường, ngay trên vế 1; khe giữa hai cánh cột không phải chỗ đi được.
    # Phòng thang rộng 2,7 m: vế 1,1725 m, cạnh cột còn 0,92 m, đủ 0,9 m. Rộng 2,6 m: vế 1,1225 m, còn 0,87 m
    assert _headroom(_factory(2.7)) == []
    ((muc, msg, ids),) = _headroom(_factory(2.6))
    assert (muc, ids) == ("loi", ("CT-P-TH1", "C-13-T1"))
    assert "cột C-13-T1 nhô vào ô thang, " in msg and "nhỏ hơn 0,9 m" in msg


def test_a_beam_along_the_wall_only_counts_when_it_narrows_the_way_too_much():
    # bỏ cột thì còn dầm biên nhô 0,2 m vào ô thang, cách mặt bậc chưa tới 2 m: rộng 2,6 m còn 0,92 m, 2,4 m còn 0,82 m
    for rong, oid in ((2.6, None), (2.4, "D-T1-41")):
        asm = _factory(rong)
        asm.model.elements[:] = [e for e in asm.model.elements if e.ifc_class != "IfcColumn"]
        hits = _headroom(asm)
        assert [ids[1] for _, _, ids in hits] == ([oid] if oid else [])
    assert "nhô vào ô thang (cách mặt bậc" in hits[0][1] and "chỉ còn rộng 0,82 m, nhỏ hơn 0,9 m" in hits[0][1]


def test_stacked_flights_leave_headroom():
    assert found(design(cao=(3.3, 3.0, 3.0, 3.0)), "tren_dau_thang") == []


# ───────────────────────── căn mẫu ─────────────────────────


@pytest.mark.parametrize("ten", ["biet-thu", "chung-cu", "truong-hoc", "van-phong", "nha-xuong", "chua"])
def test_approved_samples_have_usable_stairwells(ten):
    codes = set(HOUSE + OTHERS)
    assert [str(f) for f in check(load(DESIGNS / f"{ten}-mau.json")) if f.ma in codes] == []
