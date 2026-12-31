"""`web`: máy chủ thật với model giả đọc kịch bản, không render, không tự xuất hồ sơ."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from backend.server.app import create_app
from tests.helpers.web import RULES, fake_dist


@pytest.fixture
def web(tmp_path, monkeypatch):
    rules = tmp_path / "kich-ban.json"
    rules.write_text(json.dumps(RULES, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setenv("BIM_AI", f"gia:{rules}")
    monkeypatch.setenv("BIM_RENDER", "0")
    monkeypatch.setenv("BIM_TU_XUAT", "0")
    with TestClient(create_app(du_an=tmp_path / "du-an", dist=fake_dist(tmp_path))) as c:
        yield c
