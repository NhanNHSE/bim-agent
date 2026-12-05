"""Cấu hình chung của test."""

from __future__ import annotations

import os

import pytest


def pytest_collection_modifyitems(config, items):
    """Test gọi Gemini thật tốn lượt của gói miễn phí: chỉ chạy khi bật rõ ràng bằng BIM_GOI_GEMINI=1."""
    if os.environ.get("BIM_GOI_GEMINI") == "1":
        return
    skip = pytest.mark.skip(reason="gọi Gemini thật tốn lượt; bật bằng BIM_GOI_GEMINI=1")
    for item in items:
        if "gemini" in item.keywords:
            item.add_marker(skip)
