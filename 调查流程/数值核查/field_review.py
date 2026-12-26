"""按论文声明分派学科专项。只核清单列出的材料，结果与数值筛查分开计量。"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path

from openpyxl.utils import get_column_letter, range_boundaries

from inputs import SUFFIXES, _file, dump, fingerprint
from readers import read_tables


# 学科用于提示核查思路。实际调用取决于声明与证据类型，允许跨学科组合。
PROFILES = {
    "engineering": ("工科", "核对工况、负载、计时边界、仪器时钟和重复试验。"),
    "science": ("理科", "核对单位、系统边界、独立标样、测量误差和模型适用域。"),
    "humanities": ("人文", "回原页核版本、出处、译文、上下文及共同来源。"),
    "social_science": ("社会科学", "核对有效分母、抽样权重、量表编码、模型与标准误口径。"),
    "medicine": ("医学与生命科学", "沿用图像配准、原表复算、样本身份与共同对照核查流程。"),
}
METHODS = {
    "speedup": ("engineering", "加速比"),
    "sampling": ("engineering", "采样间隔"),
    "balance": ("science", "组分与总量"),
    "calibration": ("science", "线性校准"),
    "quote": ("humanities", "直接引文定位"),
    "overlap": ("humanities", "连续文字重合"),
    "survey": ("social_science", "分类人数与百分比"),
    "likert": ("social_science", "整数单题均值"),
    "regression": ("social_science", "回归表一致性"),
}


def catalog():
    for key, (name, hint) in PROFILES.items():
        methods = [f"{k}（{v[1]}）" for k, v in METHODS.items() if v[0] == key]
        print(f"{name} [{key}]  {hint}\n  " + "、".join(methods or ["原有 files / figures / audit"]))
    print("同一论文可组合多类检查。示例见 nofake.py demo --fields 和 调查流程/多学科核查.md")


def _required_string(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} 须为非空字符串")
    return value


def _source(base, spec, key):
    name = _required_string(spec.pop(key, None), key)
    if "\x00" in name or name.replace("\\", "/").startswith("//") or "://" in name:
        raise ValueError(f"{key} 必须指向本地文件")
    item = {"path": name}
    digest = "sha256" if key == "path" else "other_sha256"
    if digest in spec:
        value = _required_string(spec.pop(digest), digest)
        if not re.fullmatch(r"[0-9a-fA-F]{64}", value):
            raise ValueError(f"{digest} 格式无效")
        item["sha256"] = value
    return _file(base, item)


def _prepare_check(item, base):
    if not isinstance(item, dict):
        raise ValueError("field_checks 的每一项须为对象")
    spec = item.copy()
    kind = _required_string(spec.pop("kind", None), "kind")
    if kind not in METHODS:
        raise ValueError(f"未知学科检查 {kind}，运行 nofake.py fields 查看清单")
    check = dict(kind=kind)
    if "where" in spec:
        check["where"] = _required_string(spec.pop("where"), "where")
    check["path"] = _source(base, spec, "path")
    if kind == "overlap":
        check["other"] = _source(base, spec, "other")
    if kind not in ("quote", "overlap"):
        name = Path(check["path"]["path"]).name
        if not name.lower().endswith(SUFFIXES):
            raise ValueError(f"{kind} 须指定支持的表格文件")
        default = name if name.lower().endswith((".csv", ".tsv", ".gz")) else None
        check["sheet"] = _required_string(spec.pop("sheet", default), "sheet")
        region = _required_string(spec.pop("range", None), "range").upper()
        if not re.fullmatch(r"[A-Z]{1,3}[1-9]\d{0,8}:[A-Z]{1,3}[1-9]\d{0,8}", region):
            raise ValueError("range 须为 A2:D20 形式，不含表头")
        check["range"] = region
    check["parameters"] = spec
    dump(check)  # 拒绝 NaN 和 Infinity
    return check


def prepare(entry, base):
    profiles = entry.get("disciplines", [])
    if "disciplines" in entry and (
        not isinstance(profiles, list) or not profiles
        or any(not isinstance(p, str) or p not in PROFILES for p in profiles)
        or len(set(profiles)) != len(profiles)
    ):
        raise ValueError("disciplines 须为非空、无重复的学科列表，可选 " + ", ".join(PROFILES))
    checks = entry.get("field_checks", [])
    if "field_checks" in entry and (not isinstance(checks, list) or not checks):
        raise ValueError("field_checks 须为非空数组")
    tasks = [_prepare_check(item, base) for item in checks]
    if len(set(map(fingerprint, tasks))) != len(tasks):
        raise ValueError(f"{entry['id']} 的学科检查重复")
    if not profiles:
        profiles = list(dict.fromkeys(METHODS[t["kind"]][0] for t in tasks))
    return dict(disciplines=profiles, field_checks=tasks)


def reconcile_sources(papers):
    """同一原件在清单中重复引用时，版本不符会影响全部相关检查。"""
    by_path = {}
    for paper in papers:
        sources = paper["files"] + paper.get("figures", [])
        if "summary" in paper:
            sources.append(paper["summary"])
        for task in paper.get("field_checks", []):
            sources.extend(task[k] for k in ("path", "other") if k in task)
        for source in sources:
            by_path.setdefault(Path(source["path"]), []).append(source)
    for group in by_path.values():
        if len({s.get("sha256") for s in group}) > 1:
            raise ValueError(f"核版期间原件发生变化，请重新登记 {group[0]['path']}")
        error = next((s["error"] for s in group if "error" in s), None)
        if error:
            for source in group:
                source.setdefault("error", error)


def needs_numeric(paper):
    """只有明确登记了专项且没有常规材料的论文，才跳过原表和随机数任务。"""
    return not paper.get("field_checks") or any(paper.get(k) for k in ("files", "figures", "summary", "audit"))


@dataclass
class Block:
    first: int
    columns: dict[str, list[float | None]]


def _block(table, region):
    if table.error:
        raise ValueError(table.error)
    left, first, right, last = range_boundaries(region)
    h, w = table.values.shape
    if not (1 <= left <= right <= w and 1 <= first <= last <= h):
        raise ValueError(f"{region} 超出已读范围或方向错误，表格为 {h} 行 × {w} 列")
    columns = {}
    for col in range(left, right + 1):
        values = table.values[first - 1:last, col - 1]
        columns[get_column_letter(col)] = [float(v) if math.isfinite(v) else None for v in values]
    return Block(first, columns)


def _execute(task, read):
    spec = dict(task["parameters"], kind=task["kind"])
    for key in ("path", "other"):
        if key in task and "error" in task[key]:
            raise ValueError(f"{Path(task[key]['path']).name} {task[key]['error']}")
    group = METHODS[task["kind"]][0]
    if group == "humanities":
        import field_text
        spec["path"] = task["path"]["path"]
        if "other" in task:
            spec["other"] = task["other"]["path"]
        return field_text.run(spec)
    if group == "social_science":
        from field_social import run
    else:
        from field_stem import run
    table = read(task["path"]["path"], task["sheet"])
    return run(spec, _block(table, task["range"]))


def evaluate(papers, max_cells):
    """每轮重算。只保留最近一次读取的表，版本由 batch 在发布前再次核对。"""
    from functools import lru_cache

    @lru_cache(maxsize=1)
    def read(path, sheet):
        table, = read_tables(path, max_cells=max_cells, sheets=[sheet])
        return table

    results = []
    for paper in papers:
        if "disciplines" not in paper:
            continue
        record = dict(paper=paper["id"], disciplines=paper["disciplines"],
                      numeric=needs_numeric(paper), checks=[], gaps=paper["gaps"])
        for task in paper["field_checks"]:
            try:
                result = _execute(task, read)
            except (ValueError, OSError, ArithmeticError) as exc:
                result = dict(checked=0, flagged=0, summary="本项未完成", evidence=[], gaps=[str(exc)])
            uid = "FIELD-" + fingerprint([paper["id"], task])[:16]
            record["checks"].append(dict(id=uid, task=task, **result))
        results.append(record)
    return results


def _plain(value):
    # 原件名、清单和摘录只作纯文本。防止 Markdown 链接加载远端内容。
    return re.sub(r"([\\\x60*_\[\]<>|!~])", r"\\\1", " ".join(str(value).splitlines()))


def write_report(dest, records):
    """输出单位各异，不把窗口、行和引文相加为检出率。"""
    checks = [c for r in records for c in r["checks"]]
    summary = dict(papers=len(records), tasks=len(checks),
                   review=sum(bool(c["flagged"]) for c in checks),
                   gaps=sum(len(c["gaps"]) for c in checks) + sum(len(r["gaps"]) for r in records))
    (dest / "fields.json").write_text(dump(dict(summary=summary, papers=records)) + "\n", encoding="utf-8")
    lines = ["# 学科复核", "", "[核查总览](核查总览.md) · [参数、来源与结果](fields.json)", "",
             "仅覆盖登记的规则和材料。待核项须回查原件、口径和合理解释，不能据此认定学术不端。",
             "表格按原格或存档公式缓存读取，不执行公式。各项分母分别列出，文字重合段数不等于相似率。", ""]
    for record in records:
        profiles = [PROFILES[p] for p in record["disciplines"]]
        lines += [f"## {_plain(record['paper'])} · " + "、".join(n for n, _ in profiles), "",
                  " ".join(tip for _, tip in profiles), "",
                  "另有常规数值任务，见核查总览。" if record["numeric"] else
                  "只运行所列专项，未安排常规原表、随机数或跨篇数值任务。", ""]
        lines += [f"- 材料缺口 · {_plain(g)}" for g in record["gaps"]]
        if not record["checks"]:
            lines += ["本篇只标注学科，未登记学科专项。", ""]
        for item in record["checks"]:
            task = item["task"]
            kind = task["kind"]
            sources = [Path(task[k]["path"]).name for k in ("path", "other") if k in task]
            location = " ↔ ".join(sources)
            if "range" in task:
                if task["sheet"] != sources[0]:
                    location += f" / {task['sheet']}"
                location += "!" + task["range"]
            if "where" in task:
                location += " · " + task["where"]
            lines += [f"### {METHODS[kind][1]} · {item['id']}", "", _plain(location), "",
                      f"实查 {item['checked']}，待核 {item['flagged']}，缺口记录 {len(item['gaps'])}。"
                      + _plain(item["summary"]), ""]
            lines += [f"- {_plain(e)}" for e in item["evidence"]]
            lines += [f"- 缺口 · {_plain(g)}" for g in item["gaps"]]
            lines += [""]
    (dest / "学科复核.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return summary
