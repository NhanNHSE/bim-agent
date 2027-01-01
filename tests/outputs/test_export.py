"""Lệnh xuất trọn bộ (không render Blender): đủ file, báo cáo đọc được, mã thoát theo kết quả kiểm tra."""

from __future__ import annotations

import json

import ifcopenshell
import pytest

from backend.cli import main
from backend.outputs.export import export

HOUSE = {
    "khuon": "ban-thiet-ke/1", "ten": "nha-xuat", "tieu_de": "Nhà thử xuất", "khu_dat": {"rong_m": 12, "dai_m": 14},
    "tang": [{"id": "T1", "ten": "Tầng 1", "cao_m": 3.3}],
    "khoi": [{"id": "A", "hcn": {"x": 2, "y": 2, "rong": 8, "sau": 6}, "tu_tang": "T1", "den_tang": "T1"}],
    "phong": [
        {"id": "P1", "ten": "Phòng khách", "tang": "T1", "loai": "khach",
         "hcn": {"x": 2, "y": 2, "rong": 4.5, "sau": 6}},
        {"id": "P2", "ten": "Phòng ngủ", "tang": "T1", "loai": "ngu",
         "hcn": {"x": 6.5, "y": 2, "rong": 3.5, "sau": 6}},
    ],
    "cua": [
        {"id": "D1", "loai": "cua_di", "mau": "go", "phong": "P1", "canh": "truoc", "rong_m": 1.6, "cao_m": 2.4},
        {"id": "D2", "loai": "cua_di", "mau": "go", "phong": "P2", "canh": "trai", "cach_m": 1.0, "rong_m": 0.9,
         "cao_m": 2.2},
        {"id": "W1", "loai": "cua_so", "mau": "chu_nhat", "phong": "P2", "canh": "sau", "rong_m": 1.2, "cao_m": 1.4},
        {"id": "W2", "loai": "cua_so", "mau": "chu_nhat", "phong": "P1", "canh": "trai", "rong_m": 1.2, "cao_m": 1.4},
    ],
}


@pytest.fixture(scope="module")
def exported(tmp_path_factory):
    d = tmp_path_factory.mktemp("xuat")
    design = d / "nha.json"
    design.write_text(json.dumps(HOUSE, ensure_ascii=False), encoding="utf-8")
    return export(design, d / "out", render=False, date="04/12/2026", log=lambda s: None)


def test_all_outputs_written(exported):
    out = exported.out
    for name in ("model.ifc", "kiem-tra.txt", "kiem-tra.json", "chi-phi.xlsx", "chi-phi.csv", "ban-ve.pdf",
                 "ban-ve.dxf", "ban-ve/KT-01.png", "ban-ve/KT-01.pdf", "ban-ve/KT-01.dxf", "bao-cao.md", "xuat.json",
                 "khoi-luong.json"):
        assert (out / name).exists(), name
    f = ifcopenshell.open(str(out / "model.ifc"))
    assert any(q.Name == "Qto_WallBaseQuantities" for q in f.by_type("IfcElementQuantity"))
    manifest = json.loads((out / "xuat.json").read_text(encoding="utf-8"))
    assert manifest["kiem_tra"] == exported.counts
    assert [s["so"] for s in manifest["ban_ve"]] == ["KT-01", "KT-02", "KT-03", "KT-04", "KT-05"]
    assert "Bỏ bước render (--no-render)." in manifest["ghi_chu"]
    assert manifest["file"]["ban_ve_pdf"] == "ban-ve.pdf"  # đường dẫn tương đối, chép cả thư mục đi vẫn đúng


def test_quantities_saved_for_recosting(exported):
    """khoi-luong.json giữ đủ số đo để tính lại chi phí khi người dùng sửa đơn giá (không cần dựng lại)."""
    rows = json.loads((exported.out / "khoi-luong.json").read_text(encoding="utf-8"))
    assert rows == [{"ma": i.ma, "phan": i.phan, "ten": i.ten, "don_vi": i.don_vi, "khoi_luong": i.khoi_luong,
                     "cach_tinh": i.cach_tinh} for i in exported.items]


def test_report_reads_plainly(exported):
    text = (exported.out / "bao-cao.md").read_text(encoding="utf-8")
    assert text.startswith("# Nhà thử xuất")
    for part in ("## Kiểm tra", "## Chi phí ước tính", "## Khối lượng chính", "## Bản vẽ", "## Các file",
                 "![KT-01](ban-ve/KT-01.png)", "Ước tính, không thay dự toán"):
        assert part in text, part
    assert exported.cost is not None and exported.cost.tong > 0
    assert exported.cost.dien_tich_san == pytest.approx(48.0)


def test_rerun_gives_same_files(exported, tmp_path):
    first = (exported.out / "kiem-tra.json").read_text(encoding="utf-8")
    again = export(exported.out.parent / "nha.json", exported.out, render=False, date="04/12/2026",
                   log=lambda s: None)
    assert (again.out / "kiem-tra.json").read_text(encoding="utf-8") == first
    assert sorted(p.name for p in (again.out / "ban-ve").glob("*.png")) == [f"KT-0{i}.png" for i in range(1, 6)]


def test_exit_code_follows_errors(tmp_path):
    bad = json.loads(json.dumps(HOUSE))
    bad["ten"] = "nha-loi"
    bad["cua"] = [c for c in bad["cua"] if c["id"] != "D1"]  # không còn cửa ra ngoài: lỗi lối đi
    design = tmp_path / "loi.json"
    design.write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
    code = main(["xuat", str(design), "--out", str(tmp_path / "out"), "--no-render"])
    assert code == 1
    report = (tmp_path / "out" / "bao-cao.md").read_text(encoding="utf-8")
    assert "**Có lỗi phải sửa trước khi dùng.**" in report
    assert (tmp_path / "out" / "ban-ve.pdf").exists()  # có lỗi vẫn xuất đủ để xem


def test_numbers_written_the_vietnamese_way():
    from backend.number_format import thousands, trimmed
    from backend.outputs.report import fmt_dong

    # bỏ số 0 thừa sau dấu phẩy, không bỏ số 0 của hàng chục, hàng trăm
    assert [trimmed(x, 0) for x in (0, 80, 500, 12.4)] == ["0", "80", "500", "12"]
    assert [trimmed(x) for x in (30.0, 16.155, 0.0)] == ["30", "16,16", "0"]

    assert thousands(1448.284, 2) == "1.448,28"
    assert thousands(7.3257, 2) == "7,33"
    assert fmt_dong(2063814984) == "2.063.814.984 đ"


def test_other_building_types_carry_the_unchecked_label(tmp_path, monkeypatch):
    """Trường học, chung cư…: nhãn "chưa kiểm đủ quy chuẩn" kèm phần đã và chưa kiểm (rules/coverage.py) ở báo cáo,
    kiem-tra.txt; khung tên bản vẽ chỉ ghi nhãn."""
    from backend.outputs.drawings import pdf

    notes = []
    real = pdf.write_pdf

    def spy(*a, **kw):
        notes.append(kw.get("note"))
        return real(*a, **kw)

    monkeypatch.setattr(pdf, "write_pdf", spy)
    design = tmp_path / "truong.json"
    design.write_text(json.dumps({**HOUSE, "ten": "truong-xuat", "loai_cong_trinh": "truong_hoc"},
                                 ensure_ascii=False), encoding="utf-8")
    r = export(design, tmp_path / "out", render=False, date="04/12/2026", log=lambda s: None)
    report = (r.out / "bao-cao.md").read_text(encoding="utf-8")
    assert "> **Chưa kiểm đủ quy chuẩn.** Đã kiểm: số và kích thước lối ra" in report
    assert "chưa ghi cấp học (cap_hoc) nên chưa kiểm TCVN 8793:2011" in report  # bản thử không ghi cấp học
    assert "Không áp dụng cho" not in report  # danh sách luật nhà ở không chạy đã bỏ
    text = (r.out / "kiem-tra.txt").read_text(encoding="utf-8")
    assert text.splitlines()[1].startswith("Chưa kiểm đủ quy chuẩn. Đã kiểm: ")
    assert json.loads((r.out / "xuat.json").read_text(encoding="utf-8"))["loai_cong_trinh"] == "truong_hoc"
    assert notes == ["Chưa kiểm đủ quy chuẩn"]


def test_houses_carry_no_unchecked_label(exported):
    assert "Chưa kiểm" not in (exported.out / "bao-cao.md").read_text(encoding="utf-8")
    assert "Chưa kiểm" not in (exported.out / "kiem-tra.txt").read_text(encoding="utf-8")
