"""Khuôn mẫu và kiểm tra tính nhất quán của bản thiết kế."""

from __future__ import annotations

import copy
import json

import pytest

from backend.design.consistency import consistency
from backend.design.loader import DesignError, load
from backend.design.schema import BanThietKe
from backend.paths import ROOT

VILLA = ROOT / "designs" / "biet-thu-mau.json"


@pytest.fixture
def raw():
    return json.loads(VILLA.read_text(encoding="utf-8"))


def codes(raw_dict):
    return {f.ma for f in consistency(BanThietKe.model_validate(raw_dict)) if f.muc == "loi"}


def write(tmp_path, data):
    p = tmp_path / "d.json"
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return p


def test_sample_villa_is_valid():
    bt = load(VILLA)
    assert bt.ten == "biet-thu-mau"
    assert [f for f in consistency(bt) if f.muc == "loi"] == []


def test_elevations_are_cumulative():
    bt = load(VILLA)
    assert [bt.elevation(t.id) for t in bt.tang] == [0.0, 3.9, 7.5]
    assert bt.top("T3") == pytest.approx(10.8)


def test_schema_rejects_unknown_field_and_bad_numbers(raw, tmp_path):
    bad = copy.deepcopy(raw)
    bad["tang"][0]["cao_xyz"] = 3
    bad["tang"][1]["cao_m"] = 1.0
    with pytest.raises(DesignError) as e:
        load(write(tmp_path, bad))
    assert len(e.value.findings) == 2
    assert all(f.ma == "khuon_mau" for f in e.value.findings)


def test_json_schema_is_exportable():
    schema = BanThietKe.model_json_schema()
    assert "tang" in schema["properties"] and "$defs" in schema


@pytest.mark.parametrize(
    ("mutate", "code"),
    [
        (lambda d: d["phong"][0].update(tang="T9"), "tham_chieu"),
        (lambda d: d["cua"].append(dict(d["cua"][0])), "id_trung"),
        (lambda d: d["phong"][0]["hcn"].update(rong=9.0), "phong_sai_cho"),
        (lambda d: d["khoi"][0]["hcn"].update(x=12.0), "ngoai_khu_dat"),
        (lambda d: d["cua"][0].update(rong_m=5.4), "cua_ra_ngoai_canh"),
        (lambda d: d["cua"][1].update(cach_m=1.7), "cua_chong_nhau"),
        (lambda d: d["cua"][0].update(mau="khong_co"), "mau_cua"),
        (lambda d: d["cua"][4].update(cao_m=3.4), "cua_qua_cao"),
        (lambda d: d["phong_cach"].update(goi="khong_co"), "phong_cach"),
        (lambda d: d["ban_cong"][1]["hcn"].update(y=5.0), "ban_cong_chong_khoi"),
        (lambda d: d["khoi"][1].update(tu_tang="T3"), "thu_tu_tang"),
    ],
)
def test_consistency_catches_each_error(raw, mutate, code):
    mutate(raw)
    assert code in codes(raw)


def test_load_reports_all_errors_at_once(raw, tmp_path):
    raw["phong"][0]["tang"] = "T9"
    raw["khoi"][0]["hcn"]["x"] = 12.0
    with pytest.raises(DesignError) as e:
        load(write(tmp_path, raw))
    found = {f.ma for f in e.value.findings}
    assert {"tham_chieu", "ngoai_khu_dat"} <= found
