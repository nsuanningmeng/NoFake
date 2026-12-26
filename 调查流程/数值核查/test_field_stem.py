"""工理科专项的已知关系、反例及覆盖边界。"""

import json
from types import SimpleNamespace
import unittest

from field_stem import run


SPEED = dict(kind="speedup", baseline="A", elapsed="B", reported="C", atol=0.005)
STEP = dict(kind="sampling", time="AA", interval=0.1, atol=0)
BALANCE = dict(kind="balance", parts=["A", "B"], total="C", atol=0)
CAL = dict(kind="calibration", x="A", y="B", slope=2, intercept=-1, atol=0.01)


def check(spec, **columns):
    result = run(spec, SimpleNamespace(columns=columns, first=7))
    json.dumps(result, allow_nan=False)
    return result


class StemTests(unittest.TestCase):
    def test_speedup_and_bad_times(self):
        result = check(SPEED, A=[2, 1, 2, 3, 0, 5], B=[1, 3, 4, 0, 1, 1], C=[2, 0.33, 2, 1, 0, -1])
        self.assertEqual((result["checked"], result["flagged"]), (3, 1))
        self.assertIn("C9", result["evidence"][0])
        self.assertIn("0.5", result["evidence"][0])
        self.assertIn("跳过 3 项", result["gaps"][0])

    def test_speedup_inclusive_tolerance(self):
        result = check(SPEED, A=[1, 1], B=[8, 8], C=[0.13, 0.13001])
        self.assertEqual(result["flagged"], 1)
        self.assertIn("C8", result["evidence"][0])
        self.assertFalse(result["gaps"])

    def test_adjacent_pairs_no_bridging_or_sorting(self):
        result = check(STEP, AA=[0.1, 0.2, 0.3, None, 0.5, 0.4, 0.4, 0.6])
        self.assertEqual((result["checked"], result["flagged"]), (5, 3))
        self.assertIn("AA11:AA12", result["evidence"][0])
        self.assertIn("跳过 2 项", result["gaps"][0])
        for series in ([], [0.1], [None, 0.2]):
            short = check(STEP, AA=series)
            self.assertEqual(short["checked"], 0)
            self.assertTrue(short["gaps"])

    def test_balance_column_and_constant(self):
        result = check(BALANCE, A=[0.1, 3], B=[0.2, 5], C=[0.3, 7])
        self.assertEqual((result["checked"], result["flagged"]), (2, 1))
        self.assertIn("C8", result["evidence"][0])
        result = check(BALANCE | dict(total=100), A=[20, 30, None], B=[80, 71, 100])
        self.assertEqual((result["checked"], result["flagged"]), (2, 1))
        self.assertIn("A9", result["gaps"][0])

    def test_calibration_negative_zero_and_relative_tolerance(self):
        result = check(CAL | dict(rtol=0.1), A=[-1, 0.5, 2, 3], B=[-3.31, 0.01, 3.31, 5.52])
        self.assertEqual((result["checked"], result["flagged"]), (4, 1))
        self.assertIn("B10", result["evidence"][0])

    def test_nonfinite_or_out_of_range_is_a_gap(self):
        result = check(CAL, A=[1e308, 2, None, 1, True], B=[0, float("inf"), 3, float("nan"), 1])
        self.assertEqual((result["checked"], result["flagged"]), (0, 0))
        self.assertTrue(result["gaps"])
        result = check(SPEED, A=[1e308, 1e-300], B=[1e-300, 1e308], C=[1, 1])
        self.assertEqual((result["checked"], result["flagged"]), (0, 0))
        self.assertIn("跳过 2 项", result["gaps"][0])

    def test_reporting_limit_does_not_change_counts(self):
        result = check(CAL, A=[0] * 21, B=[1] * 21)
        self.assertEqual((result["checked"], result["flagged"]), (21, 21))
        self.assertEqual(len(result["evidence"]), 20)
        self.assertIn("前 20", result["summary"])

    def test_invalid_configuration(self):
        bad = [
            {}, {"kind": "unknown"}, {"kind": "sampling", "time": "AA", "interval": 1},
            SPEED | dict(extra=1), SPEED | dict(reported="A"), SPEED | dict(elapsed="D"),
            STEP | dict(interval=0), STEP | dict(interval=False), STEP | dict(atol=-1),
            STEP | dict(rtol=1), STEP | dict(rtol=float("nan")), STEP | dict(time="aa"),
            BALANCE | dict(parts=["A"]), BALANCE | dict(parts="AB"), BALANCE | dict(total="B"),
            CAL | dict(slope=None), CAL | dict(intercept=float("inf")), CAL | dict(atol=10**400),
        ]
        for spec in bad:
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                check(spec, A=[1], B=[2], C=[3], AA=[4])


if __name__ == "__main__":
    unittest.main()
