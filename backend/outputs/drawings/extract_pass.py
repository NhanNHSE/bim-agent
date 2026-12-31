"""Một lượt lõi vẽ trong tiến trình riêng:

    python -m backend.outputs.drawings.extract_pass <model.ifc> <ra.svg> <lượt, JSON>

Lõi vẽ giữ GIL suốt lượt chạy nên luồng không giúp gì; extract.py mở nhiều tiến trình như thế này cùng lúc.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from backend.outputs.drawings.extract import DrawingPass, draw_pass


def main(argv: list[str]) -> None:
    ifc, out, spec = argv
    tam = Path(out).with_suffix(".tam")
    tam.write_bytes(draw_pass(ifc, DrawingPass.from_dict(json.loads(spec))))
    tam.replace(out)  # có file là đã ghi đủ


if __name__ == "__main__":
    main(sys.argv[1:])
