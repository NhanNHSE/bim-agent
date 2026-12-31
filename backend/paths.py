"""Các thư mục của dự án, khai ở một chỗ. Dời thư mục thì chỉ sửa ở đây."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DESIGNS = ROOT / "designs"  # căn mẫu
OUT = ROOT / "out"  # kết quả của lệnh chạy tay
PROJECTS = ROOT / "du-an"  # dự án người dùng tạo trên giao diện
FRONTEND_DIST = ROOT / "frontend" / "dist"  # bản build giao diện
CASES_FILE = ROOT / "eval" / "cases.toml"  # ca của bộ chấm
BENCHMARK_RESULTS = ROOT / "eval" / "ket-qua"
