"""Cài đặt agent dùng chung cho mọi dự án (màn chuyên sâu): du-an/cai-dat.json. Thiếu file thì dùng mặc định."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

from backend.agent.loop import MAX_ROUNDS
from backend.agent.session import Session, replace_file
from backend.agent.tools import SCORE_PASS
from backend.server.editor_form import number_text
from backend.server.job_queue import ACTIVE, list_jobs

DEFAULTS = {"so_vong": MAX_ROUNDS, "diem_anh": SCORE_PASS}
LIMITS = {"so_vong": (1, 15), "diem_anh": (5.0, 9.0)}


def read_settings(root: Path) -> dict[str, Any]:
    f = Path(root) / "cai-dat.json"
    data = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    return {k: data.get(k, v) for k, v in DEFAULTS.items()}


# ───────────────────────── cài đặt agent ─────────────────────────


def _today(t: Any) -> bool:
    return isinstance(t, (int, float)) and time.localtime(t)[:3] == time.localtime()[:3]


def calls_today(root: Path) -> int:
    """Lượt gọi AI hôm nay qua giao diện web: cộng từ các việc agent bắt đầu hôm nay (việc đang chạy tính tới lúc
    này)."""
    root = Path(root)
    total = 0
    for d in [p for p in root.iterdir() if (p / "viec").is_dir()] if root.exists() else []:
        usage = None
        for v in list_jobs(d):
            if not _today(v.get("bat_dau")):
                continue
            if "luot_goi" in v:
                total += int(v["luot_goi"])
            elif v.get("trang_thai") in ACTIVE and "luot_dau" in v:
                if usage is None:
                    usage = Session(d).data.get("usage", {}).get("luot_goi", 0)
                total += max(0, int(usage) - int(v["luot_dau"]))
    return total


def _model_name() -> str:
    if os.environ.get("BIM_AI", "").startswith("gia:"):
        return "Model giả (kịch bản thử, không gọi AI)"
    from backend.ai.config import load_settings

    return load_settings().model  # chỉ lấy tên model, không bao giờ đọc ra key


def settings_view(root: Path) -> dict[str, Any]:
    return {**read_settings(root), "gioi_han": {k: list(v) for k, v in LIMITS.items()}, "mac_dinh": DEFAULTS,
            "model": _model_name(), "luot_hom_nay": calls_today(root), "viec_nang": 1, "luong_render": 4}


def save_settings(root: Path, data: dict[str, Any]) -> dict[str, Any]:
    """Ghi du-an/cai-dat.json (dùng chung mọi dự án, áp từ lần agent chạy sau). Sai thì ValueError, không ghi gì."""
    root = Path(root)
    unknown = set(data) - set(DEFAULTS)
    if unknown:
        raise ValueError(f"Không có cài đặt {', '.join(sorted(unknown))}.")
    cur = read_settings(root)
    for k, v in data.items():
        lo, hi = LIMITS[k]
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ValueError(f"{k} phải là số.")
        if k == "so_vong" and int(v) != v:
            raise ValueError("Số vòng phải là số nguyên.")
        if not lo <= v <= hi:
            raise ValueError(f"{k} phải từ {number_text(lo)} tới {number_text(hi)}.")
        cur[k] = int(v) if k == "so_vong" else float(v)
    root.mkdir(parents=True, exist_ok=True)
    tmp = root / "cai-dat.json.tmp"
    tmp.write_text(json.dumps(cur, ensure_ascii=False), encoding="utf-8")
    replace_file(tmp, root / "cai-dat.json")
    return settings_view(root)
