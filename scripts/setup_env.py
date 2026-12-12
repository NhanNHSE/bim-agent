"""Tạo môi trường Python riêng của dự án (.venv) và cài đúng các phiên bản ghim trong requirements.lock.

Chạy lại bao nhiêu lần cũng được: đã đúng thì không cài lại. Chỉ dùng thư viện chuẩn.

    python scripts/setup_env.py           # tạo .venv nếu chưa có, cài theo requirements.lock
    python scripts/setup_env.py --check   # chỉ kiểm tra, không cài
    python scripts/setup_env.py --relock  # cài theo pyproject.toml rồi ghi lại requirements.lock

Cần Python 3.11. Gỡ: xoá thư mục .venv/.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VENV = ROOT / ".venv"
LOCK = ROOT / "requirements.lock"
PY = VENV / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")


def run(*args: str) -> str:
    return subprocess.run(args, check=True, capture_output=True, text=True).stdout


def wanted() -> dict[str, str]:
    """Tên gói (chữ thường) → phiên bản, đọc từ requirements.lock."""
    out = {}
    for line in LOCK.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if "==" in line:
            name, ver = line.split("==", 1)
            out[name.strip().lower().replace("_", "-")] = ver.strip()
    return out


def installed() -> dict[str, str]:
    out = {}
    for line in run(str(PY), "-m", "pip", "freeze", "--all").splitlines():
        if "==" in line:
            name, ver = line.split("==", 1)
            out[name.strip().lower().replace("_", "-")] = ver.strip()
    return out


def missing() -> list[str]:
    have = installed()
    return [f"{n}=={v}" for n, v in wanted().items() if have.get(n) != v]


def direct_deps() -> list[str]:
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    deps = list(data["project"]["dependencies"])
    for group in data.get("dependency-groups", {}).values():
        deps += group
    return deps


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--relock", action="store_true")
    a = ap.parse_args()

    if sys.version_info[:2] != (3, 11):
        print(f"Cần Python 3.11, đang chạy {sys.version.split()[0]}")
        return 1
    if not PY.exists():
        if a.check:
            print("Chưa có .venv. Chạy: python scripts/setup_env.py")
            return 1
        print("Tạo .venv ...")
        subprocess.run([sys.executable, "-m", "venv", str(VENV)], check=True)

    if a.relock:
        subprocess.run([str(PY), "-m", "pip", "install", "-q", *direct_deps()], check=True)
        lines = [ln for ln in run(str(PY), "-m", "pip", "freeze").splitlines() if "==" in ln]
        LOCK.write_text(
            "# Sinh bằng: python scripts/setup_env.py --relock (không sửa tay)\n" + "\n".join(sorted(lines)) + "\n",
            encoding="utf-8",
        )
        print(f"Đã ghi {LOCK.name}: {len(lines)} gói")
        return 0

    todo = missing()
    if not todo:
        print(f"ENV_OK {len(wanted())} gói đúng phiên bản trong .venv")
        return 0
    if a.check:
        print("Thiếu hoặc sai phiên bản:", ", ".join(todo))
        return 1
    print(f"Cài {len(todo)} gói ...")
    subprocess.run([str(PY), "-m", "pip", "install", "-q", "-r", str(LOCK)], check=True)
    todo = missing()
    if todo:
        print("Vẫn sai sau khi cài:", ", ".join(todo))
        return 1
    print(f"ENV_OK {len(wanted())} gói đúng phiên bản trong .venv")
    return 0


if __name__ == "__main__":
    sys.exit(main())
