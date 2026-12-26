"""独立生成四篇虚构论文的检查清单，所有异常均为有意设置。"""
from __future__ import annotations

import json
from pathlib import Path
import tempfile

from scripts.demo import write_json


def generate(folder):
    tables = {
        "工况.csv": "基线毫秒,本次毫秒,报告倍数,时间秒\n100,50,2,0\n90,30,4,0.1\n80,20,4,0.3\n",
        "标样.csv": "组分甲,组分乙,输入,响应\n25,75,1,3\n40,61,2,5.8\n",
        "问卷.csv": "组别,人数,百分数\n甲,10,25\n乙,30,70\n",
        "单题.csv": "题号,人数,均值\n甲,3,2.33\n乙,3,2.50\n",
        "模型.csv": "系数,标准误,t,p\n1,0.5,2,0.073\n1,0.5,3,0.013\n",
    }
    phrase = "地方档案中的桥梁维修支出按月份逐笔登记，年度汇总另列于卷末。"
    texts = {"档案.txt": "虚构档案摘录\n" + phrase, "论文.md": "## 一段虚构的论述\n" + phrase}
    for name, text in (tables | texts).items():
        (folder / name).write_text(text, encoding="utf-8")
    papers = [
        dict(id="E01", disciplines=["engineering"], field_checks=[
            dict(kind="speedup", path="工况.csv", where="表 1 耗时", range="A2:C4",
                 baseline="A", elapsed="B", reported="C", atol=0.005),
            dict(kind="sampling", path="工况.csv", where="方法节，固定采样", range="D2:D4",
                 time="D", interval=0.1, atol=0.001),
        ]),
        dict(id="S01", disciplines=["science"], field_checks=[
            dict(kind="balance", path="标样.csv", range="A2:B3", parts=["A", "B"], total=100, atol=0.01),
            dict(kind="calibration", path="标样.csv", range="C2:D3", x="C", y="D",
                 slope=2, intercept=1, atol=0.01),
        ]),
        dict(id="H01", disciplines=["humanities"], field_checks=[
            dict(kind="quote", where="脚注 1，正对照", path="档案.txt", quote="年度汇总另列于卷末。"),
            dict(kind="quote", where="脚注 2，改动一个字", path="档案.txt", quote="年度汇总另列于卷首。"),
            dict(kind="overlap", path="论文.md", other="档案.txt", min_chars=20),
        ]),
        dict(id="C01", disciplines=["social_science"], field_checks=[
            dict(kind="survey", path="问卷.csv", range="B2:C3", count="B", percent="C", total=40, digits=1),
            dict(kind="likert", path="单题.csv", range="B2:C3", n="B", mean="C", min=1, max=5, digits=2),
            dict(kind="regression", path="模型.csv", range="A2:D3", coef="A", se="B", t="C",
                 digits=3, p="D", df=10),
        ]),
    ]
    write_json(folder / "manifest.json", dict(papers=papers))


def run_field_demo(base: Path):
    import batch

    folder = base / "demo-fields"
    try:
        folder.mkdir()
    except FileExistsError:
        folder = Path(tempfile.mkdtemp(prefix="demo-fields-", dir=base))
    generate(folder)
    run, jobs = batch.run(folder / "manifest.json", folder / "results")
    report = json.loads((run / "fields.json").read_text(encoding="utf-8"))
    actual = {r["paper"]: [(c["task"]["kind"], c["flagged"]) for c in r["checks"]]
              for r in report["papers"]}
    expected = {
        "E01": [("speedup", 1), ("sampling", 1)],
        "S01": [("balance", 1), ("calibration", 1)],
        "H01": [("quote", 0), ("quote", 1), ("overlap", 1)],
        "C01": [("survey", 1), ("likert", 1), ("regression", 1)],
    }
    if jobs or report["summary"]["gaps"] or actual != expected:
        raise RuntimeError(f"学科演示未通过，请检查 {run}")
    link = run.relative_to(folder).as_posix()
    (folder / "README.md").write_text(
        "# 多学科合成演示\n\n四篇均为虚构材料。只查九种登记规则，共十项，其中一条直接引文完全吻合。"
        "其他九项各设置一处待核，包括一处可能合理的引文重合。\n\n"
        f"[逐项复核]({link}/学科复核.md) · [运行总览]({link}/核查总览.md) · [可修改清单](manifest.json)\n\n"
        "- E01 中 90 ÷ 30 得 3，表中写 4。最后两行相隔 0.2 秒，声明为 0.1 秒。\n"
        "- S01 中 40 + 61 得 101。按校准式应读 5，表中写 5.8。\n"
        "- H01 的第二条引文把卷末改成卷首。另有一段与档案重合，须人工确认是否规范引用。\n"
        "- C01 的 30/40 应为 75%。三人单题均值 2.50 对应非整数总分。第二行系数与标准误给出的 t 约为 2，表中写 3。\n",
        encoding="utf-8")
    print("PASS · 4 篇合成材料，9 种方法，10 项检查 →", folder / "README.md")
    return folder
