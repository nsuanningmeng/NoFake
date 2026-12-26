"""合成文字和文件，仅在临时目录测试。"""

import json
from pathlib import Path
import random
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import pymupdf

import field_text as ft


class TextTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.base = Path(root.name)

    def text(self, name, value):
        path = self.base / name
        path.write_text(value, encoding="utf-8-sig")
        return str(path)

    def pdf(self, *pages):
        path = self.base / "来源.pdf"
        with pymupdf.open() as pdf:
            for text in pages:
                page = pdf.new_page()
                if text:
                    page.insert_text((40, 60), text)
            pdf.save(path)
        return str(path)

    def test_utf8_quote(self):
        path = self.text("档案.md", "首行\n\n甲：cafe\u0301 的\n支出。\n")
        spec = dict(kind="quote", path=path, quote="café的支出。")
        result = ft.run(spec)
        self.assertEqual((result["checked"], result["flagged"], result["gaps"]), (1, 0, []))
        self.assertIn("第 3–4 行", result["evidence"][0])
        for spelling in ["Café的支出。", "café的支出，"]:
            self.assertEqual(ft.run(dict(spec, quote=spelling))["flagged"], 1)

    def test_pdf_page_priority_and_missing_layers(self):
        path = self.pdf("The same first phrase.", "", "Only here. The same first phrase.")
        spec = dict(kind="quote", path=path, quote="The same first phrase.", page=3)
        result = ft.run(spec)
        self.assertIn("第 3 页", result["evidence"][0])
        self.assertIn("第 2 页", result["gaps"][0])
        self.assertEqual(result["flagged"], 0)
        different = ft.run(dict(spec, quote="Only here.", page=1))
        self.assertEqual((different["checked"], different["flagged"]), (1, 1))
        self.assertIn("第 3 页", different["evidence"][0])
        for number in (2, 4):
            other = ft.run(dict(spec, quote="Only here.", page=number))
            self.assertEqual((other["checked"], other["flagged"]), (0, 0))
            self.assertIn("第 3 页", other["evidence"][0])
            self.assertTrue(other["gaps"])
        empty = ft.run(dict(spec, path=self.pdf(""), page=1))
        self.assertEqual((empty["checked"], empty["flagged"]), (0, 0))
        self.assertTrue(empty["gaps"])

    def test_incomplete_sources_are_not_negative_matches(self):
        path = self.pdf("Available text", "", "Last line")
        spec = dict(kind="quote", path=path, quote="Unavailable")
        for options in ({}, {"page": 2}, {"page": 4}):
            result = ft.run(spec | options)
            self.assertEqual((result["checked"], result["flagged"]), (0, 0))
            self.assertTrue(result["gaps"])
        result = ft.run(dict(spec, page=3))
        self.assertEqual((result["checked"], result["flagged"]), (1, 1))
        self.assertTrue(result["gaps"])
        with patch.object(ft, "_CHARS", 9):
            for page in (1, 3):
                result = ft.run(dict(spec, page=page))
                self.assertEqual((result["checked"], result["flagged"]), (0, 0))
                self.assertTrue(result["gaps"])
            found = ft.run(dict(spec, quote="Available"))
            self.assertEqual((found["checked"], found["flagged"]), (1, 0))
        with patch.object(ft, "_PAGES", 1):
            result = ft.run(dict(spec, page=3))
            self.assertEqual((result["checked"], result["flagged"]), (0, 0))
            self.assertTrue(result["gaps"])

    def test_never_join_pdf_pages(self):
        path = self.pdf("abcdefghi", "JKLMNOPQR")
        self.assertEqual(ft.run(dict(kind="quote", path=path, quote="ghiJKL"))["flagged"], 1)
        text = self.text("文本.txt", "fghiJKLM")
        for a, b in ((text, path), (path, text)):
            result = ft.run(dict(kind="overlap", path=a, other=b, min_chars=8))
            self.assertEqual(result["flagged"], 0)
            self.assertFalse(result["gaps"])

    def test_docx(self):
        path = self.base / "正文.docx"
        with ZipFile(path, "w") as archive:
            archive.writestr("word/document.xml", """
            <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
              <w:body>
                <w:p><w:r><w:t>一</w:t></w:r></w:p>
                <w:p><w:r><w:t>合</w:t></w:r><w:del><w:r><w:t>删</w:t></w:r></w:del>
                     <w:r><w:t>并</w:t></w:r></w:p>
                <w:p><w:r><w:t>正文</w:t></w:r></w:p>
              </w:body>
            </w:document>""")
        result = ft.run(dict(kind="quote", path=str(path), quote="合并正文"))
        self.assertEqual(result["flagged"], 0)
        self.assertIn("第 2–3 段", result["evidence"][0])

    def test_maximal_matches_and_privacy(self):
        phrase = "这段人工生成的文字不应整段出现在核查记录中"
        a = self.text("甲.txt", "前言\n" + phrase + "\n在甲文记载")
        b = self.text("乙.md", "异\n\n" + phrase + "\n另见。" + phrase)
        spec = dict(kind="overlap", path=a, other=b, min_chars=8)
        result = ft.run(spec)
        self.assertEqual(result["checked"], len(phrase) + 7 - 8 + 1)
        self.assertEqual(result["flagged"], 1)
        self.assertFalse(result["gaps"])
        evidence = result["evidence"][0]
        self.assertIn(f"连续 {len(phrase)} 字符", evidence)
        self.assertIn("甲文第 2 行", evidence)
        self.assertIn("乙文第 3 行", evidence)
        self.assertNotIn(phrase, json.dumps(result, ensure_ascii=False))
        short = ft.run(dict(spec, min_chars=100))
        self.assertEqual(short["checked"], 0)
        self.assertTrue(short["gaps"])

    def test_limits(self):
        a = self.text("甲.txt", "a" * 20)
        b = self.text("乙.txt", "a" * 8)
        with patch.object(ft, "_CHARS", 15), patch.object(ft, "_EXAMPLES", 2):
            result = ft.run(dict(kind="overlap", path=a, other=b, min_chars=8))
        self.assertEqual((result["checked"], result["flagged"]), (8, 8))
        self.assertEqual(len(result["evidence"]), 2)
        self.assertEqual(len(result["gaps"]), 2)

    def test_no_coverage(self):
        for name in ["空.txt", "损坏.md", "损坏.pdf", "损坏.docx"]:
            path = self.base / name
            path.write_bytes(b"" if "空" in name else b"\xff\xff")
            result = ft.run(dict(kind="quote", path=str(path), quote="字"))
            self.assertEqual(result["checked"], 0)
            self.assertTrue(result["gaps"])

    def test_strict_parameters(self):
        path = self.text("甲.txt", "测试")
        quote = dict(kind="quote", path=path, quote="字")
        overlap = dict(kind="overlap", path=path, other="other.txt")
        for extra in (dict(page=1), dict(quote="！"), dict(quote="字" * 4097),
                      dict(other="x.md"), dict(path="x.csv"), dict(path="x.pdf", page=True)):
            with self.assertRaises(ValueError):
                ft.run(quote | extra)
        for extra in (dict(min_chars=7), dict(min_chars=True), dict(min_chars=257),
                      dict(min_chars=8.0), dict(quote="字"), dict(other=path), dict(other=None)):
            with self.assertRaises(ValueError):
                ft.run(overlap | extra)

    def test_compare_with_exhaustive_search(self):
        # 对随机短串穷举所有无法左右扩展的片段，并核对乙文首个定位。
        rng = random.Random(1729)
        for _ in range(200):
            a, *b = ["".join(rng.choices("abc", k=17)) for _ in range(3)]
            states = ft._index([ft._Part(s, [0], "行", None) for s in b])
            actual = list(ft._segments(a, states, 3))
            expected = []
            for stop in range(3, len(a) + 1):
                for start in range(stop - 2):
                    piece = a[start:stop]
                    if not any(piece in s for s in b):
                        continue
                    if stop == len(a) or not any(a[start:stop + 1] in s for s in b):
                        first = next((i, s.find(piece) + len(piece)) for i, s in enumerate(b) if piece in s)
                        expected.append((stop, len(piece), first))
                    break
            self.assertEqual(actual, expected)


if __name__ == "__main__":
    unittest.main()
