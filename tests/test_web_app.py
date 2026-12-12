"""Khung giao diện web (đợt 4, bước 1): máy chủ FastAPI phục vụ API và bản build React, chỉ nghe ở 127.0.0.1."""

from __future__ import annotations

from fastapi.testclient import TestClient

from bim_agent.__main__ import main
from bim_agent.web.app import create_app


def _dist(tmp_path):
    d = tmp_path / "dist"
    (d / "assets").mkdir(parents=True, exist_ok=True)
    (d / "index.html").write_text("<!doctype html><title>BIM Agent</title><div id=root></div>", encoding="utf-8")
    (d / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    return d


def test_health(tmp_path):
    c = TestClient(create_app(du_an=tmp_path / "du-an", dist=_dist(tmp_path)))
    r = c.get("/api/suc-khoe")
    assert r.status_code == 200 and r.json()["ok"] is True


def test_serves_built_app_with_fallback_for_screen_urls(tmp_path):
    c = TestClient(create_app(du_an=tmp_path / "du-an", dist=_dist(tmp_path)))
    assert "BIM Agent" in c.get("/").text
    assert "BIM Agent" in c.get("/du-an/biet-thu-1/ban-ve").text  # đường dẫn màn hình → index.html
    js = c.get("/assets/app.js")
    assert js.status_code == 200 and "javascript" in js.headers["content-type"]
    api = c.get("/api/khong-co")
    assert api.status_code == 404 and api.headers["content-type"].startswith("application/json")
    assert c.get("/assets/khong-co.js").status_code == 404


def test_missing_build_says_how_to_build(tmp_path):
    c = TestClient(create_app(du_an=tmp_path / "du-an", dist=tmp_path / "chua-build"))
    r = c.get("/")
    assert r.status_code == 503 and "npm run build" in r.text


def test_static_files_cannot_escape_build_folder(tmp_path):
    (tmp_path / "bi-mat.txt").write_text("khong duoc doc", encoding="utf-8")
    c = TestClient(create_app(du_an=tmp_path / "du-an", dist=_dist(tmp_path)))
    for url in ("/assets/../../bi-mat.txt", "/..%2Fbi-mat.txt", "/assets/%2E%2E/%2E%2E/bi-mat.txt"):
        assert "khong duoc doc" not in c.get(url).text


def test_sample_descriptions_come_from_house_cases(tmp_path):
    mau = TestClient(create_app(du_an=tmp_path / "du-an", dist=_dist(tmp_path))).get("/api/mo-ta-mau").json()
    assert 3 <= len(mau) <= 5 and all(m["nhan"] and len(m["mo_ta"]) > 40 for m in mau)
    assert any("mái Thái" in m["mo_ta"] for m in mau)


def test_project_list_is_empty_at_first(tmp_path):
    c = TestClient(create_app(du_an=tmp_path / "du-an", dist=_dist(tmp_path)))
    assert c.get("/api/du-an").json() == []


def test_command_listens_on_localhost_only(monkeypatch, tmp_path):
    seen = {}
    monkeypatch.setattr("uvicorn.run", lambda app, host, port, **kw: seen.update(host=host, port=port))
    assert main(["web", "--khong-mo", "--cong", "8799", "--du-an", str(tmp_path / "du-an")]) == 0
    assert seen == {"host": "127.0.0.1", "port": 8799}
