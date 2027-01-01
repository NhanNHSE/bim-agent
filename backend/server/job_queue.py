"""Hàng đợi việc nặng (thiết kế 3.5, 3.8): mỗi lúc chỉ một việc, mỗi việc một tiến trình con, trạng thái lưu trên đĩa.
Riêng việc nhẹ không gọi AI, không render (`LIGHT_JOBS`, chừng 10 giây) được chạy cạnh một việc nặng của dự án khác.

    du-an/<mã>/viec/001.json    {so, loai, tham_so, trang_thai, tao_luc, bat_dau, xong_luc, nhip, pid, thong_diep}
    du-an/<mã>/viec/001.log     đầu ra của tiến trình con (chi tiết kỹ thuật khi có lỗi)

trang_thai: cho → dang_chay → xong | tam_dung | loi | huy. Tiến trình con (job_worker.py) tự ghi nhịp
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

from backend.agent.session import replace_file
from backend.paths import ROOT

AGENT_JOBS = ("thiet_ke", "tiep", "sua_bang_loi", "tra_loi")
SIDE_JOBS = ("xuat", "render_goc")  # làm thêm đầu ra từ bản đã giao, không đổi thiết kế: không khoá việc sửa
LIGHT_JOBS = ("mo_ban", "sua_tay", "hoan_tac")  # dựng và kiểm tra bản có sẵn: không đợi dự án khác xuất hồ sơ
HEARTBEAT_S = 3.0  # tiến trình con ghi nhịp tim mỗi chừng này giây
HEARTBEAT_LOST_S = 20.0  # quá chừng này giây không có nhịp tim thì coi như tiến trình đã chết
ACTIVE = ("cho", "dang_chay")


def read_job(path: Path) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_job(path: Path, job: dict[str, Any]) -> None:
    """Ghi an toàn: file tạm rồi thay, đọc giữa chừng không bao giờ thấy file dở."""
    path = Path(path)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(job, ensure_ascii=False, indent=1), encoding="utf-8")
    replace_file(tmp, path)


def list_jobs(du_an_dir: Path) -> list[dict[str, Any]]:
    d = Path(du_an_dir) / "viec"
    out = []
    for f in sorted(d.glob("[0-9][0-9][0-9].json")) if d.exists() else []:
        try:
            out.append(read_job(f))
        except (OSError, json.JSONDecodeError):
            continue  # đang được ghi: lần đọc sau sẽ thấy
    return out


def add_job(du_an_dir: Path, loai: str, tham_so: dict[str, Any] | None = None) -> dict[str, Any]:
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


def requeue_stopped_export(du_an_dir: Path, phien_ban: int | None) -> None:
    """Lần xuất gần nhất của bản đang dùng bị ngừng giữa chừng (nhường bản sửa) mà bản sửa không thành: xuất lại."""
    lan = [v for v in list_jobs(du_an_dir) if v["loai"] == "xuat"
           and (v.get("tham_so") or {}).get("phien_ban") == phien_ban]
    if phien_ban and lan and lan[-1]["trang_thai"] in ("huy", "tam_dung"):
        add_job(du_an_dir, "xuat", {"phien_ban": phien_ban})


def kill_tree(p: subprocess.Popen) -> None:
    """Ngắt tiến trình việc cùng các tiến trình con của nó (lõi vẽ bản vẽ, Blender): Windows không tự ngắt con theo cha,
    để lại thì chúng chạy tiếp vài chục giây và giành máy với việc mới."""
    if sys.platform == "win32":
        r = subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        if r.returncode == 0:
            return
    if p.poll() is None:
        p.terminate()


class JobQueue:
    """Một luồng nền: chọn việc đang chờ lâu nhất (mọi dự án) mà chạy được ngay, chạy trong tiến trình con."""

    def __init__(self, root: Path, poll: float = 0.4):
        self.root = Path(root)
        self.poll = poll
        self._children: dict[Path, subprocess.Popen] = {}  # file việc → tiến trình con đang chạy
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None

    # ── vòng đời ──

    def start(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        now = time.time()
        for f in self.root.glob("*/viec/[0-9][0-9][0-9].json"):
            job = read_job(f)
            if job["trang_thai"] == "dang_chay" and now - (job.get("nhip") or 0) > HEARTBEAT_LOST_S:
                job.update(trang_thai="tam_dung", xong_luc=now,
                           thong_diep="Máy tắt hoặc máy chủ dừng khi việc đang chạy. Bấm Chạy tiếp để làm tiếp từ "
                                      "bước đã lưu.")
                write_job(f, job)
        self._thread = threading.Thread(target=self._loop, name="hang-doi", daemon=True)
        self._thread.start()

    def shutdown(self) -> None:
        """Tắt máy chủ: dừng tiến trình con đang chạy (việc thành tạm dừng khi mở lại, chạy tiếp được)."""
        self._stop.set()
        with self._lock:
            for p in self._children.values():
                if p.poll() is None:
                    p.terminate()
        if self._thread:
            self._thread.join(timeout=5)

    # ── điều khiển ──

    def stop(self, du_an_dir: Path) -> str:
        """Nút dừng: agent dừng ở lượt kế (cờ `dung`, đúng điều kiện dừng sẵn có); việc khác thì tắt hẳn; việc đang
        chờ thì huỷ. Trả lời nhắn cho người dùng."""
        du_an_dir = Path(du_an_dir)
        msg = "Không có việc nào đang chạy."
        for job in list_jobs(du_an_dir):
            f = du_an_dir / "viec" / f"{job['so']:03d}.json"
            if job["trang_thai"] == "cho":
                job.update(trang_thai="huy", xong_luc=time.time(), thong_diep="Đã huỷ trước khi chạy.")
                write_job(f, job)
                msg = "Đã huỷ việc đang chờ."
            elif job["trang_thai"] == "dang_chay":
                if job["loai"] in AGENT_JOBS:
                    (du_an_dir / "dung").write_text("", encoding="utf-8")
                    msg = "Agent sẽ dừng sau bước đang làm."
                else:
                    self._kill(f)
                    msg = "Đã dừng."
        return msg

    def stop_export(self, du_an_dir: Path) -> None:
        """Người dùng dựng bản sửa: ngừng xuất hồ sơ, ngừng render bản cũ của dự án này (sắp bị thay).
        Bản sửa không dựng được thì `requeue_stopped_export` xếp lại."""
        du_an_dir = Path(du_an_dir)
        for job in list_jobs(du_an_dir):
            f = du_an_dir / "viec" / f"{job['so']:03d}.json"
            if job["loai"] not in SIDE_JOBS or job["trang_thai"] not in ACTIVE:
                continue
            if job["trang_thai"] == "cho":
                job.update(trang_thai="huy", xong_luc=time.time(), thong_diep="Nhường chỗ cho bản sửa mới.")
                write_job(f, job)
                continue
            self._kill(f)

    def _kill(self, f: Path) -> None:
        with self._lock:
            p = self._children.get(f)
            if p and p.poll() is None:
                kill_tree(p)

    # ── luồng nền ──

    def _next_job(self) -> Path | None:
        """Việc chờ lâu nhất chạy được ngay: máy đang rảnh, hoặc là việc nhẹ và chỉ có một việc nặng của dự án khác
        đang chạy."""
        cho, chay = [], []
        for f in self.root.glob("*/viec/[0-9][0-9][0-9].json"):
            try:
                job = read_job(f)
            except (OSError, json.JSONDecodeError):
                continue
            # tiến trình con của lần chạy máy chủ trước còn nhịp tim thì cũng tính là đang chạy
            con_nhip = time.time() - (job.get("nhip") or 0) <= HEARTBEAT_LOST_S
            if f in self._children or (job["trang_thai"] == "dang_chay" and con_nhip):
                chay.append((f.parent, job["loai"]))
            elif job["trang_thai"] == "cho":
                cho.append((job["tao_luc"], f, job["loai"]))
        for _, f, loai in sorted(cho):
            if not chay or (loai in LIGHT_JOBS and len(chay) == 1 and chay[0][1] not in LIGHT_JOBS
                            and chay[0][0] != f.parent):
                return f
        return None

    def _launch(self, f: Path) -> None:
        job = read_job(f)
        job.update(trang_thai="dang_chay", bat_dau=time.time(), nhip=time.time(), thong_diep="")
        write_job(f, job)
        log = f.with_suffix(".log").open("ab")
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
        with self._lock:
            self._children[f] = subprocess.Popen([sys.executable, "-m", "backend.server.job_worker", str(f)], cwd=ROOT,
                                                 env=env,
                                                 stdout=log, stderr=subprocess.STDOUT, creationflags=flags)
        log.close()

    def _finish(self, f: Path) -> None:
        code = self._children[f].returncode
        job = read_job(f)
        if job["trang_thai"] == "dang_chay":  # tiến trình chết trước khi kịp ghi kết quả
            job.update(trang_thai="tam_dung" if code != 0 else "xong", xong_luc=time.time(),
                       thong_diep="Việc bị ngắt giữa chừng. Bấm Chạy tiếp để làm tiếp từ bước đã lưu."
                       if code != 0 else job.get("thong_diep", ""))
            write_job(f, job)
        with self._lock:
            del self._children[f]

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                for f in [f for f, p in self._children.items() if p.poll() is not None]:
                    self._finish(f)
                if (f := self._next_job()) is not None:
                    self._launch(f)
                    continue
            except Exception as e:  # luồng nền không được chết; ghi lại rồi thử vòng sau
                print(f"hàng đợi: {type(e).__name__}: {e}", file=sys.stderr)
            self._stop.wait(self.poll)
