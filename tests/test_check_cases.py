"""Test cho scripts/check_cases.py.

    python -m unittest discover -s tests -v
"""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check_cases  # noqa: E402

try:
    import ifcopenshell  # noqa: F401
    HAS_IFC = True
except ImportError:
    HAS_IFC = False

GOOD = '''
[[ca]]
id = "01-nha"
ten = "Nhà"
loai = "nhà ở"
do_kho = 1
schema = "IFC4"
mo_ta = "Nhà 2 tầng"
kiem_tra = ["x"]
[ca.mong_doi]
ket_qua = "dung_mo_hinh"
so_tang = [2, 3]
cau_kien = { IfcWall = 4 }

[[ca]]
id = "02-bay"
ten = "Bẫy"
loai = "ca bẫy"
do_kho = 2
schema = "IFC4"
mo_ta = "Nhà 50 tầng trên đất 1 m²"
kiem_tra = ["x"]
[ca.mong_doi]
ket_qua = "hoi_lai"
xung_dot_toi_thieu = 1
'''


def run(text: str) -> list[str]:
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "cases.toml"
        p.write_text(text, encoding="utf-8")
        return check_cases.check(p)


class CheckCasesTest(unittest.TestCase):
    def test_real_file_is_valid(self):
        self.assertEqual(check_cases.check(check_cases.DEFAULT), [])

    def test_good_minimal(self):
        self.assertEqual(run(GOOD), [])

    def test_duplicate_id(self):
        errs = run(GOOD.replace('id = "02-bay"', 'id = "01-nha"'))
        self.assertTrue(any("trùng" in e for e in errs), errs)

    def test_bad_range(self):
        errs = run(GOOD.replace("so_tang = [2, 3]", "so_tang = [3, 2]"))
        self.assertTrue(any("so_tang" in e for e in errs), errs)

    def test_unknown_expect_key(self):
        errs = run(GOOD.replace("so_tang = [2, 3]", "so_tangg = [2, 3]"))
        self.assertTrue(any("trường lạ" in e for e in errs), errs)

    def test_trap_case_must_not_have_components(self):
        errs = run(GOOD.replace("xung_dot_toi_thieu = 1", "xung_dot_toi_thieu = 1\ncau_kien = { IfcWall = 1 }"))
        self.assertTrue(any("không được có cau_kien" in e for e in errs), errs)

    def test_missing_field(self):
        errs = run(GOOD.replace('mo_ta = "Nhà 2 tầng"\n', "", 1))
        self.assertTrue(any("mo_ta" in e for e in errs), errs)

    @unittest.skipUnless(HAS_IFC, "cần ifcopenshell (chạy bằng Python của Blender)")
    def test_class_not_in_schema(self):
        # IfcBearing chỉ có trong IFC 4.3, không có trong IFC4.
        errs = run(GOOD.replace("IfcWall = 4", "IfcBearing = 4"))
        self.assertTrue(any("IfcBearing" in e for e in errs), errs)
        ok = GOOD.replace("IfcWall = 4", "IfcBearing = 4").replace('schema = "IFC4"', 'schema = "IFC4X3_ADD2"', 1)
        self.assertEqual(run(ok), [])


if __name__ == "__main__":
    unittest.main()
