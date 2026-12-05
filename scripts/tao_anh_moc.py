"""Tạo ảnh mốc cho bước tự chấm ảnh (quyết định 24): ảnh xem trước của căn biệt thự mẫu người dùng đã duyệt.

    .venv/Scripts/python scripts/tao_anh_moc.py

Dựng designs/biet-thu-mau.json → IFC → render xem trước (đúng cấu hình agent dùng: 960×600, 16 mẫu) → JPEG vào
bim_agent/agent/anh_moc/biet-thu-mau.jpg. Chạy lại khi căn mẫu hoặc cách render xem trước đổi và người dùng duyệt lại.
"""

from __future__ import annotations

import hashlib
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PIL import Image  # noqa: E402

from bim_agent.agent.cham_anh import ANH_MOC  # noqa: E402
from bim_agent.agent.tools import render_preview  # noqa: E402
from bim_agent.build.assemble import Assembly  # noqa: E402
from bim_agent.build.ifc_writer import write as write_ifc  # noqa: E402
from bim_agent.design.check import load  # noqa: E402

DESIGN = ROOT / "designs" / "biet-thu-mau.json"


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        ifc = write_ifc(Assembly(load(DESIGN)).run().model, Path(tmp) / "model.ifc")
        png = render_preview(ifc, Path(tmp) / "xem")
        ANH_MOC.parent.mkdir(parents=True, exist_ok=True)
        Image.open(png).convert("RGB").save(ANH_MOC, "JPEG", quality=90, optimize=True)
    digest = hashlib.sha256(ANH_MOC.read_bytes()).hexdigest()[:16]
    print(f"Ảnh mốc: {ANH_MOC.relative_to(ROOT)} ({ANH_MOC.stat().st_size // 1024} KB, sha256 {digest}…)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
