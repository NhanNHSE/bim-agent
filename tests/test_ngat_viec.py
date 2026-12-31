"""Ngắt một việc đang chạy: tiến trình con cũng phải dừng, và khoá Blender bỏ lại không chặn lần render sau."""

from __future__ import annotations

import os
import subprocess
import sys
import time

from bim_agent.render.runner import _Lock, con_song
from bim_agent.web.hang_doi import _ngat_ca_cay

CHA = ("import subprocess, sys, time; p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); "
       "print(p.pid, flush=True); time.sleep(60)")


def test_stopping_a_job_stops_its_children():
    p = subprocess.Popen([sys.executable, "-c", CHA], stdout=subprocess.PIPE, text=True)
    con = int(p.stdout.readline())
    try:
        assert con_song(con)
        _ngat_ca_cay(p)
        assert p.wait(10) != 0
        if sys.platform == "win32":
            het = time.time() + 10
            while con_song(con) and time.time() < het:
                time.sleep(0.05)
            assert not con_song(con)
    finally:
        if con_song(con):
            os.kill(con, 9)


def test_lock_left_by_a_dead_process_is_taken_over(tmp_path):
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    f = tmp_path / ".blender.lock"
    f.write_text(str(p.pid))
    t0 = time.time()
    with _Lock(f, wait=5):
        assert f.read_text() == str(os.getpid())
    assert time.time() - t0 < 2 and not f.exists()
    assert con_song(os.getpid())
