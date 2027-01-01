"""Viết số kiểu Việt Nam (dấu phẩy thập phân) trong lời báo, bảng và bản vẽ. Mọi nơi in số cho người đọc dùng ở đây."""

from __future__ import annotations

import math


def _comma(text: str) -> str:
    return text.replace(".", ",")


def compact(x: float) -> str:
    """Như người ta gõ, không số 0 thừa: 0.2 → '0,2', 3.0 → '3'."""
    return _comma(f"{x:g}")


def rounded(x: float, digits: int = 2) -> str:
    """Làm tròn rồi viết gọn: 3.4 → '3,4', 3.456 → '3,46'."""
    return _comma(f"{round(x, digits):g}")


def trimmed(x: float, digits: int = 2) -> str:
    """Số lẻ cố định rồi bỏ số 0 thừa, không bao giờ viết dạng mũ: 16.155 → '16,16', 30.0 → '30'."""
    text = f"{x:.{digits}f}"
    return _comma(text.rstrip("0").rstrip(".") if "." in text else text)  # không có phần lẻ thì "500" giữ nguyên


def fixed(x: float, digits: int = 1) -> str:
    """Đủ số lẻ, giữ số 0: 57.7 → '57,7', 12 → '12,0'."""
    return _comma(f"{x:.{digits}f}")


def half_up(x: float, digits: int = 2) -> str:
    """Như `trimmed` nhưng nửa thì làm tròn lên (cách làm tròn quen dùng): 3.045 → '3,05', 88.0 → '88'."""
    return trimmed(math.floor(x * 10**digits + 0.5 + 1e-6) / 10**digits, digits)


def thousands(x: float, digits: int = 1) -> str:
    """Có dấu chấm ngăn hàng nghìn: 12345.6 → '12.345,6'."""
    return f"{x:,.{digits}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def metres(x: float, digits: int = 2) -> str:
    return fixed(x, digits) + " m"


def square_metres(x: float) -> str:
    return fixed(x, 1) + " m²"


def millimetres(x: float) -> str:
    """Số đo tính bằng mét, in ra milimét nguyên: 0.9 → '900 mm'."""
    return f"{round(x * 1000)} mm"
