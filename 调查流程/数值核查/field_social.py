"""从核准的表区复算问卷比例、单题量表均值和回归表。"""

import math
import re
from fractions import Fraction


_COLUMNS = {"survey": ("count", "percent"), "likert": ("n", "mean"),
            "regression": ("coef", "se", "t")}
_PARAMS = {"survey": {"total", "fraction"}, "likert": {"min", "max"},
           "regression": {"p", "df", "p_digits"}}
_LIMIT = 50


def _integer(value, name, low=-(2**53 - 1), high=2**53 - 1):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name} 应为 {low} 至 {high} 的整数")
    return value


def _validate(spec, block):
    kind = spec.get("kind") if isinstance(spec, dict) else None
    if not isinstance(kind, str) or kind not in _COLUMNS:
        raise ValueError("社科核查类型无效")
    names = _COLUMNS[kind]
    extra = set(spec) - {"kind", "digits", *names} - _PARAMS[kind]
    if extra:
        raise ValueError(f"{kind} 未知参数 {sorted(extra)}")
    _integer(spec.get("digits"), "digits", 0, 12)
    if kind == "survey":
        _integer(spec.get("total"), "total", 1)
        if type(spec.get("fraction", False)) is not bool:
            raise ValueError("fraction 应为布尔值")
    elif kind == "likert":
        low = _integer(spec.get("min"), "min")
        if _integer(spec.get("max"), "max") <= low:
            raise ValueError("量表上界应大于下界")
    elif any(k in spec for k in ("p", "df", "p_digits")):
        names += ("p",)
        _integer(spec.get("df"), "df", 1)
        _integer(spec.get("p_digits", spec["digits"]), "p_digits", 0, 12)
    cols = [spec.get(k) for k in names]
    for name, col in zip(names, cols):
        if not isinstance(col, str) or not re.fullmatch("[A-Z]+", col) or col not in block.columns:
            raise ValueError(f"{name} 须指定选区内的大写列号")
    if len(set(cols)) != len(cols):
        raise ValueError(f"{kind} 的字段须对应不同列")
    if len({len(block.columns[c]) for c in cols}) != 1:
        raise ValueError("各列长度不一致")
    return cols


def _number(x):
    if type(x) not in (int, float) or abs(x) >= 2**53 or not math.isfinite(x):
        raise ValueError("缺少可核对的有限数值")
    return x


def _count(x, minimum):
    if _number(x) < minimum or int(x) != x:
        raise ValueError(f"人数须为不小于 {minimum} 的整数")
    return int(x)


def _printed(x, digits, *, factor=1):
    """按刊出精度恢复有理数。允许百分数读成浮点比例时的几个末位误差。"""
    scale = 10**digits
    divisor = scale * factor
    ticks = round(_number(x) * divisor)
    if math.ulp(x) * divisor >= 0.25 or abs(x - ticks / divisor) > 2 * math.ulp(x):
        raise ValueError(f"存值 {x} 与声明的 {digits} 位小数或单位不符，请核对原刊精度")
    return Fraction(ticks, scale)


def _survey(spec, count, value, half):
    pct = _printed(value, spec["digits"], factor=100 if spec.get("fraction") else 1)
    if not 0 <= pct <= 100:
        raise ValueError("公布占比超出 0% 至 100%")
    n = spec["total"]
    actual = Fraction(100 * count, n)
    if abs(actual - pct) > half:
        return f"{count}/{n} 对应 {float(actual):.15g}%，刊出 {float(pct):.15g}%"


def _likert(spec, n, value, half):
    n = _count(n, 1)
    mean = _printed(value, spec["digits"])
    # 总分必须同时处于量表的可达范围和刊出均值允许的闭区间。
    low = max(n * spec["min"], math.ceil(n * (mean - half)))
    high = min(n * spec["max"], math.floor(n * (mean + half)))
    if low > high:
        return f"n={n}，均值 {value} 要求整数总分至少 {low} 且至多 {high}，无交集"


def _regression(spec, values, half):
    coef, se, t = (_printed(x, spec["digits"]) for x in values[:3])
    if se <= half:
        raise ValueError("标准误的舍入区间须全为正")
    if "p" in spec:
        digits = spec.get("p_digits", spec["digits"])
        p = _printed(values[3], digits)
        if not 0 <= p <= 1:
            raise ValueError("双侧 P 应在 0 至 1 之间")

    ratios = [(coef + a) / (se + b) for a in (-half, half) for b in (-half, half)]
    lo, hi = max(t - half, min(ratios)), min(t + half, max(ratios))
    if lo > hi:
        return (f"系数 {values[0]} / 标准误 {values[1]} 允许的 t 约为 "
                f"[{float(min(ratios)):.15g}, {float(max(ratios)):.15g}]，与刊出 t={values[2]} 舍入区间无交集")
    if "p" not in spec:
        return

    # 只在系数、标准误和刊出 t 共同允许的区间内计算双侧 P。
    from scipy.special import stdtr

    df = spec["df"]
    near = 0 if lo <= 0 <= hi else min(abs(lo), abs(hi))
    far = max(abs(lo), abs(hi))
    pmin, pmax = (2 * float(stdtr(df, -float(x))) for x in (far, near))
    if not 0 <= pmin <= pmax <= 1:
        raise ValueError("双侧 P 数值计算异常")
    radius = Fraction(1, 2 * 10**digits)
    distance = max(float(p - radius) - pmax, pmin - float(p + radius))
    if abs(distance) <= 1e-14:
        raise ValueError("双侧 P 接近数值精度边界，须独立复算")
    if distance > 0:
        return (f"t={values[2]}，df={df}，共同可行的双侧 P 约为 "
                f"[{pmin:.15g}, {pmax:.15g}]，与刊出 P={values[3]} 舍入区间无交集")


def run(spec: dict, block) -> dict:
    cols = _validate(spec, block)
    kind = spec["kind"]
    digits = spec["digits"]
    half = Fraction(1, 2 * 10**digits)
    size = len(block.columns[cols[0]])
    checked = flagged = skipped = total = 0
    evidence, gaps = [], []
    count_rows = 0
    if kind == "survey":
        scale = "0–1" if spec.get("fraction") else "0–100"
        note = (f"同一分母 {spec['total']}，互斥且穷尽的未加权分类，占比按 {scale} 输入，"
                f"百分数保留 {digits} 位小数。逐行核比例，人数齐全时另核一次合计。")
    elif kind == "likert":
        note = f"等权单题整数评分 {spec['min']} 至 {spec['max']}，均值保留 {digits} 位小数。"
    else:
        note = f"零假设为系数等于零，系数、标准误与带符号 t 均保留 {digits} 位小数。"
        if "p" in spec:
            note += f"未调整双侧 t 检验，df={spec['df']}，P 保留 {spec.get('p_digits', digits)} 位小数。"
        else:
            note += "未核 P 值。"

    for row, values in enumerate(zip(*(block.columns[c] for c in cols)), block.first):
        where = "、".join(f"{c}{row}" for c in cols)
        try:
            if kind == "survey":
                count = _count(values[0], 0)
                count_rows += 1
                total += count
                issue = _survey(spec, count, values[1], half)
            elif kind == "likert":
                issue = _likert(spec, *values, half)
            else:
                issue = _regression(spec, values, half)
        except ValueError as exc:
            skipped += 1
            if skipped <= _LIMIT:
                gaps.append(f"{where} 未核。{exc}")
            continue
        checked += 1
        if issue:
            flagged += 1
            if flagged <= _LIMIT:
                evidence.append(f"{where} {issue}")

    if skipped > _LIMIT:
        gaps.append(f"另有 {skipped - _LIMIT} 行未核，按原表复查。")
    if flagged > _LIMIT:
        evidence.append(f"另有 {flagged - _LIMIT} 行需复核，按原表复查。")
    if kind == "survey":
        if size and count_rows == size:
            checked += 1
            if total != spec["total"]:
                flagged += 1
                evidence.append(f"{cols[0]}{block.first}:{cols[0]}{block.first + size - 1} "
                                f"人数合计 {total}，声明分母 {spec['total']}")
        else:
            gaps.append("分类人数不完整，未核人数合计。")
    if not size:
        gaps.append("选区没有数据行。")
    summary = f"{note}按最近值舍入，两端半格均保留。{size} 行中实查 {size - skipped} 行。"
    return dict(checked=checked, flagged=flagged, summary=summary, evidence=evidence, gaps=gaps)
