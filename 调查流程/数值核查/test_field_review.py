"""清单、常规与学科任务分流、读表、退出码和合成演示的集成验证。"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from openpyxl import Workbook

import batch
import field_review
from inputs import plan, sha
from scripts.field_demo import run_field_demo


ROOT = Path(__file__).resolve().parents[2]


class FieldReviewTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name) / "核查 样本"
        self.base.mkdir()
        self.manifest = self.base / "清单.json"
        self.out = self.base / "输出"
        self.src = self.base / "档案.txt"
        self.src.write_text("第一行\n试验的记录分为三册。", encoding="utf-8")
        self.quote = dict(kind="quote", path=self.src.name, quote="记录分为三册")
        self.table = self.base / "时间.csv"
        self.table.write_text("时间,记录\n" + "".join(f"{i},{i*i+3}\n" for i in range(12)), encoding="utf-8")
        self.sampling = dict(kind="sampling", path=self.table.name, range="A2:A13",
                             time="A", interval=1, atol=0)

    def write(self, papers):
        data = dict(papers=papers, options=dict(rng_mode="quick"))
        self.manifest.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8-sig")
        return self.manifest

    def cli(self, tasks, code, **paper):
        self.write([dict(id="样例", field_checks=tasks, **paper)])
        proc = subprocess.run([sys.executable, "-B", "-X", "utf8", str(ROOT / "nofake.py"), "scan",
                               str(self.manifest), "--out", str(self.out)], cwd=self.base,
                              capture_output=True, encoding="utf-8")
        self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
        folder = Path(proc.stdout.strip().splitlines()[-1]).parent
        self.assertTrue((folder / "核查总览.md").is_file())
        self.assertFalse((folder / "随机数复核.md").exists())
        return json.loads((folder / "fields.json").read_text(encoding="utf-8"))

    def test_standalone_cli_flags_and_missing_are_distinct(self):
        tasks = [self.quote, dict(self.quote, quote="记录分为五册")]
        report = self.cli(tasks, 0)
        self.assertEqual(report["summary"], dict(papers=1, tasks=2, review=1, gaps=0))
        self.assertEqual(report["papers"][0]["disciplines"], ["humanities"])
        report = self.cli(tasks + [dict(self.quote, path="缺件.txt")], 2)
        self.assertEqual(report["summary"]["gaps"], 1)
        self.assertEqual(report["papers"][0]["checks"][-1]["checked"], 0)
        self.assertEqual(len(list(self.out.glob("run-*"))), 2)

    def test_declared_gaps_and_bad_rule_do_not_hide_other_checks(self):
        report = self.cli([self.sampling, dict(self.sampling, typo=1)], 2, gaps=["未提供附录"])
        self.assertEqual(report["summary"]["gaps"], 2)
        self.assertEqual([r["checked"] for r in report["papers"][0]["checks"]], [11, 0])

    def test_mixed_manifest_and_cached_numerical_jobs(self):
        papers = [dict(id="原有", files=[self.table.name]),
                  dict(id="交叉", disciplines=["engineering", "science"],
                       files=[self.table.name], field_checks=[self.sampling]),
                  dict(id="人文", field_checks=[self.quote])]
        folder, jobs = batch.run(self.write(papers), self.out)
        self.assertEqual(len(jobs), 3)
        self.assertEqual(set(jobs[-1]["papers"]), {"原有", "交叉"})
        text = (folder / "核查总览.md").read_text(encoding="utf-8")
        self.assertIn("2 篇进入常规", text)
        self.assertIn("1 个跨篇组合", text)
        self.assertTrue((folder / "专项复核.md").is_file())
        self.src.write_text("第四册记录", encoding="utf-8")
        new, cached = batch.run(self.manifest, self.out)
        self.assertTrue(all(j["reused"] for j in cached))
        self.assertEqual(json.loads((new / "run.json").read_text(encoding="utf-8"))["field_summary"]["review"], 1)

    def test_workbook_location_cache_and_table_bounds(self):
        wb = Workbook()
        ws = wb.active
        ws.title = "附录"
        ws.append(["标签", "参考", "响应"])
        ws.append(["甲", 1, 3])
        ws.append(["乙", 2, 6])
        ws.append(["丙", 4, "=B4*2+1"])
        wb.save(self.base / "标样.xlsx")
        wb.close()
        rule = dict(kind="calibration", path="标样.xlsx", sheet="附录", range="B2:C4",
                    x="B", y="C", slope=2, intercept=1, atol=0)
        report = self.cli([rule, dict(rule, range="B2:C5"), dict(rule, sheet="不存在")], 2)
        first, bad_range, bad_sheet = report["papers"][0]["checks"]
        self.assertEqual((first["checked"], first["flagged"]), (2, 1))
        self.assertIn("C3", first["evidence"][0])
        self.assertIn("C4", first["gaps"][0])
        for item in (bad_range, bad_sheet):
            self.assertTrue(item["gaps"])
            self.assertEqual(item["checked"], 0)

    def test_version_mismatch_affects_every_reference(self):
        wrong = dict(path=self.table.name, sha256="0"*64)
        papers = [dict(id="A", files=[wrong]), dict(id="B", field_checks=[self.sampling])]
        _, normalized = plan(self.write(papers))
        result = field_review.evaluate(normalized, 100)[0]["checks"][0]
        self.assertEqual(result["checked"], 0)
        self.assertIn("SHA-256", result["gaps"][0])
        ok = dict(self.quote, sha256=sha(self.src))
        report = self.cli([ok, dict(kind="overlap", path="乙.txt", other=self.src.name,
                                    other_sha256="0"*64)], 2)
        self.assertTrue(all(not c["checked"] for c in report["papers"][0]["checks"]))

    def test_source_changes_during_scan_prevent_publication(self):
        original = field_review.evaluate

        def changed(*args):
            results = original(*args)
            self.src.write_text("修订", encoding="utf-8")
            return results

        with patch.object(field_review, "evaluate", changed), self.assertRaisesRegex(ValueError, "变更"):
            batch.run(self.write([dict(id="A", field_checks=[self.quote])]), self.out)
        self.assertFalse(list(self.out.glob("run-*")))

    def test_invalid_manifest(self):
        for fields in (dict(disciplines=["other"]), dict(disciplines=["science"]*2),
                       dict(field_checks=[]), dict(field_checks=[self.quote]*2),
                       dict(field_checks=[dict(self.quote, path="https://example.org/档案.txt")]),
                       dict(field_checks=[dict(self.quote, kind="other")]),
                       dict(field_checks=[dict(self.sampling, range="A3")])):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                plan(self.write([dict(id="A", **fields)]))
        with self.assertRaisesRegex(ValueError, "常规数值筛查"):
            plan(self.write([dict(id="A", files=[self.table.name],
                                  audit=dict(checks=[dict(left={}, right={"paper": "B"})])),
                             dict(id="B", field_checks=[self.quote])]))

    def test_full_field_demo(self):
        folder = run_field_demo(self.base)
        self.assertTrue((folder / "README.md").is_file())
        report, = (folder / "results").glob("run-*/学科复核.md")
        text = report.read_text(encoding="utf-8")
        for _, method in field_review.METHODS.values():
            self.assertIn(method, text)


if __name__ == "__main__":
    unittest.main()
