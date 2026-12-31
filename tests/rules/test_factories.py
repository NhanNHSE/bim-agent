"""Luật TCVN 4604:2012 cho nhà xưởng (mức cảnh báo vì là tiêu chuẩn): chiều cao từ nền tới mặt dưới kết cấu đỡ mái
(3.1.8) và chiều dài cửa mái (4.2.7). Bộ dựng đặt cửa trời lùi vào một bước cột từ mỗi đầu hồi (4.2.7).

Xưởng thử `xuong()` (tests/helpers/factory.py): 30 × 40 m hai nhịp 15 m, bước cột 8 m, cao 9 m (hai tầng 4,5 m thông
nhau), kèo nhịp 15 m cao 0,45 m (đáy kèo cao 8,57 m); mái tôn có cửa trời dọc nóc. `low_hall`: một tầng
3,5 m, đáy kèo cao 3,07 m.
"""

from __future__ import annotations

import copy

import pytest

from backend.building.assembly.assembler import Assembly
from backend.rules import RULES, check, factories, load_sources
from backend.rules.factories import FACTORY_RULES
from tests.helpers.designs import bt_of, ctx_of, office
from tests.helpers.factory import xuong


def with_(change) -> dict:
    d = copy.deepcopy(xuong())
    change(d)
    return d


def found(d, ma: str | None = None):
    return [f for f in check(bt_of(d)) if f.ma in FACTORY_RULES and (ma is None or f.ma == ma)]


def ids(fs) -> set[tuple[str, ...]]:
    return {f.doi_tuong for f in fs}


def low_hall(d: dict) -> None:
    """Xưởng một tầng cao 3,5 m, không cầu trục, không văn phòng; cửa cuốn 3 × 3 m."""
    d["tang"] = [{"id": "T1", "ten": "Tầng 1", "cao_m": 3.5}]
    d["khoi"] = [dict(d["khoi"][0], den_tang="T1", thong_tang=False)]
    d["phong"] = [p for p in d["phong"] if p["loai"] == "xuong"]
    d["phong"][0]["hcn"] = {"x": 5, "y": 5, "rong": 30, "sau": 8}
    d["cua"] = [dict(c, rong_m=3, cao_m=3) for c in d["cua"] if c["mau"] == "cuon"]
    d["cua"][1]["cach_m"] = 15
    d["mai"][0]["tren_tang"] = "T1"
    d["cau_truc"] = []


def long_hall(d: dict) -> None:
    """Xưởng dài 104 m, bước cột 8 m: cửa trời lùi một bước cột mỗi đầu, dài 88 m."""
    d["khu_dat"]["dai_m"] = 120
    d["khoi"][0]["hcn"]["sau"] = 104
    d["khoi"][0]["nhip_y_m"] = [8] * 13
    d["phong"][1]["hcn"]["sau"] = 96
    d["mai"][0]["hcn"]["sau"] = 104


def test_rules_are_registered_for_factories_with_sources():
    sources = load_sources()
    assert FACTORY_RULES == {"cao_nha_xuong", "cua_troi_nha_xuong"}
    for ma in FACTORY_RULES:
        r = RULES[ma]
        assert r.nhom == "quy_chuan" and r.loai == {"nha_xuong"}, ma
        s = sources[r.nguon]
        assert s.van_ban.startswith("TCVN 4604:2012") and s.xac_nhan and "atld.vn" in s.url and s.dieu, ma


def test_clean_factory_and_sample_pass():
    assert found(xuong()) == []
    assert [f for f in check(bt_of("nha-xuong-mau")) if f.ma in FACTORY_RULES] == []


def test_other_building_types_skip_factory_rules():
    assert [f for f in check(bt_of(office())) if f.ma in FACTORY_RULES] == []


# ───────────────────────── 3.1.8: chiều cao xưởng ─────────────────────────


def test_hall_lower_than_3_6_m_under_the_rafters():
    fs = found(with_(low_hall), "cao_nha_xuong")
    assert ids(fs) == {("XA",), ("XB",)}
    assert all(f.muc == "canh_bao" and "3,07 m" in f.thong_diep and "3,6 m" in f.thong_diep for f in fs)


def test_hall_height_is_measured_to_the_underside_of_the_rafters():
    ctx = ctx_of(xuong())
    xa = next(p for p in ctx.bt.phong if p.id == "XA")
    # đỉnh cột 9 m; đầu kèo ở mép trong tường cao thêm 0,22 m × 10 %; kèo nhịp 15 m cao 0,45 m
    assert factories.hall_height(ctx, xa) == pytest.approx(9.0 + 0.022 - 0.45, abs=0.005)


# ───────────────────────── 4.2.7: cửa mái ─────────────────────────


def test_roof_monitor_starts_one_column_bay_from_each_gable():
    a = Assembly(bt_of(xuong())).run()
    assert a.metal["M1"].monitor[1:] == pytest.approx((8.0, 32.0))
    roof = next(e for e in a.model.elements if e.id == "M1")
    assert roof.props["cua_troi_dai_m"] == pytest.approx(24.0)

    def bays_10(d):
        d["khoi"][0]["nhip_y_m"] = [10, 10, 10, 10]

    assert Assembly(bt_of(with_(bays_10))).run().metal["M1"].monitor[1:] == pytest.approx((10.0, 30.0))


def test_roof_monitor_longer_than_84_m():
    fs = found(with_(long_hall), "cua_troi_nha_xuong")
    assert ids(fs) == {("M1",)} and fs[0].muc == "canh_bao"
    assert "88 m" in fs[0].thong_diep and "84 m" in fs[0].thong_diep and "hai mái" in fs[0].thong_diep
