"""Tạo ảnh mốc cho bước tự chấm ảnh (quyết định 24, 31): ảnh xem trước của căn mẫu người dùng đã duyệt bằng mắt.

    .venv/Scripts/python scripts/make_reference_images.py                       # nhà ở: designs/biet-thu-mau.json
    .venv/Scripts/python scripts/make_reference_images.py --loai truong_hoc     # designs/truong-hoc-mau.json
    .venv/Scripts/python scripts/make_reference_images.py --loai chua --thiet-ke designs/chua-mau.json

Dựng căn mẫu → IFC → render xem trước (đúng cấu hình agent dùng: 960×600, 16 mẫu) → JPEG vào
backend/agent/reference_images/<tên>.jpg (nhà ở: biet-thu-mau.jpg; loại khác: <loai>.jpg, vd truong_hoc.jpg). Chạy lại
khi căn mẫu hoặc cách render xem trước đổi, rồi người dùng duyệt lại ảnh. Chạy lại cùng đầu vào thì ra cùng ảnh.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import tempfile
from pathlib import Path
from typing import get_args

from PIL import Image

from backend.agent.image_review import DEFAULT_REFERENCE, REFERENCE_DIR
from backend.design.schema import LoaiCongTrinh

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def dich(loai: str) -> Path:
    """File ảnh mốc của một loại công trình (cùng quy ước với image_review.reference_image_for)."""
    return DEFAULT_REFERENCE if loai == "nha_o" else REFERENCE_DIR / f"{loai}.jpg"


def thiet_ke_mac_dinh(loai: str) -> Path:
    name = "biet-thu-mau" if loai == "nha_o" else f"{loai.replace('_', '-')}-mau"
    return ROOT / "designs" / f"{name}.json"


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # cửa sổ lệnh Windows mặc định không in được tiếng Việt
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--loai", default="nha_o", choices=get_args(LoaiCongTrinh), help="loại công trình (mặc định nha_o)")
    ap.add_argument("--thiet-ke", type=Path, help="file bản thiết kế mẫu (mặc định designs/<loai>-mau.json)")
    a = ap.parse_args(argv)
    design = a.thiet_ke or thiet_ke_mac_dinh(a.loai)
    if not design.exists():
        print(f"Không thấy bản thiết kế mẫu {design}", file=sys.stderr)
        return 2

    from backend.agent.tools import render_preview
    from backend.building.assembly.assembler import Assembly
    from backend.building.ifc_writer import write as write_ifc
    from backend.design.loader import load

    bt = load(design)
    if bt.loai_cong_trinh != a.loai:
        print(f"{design.name} ghi loai_cong_trinh = {bt.loai_cong_trinh}, không phải {a.loai}", file=sys.stderr)
        return 2
    out = dich(a.loai)
    with tempfile.TemporaryDirectory() as tmp:
        ifc = write_ifc(Assembly(bt).run().model, Path(tmp) / "model.ifc")
        png = render_preview(ifc, Path(tmp) / "xem")
        out.parent.mkdir(parents=True, exist_ok=True)
        Image.open(png).convert("RGB").save(out, "JPEG", quality=90, optimize=True)
    digest = hashlib.sha256(out.read_bytes()).hexdigest()[:16]
    print(f"Ảnh mốc: {out.relative_to(ROOT)} ({out.stat().st_size // 1024} KB, sha256 {digest}…)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
