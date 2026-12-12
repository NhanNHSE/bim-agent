"""Cài đặt agent dùng chung cho mọi dự án (màn chuyên sâu): du-an/cai-dat.json. Thiếu file thì dùng mặc định."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from bim_agent.agent.loop import MAX_ROUNDS
from bim_agent.agent.tools import SCORE_PASS

MAC_DINH = {"so_vong": MAX_ROUNDS, "diem_anh": SCORE_PASS}
GIOI_HAN = {"so_vong": (1, 15), "diem_anh": (5.0, 9.0)}


def doc_cai_dat(root: Path) -> dict[str, Any]:
    f = Path(root) / "cai-dat.json"
    data = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    return {k: data.get(k, v) for k, v in MAC_DINH.items()}
