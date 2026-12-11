"""Phiên làm việc của agent: một thư mục trên đĩa, ghi lại mọi thứ để xem lại và chạy tiếp được.

    out/phien/<ngày-giờ>/
        mo-ta.txt        lời mô tả gốc
        v001.json ...    các phiên bản bản thiết kế, không bao giờ ghi đè (thiết kế 3.3)
        ifc/v001.ifc     mô hình dựng từ từng phiên bản
        xem/v001/        ảnh xem trước
        nhat-ky.jsonl    nhật ký công cụ: mỗi lần gọi một dòng, kèm chi tiết lỗi kỹ thuật
        state.json       trạng thái (yêu cầu, kết quả kiểm tra, điểm ảnh, lịch sử trò chuyện, kết thúc)
"""

from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Any

VERSION_RE = re.compile(r"^v(\d{3,})\.json$")
LOG_LIMIT = 4000  # ký tự tối đa của đối số/kết quả ghi vào nhật ký


def _clip(value: Any) -> Any:
    text = json.dumps(value, ensure_ascii=False, default=str)
    return value if len(text) <= LOG_LIMIT else text[:LOG_LIMIT] + "…"


class Session:
    def __init__(self, directory: Path):
        self.dir = Path(directory)
        state = self.dir / "state.json"
        self.data: dict[str, Any] = json.loads(read_text_retry(state)) if state.exists() else {}

    @classmethod
    def create(cls, root: Path, mo_ta: str) -> Session:
        root.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        for k in range(1, 1000):
            d = root / (stamp if k == 1 else f"{stamp}-{k}")
            try:
                d.mkdir()
                break
            except FileExistsError:
                continue
        (d / "mo-ta.txt").write_text(mo_ta, encoding="utf-8")
        s = cls(d)
        s.save()
        return s

    @classmethod
    def at(cls, directory: Path, mo_ta: str) -> Session:
        """Phiên ở đúng thư mục cho trước (bộ chấm): đã có thì mở để chạy tiếp, chưa có thì tạo."""
        directory = Path(directory)
        if (directory / "mo-ta.txt").exists():
            return cls.open(directory)
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "mo-ta.txt").write_text(mo_ta, encoding="utf-8")
        s = cls(directory)
        s.save()
        return s

    @classmethod
    def open(cls, directory: Path) -> Session:
        if not (Path(directory) / "mo-ta.txt").exists():
            raise FileNotFoundError(f"không phải thư mục phiên làm việc: {directory}")
        return cls(directory)

    @property
    def mo_ta(self) -> str:
        return (self.dir / "mo-ta.txt").read_text(encoding="utf-8")

    # ── phiên bản ──

    @property
    def latest(self) -> int | None:
        nums = [int(m.group(1)) for p in self.dir.glob("v*.json") if (m := VERSION_RE.match(p.name))]
        return max(nums) if nums else None

    def save_version(self, design: dict[str, Any]) -> int:
        n = (self.latest or 0) + 1
        while True:
            try:
                with (self.dir / f"v{n:03d}.json").open("x", encoding="utf-8") as fh:  # "x": không bao giờ đè
                    json.dump(design, fh, ensure_ascii=False, indent=2)
                return n
            except FileExistsError:
                n += 1

    def version(self, n: int) -> dict[str, Any]:
        return json.loads((self.dir / f"v{n:03d}.json").read_text(encoding="utf-8"))

    # ── nhật ký, trạng thái ──

    def log(self, tool: str, args: Any, result: Any, detail: str | None = None) -> None:
        row = {"thoi_gian": time.strftime("%Y-%m-%d %H:%M:%S"), "cong_cu": tool, "doi_so": _clip(args),
               "ket_qua": _clip(result)}
        if detail:
            row["chi_tiet"] = detail
        with (self.dir / "nhat-ky.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")

    def save(self) -> None:
        """Ghi state.json an toàn: ghi file tạm rồi thay, máy tắt giữa chừng không làm hỏng trạng thái cũ."""
        tmp = self.dir / "state.json.tmp"
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        replace_file(tmp, self.dir / "state.json")


def read_text_retry(path: Path, wait_s: float = 5.0) -> str:
    """Đọc file văn bản, đợi khi Windows tạm từ chối vì tiến trình khác đang thay file đó (agent ghi state.json đúng
    lúc giao diện web đọc). Hết thời gian đợi thì báo lỗi như bình thường."""
    deadline = time.monotonic() + wait_s
    while True:
        try:
            return path.read_text(encoding="utf-8")
        except PermissionError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.02)


def replace_file(tmp: Path, target: Path, wait_s: float = 5.0) -> None:
    """os.replace, nhưng đợi khi file đích đang được tiến trình khác đọc (Windows từ chối thay file đang mở: giao diện
    web đọc state.json đúng lúc agent ghi). Hết thời gian đợi thì báo lỗi như os.replace."""
    deadline = time.monotonic() + wait_s
    while True:
        try:
            os.replace(tmp, target)
            return
        except PermissionError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.02)
