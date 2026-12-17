"""Bộ công cụ của agent và phiên làm việc: lưu phiên bản (không ghi đè), sửa theo id, dựng và kiểm tra,
render và chấm ảnh, hỏi lại, hoàn tất do code quyết định. Không gọi Gemini, không chạy Blender (render giả).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from bim_agent.agent.cham_anh import ANH_MOC
from bim_agent.agent.session import Session
from bim_agent.agent.tools import Toolbox
from bim_agent.ai import ToolCall
from bim_agent.ai.fake import ScriptedModel

HOUSE = {
    "khuon": "ban-thiet-ke/1", "ten": "nha-thu", "tieu_de": "Nhà thử", "khu_dat": {"rong_m": 12, "dai_m": 14},
    "tang": [{"id": "T1", "ten": "Tầng 1", "cao_m": 3.3}],
    "khoi": [{"id": "A", "hcn": {"x": 2, "y": 2, "rong": 8, "sau": 6}, "tu_tang": "T1", "den_tang": "T1"}],
    "phong": [
        {"id": "P1", "ten": "Phòng khách", "tang": "T1", "loai": "khach",
         "hcn": {"x": 2, "y": 2, "rong": 4.5, "sau": 6}},
        {"id": "P2", "ten": "Phòng ngủ", "tang": "T1", "loai": "ngu", "hcn": {"x": 6.5, "y": 2, "rong": 3.5, "sau": 6}},
    ],
    "cua": [
        {"id": "D1", "loai": "cua_di", "mau": "go", "phong": "P1", "canh": "truoc", "rong_m": 1.6, "cao_m": 2.4},
        {"id": "D2", "loai": "cua_di", "mau": "go", "phong": "P2", "canh": "trai", "cach_m": 1.0, "rong_m": 0.9,
         "cao_m": 2.2},
        {"id": "W1", "loai": "cua_so", "mau": "chu_nhat", "phong": "P2", "canh": "sau", "rong_m": 1.2, "cao_m": 1.4},
        {"id": "W2", "loai": "cua_so", "mau": "chu_nhat", "phong": "P1", "canh": "trai", "rong_m": 1.2, "cao_m": 1.4},
    ],
    "mai": [{"id": "M1", "hcn": {"x": 2, "y": 2, "rong": 8, "sau": 6}, "tren_tang": "T1", "doc_deg": 30}],
}


def fake_render(ifc: Path, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    p = out_dir / "phoi_canh.png"
    p.write_bytes(b"\x89PNG anh gia " + ifc.name.encode())
    return p


def score(diem: float):
    return {"tieu_chi": [{"ten": "hình khối", "diem": diem, "nhan_xet": "ổn"}], "diem_chung": diem,
            "can_sua": [] if diem >= 7 else ["mái quá phẳng"]}


@pytest.fixture
def box(tmp_path):
    s = Session.create(tmp_path / "phien", "Nhà một tầng hai phòng, mái dốc.")
    model = ScriptedModel([], json_replies=[score(8.0), score(5.0), score(8.5)])
    return Toolbox(s, model, render=fake_render)


def call(box: Toolbox, name: str, **args) -> dict:
    return box.run(ToolCall(name, args, "c")).content


# ───────────────────────── phiên làm việc ─────────────────────────


def test_session_versions_never_overwrite(tmp_path):
    s = Session.create(tmp_path / "phien", "mô tả")
    assert re.fullmatch(r"\d{8}-\d{6}(-\d+)?", s.dir.name)
    assert (s.dir / "mo-ta.txt").read_text(encoding="utf-8") == "mô tả"
    assert s.latest is None
    assert s.save_version(HOUSE) == 1 and s.save_version(HOUSE) == 2
    assert sorted(p.name for p in s.dir.glob("v*.json")) == ["v001.json", "v002.json"]
    assert s.version(1) == HOUSE and s.latest == 2
    s.data["thu"] = 1
    s.log("viet_thiet_ke", {"a": 1}, {"ok": True})
    s.save()
    again = Session.open(s.dir)
    assert again.latest == 2 and again.data["thu"] == 1 and again.mo_ta == "mô tả"
    assert again.save_version(HOUSE) == 3  # mở lại vẫn ghi tiếp, không đè
    lines = (s.dir / "nhat-ky.jsonl").read_text(encoding="utf-8").splitlines()
    assert json.loads(lines[0])["cong_cu"] == "viet_thiet_ke"


def test_session_save_waits_while_state_is_being_read(tmp_path):
    # Windows: giao diện web đọc state.json đúng lúc agent ghi đè thì os.replace bị từ chối; phải đợi rồi ghi được
    import threading
    import time

    s = Session.create(tmp_path / "phien", "mô tả")
    fh = (s.dir / "state.json").open("rb")
    threading.Timer(0.3, fh.close).start()
    s.data["thu"] = 2
    t0 = time.monotonic()
    s.save()
    assert Session.open(s.dir).data["thu"] == 2 and time.monotonic() - t0 < 5
    # hai phiên tạo cùng một giây không đè nhau
    assert Session.create(tmp_path / "phien", "x").dir != Session.create(tmp_path / "phien", "y").dir


# ───────────────────────── viết, sửa, xem ─────────────────────────


def test_specs_are_plain_object_schemas(box):
    names = [t.name for t in box.specs()]
    assert names == ["ghi_yeu_cau", "viet_thiet_ke", "sua_thiet_ke", "xem_thiet_ke", "dung_va_kiem_tra",
                     "render_va_cham", "hoi_lai", "hoan_tat"]
    for t in box.specs():
        assert t.parameters["type"] == "object" and t.description
        assert "$ref" not in json.dumps(t.parameters)  # khuôn đối số đơn giản, model nào cũng đọc được


def test_write_valid_design_saves_and_reports(box):
    r = call(box, "viet_thiet_ke", ban_thiet_ke=HOUSE)
    assert r["ok"] and r["phien_ban"] == 1
    assert set(r["dem"]) == {"loi", "canh_bao", "goi_y"}
    assert all(set(f) >= {"muc", "ma", "noi_dung"} for f in r["phat_hien"])
    assert box.session.latest == 1


def test_write_rejects_schema_errors_without_saving(box):
    bad = json.loads(json.dumps(HOUSE))
    bad["tang"][0]["cao_m"] = 13
    bad["phong"][0]["loai"] = "ho_boi"
    r = call(box, "viet_thiet_ke", ban_thiet_ke=bad)
    assert not r["ok"] and box.session.latest is None
    text = json.dumps(r["loi_khuon_mau"], ensure_ascii=False)
    assert "tang.0.cao_m" in text and "phong.0.loai" in text


def test_write_inconsistent_design_is_saved_with_errors(box):
    bad = json.loads(json.dumps(HOUSE))
    bad["cua"][0]["phong"] = "P9"  # cửa gắn vào phòng không có
    r = call(box, "viet_thiet_ke", ban_thiet_ke=bad)
    assert r["ok"] and r["phien_ban"] == 1 and r["dem"]["loi"] >= 1
    assert any("P9" in f["noi_dung"] for f in r["phat_hien"])


def test_edit_by_id_merges_adds_removes(box):
    call(box, "viet_thiet_ke", ban_thiet_ke=HOUSE)
    r = call(box, "sua_thiet_ke", thao_tac=[
        {"lam": "sua", "muc": "phong", "id": "P2", "gia_tri": {"hcn": {"rong": 3.4}}},
        {"lam": "sua", "muc": "cua", "id": "D2", "gia_tri": {"cach_m": None}},
        {"lam": "them", "muc": "cua", "gia_tri": {"id": "W3", "loai": "cua_so", "mau": "vom", "phong": "P1",
                                                   "canh": "sau", "rong_m": 1.0, "cao_m": 1.6}},
        {"lam": "xoa", "muc": "cua", "id": "W2"},
        {"lam": "sua", "muc": "khu_dat", "gia_tri": {"rong_m": 11.5}},
        {"lam": "thay", "muc": "gia_dinh", "gia_tri": ["Nền cao 0,45 m."]},
    ])
    assert r["ok"] and r["phien_ban"] == 2
    v1, v2 = box.session.version(1), box.session.version(2)
    assert v1 == HOUSE  # bản cũ giữ nguyên
    p2 = next(p for p in v2["phong"] if p["id"] == "P2")
    assert p2["hcn"] == {"x": 6.5, "y": 2, "rong": 3.4, "sau": 6}
    d2 = next(c for c in v2["cua"] if c["id"] == "D2")
    assert "cach_m" not in d2
    assert [c["id"] for c in v2["cua"]] == ["D1", "D2", "W1", "W3"]
    assert v2["khu_dat"] == {"rong_m": 11.5, "dai_m": 14} and v2["gia_dinh"] == ["Nền cao 0,45 m."]


@pytest.mark.parametrize("op, words", [
    ({"lam": "sua", "muc": "phong", "id": "P9", "gia_tri": {"ten": "x"}}, "P9"),
    ({"lam": "them", "muc": "phong", "gia_tri": {"id": "P1", "ten": "x"}}, "P1"),
    ({"lam": "xoa", "muc": "mai_bang", "id": "M1"}, "mai_bang"),
    ({"lam": "nhay", "muc": "phong", "id": "P1"}, "nhay"),
])
def test_bad_edit_changes_nothing(box, op, words):
    call(box, "viet_thiet_ke", ban_thiet_ke=HOUSE)
    r = call(box, "sua_thiet_ke", thao_tac=[{"lam": "thay", "muc": "tieu_de", "gia_tri": "Nhà mới"}, op])
    assert not r["ok"] and words in json.dumps(r, ensure_ascii=False)
    assert box.session.latest == 1  # cả lô thao tác bị bỏ, kể cả thao tác đúng đứng trước


def test_edit_before_any_design(box):
    r = call(box, "sua_thiet_ke", thao_tac=[{"lam": "thay", "muc": "tieu_de", "gia_tri": "x"}])
    assert not r["ok"] and "viet_thiet_ke" in r["loi"]


def test_view_design_section(box):
    call(box, "viet_thiet_ke", ban_thiet_ke=HOUSE)
    assert call(box, "xem_thiet_ke", muc="cua")["cua"] == HOUSE["cua"]
    whole = call(box, "xem_thiet_ke")
    assert whole["phien_ban"] == 1 and whole["ban_thiet_ke"] == HOUSE


# ───────────────────────── dựng, render, hoàn tất ─────────────────────────


def test_build_check_render_and_finish(box):
    assert not call(box, "hoan_tat", tom_tat="xong")["dat"]  # chưa có gì
    call(box, "viet_thiet_ke", ban_thiet_ke=HOUSE)
    r = call(box, "render_va_cham")
    assert not r["ok"] and "dung_va_kiem_tra" in r["loi"]  # phải dựng trước
    done = call(box, "hoan_tat", tom_tat="xong")
    assert not done["dat"] and any("dung_va_kiem_tra" in x for x in done["ly_do"])

    k = call(box, "dung_va_kiem_tra")
    assert k["ok"] and k["phien_ban"] == 1 and k["dem"]["loi"] == 0, k
    assert (box.session.dir / "ifc" / "v001.ifc").exists()

    res = box.run(ToolCall("render_va_cham", {}, "c"))
    assert res.content["diem_chung"] == 8.0 and res.images and Path(res.images[0]).exists()
    # lượt chấm riêng: ảnh mốc (căn mẫu người dùng đã duyệt = 7 điểm) trước, ảnh cần chấm sau (quyết định 24)
    judge = box.model.requests[-1]
    assert judge["images"] == [str(ANH_MOC), *res.images] and ANH_MOC.exists()
    assert "ẢNH MỐC" in judge["system"] + judge["prompt"] and "7" in judge["prompt"]
    assert call(box, "hoan_tat", tom_tat="Nhà một tầng hai phòng.")["dat"]
    assert box.session.data["ket_thuc"]["ly_do"] == "dat"


def test_finish_refuses_low_score_or_stale_check(box):
    call(box, "viet_thiet_ke", ban_thiet_ke=HOUSE)
    call(box, "dung_va_kiem_tra")
    call(box, "render_va_cham")  # 8,0
    call(box, "sua_thiet_ke", thao_tac=[{"lam": "thay", "muc": "tieu_de", "gia_tri": "Nhà thử 2"}])
    r = call(box, "hoan_tat", tom_tat="xong")
    assert not r["dat"] and any("v002" in x for x in r["ly_do"])  # bản mới chưa dựng, chưa chấm
    call(box, "dung_va_kiem_tra")
    call(box, "render_va_cham")  # 5,0 < ngưỡng
    r = call(box, "hoan_tat", tom_tat="xong")
    assert not r["dat"] and any("5" in x and "7" in x for x in r["ly_do"])
    assert "ket_thuc" not in box.session.data


def test_finish_without_render_when_disabled(tmp_path):
    s = Session.create(tmp_path / "phien", "x")
    b = Toolbox(s, ScriptedModel([]), render=None)
    assert "render_va_cham" not in [t.name for t in b.specs()]
    call(b, "viet_thiet_ke", ban_thiet_ke=HOUSE)
    call(b, "dung_va_kiem_tra")
    assert call(b, "hoan_tat", tom_tat="xong")["dat"]


def test_ask_back_and_requirements_are_recorded(box):
    r = call(box, "ghi_yeu_cau", yeu_cau=["2 phòng"], tu_quyet=["cao tầng 3,3 m"], chua_dung_duoc=["hồ bơi"])
    assert r["ok"] and box.session.data["yeu_cau"]["chua_dung_duoc"] == ["hồ bơi"]
    r = call(box, "hoi_lai", mau_thuan=[{"van_de": "Lô 15 m² không đủ 4 phòng ngủ", "cach_xu_ly": ["bớt phòng"]}])
    assert r["ok"] and box.session.data["ket_thuc"]["ly_do"] == "hoi_lai"
    assert box.session.data["ket_thuc"]["mau_thuan"][0]["van_de"].startswith("Lô 15")


def test_ask_back_can_recommend_an_option(box):
    spec = next(t for t in box.specs() if t.name == "hoi_lai")
    item = spec.parameters["properties"]["mau_thuan"]["items"]
    assert {"loai", "khuyen_dung"} <= set(item["properties"]) and item["required"] == ["van_de", "cach_xu_ly"]
    conflict = {"van_de": "Lô 4 m không đỗ được 2 ô tô song song", "loai": "khong_du_cho",
                "cach_xu_ly": ["Đỗ 2 xe nối đuôi", "Chỉ đỗ 1 ô tô"], "khuyen_dung": 1}
    assert call(box, "hoi_lai", mau_thuan=[conflict])["ok"]
    assert box.session.data["ket_thuc"]["mau_thuan"] == [conflict]


def test_running_tool_is_recorded_for_the_web_page(box, monkeypatch):
    seen = {}
    real = box._tools["xem_thiet_ke"]

    def spy(**kw):
        seen["memory"] = dict(box.session.data.get("dang_goi") or {})
        seen["disk"] = json.loads((box.session.dir / "state.json").read_text(encoding="utf-8")).get("dang_goi")
        return real(**kw)

    box._tools["xem_thiet_ke"] = spy
    call(box, "xem_thiet_ke")
    assert seen["memory"]["cong_cu"] == "xem_thiet_ke" and seen["disk"]["cong_cu"] == "xem_thiet_ke"
    assert "dang_goi" not in box.session.data
    assert "dang_goi" not in json.loads((box.session.dir / "state.json").read_text(encoding="utf-8"))


def test_built_check_keeps_findings_with_group_and_source(box):
    no_door = {**HOUSE, "cua": [c for c in HOUSE["cua"] if c["id"] != "D1"]}
    call(box, "viet_thiet_ke", ban_thiet_ke=no_door)
    call(box, "dung_va_kiem_tra")
    (f,) = [x for x in box.session.data["kiem_tra"]["1"]["phat_hien"] if x["ma"] == "loi_di"]
    assert f["muc"] == "loi" and f["nhom"] == "cong_nang" and isinstance(f["nguon"], str) and f["noi_dung"]


def test_unknown_tool_and_tool_crash_do_not_raise(box, monkeypatch):
    assert "khong_co" in box.run(ToolCall("khong_co", {}, "c")).content["loi"]

    def boom(*a, **k):
        raise RuntimeError("hỏng bất ngờ")

    call(box, "viet_thiet_ke", ban_thiet_ke=HOUSE)
    monkeypatch.setattr("bim_agent.agent.tools.write_ifc", boom)
    r = call(box, "dung_va_kiem_tra")
    assert not r["ok"] and "hỏng bất ngờ" in r["loi"]
    log = (box.session.dir / "nhat-ky.jsonl").read_text(encoding="utf-8")
    assert "Traceback" in log  # chi tiết kỹ thuật vào nhật ký, agent chỉ thấy câu ngắn


def test_prompt_asks_agent_to_copy_requested_room_areas():
    from bim_agent.agent.prompts import system_prompt

    p = system_prompt()
    rule = next(line for line in p.splitlines() if "dt_yeu_cau_m2" in line and line.startswith("- "))
    assert "lọt lòng" in rule and "không tự đổi" in rule and "gia_dinh" in rule


def test_anchor_image_follows_building_type(tmp_path, monkeypatch):
    """Ảnh mốc chấm ảnh theo loại công trình (quyết định 31); loại chưa có ảnh mốc riêng thì dùng căn biệt thự và ghi
    chú lại."""
    import shutil

    from bim_agent.agent import cham_anh

    folder = tmp_path / "anh_moc"
    folder.mkdir()
    shutil.copy(ANH_MOC, folder / ANH_MOC.name)
    monkeypatch.setattr(cham_anh, "ANH_MOC_DIR", folder)
    assert cham_anh.anh_moc_cho("nha_o") == (folder / ANH_MOC.name, True)
    assert cham_anh.anh_moc_cho("truong_hoc") == (folder / ANH_MOC.name, False)

    s = Session.create(tmp_path / "phien", "Trường học một tầng.")
    box = Toolbox(s, ScriptedModel([], json_replies=[score(7.5), score(7.5)]), render=fake_render)
    call(box, "viet_thiet_ke", ban_thiet_ke={**HOUSE, "loai_cong_trinh": "truong_hoc"})
    call(box, "dung_va_kiem_tra")
    call(box, "render_va_cham")
    assert box.model.requests[-1]["images"][0] == str(folder / ANH_MOC.name)
    assert s.data["cham"]["1"]["ghi_chu"] == "chưa có ảnh mốc cho loại truong_hoc"

    (folder / "truong_hoc.jpg").write_bytes(ANH_MOC.read_bytes())
    assert cham_anh.anh_moc_cho("truong_hoc") == (folder / "truong_hoc.jpg", True)
    call(box, "render_va_cham")
    assert box.model.requests[-1]["images"][0] == str(folder / "truong_hoc.jpg")
    assert s.data["cham"]["1"]["anh_moc"] == "truong_hoc.jpg" and "ghi_chu" not in s.data["cham"]["1"]


def test_prompt_explains_building_types_and_typical_storeys():
    from bim_agent.agent.prompts import system_prompt

    p = system_prompt()
    for word in ("loai_cong_trinh", "truong_hoc", "chung_cu", "van_phong", "nha_xuong", "giong_tang", "~"):
        assert word in p, word
    rule = next(line for line in p.splitlines() if "giong_tang" in line and line.startswith("- "))
    assert "tầng mẫu" in rule

def test_prompt_explains_open_rooms_railings_square_columns_and_new_materials():
    from bim_agent.agent.prompts import system_prompt

    p = system_prompt()
    for word in ("song_thep", "tuong_lung", "vuong", "hoc", "lan_can_thep", "ton_gia_ngoi_do", "son_vang_nhat",
                 "son_xanh_nhat"):
        assert word in p, word
    rule = next(line for line in p.splitlines() if line.startswith("- phòng hở"))
    assert "ho =" in rule and "không đặt cửa" in rule and "lan can" in rule and "cột" in rule


def test_prompt_explains_apartment_vocabulary():
    """Đợt 5 bước 2: tầng hầm, dốc xe, mái bằng, tum thang, thang máy, mặt kính, lan can kính, gói hiện đại."""
    from bim_agent.agent.prompts import system_prompt

    p = system_prompt()
    for word in ("ham", "doc_xe", "thang_may", "mat_kinh", "can_ho", "thuong_mai", "de_xe", "hien_dai",
                 "vat_lieu_tuong", "tuong_chan_m", "mai_bang", "inox"):
        assert word in p, word
    lines = p.splitlines()
    ham = next(line for line in lines if line.startswith("- tầng hầm"))
    assert "ĐẦU" in ham and "doc_xe" in ham and "15 %" in ham
    lift = next(line for line in lines if line.startswith("- thang máy"))
    assert "chồng" in lift and "mau thang_may" in lift
    roof = next(line for line in lines if line.startswith("- mái:"))
    assert "kieu = bang" in roof and "tum" in roof.lower()
    frame = next(line for line in lines if line.startswith("- khung bê tông"))
    assert "dải" in frame


def test_prompt_explains_factory_vocabulary():
    """Đợt 5 bước 5: khối thông tầng, khối văn phòng chồng ở góc, gói cong_nghiep, mái tôn mỗi nhịp một mái, cửa trời,
    cầu trục, cửa cuốn, phòng xưởng, tầng tới 12 m, đổi % dốc ra độ."""
    from bim_agent.agent.prompts import system_prompt

    p = system_prompt()
    for word in ("thong_tang", "cong_nghiep", "kieu = ton", "cua_troi", "xa_go_m", "cau_truc", "cao_ray_m", "cuon",
                 "xuong", "nha_xuong", "phong_tren_khoang_thong"):
        assert word in p, word
    lines = p.splitlines()
    hall = next(line for line in lines if line.startswith("- nhà xưởng"))
    assert "12 m" in hall and "nhip_y_m [30, 30]" in hall and "MỘT khối thong_tang" in hall
    office = next(line for line in lines if line.startswith("- văn phòng trong nhà xưởng"))
    assert "THƯỜNG" in office and "chừa" in office
    roof = next(line for line in lines if line.startswith("- mái tôn"))
    assert "10 % ≈ 5,7°" in roof and "MỖI NHỊP MỘT MÁI" in roof and "1/3" in roof
    crane = next(line for line in lines if line.startswith("- cầu trục"))
    assert "1,5 m" in crane and "3 m" in crane


def test_counts_come_from_the_design_not_from_the_image_critic():
    """Ca 05 (2026-12-11): máy chấm ảnh đếm "8 tầng thay vì 9" trên bản đủ 9 tầng nổi, agent thêm tầng 10.
    Máy chấm ảnh không được đếm tầng/căn; agent không thêm bớt tầng theo lời chấm ảnh."""
    from bim_agent.agent.cham_anh import prompt
    from bim_agent.agent.prompts import system_prompt

    critic = prompt("Chung cư 9 tầng", None)
    assert "đừng đếm" in critic and "tầng" in critic
    step = system_prompt().split("\n5. ", 1)[1].split("\n6. ", 1)[0]
    assert "KHÔNG theo lời chấm ảnh" in step


def test_prompt_asks_for_tonal_contrast_on_the_podium():
    """Tầng đế phải khác độ sáng tối, không chỉ khác tên vật liệu (da_granite gần màu son_xam)."""
    from bim_agent.agent.prompts import system_prompt

    rule = next(line for line in system_prompt().splitlines() if line.startswith("- tang.vat_lieu_tuong"))
    assert "SÁNG TỐI" in rule and "son_xam_dam" in rule


def test_prompt_explains_office_vocabulary():
    """Đợt 5 bước 3: vách kính treo, lam che nắng, lưới cột, vườn trên mái, lan can kính mép mái, phòng văn phòng."""
    from bim_agent.agent.prompts import system_prompt
    from bim_agent.agent.tools import LIST_SECTIONS

    p = system_prompt()
    for word in ("vach_kinh", "lam", "luoi_cot_m", "vuon = true", "lan_can = kinh", "van_phong", "ky_thuat",
                 "cot_trong_loi", "lam_che_cua", "kinh_vach", "nhom_bac"):
        assert word in p, word
    lines = p.splitlines()
    grid = next(line for line in lines if line.startswith("- lưới cột"))
    assert "MỌI giao điểm" in grid and "đường lưới" in grid
    cw = next(line for line in lines if line.startswith("- vách kính treo"))
    assert "KHÔNG đặt cửa sổ" in cw and "CẢ MỘT MẶT" in cw
    assert {"vach_kinh", "lam"} <= set(LIST_SECTIONS)  # agent thêm, sửa, bỏ được qua sua_thiet_ke


def test_every_design_section_is_editable():
    """Luật bước 5: agent sửa được mọi mục của bản thiết kế qua sua_thiet_ke, kể cả cap_hoc, so_cong_nhan (bộ luật
    trường học, nhà xưởng nhắc ghi) và cau_truc; chỉ trừ khuon (mã khuôn cố định)."""
    from bim_agent.agent.tools import LIST_SECTIONS, VALUE_SECTIONS, apply_ops
    from bim_agent.design.schema import BanThietKe

    assert set(LIST_SECTIONS) | set(VALUE_SECTIONS) == set(BanThietKe.model_fields) - {"khuon"}
    d = apply_ops({"loai_cong_trinh": "truong_hoc"}, [{"lam": "thay", "muc": "cap_hoc", "gia_tri": "tieu_hoc"},
                                                      {"lam": "thay", "muc": "so_cong_nhan", "gia_tri": 120}])
    assert d == {"loai_cong_trinh": "truong_hoc", "cap_hoc": "tieu_hoc", "so_cong_nhan": 120}


def test_prompt_explains_pagoda_vocabulary_and_a_grid_example_with_three_bays_deep():
    """Đợt 5 bước 4: mái cong, chồng diêm, chia gian, cột gỗ, cửa bức bàn, gói truyền thống Bắc Bộ, nền cao.
    Ví dụ lưới cũ (25,2 × 16,8 m) làm agent văn phòng hay chọn cạnh ngắn 16,8 m; ví dụ mới sâu 3 ô."""
    from bim_agent.agent.prompts import system_prompt

    p = system_prompt()
    lines = p.splitlines()
    roof = next(line for line in lines if line.startswith("- mái:"))
    assert "kieu = cong" in roof and "chong_diem" in roof and "co_diem_m" in roof and "lui_m" in roof
    bays = next(line for line in lines if line.startswith("- chia gian"))
    assert "nhip_x_m" in bays and "nhip_y_m" in bays and "luoi_cot_m" in bays and "cot_san_m" in bays
    assert "buc_ban" in p and "truyen_thong_bac_bo" in p and "go (cột gỗ tròn kê chân tảng đá)" in p
    grid = next(line for line in lines if line.startswith("- lưới cột"))
    assert "33,6 × 25,2 m" in grid and "4 × 3 ô" in grid and "25,2 × 16,8" not in p


def test_prompt_tells_what_is_checked_for_other_building_types():
    """Luật bước 5: lời dặn nói trước các luật sẽ kiểm cho công trình khác nhà ở (2 lối ra thoát nạn, căn hộ, phòng
    học, nhà xưởng, kết cấu sơ bộ) để agent thiết kế đúng ngay; số trong lời dặn lấy đúng hằng số của luật. Câu cũ
    "chỉ kiểm mô hình 3D… chưa kiểm quy chuẩn và kết cấu" (trước luật bước 1) đã bỏ."""
    from bim_agent.agent.prompts import system_prompt
    from bim_agent.rules import chung_cu, ket_cau, nha_xuong, truong_hoc

    def n(v: float) -> str:
        return f"{v:g}".replace(".", ",")

    p = system_prompt()
    assert "chỉ kiểm mô hình 3D" not in p and "chưa kiểm quy chuẩn và kết cấu" not in p
    part = p.split("CÔNG TRÌNH KHÁC NHÀ Ở", 1)[1].split("THƯ VIỆN", 1)[0]
    lines = {line.split(":", 1)[0]: line for line in part.splitlines() if line.startswith("- ")}
    assert set(lines) == {"- kiểm thoát nạn", "- kiểm chung cư", "- kiểm trường học", "- kiểm nhà xưởng", "- kiểm chùa",
                          "- kiểm kết cấu sơ bộ"}
    escape = lines["- kiểm thoát nạn"]
    for word in ("2 lối ra", "2 buồng thang", "50 người", "nửa đường chéo", "0,8 m", "1,2 m", "1,9 m", "1 m",
                 "xuyên", "N1", "gia_dinh"):
        assert word in escape, word
    flats = lines["- kiểm chung cư"]
    for v in (chung_cu.FLAT_MIN, chung_cu.BEDROOM_MIN, chung_cu.RESCUE_WINDOW, chung_cu.RAILING_MIN):
        assert f"{n(v)} m" in flats, v
    assert f"{chung_cu.FLATS_PER_LIFT} căn" in flats and "500 m²" in flats and "2,6 m" in flats
    school = lines["- kiểm trường học"]
    assert "cap_hoc" in school and f"{truong_hoc.MAX_FLOORS['tieu_hoc']} tầng" in school
    for v in (truong_hoc.HALL_MIN, truong_hoc.ONE_SIDE_WIDTH, truong_hoc.DOOR_WIDTH, truong_hoc.MAIN_FLIGHT):
        assert f"{n(v)} m" in school, v
    assert f"{truong_hoc.DOORS_MIN} cửa đi" in school and "3,3 m" in school and "tầng hầm" in school
    hall = lines["- kiểm nhà xưởng"]
    assert f"{n(nha_xuong.HALL_MIN)} m" in hall and f"{n(nha_xuong.MONITOR_MAX)} m" in hall
    assert "so_cong_nhan" in hall and "hạng C" in hall
    assert "1 m²/người" in lines["- kiểm chùa"]
    frame = lines["- kiểm kết cấu sơ bộ"]
    _, warn, err = ket_cau.BEAM_LIMITS["btct"]
    assert f"{n(warn)} m" in frame and f"{n(err)} m" in frame
    assert f"{n(ket_cau.PANEL_WARN_CT)} m" in frame and f"{n(ket_cau.PANEL_ERR_CT)} m" in frame
    assert "cua_trung_cot" in frame and "cach_m" in frame and "cua_cat_dam" in frame
    rule = next(line for line in p.splitlines() if line.startswith("- loai_cong_trinh"))
    assert "chưa kiểm đủ quy chuẩn" in rule and "không phải lỗi" in rule
