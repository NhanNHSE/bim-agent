"""Hàng đợi việc nặng (thiết kế 3.5, 3.8): mỗi lúc chỉ một việc, mỗi việc một tiến trình con, trạng thái lưu trên đĩa.

    du-an/<mã>/viec/001.json    {so, loai, tham_so, trang_thai, tao_luc, bat_dau, xong_luc, nhip, pid, thong_diep}
    du-an/<mã>/viec/001.log     đầu ra của tiến trình con (chi tiết kỹ thuật khi có lỗi)

trang_thai: cho → dang_chay → xong | tam_dung | loi | huy. Tiến trình con (`python -m bim_agent.web.viec`) tự ghi nhịp
tim mỗi vài giây và tự ghi kết quả; máy chủ chỉ ghi file việc khi xếp việc, khi bắt đầu và khi tiến trình chết mà chưa
kịp ghi. Nhờ vậy tắt máy chủ hay đóng trang không mất gì: mở lại thì việc đang chạy mà mất nhịp tim thành "tạm dừng".
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

from bim_agent.agent.session import replace_file

LOAI_AGENT = ("thiet_ke", "tiep", "sua_bang_loi", "tra_loi")
NHIP_GIAY = 3.0  # tiến trình con ghi nhịp tim mỗi chừng này giây
MAT_NHIP = 20.0  # quá chừng này giây không có nhịp tim thì coi như tiến trình đã chết
HOAT_DONG = ("cho", "dang_chay")
ROOT = Path(__file__).resolve().parents[2]


def doc_viec(path: Path) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def ghi_viec(path: Path, job: dict[str, Any]) -> None:
    """Ghi an toàn: file tạm rồi thay, đọc giữa chừng không bao giờ thấy file dở."""
    path = Path(path)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(job, ensure_ascii=False, indent=1), encoding="utf-8")
    replace_file(tmp, path)


def danh_sach_viec(du_an_dir: Path) -> list[dict[str, Any]]:
    d = Path(du_an_dir) / "viec"
    out = []
    for f in sorted(d.glob("[0-9][0-9][0-9].json")) if d.exists() else []:
        try:
            out.append(doc_viec(f))
        except (OSError, json.JSONDecodeError):
            continue  # đang được ghi: lần đọc sau sẽ thấy
    return out


def them_viec(du_an_dir: Path, loai: str, tham_so: dict[str, Any] | None = None) -> dict[str, Any]:
    d = Path(du_an_dir) / "viec"
    d.mkdir(parents=True, exist_ok=True)
    n = len(list(d.glob("[0-9][0-9][0-9].json"))) + 1
    while True:
        f = d / f"{n:03d}.json"
        job = {"so": n, "loai": loai, "tham_so": tham_so or {}, "trang_thai": "cho", "tao_luc": time.time(),
               "bat_dau": None, "xong_luc": None, "nhip": None, "pid": None, "thong_diep": ""}
        try:
            with f.open("x", encoding="utf-8") as fh:  # "x": hai bên cùng xếp việc không đè nhau
                json.dump(job, fh, ensure_ascii=False, indent=1)
            return job
        except FileExistsError:
            n += 1


class HangDoi:
    """Một luồng nền: chọn việc đang chờ lâu nhất (mọi dự án), chạy trong tiến trình con, đợi xong rồi chọn việc kế."""

    def __init__(self, root: Path, poll: float = 0.4):
        self.root = Path(root)
        self.poll = poll
        self.proc: subprocess.Popen | None = None
        self.job_file: Path | None = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None

    # ── vòng đời ──

    def khoi_dong(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        now = time.time()
        for f in self.root.glob("*/viec/[0-9][0-9][0-9].json"):
            job = doc_viec(f)
            if job["trang_thai"] == "dang_chay" and now - (job.get("nhip") or 0) > MAT_NHIP:
                job.update(trang_thai="tam_dung", xong_luc=now,
                           thong_diep="Máy tắt hoặc máy chủ dừng khi việc đang chạy. Bấm Chạy tiếp để làm tiếp từ "
                                      "bước đã lưu.")
                ghi_viec(f, job)
        self._thread = threading.Thread(target=self._vong, name="hang-doi", daemon=True)
        self._thread.start()

    def tat(self) -> None:
        """Tắt máy chủ: dừng tiến trình con đang chạy (việc thành tạm dừng khi mở lại, chạy tiếp được)."""
        self._stop.set()
        with self._lock:
            if self.proc and self.proc.poll() is None:
                self.proc.terminate()
        if self._thread:
            self._thread.join(timeout=5)

    # ── điều khiển ──

    def dung(self, du_an_dir: Path) -> str:
        """Nút dừng: agent dừng ở lượt kế (cờ `dung`, đúng điều kiện dừng sẵn có); việc khác thì tắt hẳn; việc đang
        chờ thì huỷ. Trả lời nhắn cho người dùng."""
        du_an_dir = Path(du_an_dir)
        msg = "Không có việc nào đang chạy."
        for job in danh_sach_viec(du_an_dir):
            f = du_an_dir / "viec" / f"{job['so']:03d}.json"
            if job["trang_thai"] == "cho":
                job.update(trang_thai="huy", xong_luc=time.time(), thong_diep="Đã huỷ trước khi chạy.")
                ghi_viec(f, job)
                msg = "Đã huỷ việc đang chờ."
            elif job["trang_thai"] == "dang_chay":
                if job["loai"] in LOAI_AGENT:
                    (du_an_dir / "dung").write_text("", encoding="utf-8")
                    msg = "Agent sẽ dừng sau bước đang làm."
                else:
                    with self._lock:
                        if self.proc and self.job_file == f and self.proc.poll() is None:
                            self.proc.terminate()
                    msg = "Đã dừng."
        return msg

    def dang_chay(self) -> Path | None:
        return self.job_file if self.proc else None

    # ── luồng nền ──

    def _cho_lau_nhat(self) -> Path | None:
        best = None
        for f in self.root.glob("*/viec/[0-9][0-9][0-9].json"):
            try:
                job = doc_viec(f)
            except (OSError, json.JSONDecodeError):
                continue
            if job["trang_thai"] == "dang_chay" and time.time() - (job.get("nhip") or 0) <= MAT_NHIP:
                return None  # tiến trình con của lần chạy máy chủ trước vẫn sống: đợi nó xong
            if job["trang_thai"] == "cho" and (best is None or job["tao_luc"] < best[0]):
                best = (job["tao_luc"], f)
        return best[1] if best else None

    def _bat_dau(self, f: Path) -> None:
        job = doc_viec(f)
        job.update(trang_thai="dang_chay", bat_dau=time.time(), nhip=time.time(), thong_diep="")
        ghi_viec(f, job)
        log = f.with_suffix(".log").open("ab")
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
        with self._lock:
            self.proc = subprocess.Popen([sys.executable, "-m", "bim_agent.web.viec", str(f)], cwd=ROOT, env=env,
                                         stdout=log, stderr=subprocess.STDOUT, creationflags=flags)
            self.job_file = f
        log.close()

    def _xong(self) -> None:
        assert self.proc is not None and self.job_file is not None
        code = self.proc.returncode
        job = doc_viec(self.job_file)
        if job["trang_thai"] == "dang_chay":  # tiến trình chết trước khi kịp ghi kết quả
            job.update(trang_thai="tam_dung" if code != 0 else "xong", xong_luc=time.time(),
                       thong_diep="Việc bị ngắt giữa chừng. Bấm Chạy tiếp để làm tiếp từ bước đã lưu."
                       if code != 0 else job.get("thong_diep", ""))
            ghi_viec(self.job_file, job)
        with self._lock:
            self.proc, self.job_file = None, None

    def _vong(self) -> None:
        while not self._stop.is_set():
            try:
                if self.proc is not None:
                    if self.proc.poll() is not None:
                        self._xong()
                        continue
                else:
                    f = self._cho_lau_nhat()
                    if f is not None:
                        self._bat_dau(f)
                        continue
            except Exception as e:  # luồng nền không được chết; ghi lại rồi thử vòng sau
                print(f"hàng đợi: {type(e).__name__}: {e}", file=sys.stderr)
            self._stop.wait(self.poll)
