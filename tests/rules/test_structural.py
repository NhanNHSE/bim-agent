"""Luật kết cấu sơ bộ cho công trình không phải nhà ở: nhịp dầm và ô sàn theo loại khung, cột không
có cột đỡ (dầm chuyển), dầm thấp trên đường thoát nạn (QCVN 06 3.3.6); cửa cắt dầm và cửa trùng cột cho mọi
loại.

Chỉ xét dầm và sàn thật sự được dựng (lòng xưởng thông tầng có dầm khung trừu tượng nhưng không dựng). Phát hiện gom
theo cả công trình (một dòng mỗi mức), không phải mỗi dầm một dòng. Ngưỡng là kinh nghiệm chọn sơ bộ
(`so_bo_ket_cau_cong_trinh`, chưa xác nhận): dầm BTCT 9/12 m, dầm thép đỡ sàn 12/18 m, dầm gỗ 6/8 m; ô sàn cạnh ngắn
6/9 m.

Số nhịp lấy từ khung hiện có (tâm cột lùi vào nửa bề dày tường): khối 30 × 12 m không khai lưới chỉ có cột ở cạnh, dầm
ngang khối nhịp 11,78 m (BTCT) hay 11,67 m (gỗ); nhịp 7,5 m ở cạnh khối còn 7,39 m.
"""

from __future__ import annotations

import pytest

from backend.rules import RULES, check, load_sources, unchecked_note
from backend.rules.base import run_rules
from tests.helpers.designs import bt_of, ctx_of, door, office
from tests.helpers.house_block import block

CT_RULES = ("nhip_dam_cong_trinh", "o_san_cong_trinh", "cot_khong_do_cong_trinh", "dam_thap_thoat_nan")


def ct(khoi: dict, loai: str = "van_phong", goi: str | None = None, tang=(("T1", 3.6), ("T2", 3.6))) -> dict:
    """Bản thiết kế khối đơn giản (test_rules.block) cho loại công trình `loai`; phần tử thứ 7 của mỗi khối (nếu có)
    là các trường thêm của khối, vd lưới cột."""
    d = block({k: v[:6] for k, v in khoi.items()}, tang=tang, rong=50, dai=40)
    d["loai_cong_trinh"] = loai
    if goi:
        d["phong_cach"] = {"goi": goi}
    for k in d["khoi"]:
        if len(khoi[k["id"]]) > 6:
            k.update(khoi[k["id"]][6])
    return d


def hits(d, ma: str, muc: str | None = None):
    ctx = ctx_of(d)
    return [f for f in run_rules(ctx) if f.ma == ma and (muc is None or f.muc == muc)]


AUTO_12 = {"K": (5, 5, 30, 12, "T1", "T2")}


# ───────────────────────── đăng ký, nguồn ─────────────────────────


def test_rules_are_registered_for_every_other_building_type_with_unconfirmed_source():
    sources = load_sources()
    for ma in ("nhip_dam_cong_trinh", "o_san_cong_trinh", "cot_khong_do_cong_trinh"):
        r = RULES[ma]
        assert r.nhom == "ket_cau" and r.nguon == "so_bo_ket_cau_cong_trinh"
        assert r.loai == frozenset({"truong_hoc", "chung_cu", "van_phong", "chua", "nha_xuong"})
    assert sources["so_bo_ket_cau_cong_trinh"].xac_nhan is False
    r = RULES["dam_thap_thoat_nan"]
    assert r.nguon == "qcvn06_3.3.6" and "nha_o" not in r.loai and len(r.loai) == 5
    assert RULES["cua_cat_dam"].loai is None  # cửa cắt dầm là va chạm hình học, đúng cho mọi loại
    # luật nhà ở giữ nguyên
    for ma in ("nhip_dam", "o_san", "cot_khong_do", "dam_thap", "ban_cong_dua"):
        assert RULES[ma].loai == frozenset({"nha_o"})


def test_scope_text_names_the_preliminary_structure_checks_and_what_is_left():
    """Nhãn "chưa kiểm đủ quy chuẩn" của công trình (rules/coverage.py) nói đã kiểm kết cấu sơ bộ; ban công đua,
    tính toán kết cấu vẫn là phần chưa kiểm."""
    text = unchecked_note("van_phong")
    da, chua = text.split(" Chưa kiểm: ")
    assert "kết cấu sơ bộ: nhịp dầm, ô sàn, cột không có cột đỡ, cửa cắt qua dầm hay đè lên cột" in da
    assert "tính toán kết cấu và móng (mới kiểm sơ bộ kích thước), độ đua ban công" in chua


def test_house_keeps_its_own_rules_and_other_types_do_not_run_them():
    d = ct(AUTO_12, loai="nha_o")
    assert [f.muc for f in hits(d, "nhip_dam")][:1] == ["loi"]  # 11,78 m > 8 m của nhà ở
    assert all(hits(d, m) == [] for m in CT_RULES)
    assert hits(ct(AUTO_12), "nhip_dam") == []


# ───────────────────────── nhịp dầm ─────────────────────────


def test_concrete_beams_over_9_m_warn_once_for_the_whole_building():
    (f,) = hits(ct(AUTO_12), "nhip_dam_cong_trinh")
    assert f.muc == "canh_bao" and len(f.doi_tuong) == 16  # 8 dầm ngang khối mỗi cao độ, hai cao độ
    assert all(i.startswith("D-T") for i in f.doi_tuong)
    assert f.thong_diep.startswith("16 dầm BTCT nhịp trên 9 m (lớn nhất 11,78 m")
    assert "T1, T2" in f.thong_diep and "nhip_x_m" in f.thong_diep


def test_concrete_beams_over_12_m_are_errors():
    found = hits(ct({"K": (5, 5, 30, 13, "T1", "T2")}), "nhip_dam_cong_trinh")
    assert [f.muc for f in found] == ["loi"]
    assert found[0].thong_diep.startswith("16 dầm BTCT nhịp trên 12 m (lớn nhất 12,78 m")
    assert "cong_nghiep" in found[0].thong_diep  # gợi ý đổi sang khung thép


def test_column_grid_with_short_spans_is_clean():
    d = ct({"K": (5, 5, 30, 12, "T1", "T2", {"nhip_x_m": [7.5] * 4, "nhip_y_m": [7, 5]})})
    assert hits(d, "nhip_dam_cong_trinh") == []


def test_steel_floor_beams_thresholds_12_and_18_m():
    d = ct({"K": (5, 5, 30, 12, "T1", "T2", {"nhip_x_m": [15, 15], "nhip_y_m": [6, 6]})}, goi="cong_nghiep")
    (f,) = hits(d, "nhip_dam_cong_trinh")
    assert f.muc == "canh_bao" and f.thong_diep.startswith("12 dầm thép nhịp trên 12 m (lớn nhất 14,9 m")
    d = ct({"K": (5, 5, 30, 12, "T1", "T2", {"nhip_x_m": [10, 20], "nhip_y_m": [6, 6]})}, goi="cong_nghiep")
    (f,) = hits(d, "nhip_dam_cong_trinh")
    assert f.muc == "loi" and f.thong_diep.startswith("6 dầm thép nhịp trên 18 m (lớn nhất 19,9 m")


def test_timber_beams_thresholds_6_and_8_m():
    d = ct({"K": (5, 5, 30, 12, "T1", "T2", {"nhip_x_m": [7.5] * 4, "nhip_y_m": [6, 6]})}, loai="chua",
           goi="truyen_thong_bac_bo")
    (f,) = hits(d, "nhip_dam_cong_trinh")
    assert f.muc == "canh_bao" and f.thong_diep.startswith("24 dầm gỗ nhịp trên 6 m (lớn nhất 7,5 m")
    (f,) = hits(ct(AUTO_12, loai="chua", goi="truyen_thong_bac_bo"), "nhip_dam_cong_trinh")
    assert f.muc == "loi" and f.thong_diep.startswith("16 dầm gỗ nhịp trên 8 m (lớn nhất 11,67 m")


def test_factory_sample_builds_no_stray_steel_beams():
    """Xưởng mẫu: không dựng dầm thép đỉnh tầng 2 dưới mái tôn (kể cả chỗ hai mái giáp nhau, đầu dầm nằm ngoài từng
    mái), và không dựng dầm lưới của lòng xưởng dưới sàn lửng văn phòng (trước đây dầm 17,9 m)."""
    ctx = ctx_of("nha-xuong-mau")
    steel = [e for e in ctx.model.by_class("IfcBeam") if e.name.startswith("Dầm thép")]
    assert steel and all(e.storey == "T1" for e in steel)
    assert max(float(e.props["nhip_m"]) for e in steel) <= 12
    assert [f for f in run_rules(ctx) if f.nhom == "ket_cau"] == []


# ───────────────────────── ô sàn ─────────────────────────


def test_slab_panels_over_6_m_warn_once_naming_the_slabs():
    d = ct({"K": (5, 5, 30, 12, "T1", "T2", {"nhip_x_m": [7.5] * 4, "nhip_y_m": [7, 5]})})
    (f,) = hits(d, "o_san_cong_trinh")
    assert f.muc == "canh_bao" and f.doi_tuong == ("SAN-T2-1", "SAN-MAI-1")
    assert f.thong_diep.startswith("8 ô sàn cạnh ngắn trên 6 m (lớn nhất 7 × 7,5 m")
    assert "120 mm" in f.thong_diep and "175 mm" in f.thong_diep  # sàn mô hình; sơ bộ cạnh ngắn / 40
    assert "dầm phụ" in f.thong_diep


def test_slab_panels_over_9_m_are_errors_and_6_m_is_fine():
    (f,) = hits(ct({"K": (5, 5, 30, 12, "T1", "T2", {"luoi_cot_m": 12})}), "o_san_cong_trinh")
    assert f.muc == "loi" and f.thong_diep.startswith("6 ô sàn cạnh ngắn trên 9 m (lớn nhất 10 × 12 m")
    d = ct({"K": (5, 5, 30, 12, "T1", "T2", {"nhip_x_m": [7.5] * 4, "nhip_y_m": [6, 6]})})
    assert hits(d, "o_san_cong_trinh") == []


def test_panels_without_a_slab_are_not_checked():
    """Ô khung ở cao độ mái tôn không có sàn: không xét. Bản thử: nhà thép 30 × 12 m lưới 15 × 6 m (ô 6 × 15 m, ổn),
    mái tôn trên tầng 2 → chỉ còn sàn tầng 2; thu lưới thành 10 × 12 m thì ô 10 × 12 m chỉ báo ở sàn SAN-T2-1."""
    d = ct({"K": (5, 5, 30, 12, "T1", "T2", {"nhip_x_m": [10, 10, 10], "nhip_y_m": [12]})}, goi="cong_nghiep")
    d["mai"] = [{"id": "M", "kieu": "ton", "hcn": {"x": 5, "y": 5, "rong": 30, "sau": 12}, "tren_tang": "T2",
                 "doc_deg": 5.71, "vuon_m": 0.5}]
    (f,) = hits(d, "o_san_cong_trinh")
    assert f.muc == "loi" and f.doi_tuong == ("SAN-T2-1",)


# ───────────────────────── cột không có cột đỡ ─────────────────────────


def _setback(top: str = "T3") -> dict:
    """Khối K chỉ tầng 1, lưới 10 × 6 m (đường x 5, 15, 25, 35; y 5, 11, 17); khối B 4 × 6 m từ tầng 2 tới `top` (tầng
    trên cùng) đặt trên K, lưới riêng x 15, 17, 19 × y 8, 10, 14. Cạnh x = 15 của B nằm trên dầm lưới của K; ba cạnh kia
    được khung thêm dầm đỡ ở sàn tầng 1; điểm lưới giữa (17; 10) không nằm trên dầm nào."""
    tang = (("T1", 3.6), ("T2", 3.6), ("T3", 3.6))[: int(top[1:])]
    return ct({"K": (5, 5, 30, 12, "T1", "T1", {"nhip_x_m": [10, 10, 10], "nhip_y_m": [6, 6]}),
               "B": (15, 8, 4, 6, "T2", top, {"nhip_x_m": [2, 2], "nhip_y_m": [2, 4]})}, tang=tang)


def _col(ctx, x: float, y: float) -> str:
    return next(c.id for c in ctx.frame.columns if c.src == (x, y))


def test_columns_standing_on_beams_warn_transfer_beams_and_off_beam_columns_are_errors():
    ctx = ctx_of(_setback())
    edge = {_col(ctx, x, y) for x, y in ((15, 8), (15, 10), (15, 14), (17, 8), (19, 8), (19, 10), (17, 14), (19, 14))}
    found = [f for f in run_rules(ctx) if f.ma == "cot_khong_do_cong_trinh"]
    assert sorted(f.muc for f in found) == ["canh_bao", "loi"]
    warn = next(f for f in found if f.muc == "canh_bao")
    err = next(f for f in found if f.muc == "loi")
    assert edge <= set(warn.doi_tuong)
    support = {b.id for b in ctx.frame.beams if b.kind == "do"}
    assert support and support & set(warn.doi_tuong)  # cột mép khối đứng trên dầm đỡ khung tự thêm
    assert warn.thong_diep.startswith("tầng T2: cột ") and "dầm chuyển" in warn.thong_diep
    assert err.doi_tuong == (_col(ctx, 17, 10),)
    assert "không đứng trên dầm nào" in err.thong_diep and "nhip_x_m" in err.thong_diep


def test_top_storey_columns_on_beams_are_only_a_hint():
    """Tum thang, phòng kỹ thuật trên mái: cột đặt lên dầm sàn mái là cách làm thường gặp, tải nhỏ → gợi ý; cột không
    đứng trên dầm nào vẫn là lỗi."""
    ctx = ctx_of(_setback(top="T2"))
    found = {f.muc: f for f in run_rules(ctx) if f.ma == "cot_khong_do_cong_trinh"}
    assert set(found) == {"goi_y", "loi"}
    assert found["goi_y"].thong_diep.startswith("tầng T2 (tầng trên cùng): cột ")
    assert "kiểm" in found["goi_y"].thong_diep


# ───────────────────────── dầm thấp ─────────────────────────


def test_low_beams_on_escape_routes_are_errors_measured_from_the_built_member():
    d = ct(AUTO_12, tang=(("T1", 2.6), ("T2", 3.6)))
    (f,) = hits(d, "dam_thap_thoat_nan")
    assert f.muc == "loi" and len(f.doi_tuong) == 8  # 8 dầm ngang khối cao 1,0 m ở cao độ T1
    assert "1,60 m" in f.thong_diep and "3.3.6" in f.thong_diep
    assert hits(ct(AUTO_12), "dam_thap_thoat_nan") == []
    # khung thép: đáy dầm lấy từ tiết diện chữ I thật (cao 0,6 m), không phải chiều cao dầm BTCT tương đương (1,7 m)
    d = ct({"K": (5, 5, 30, 12, "T1", "T2", {"nhip_x_m": [10, 20], "nhip_y_m": [6, 6]})}, goi="cong_nghiep")
    assert hits(d, "dam_thap_thoat_nan") == []


# ───────────────────────── cửa cắt dầm ─────────────────────────


def test_window_cutting_through_a_beam_is_caught_for_offices():
    d = office()
    d["cua"].append({"id": "W-cao", "loai": "cua_so", "mau": "chu_nhat", "phong": "B-2", "canh": "truoc",
                     "cach_m": 5, "rong_m": 1.5, "cao_m": 2.4})  # bệ 0,9 + 2,4 = 3,3 > đáy dầm biên
    found = [f for f in check(bt_of(d)) if f.ma == "cua_cat_dam"]
    assert [f.doi_tuong[0] for f in found] == ["W-cao"] and found[0].muc == "loi"


def test_openings_without_a_host_wall_are_skipped():
    """Cửa trên vách kính treo không có tường chủ (`tuong`): trước đây làm luật lỗi KeyError."""
    d = office()
    d["cua"].append(door("D-thu", "B-2", "trai", 2))
    ctx = ctx_of(d)
    ctx.elements["D-thu"].props.pop("tuong")
    assert [f for f in run_rules(ctx) if f.ma == "cua_cat_dam"] == []


# ───────────────────────── cửa trùng cột ─────────────────────────


def _window(cach: float) -> dict:
    """Cửa sổ rộng 1,2 m trên tường trước phòng B-2 (x 15–25) của office(); cột C-04 ở x 17,747–17,967."""
    return {"id": "W-cot", "loai": "cua_so", "mau": "chu_nhat", "phong": "B-2", "canh": "truoc", "cach_m": cach,
            "rong_m": 1.2, "cao_m": 1.4}


def _clash(d, oid: str | None = None) -> list:
    return [f for f in check(bt_of(d)) if f.ma == "cua_trung_cot" and (oid is None or f.doi_tuong[0] == oid)]


def _sample(name: str, **changes) -> dict:
    """Căn mẫu designs/<name>.json, sửa vài cửa: changes = {id cửa: {trường: giá trị, None là xoá trường}}."""
    import json

    from tests.helpers.designs import ROOT

    d = json.loads((ROOT / "designs" / f"{name}.json").read_text(encoding="utf-8"))
    for c in d["cua"]:
        for k, v in changes.get(c["id"].replace("-", "_"), {}).items():
            if v is None:
                c.pop(k, None)
            else:
                c[k] = v
    return d


def test_opening_over_a_column_is_an_error_for_every_building_type():
    """Thông báo chỉ cách sửa: cach_m gần nhất ở hai phía để cửa ra hẳn khỏi cột (làm tròn ra ngoài theo 5 cm)."""
    for loai in ("van_phong", "nha_o"):
        d = office(loai=loai)
        d["cua"].append(_window(2.857))  # tâm cửa đúng tâm cột C-04
        found = _clash(d, "W-cot")
        assert [(f.muc, f.doi_tuong) for f in found] == [("loi", ("W-cot", "C-04-T2"))], loai
        assert found[0].thong_diep == ("cửa W-cot đè lên cột C-04-T2 0,22 m theo chiều dài tường; dời cửa tới "
                                       "cach_m = 2,1 hoặc cach_m = 3,6")  # đè hết bề rộng cột
    r = RULES["cua_trung_cot"]
    assert r.loai is None and r.nhom == "ket_cau" and r.nguon == "nguyen_tac"


def test_opening_beside_or_touching_a_column_is_fine():
    for cach in (4.5, 3.567, 2.1, 3.6):  # cách xa; mép cửa chạm đúng mặt cột; hai vị trí thông báo gợi ý
        d = office()
        d["cua"].append(_window(cach))
        assert _clash(d, "W-cot") == [], cach


def test_suggestions_avoid_every_column_and_neighbouring_opening():
    """Chùa mẫu trước khi sửa: cửa bức bàn BB1 rộng 2,44 m giữa hai chân tảng chỉ cách nhau 2,29 m. Dời sang trái hay
    phải đều đè cột, ô kế bên đã có cửa BB2 nên không được gợi ý dời sang đó: thông báo bảo thu hẹp cửa. Làm theo thì
    hết lỗi."""
    found = _clash(_sample("chua-mau", BB1={"cach_m": 1.5, "rong_m": 2.44}), "BB1")
    assert [f.doi_tuong for f in found] == [("BB1", "C-09-T1")]
    assert found[0].thong_diep.endswith("chỗ trống quanh cửa chỉ còn 2,29 m: thu hẹp cửa xuống 2,25 m, đặt tâm ở "
                                        "cach_m = 1,58, hoặc đặt cửa sang cạnh khác")
    assert _clash(_sample("chua-mau", BB1={"cach_m": 1.58, "rong_m": 2.25}), "BB1") == []


def test_concrete_column_hidden_in_a_house_wall_still_counts():
    """Biệt thự mẫu trước khi sửa: cửa sổ vòm W1-ngu-2 đặt giữa cạnh phòng ngủ trùng cột BTCT C-07 (220 × 220) trong
    tường. Ảnh phối cảnh giấu cột khuất trong tường nên không thấy, nhưng trong mô hình cột xuyên qua cửa."""
    found = _clash(_sample("biet-thu-mau", W1_ngu_2={"cach_m": None}), "W1-ngu-2")
    assert [(f.doi_tuong, f.thong_diep.split("; ")[1]) for f in found] == [
        (("W1-ngu-2", "C-07-T1"), "dời cửa tới cach_m = 1,25 hoặc cach_m = 2,75")]


def test_column_standing_just_behind_a_door_in_a_steel_hall_counts():
    """Xưởng mẫu trước khi sửa: cột thép đứng sát mặt trong tường (không nằm trong tường) giữa cửa cuốn CC3 vẫn chắn
    lối; cửa CC9 lấn cột; cửa kính DVP lấn mép cánh cột 2,5 cm; cửa sổ W24 phòng họp tầng 2 trùng cột. Căn mẫu hiện tại
    đã dời cả bốn."""
    d = _sample("nha-xuong-mau", CC3={"cach_m": 18.0}, CC9={"cach_m": 70.0}, W24={"cach_m": None}, DVP={"cach_m": 9.0})
    assert sorted(f.doi_tuong[0] for f in _clash(d)) == ["CC3", "CC9", "DVP", "W24"]


def test_upper_storey_window_in_a_full_height_hall_wall_is_checked():
    """Tường xưởng cao suốt hai tầng thuộc tầng 1; cửa sổ tầng lửng W22 khoét vào lớp tôn ốp (ghi lớp đó làm tường chủ)
    và lấy cao độ theo tầng 2 của nó. Trước khi sửa, W22 nằm ngay trước cột thép C-02."""
    ctx = ctx_of(_sample("nha-xuong-mau", W22={"cach_m": 8.5}))
    assert ctx.wall_refs["T1-OT01"] is ctx.wall_refs["T1-TN01"]
    found = [f for f in run_rules(ctx) if f.ma == "cua_trung_cot"]
    assert [f.doi_tuong for f in found] == [("W22", "C-02-T1")]
    assert "0,25 m" in found[0].thong_diep


def test_openings_without_a_host_wall_are_not_checked_for_columns():
    d = office()
    d["cua"].append(_window(2.857))
    ctx = ctx_of(d)
    ctx.elements["W-cot"].props.pop("tuong")
    assert [f for f in run_rules(ctx) if f.ma == "cua_trung_cot" and f.doi_tuong[0] == "W-cot"] == []


@pytest.mark.parametrize("name", ["biet-thu-mau", "chua-mau", "chung-cu-mau", "nha-xuong-mau", "truong-hoc-mau",
                                  "van-phong-mau"])
def test_no_sample_has_an_opening_over_a_column(name):
    assert [str(f) for f in _clash(_sample(name))] == []


# ───────────────────────── căn mẫu ─────────────────────────


@pytest.mark.parametrize("name", ["chua-mau"])
def test_clean_samples_stay_clean(name):
    ctx = ctx_of(name)
    assert [str(f) for f in run_rules(ctx) if f.nhom == "ket_cau"] == []


# ───────────────────────── nhà có tầng hầm ─────────────────────────


def basement_house(ramp_y: float) -> dict:
    """Khối 10 × 12 m có hầm, cột ở mép phải tại y = 5; 9; 13; 17. Dốc rộng 3,5 m xuống từ bên phải."""
    d = block({"H": (5, 5, 10, 12, "H1", "H1"), "K": (5, 5, 10, 12, "T1", "T1")}, tang=(("H1", 3.0), ("T1", 3.6)),
              rong=40)
    d["tang"][0]["ham"] = True
    d["phong"][0]["loai"] = "de_xe"
    d["ban_cong"] = [{"id": "SANH", "ten": "Sảnh", "tang": "T1", "hcn": {"x": 8, "y": 2, "rong": 4, "sau": 3}}]
    d["doc_xe"] = [{"id": "DX1", "hcn": {"x": 15, "y": ramp_y, "rong": 17, "sau": 3.5}, "huong_xuong": "trai",
                    "tang": "H1"}]
    return d


def test_column_in_the_middle_of_the_ramp_mouth_blocks_cars():
    assert not hits(basement_house(9.25), "cot_chan_doc_xe")  # nằm gọn giữa hai cột
    assert not hits(basement_house(13.4), "cot_chan_doc_xe")  # cột góc lấn mép dốc 16 cm, lọt trong bề dày tường chắn
    found = hits(basement_house(7.0), "cot_chan_doc_xe")
    assert [f.muc for f in found] == ["loi"] and "y = 9 m" in found[0].thong_diep


def test_ground_floor_porch_is_not_a_cantilever_when_there_is_a_basement():
    assert not hits(basement_house(9.25), "ban_cong_dua")  # sảnh sâu 3 m nằm trên đất


def test_columns_may_stand_inside_a_car_park():
    """Hai khối hầm liền nhau mở thông: hàng cột ở chỗ giáp đứng giữa chỗ để xe, không có tường che."""
    d = block({"H": (5, 5, 10, 12, "H1", "H1"), "G": (15, 5, 10, 12, "H1", "H1")}, tang=(("H1", 3.0), ("T1", 3.6)),
              rong=40)
    d["tang"][0]["ham"] = True
    d["phong"][0].update(loai="de_xe", mo_thong=["P-G"])
    d["phong"][1]["loai"] = "de_xe"
    assert not hits(d, "cot_trong_phong")
    for p in d["phong"]:
        p["loai"] = "khac"
    assert hits(d, "cot_trong_phong")
