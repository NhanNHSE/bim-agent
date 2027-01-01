"""Chạy Blender ngầm để render: tiến trình riêng, mỗi lúc một tiến trình, có giới hạn thời gian và số luồng.

Dùng từ .venv: render(Path("out/x/model.ifc")). Nhật ký đầy đủ của Blender ghi vào <thư mục ảnh>/blender.log.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from backend.building.library.styles import LIBRARY_DIR
from backend.outputs.render.blender.viewpoints import CORNERS, image_name
from backend.paths import ROOT

SCENE = Path(__file__).resolve().parent / "blender" / "scene.py"
MATERIALS = LIBRARY_DIR / "materials.json"
LOCK = ROOT / "out" / ".blender.lock"
MAX_W, MAX_H = 1920, 1200
VIEWS = ("phoi_canh", "tam_mat")


class RenderError(Exception):
    pass


def blender_exe() -> Path:
    cfg = json.loads((ROOT / "tools.json").read_text(encoding="utf-8"))
    exe = ROOT / ".tools" / cfg["blender"]["dir"] / "blender.exe"
    if not exe.exists():
        raise RenderError(f"chưa cài Blender ({exe}); chạy: python scripts/setup_tools.py")
    return exe


def is_alive(pid: int) -> bool:
    if sys.platform != "win32":
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        return True
    import ctypes

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = ctypes.c_void_p
    h = k.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
    if not h:
        return ctypes.get_last_error() == 5  # bị từ chối quyền: có tiến trình đó
    try:
        return k.WaitForSingleObject(ctypes.c_void_p(h), 0) == 0x102  # WAIT_TIMEOUT: chưa kết thúc
    finally:
        k.CloseHandle(ctypes.c_void_p(h))


class _Lock:
    """Khoá file: chỉ một tiến trình Blender mỗi lúc. Khoá cũ hơn `stale` giây coi như bỏ lại sau sự cố."""

    def __init__(self, path: Path, wait: float = 900, stale: float = 3600):
        self.path, self.wait, self.stale = path, wait, stale

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        t0 = time.time()
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, str(os.getpid()).encode())
                os.close(fd)
                return self
            except FileExistsError:
                if self._abandoned() or time.time() - self.path.stat().st_mtime > self.stale:
                    self.path.unlink(missing_ok=True)
                    continue
                if time.time() - t0 > self.wait:
                    raise RenderError(f"đang có việc Blender khác chạy (khoá {self.path})") from None
                time.sleep(2)

    def _abandoned(self) -> bool:
        """Tiến trình ghi khoá đã chết (vd người dùng ngắt việc xuất giữa chừng) nên không ai mở khoá nữa."""
        try:
            pid = int(self.path.read_text().strip())
        except (OSError, ValueError):
            return False
        return not is_alive(pid)

    def __exit__(self, *exc):
        self.path.unlink(missing_ok=True)


def _font() -> Path:
    """Phông chữ tên phòng trên ảnh cắt: DejaVu Sans đi kèm matplotlib (có đủ dấu tiếng Việt), như trên bản vẽ."""
    spec = importlib.util.find_spec("matplotlib")
    return Path(spec.origin).parent / "mpl-data" / "fonts" / "ttf" / "DejaVuSans.ttf"


def render(ifc: Path, views: list[str] | None = None, width: int = 1600, height: int = 1000, samples: int = 48,
           gltf: bool = True, out_dir: Path | None = None, threads: int = 4, timeout: float = 600,
           corner: str = CORNERS[0], extra: dict | None = None) -> list[Path]:
    """Render các góc `views`, nhìn từ phía `corner` (viewpoints.CORNERS); `extra` là tham số khác của scene.py."""
    ifc = ifc.resolve()
    if not ifc.exists():
        raise RenderError(f"không thấy file {ifc}")
    views = list(views or VIEWS)
    width, height = min(width, MAX_W), min(height, MAX_H)
    out_dir = (out_dir or ifc.parent / "render").resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    tex = ROOT / ".tools" / "textures"
    args = {
        "ifc": str(ifc), "out_dir": str(out_dir), "views": views, "width": width, "height": height,
        "samples": samples, "materials": str(MATERIALS), "threads": min(threads, 4),
        "textures": str(tex) if tex.exists() else None, "font": str(_font()), "corner": corner,
        "gltf": str(ifc.with_suffix(".glb")) if gltf else None,
        **(extra or {}),
    }
    cmd = [str(blender_exe()), "-b", "-t", str(min(threads, 4)), "--python-exit-code", "3",
           "--python", str(SCENE), "--", json.dumps(args, ensure_ascii=False)]
    log = out_dir / "blender.log"
    with _Lock(LOCK):
        for attempt in (1, 2):
            t0 = time.time()
            with log.open("w", encoding="utf-8", errors="replace") as fh:
                try:
                    proc = subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT, timeout=timeout,
                                          cwd=str(ROOT))
                    code = proc.returncode
                except subprocess.TimeoutExpired:
                    code = None
            text = log.read_text(encoding="utf-8", errors="replace")
            if code == 0 and "SCENE" in text and "XONG" in text:
                break
            reason = "quá thời gian" if code is None else f"mã thoát {code}"
            if attempt == 2:
                tail = "\n".join(text.splitlines()[-15:])
                raise RenderError(f"Blender lỗi ({reason}) sau 2 lần; xem {log}\n{tail}")
            time.sleep(3)
    outputs = [out_dir / image_name(v, corner) for v in views]
    if gltf:
        outputs.append(ifc.with_suffix(".glb"))
    missing = [p for p in outputs if not p.exists()]
    if missing:
        raise RenderError(f"Blender chạy xong nhưng thiếu file: {', '.join(map(str, missing))}")
    print(f"Render xong trong {time.time() - t0:.0f} s")
    return outputs
