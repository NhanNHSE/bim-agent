"""Một lượt lõi vẽ trong tiến trình riêng: `python -m bim_agent.drawings.ve_luot <model.ifc> <ra.svg> <lượt, JSON>`.

Lõi vẽ giữ GIL suốt lượt chạy nên luồng không giúp gì; drawings.extract mở nhiều tiến trình như thế này cùng lúc.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from bim_agent.drawings.extract import Luot, ve


def main(argv: list[str]) -> None:
    ifc, out, spec = argv
    tam = Path(out).with_suffix(".tam")
    tam.write_bytes(ve(ifc, Luot.doc(json.loads(spec))))
    tam.replace(out)  # có file là đã ghi đủ


if __name__ == "__main__":
    main(sys.argv[1:])
