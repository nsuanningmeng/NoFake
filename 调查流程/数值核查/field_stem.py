"""按已登记的工况、采样间隔或标定参数逐行复算，不从结果反推最优参数。"""

from collections import Counter
from decimal import Decimal, localcontext
import math
import re
import sys


_REQUIRED = {
    "speedup": "baseline elapsed reported",
    "sampling": "time interval",
    "balance": "parts total",
    "calibration": "x y slope intercept",
}
_MAX = Decimal(str(sys.float_info.max))
_MIN = Decimal(str(math.ulp(0.0)))
_EXAMPLES = 20


def _number(value, name):
    if (isinstance(value, (int, float)) and not isinstance(value, bool)
            and -sys.float_info.max <= value <= sys.float_info.max):
        return Decimal(str(value))
    raise ValueError(f"{name} 须为有限数值")


def _rule(spec):
    """返回所用列、说明、以及把一行换成 (实测值, 预期分子, 正分母) 的函数。"""
    kind = spec.get("kind") if isinstance(spec, dict) else None
    if not isinstance(kind, str) or kind not in _REQUIRED:
        raise ValueError("未知工科或理科核查方法")
    required = {"kind", "atol", *_REQUIRED[kind].split()}
    extra, missing = set(spec) - required - {"rtol"}, required - set(spec)
    if extra or missing:
        raise ValueError(f"{kind} 未知字段 {sorted(extra)}，缺少字段 {sorted(missing)}")

    if kind == "speedup":
        cols = [spec["baseline"], spec["elapsed"], spec["reported"]]

        def measure(baseline, elapsed, reported):
            if baseline <= 0 or elapsed <= 0 or reported < 0:
                raise ValueError("耗时须为正，报告倍数须非负")
            return reported, baseline, elapsed

        return cols, "基线耗时 ÷ 新耗时与报告倍数对照，两种耗时须同单位", measure

    if kind == "sampling":
        step = _number(spec["interval"], "interval")
        if step <= 0:
            raise ValueError("interval 须大于零")
        return [spec["time"]], f"相邻时间戳之差与间隔 {step} 对照", lambda t0, t1: (t1 - t0, step, 1)

    if kind == "balance":
        parts = spec["parts"]
        if not isinstance(parts, list) or len(parts) < 2:
            raise ValueError("parts 至少需要两列")
        if isinstance(spec["total"], str):
            return [*parts, spec["total"]], "分项之和与总量列对照", lambda *v: (sum(v[:-1]), v[-1], 1)
        total = _number(spec["total"], "total")
        return parts, f"分项之和与声明总量 {total} 对照", lambda *v: (sum(v), total, 1)

    a = _number(spec["slope"], "slope")
    b = _number(spec["intercept"], "intercept")
    return [spec["x"], spec["y"]], f"按 y = {a} × x + ({b}) 复算", lambda x, y: (y, a * x + b, 1)


def run(spec, block):
    names, label, measure = _rule(spec)
    if any(not isinstance(c, str) or not re.fullmatch("[A-Z]+", c) or c not in block.columns for c in names):
        raise ValueError("须使用选区内的原始大写列字母")
    if len(set(names)) != len(names):
        raise ValueError("同一核查项的各列不可重复")
    atol = _number(spec["atol"], "atol")
    rtol = _number(spec.get("rtol", 0), "rtol")
    if atol < 0 or not 0 <= rtol < 1:
        raise ValueError("要求 atol ≥ 0 且 0 ≤ rtol < 1")
    columns = [block.columns[c] for c in names]
    n = len(columns[0])
    if any(len(values) != n for values in columns):
        raise ValueError("各列长度不一致")

    checked = flagged = 0
    evidence, gaps = [], []
    skipped = Counter()
    first_skip = {}
    sampling = spec["kind"] == "sampling"
    # 取读表后的十进制表示。先同乘正分母再比容差，避免循环小数或浮点尾差翻转边界。
    with localcontext(prec=2048):
        for i in range(1 if sampling else 0, n):
            row = block.first + i
            if sampling:
                coords = f"{names[0]}{row - 1}:{names[0]}{row}"
                raw = (columns[0][i - 1], columns[0][i])
            else:
                coords = "、".join(f"{c}{row}" for c in names)
                raw = (col[i] for col in columns)
            try:
                observed, num, den = measure(*(_number(v, "原格") for v in raw))
                error = abs(observed * den - num)
                limit = atol * den + rtol * abs(num)
                if any(abs(v) > _MAX * den or (v and abs(v) < _MIN * den)
                       for v in (observed * den, num, error, limit)):
                    raise ValueError("复算数值超出浮点表示范围")
            except ValueError as exc:
                skipped[str(exc)] += 1
                first_skip.setdefault(str(exc), coords)
                continue
            checked += 1
            if error > limit:
                flagged += 1
                if len(evidence) < _EXAMPLES:
                    with localcontext(prec=20):
                        evidence.append(f"{coords}　实测 {+observed}，预期 {num / den}，"
                                        f"绝对差 {error / den} 大于容差 {limit / den}")

    gaps.extend(f"{reason}，跳过 {count} 项，首处 {first_skip[reason]}" for reason, count in skipped.items())
    if not checked and not gaps:
        gaps.append("至少需要连续两行时间戳" if sampling else "选区没有可核行")
    unit = "对相邻行" if sampling else "行"
    summary = (f"{label}。实查 {checked} {unit}，{flagged} 项待复核。"
               f"容差为 {atol} + {rtol} × |预期|。")
    if flagged > len(evidence):
        summary += f"仅展示前 {len(evidence)} 项待复核位置。"
    return dict(checked=checked, flagged=flagged, summary=summary, evidence=evidence, gaps=gaps)
