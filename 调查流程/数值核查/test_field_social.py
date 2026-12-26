"""只用合成表格检查社科核查规则与舍入边界。"""

import json
import unittest
from types import SimpleNamespace

from field_social import run


SURVEY = dict(kind="survey", count="B", percent="C", total=40, digits=1)
LIKERT = dict(kind="likert", n="B", mean="C", min=1, max=5, digits=2)
REG = dict(kind="regression", coef="B", se="C", t="D", digits=3)
REG_P = dict(REG, p="E", df=10)


def block(*rows):
    return SimpleNamespace(first=8, columns=dict(zip("BCDE", zip(*rows))))


class SocialTest(unittest.TestCase):
    def verify(self, spec, data, checked, flagged, incomplete=False):
        r = run(spec, data)
        json.dumps(r, allow_nan=False)
        self.assertEqual((r["checked"], r["flagged"]), (checked, flagged), r)
        self.assertEqual(bool(r["gaps"]), incomplete, r)
        self.assertEqual(bool(r["evidence"]), bool(flagged), r)
        return r

    def test_survey_checks_rows_and_batch_separately(self):
        r = self.verify(SURVEY, block((10, 25), (30, 70)), 3, 1)
        self.assertIn("C9", r["evidence"][0])
        r = self.verify(SURVEY, block((10, 25), (20, 50)), 3, 1)
        self.assertIn("B8:B9", r["evidence"][0])

    def test_survey_rounding_and_scale(self):
        # 33.3 × 3 不必恰好为 100。文本百分数会由统一读取器除以 100。
        self.verify(dict(SURVEY, total=3, fraction=True), block(*[(1, 33.3 / 100)] * 3), 4, 0)
        self.verify(dict(SURVEY, total=8, digits=0), block((1, 12), (7, 88)), 3, 0)
        self.verify(dict(SURVEY, total=8, digits=0), block((1, 13), (7, 87)), 3, 0)

    def test_invalid_counts_exclude_batch_without_masking_other_rows(self):
        self.verify(SURVEY, block((10, 26), (-2, 7), (None, 0), (2.4, 6)), 1, 1, True)
        self.verify(SURVEY, block((10, None), (30, 75)), 2, 0, True)
        self.verify(SURVEY, block((10, 25.04), (30, 110)), 1, 0, True)

    def test_likert_integer_grid_and_bounds(self):
        r = self.verify(LIKERT, block((3, 2.33), (3, 2.50), (5, 5.20)), 3, 2)
        self.assertIn("C9", r["evidence"][0])
        self.assertIn("总分", r["evidence"][1])
        self.verify(LIKERT, block((1, 1), (1, 5), (8, 1.12), (8, 1.13)), 4, 0)
        self.verify(dict(LIKERT, min=-3), block((3, -2.33), (3, -2.50)), 2, 1)

    def test_regression_uses_joint_rounding_interval(self):
        # t=2 虽不等于 0.67/0.33，仍可对应 2/3 和 1/3 的舍入结果。
        self.verify(dict(REG, digits=2), block((.67, .33, 2), (-.67, .33, -2)), 2, 0)
        self.verify(REG, block((1, .5, 2), (-1, .5, 2)), 2, 1)
        self.verify(REG_P, block((1, .5, 2, .073), (1, .5, 3, .013)), 2, 1)

    def test_regression_two_sided_p_and_zero_crossing(self):
        data = block((-1, .5, -2, .07), (0, 1, 0, 1), (1, .5, 2, .04))
        r = self.verify(dict(REG_P, p_digits=2), data, 3, 1)
        self.assertIn("E10", r["evidence"][0])
        self.assertIn("双侧 P", r["evidence"][0])

    def test_invalid_cells_are_gaps(self):
        self.verify(REG_P, block((1, 0, 2, .073), (1, -1, 2, .073),
                                 (1, .5, 2, 1.5), (1, .5, 2, None)), 0, 0, True)
        self.verify(LIKERT, block((0, 1), (True, 1), (3.3, 2), (2, float("inf")),
                                  (None, 1), (2, float("nan")), (3, 2.333)), 0, 0, True)
        self.verify(LIKERT, SimpleNamespace(first=1, columns={"B": [], "C": []}), 0, 0, True)

    def test_reject_ambiguous_parameters(self):
        for spec in (dict(SURVEY, total=True), dict(SURVEY, total=0), dict(SURVEY, fraction="yes"),
                     dict(LIKERT, max=1), dict(LIKERT, min=1.5), dict(LIKERT, mean="B"),
                     dict(LIKERT, mean="AA"), dict(LIKERT, unknown=True),
                     dict(REG, digits=-1), dict(REG, digits=True), dict(REG, digits=13),
                     dict(REG, p="E"), dict(REG, df=10), dict(REG, p_digits=2), dict(REG_P, df=1.5)):
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                run(spec, block((1, 2, 3, 4)))

    def test_counts_include_rows_beyond_display_limit(self):
        data = block(*([(3, 2.5)] * 60 + [(None, None)] * 60))
        r = self.verify(LIKERT, data, 60, 60, True)
        self.assertIn("10 行", r["evidence"][-1])
        self.assertIn("10 行", r["gaps"][-1])


if __name__ == "__main__":
    unittest.main()
