"""Tham số của lần render (runner.py truyền qua dòng lệnh dạng JSON) và nhật ký, dùng chung cho các file cạnh đây."""

from __future__ import annotations

import json
import sys
import time

ARGS: dict = json.loads(sys.argv[sys.argv.index("--") + 1])
_START = time.time()


def log(msg: str) -> None:
    print(f"SCENE {time.time() - _START:6.1f}s {msg}", flush=True)
