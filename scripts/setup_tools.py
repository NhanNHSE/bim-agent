"""Cài Blender (bản portable), add-on Bonsai và ảnh vân PBR vào .tools/ theo phiên bản ghim trong tools.json.

Chạy lại bao nhiêu lần cũng được: bước nào đã xong thì bỏ qua. Mọi file tải về đều được kiểm SHA-256.
Chỉ dùng thư viện chuẩn của Python. Hiện chỉ hỗ trợ Windows x64.

    python scripts/setup_tools.py                      # cài hoặc kiểm tra
    python scripts/setup_tools.py --check              # chỉ kiểm tra, không tải
    python scripts/setup_tools.py --ai-local           # chỉ cài AI chạy local: llama.cpp vào .tools/, model vào models/
    python scripts/setup_tools.py --ai-local --check

Gỡ: xoá thư mục .tools/ (và models/ nếu đã cài AI local).
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / ".tools"
MODELS = ROOT / "models"
DOWNLOADS = TOOLS / "downloads"
LOG = TOOLS / "setup.log"

CHECK_EXPR = (
    "import bpy, addon_utils, ifcopenshell; "
    "ok = any(m.__name__.endswith('bonsai') for m in addon_utils.modules() "
    "if addon_utils.check(m.__name__)[1]); "
    "print('TOOLS_OK' if ok else 'BONSAI_NOT_ENABLED', bpy.app.version_string, ifcopenshell.version)"
)


def log(msg: str) -> None:
    line = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    TOOLS.mkdir(exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch(url: str, expected: str, offline: bool, name: str | None = None) -> Path:
    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    dest = DOWNLOADS / (name or url.rsplit("/", 1)[-1])
    if dest.exists() and sha256(dest) == expected:
        log(f"đã có {dest.name} (hash khớp)")
        return dest
    if offline:
        raise SystemExit(f"thiếu hoặc sai hash: {dest.name}")
    log(f"tải {url}")
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": "setup-tools/1.0"})
    with urllib.request.urlopen(req) as r, tmp.open("wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)
    got = sha256(tmp)
    if got != expected:
        tmp.unlink()
        raise SystemExit(f"SHA-256 sai cho {dest.name}: {got} != {expected}")
    tmp.replace(dest)
    log(f"tải xong {dest.name}, hash khớp")
    return dest


def blender_exe(cfg: dict) -> Path:
    return TOOLS / cfg["blender"]["dir"] / "blender.exe"


def run_blender(exe: Path, *args: str) -> str:
    out = subprocess.run(
        # Không dùng --factory-startup: cờ này bỏ qua danh sách add-on đã bật nên Bonsai sẽ không được nạp.
        [str(exe), "--background", *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600,
    )
    text = out.stdout + out.stderr
    if out.returncode != 0:
        log(text[-2000:])
        raise SystemExit(f"blender trả mã {out.returncode}")
    return text


def main() -> int:
    # Console Windows mặc định là cp1252, không in được tiếng Việt.
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="chỉ kiểm tra, không tải hay cài")
    ap.add_argument("--ai-local", action="store_true",
                    help="chỉ cài AI chạy local (llama.cpp và các model trong tools.json, ~43 GB)")
    a = ap.parse_args()
    if sys.platform != "win32":
        raise SystemExit("hiện chỉ hỗ trợ Windows x64")
    cfg = json.loads((ROOT / "tools.json").read_text(encoding="utf-8"))
    if a.ai_local:
        return 0 if local_ai(cfg, a.check) else 1
    exe = blender_exe(cfg)

    if not exe.exists():
        if a.check:
            raise SystemExit("chưa cài Blender")
        z = fetch(cfg["blender"]["url"], cfg["blender"]["sha256"], offline=False)
        log(f"giải nén {z.name}")
        with zipfile.ZipFile(z) as zf:
            zf.extractall(TOOLS)
    # Thư mục "portable" cạnh blender.exe: cấu hình và add-on nằm trong .tools/, không đụng tới máy.
    (exe.parent / "portable").mkdir(exist_ok=True)

    out = run_blender(exe, "--python-expr", CHECK_EXPR)
    if "TOOLS_OK" not in out:
        if a.check:
            raise SystemExit("chưa cài hoặc chưa bật Bonsai")
        z = fetch(cfg["bonsai"]["url"], cfg["bonsai"]["sha256"], offline=False)
        log(f"cài add-on {z.name}")
        run_blender(exe, "--command", "extension", "install-file", "--repo", "user_default", "--enable", str(z))
        out = run_blender(exe, "--python-expr", CHECK_EXPR)

    line = next((s for s in out.splitlines() if s.startswith(("TOOLS_OK", "BONSAI_NOT_ENABLED"))), "")
    log(f"kiểm tra: {line or 'không có kết quả'}")
    tex_ok = textures(cfg.get("textures", {}), a.check)
    return 0 if line.startswith("TOOLS_OK") and tex_ok else 1


def download(url: str, dest: Path, expected: str) -> None:
    """Tải file lớn vào `dest`, tải tiếp phần còn thiếu nếu lần trước bị ngắt (`.part`), kiểm SHA-256 rồi ghi dấu
    `<file>.sha256` để lần sau khỏi băm lại vài GB."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    have = tmp.stat().st_size if tmp.exists() else 0
    headers = {"User-Agent": "setup-tools/1.0", **({"Range": f"bytes={have}-"} if have else {})}
    log(f"tải {url}" + (f" (tiếp từ {have / 1e9:.2f} GB)" if have else ""))
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers)) as r:
        mode = "ab" if have and r.status == 206 else "wb"
        with tmp.open(mode) as f:
            while chunk := r.read(1 << 22):
                f.write(chunk)
    got = sha256(tmp)
    if got != expected:
        tmp.unlink()
        raise SystemExit(f"SHA-256 sai cho {dest.name}: {got} != {expected}")
    tmp.replace(dest)
    dest.with_name(dest.name + ".sha256").write_text(expected)
    log(f"tải xong {dest.name}, hash khớp")


def verified(path: Path, expected: str) -> bool:
    mark = path.with_name(path.name + ".sha256")
    return path.exists() and mark.exists() and mark.read_text().strip() == expected


def local_ai(cfg: dict, check: bool) -> bool:
    """llama.cpp (llama-server) vào .tools/<dir>/, model GGUF vào models/<dir>/ theo tools.json."""
    ok = True
    lc = cfg["llama_cpp"]
    home = TOOLS / lc["dir"]
    if not (home / "llama-server.exe").exists():
        if check:
            log("chưa cài llama.cpp")
            ok = False
        else:
            z = fetch(lc["url"], lc["sha256"], offline=False)
            log(f"giải nén {z.name}")
            with zipfile.ZipFile(z) as zf:
                zf.extractall(home)
            if not (home / "llama-server.exe").exists():
                raise SystemExit(f"không thấy llama-server.exe trong {z.name}")
    for key, m in cfg.get("models", {}).items():
        if key.startswith("_"):
            continue
        for name, digest in m["files"].items():
            dest = MODELS / m["dir"] / name
            if verified(dest, digest):
                continue
            if check:
                log(f"thiếu model {key}: {name}")
                ok = False
                continue
            download(f"https://huggingface.co/{m['repo']}/resolve/{m['revision']}/{name}", dest, digest)
    log("AI local: đủ" if ok else "AI local: còn thiếu")
    return ok


TEX_MAPS = ("Color", "Roughness", "Displacement")


def textures(spec: dict, check: bool) -> bool:
    """Ảnh vân PBR: tải zip (kiểm SHA-256), giải nén các ảnh cần dùng vào .tools/textures/<khoá>/."""
    ok = True
    for key, t in spec.items():
        if key.startswith("_"):
            continue
        dest = TOOLS / "textures" / key
        want = [dest / f"{m}.jpg" for m in TEX_MAPS]
        marker = dest / "asset.txt"  # đổi bộ ảnh trong tools.json thì giải nén lại
        if all(p.exists() for p in want) and marker.exists() and marker.read_text().strip() == t["asset"]:
            continue
        if check:
            log(f"thiếu ảnh vân {key} ({t['asset']})")
            ok = False
            continue
        z = fetch(t["url"], t["sha256"], offline=False, name=f"{t['asset']}_1K-JPG.zip")
        dest.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(z) as zf:
            for m in TEX_MAPS:
                member = f"{t['asset']}_1K-JPG_{m}.jpg"
                (dest / f"{m}.jpg").write_bytes(zf.read(member))
        marker.write_text(t["asset"])
        log(f"ảnh vân {key}: {t['asset']}")
    if ok:
        log(f"ảnh vân: đủ {sum(1 for k in spec if not k.startswith('_'))} bộ")
    return ok


if __name__ == "__main__":
    sys.exit(main())
