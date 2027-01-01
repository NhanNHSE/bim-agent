"""Ảnh render ở màn kết quả: góc nào đã có ảnh, góc nào bấm để render, việc render riêng một góc (render giả)."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.outputs.render.runner import RenderError
from backend.server.app import create_app
from backend.server.job_queue import JobQueue, list_jobs, read_job, write_job
from backend.server.projects import project_detail
from backend.server.renders import gallery, render_view_job, request_render
from tests.helpers.agent_runs import three_rounds
from tests.helpers.web import fake_dist


@pytest.fixture
def exported(tmp_path, monkeypatch) -> Path:
    """Dự án đã xuất bản 3, xuất từ trước khi có ảnh cắt: chỉ có hai ảnh cũ."""
    png = tmp_path / "gia.png"
    png.write_bytes(b"anh moi")
    monkeypatch.setenv("BIM_RENDER", f"gia:{png}")
    d = three_rounds(tmp_path / "du-an").dir
    out = d / "xuat" / "v003"
    (out / "render").mkdir(parents=True)
    (out / "model.ifc").write_bytes(b"x")
    (out / "xuat.json").write_text(json.dumps({"kiem_tra": {"loi": 0, "canh_bao": 0, "goi_y": 0}}), encoding="utf-8")
    for name in ("phoi_canh.png", "tam_mat.png"):
        (out / "render" / name).write_bytes(b"x")
    return d


def shots(d: Path) -> dict[tuple[str, str], dict]:
    return {(v["goc"], s["ma"]): s for v in gallery(d, 3, list_jobs(d), True) for s in v["huong"]}


def set_last_job(d: Path, **change) -> None:
    job = list_jobs(d)[-1]
    write_job(d / "viec" / f"{job['so']:03d}.json", {**job, **change})


def test_missing_angles_are_listed_so_they_can_be_rendered(exported):
    k = shots(exported)
    assert len(k) == 9  # phối cảnh và tầng 1: bốn phía; tầm mắt: một
    assert k["phoi_canh", "truoc_trai"]["url"].split("?")[0].endswith("/xuat/v003/render/phoi_canh.png")
    assert k["phoi_canh", "sau_phai"] == {"ma": "sau_phai", "ten": "Sau, bên phải", "url": None, "dang_render": False,
                                          "loi": None}
    assert k["cat_1", "truoc_trai"]["url"] is None


def test_without_a_renderer_only_existing_pictures_are_shown(exported, monkeypatch):
    monkeypatch.setenv("BIM_RENDER", "0")
    assert list(shots(exported)) == [("phoi_canh", "truoc_trai"), ("tam_mat", "truoc_trai")]
    with pytest.raises(ValueError, match="đang tắt"):
        request_render(exported, 3, "cat_1", "truoc_trai")


def test_light_preview_stands_in_until_the_full_picture_exists(exported):
    (exported / "xuat" / "v003" / "render" / "phoi_canh.png").unlink()
    first = gallery(exported, 3, [], True)[0]
    assert first["nhe"].endswith("/xem/v003/phoi_canh.png") and first["huong"][0]["url"] is None


def test_version_that_no_longer_loads_still_shows_its_pictures(exported):
    (exported / "v003.json").write_text("{}", encoding="utf-8")
    assert [v["goc"] for v in gallery(exported, 3, [], True)] == ["phoi_canh", "tam_mat"]


def test_rendering_one_angle(exported):
    request_render(exported, 3, "cat_1", "sau_phai")
    request_render(exported, 3, "cat_1", "sau_phai")  # bấm hai lần: một việc
    (job,) = [v for v in list_jobs(exported) if v["loai"] == "render_goc"]
    assert shots(exported)["cat_1", "sau_phai"]["dang_render"] is True
    assert render_view_job(exported, job)["trang_thai"] == "xong"
    set_last_job(exported, trang_thai="xong")
    k = shots(exported)["cat_1", "sau_phai"]
    assert k["dang_render"] is False and "/render/cat_1-sau_phai.png?t=" in k["url"]
    assert (exported / "xuat" / "v003" / "render" / "cat_1-sau_phai.png").read_bytes() == b"anh moi"
    request_render(exported, 3, "cat_1", "sau_phai")  # render lại ảnh đã có
    assert [v["loai"] for v in list_jobs(exported)].count("render_goc") == 2


def test_failed_render_says_why_and_keeps_the_old_picture(exported, monkeypatch):
    def broken(*_, **__):
        raise RenderError("chưa cài Blender (x); chạy: python scripts/setup_tools.py\nnhật ký dài")

    monkeypatch.setenv("BIM_RENDER", "1")
    monkeypatch.setattr("backend.outputs.render.runner.render", broken)
    request_render(exported, 3, "phoi_canh", "truoc_trai")
    ket = render_view_job(exported, list_jobs(exported)[-1])
    assert ket == {"trang_thai": "loi", "thong_diep": "Không render được: chưa cài Blender (x); chạy: python "
                                                      "scripts/setup_tools.py"}
    set_last_job(exported, **ket)
    k = shots(exported)["phoi_canh", "truoc_trai"]
    assert k["loi"] == ket["thong_diep"] and k["url"] and not k["dang_render"]


@pytest.mark.parametrize("n, goc, huong, why", [
    (3, "cat_7", "truoc_trai", "không có góc"), (3, "tam_mat", "sau_phai", "không có góc"),
    (3, "../../x", "truoc_trai", "không có góc"), (2, "phoi_canh", "truoc_trai", "chưa xuất xong")])
def test_unknown_angles_are_refused(exported, n, goc, huong, why):
    with pytest.raises(ValueError, match=why):
        request_render(exported, n, goc, huong)


def test_rendering_does_not_lock_the_project(exported):
    request_render(exported, 3, "cat_1", "truoc_trai")
    k = project_detail(exported)
    assert k["nhan"] == "Đang render ảnh" and k["ket_qua"]["dang_xuat"] is False
    assert not any("xuất" in b["tieu_de"].lower() for b in k["buoc"] if b["trang_thai"] == "chay")
    JobQueue(exported.parent).stop_export(exported)  # dựng bản sửa: bỏ luôn ảnh đang chờ của bản cũ
    assert list_jobs(exported)[-1]["trang_thai"] == "huy"


def test_render_button_over_http(exported, tmp_path):
    (exported / "du-an.json").write_text(json.dumps({"ma": exported.name, "tao_luc": ""}), encoding="utf-8")
    with TestClient(create_app(du_an=exported.parent, dist=fake_dist(tmp_path))) as c:
        url = f"/api/du-an/{exported.name}/render"
        r = c.post(url, json={"phien_ban": 3, "goc": "cat_9", "huong": "truoc_trai"})
        assert r.status_code == 409 and "không có góc" in r.json()["loi"]
        assert c.post(url, json={"phien_ban": 3, "goc": "cat_1", "huong": "truoc_trai"}).json() == {"ok": True}
        f = exported / "viec" / f"{list_jobs(exported)[-1]['so']:03d}.json"
        t0 = time.monotonic()
        while read_job(f)["trang_thai"] in ("cho", "dang_chay") and time.monotonic() - t0 < 60:
            time.sleep(0.2)
        assert read_job(f)["trang_thai"] == "xong"
        cut = c.get(f"/api/du-an/{exported.name}").json()["ket_qua"]["anh_render"][2]
        assert c.get(cut["huong"][0]["url"]).content == b"anh moi"
