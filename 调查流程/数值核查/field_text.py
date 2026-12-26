"""只在指定的本地来源内定位直接引文和连续重合文字。"""

from bisect import bisect_right
from dataclasses import dataclass, field
from hashlib import sha256
import heapq
from pathlib import Path
import unicodedata
from zipfile import BadZipFile, ZipFile

import pymupdf
from lxml import etree


_CHARS = 150_000
_PAGES = 300
_EXAMPLES = 30
_TEXT_BYTES = 8 * 1024**2
_FILE_BYTES = 64 * 1024**2
_SCOPE = "按 Unicode NFC 归一，忽略空白，保留大小写和标点。PDF 只查单页文字层，DOCX 只查正文段落。"


def _normalize(text):
    return "".join(unicodedata.normalize("NFC", text).split())


def _path(value):
    if not isinstance(value, str) or not value.strip() or "\x00" in value or value.startswith(("//", "\\\\")):
        raise ValueError("须提供本地文件路径")
    path = Path(value)
    if path.suffix.lower() not in {".txt", ".md", ".pdf", ".docx"}:
        raise ValueError("文字核对仅支持 UTF-8 TXT、MD、文字层 PDF 和 DOCX")
    return path


@dataclass
class _Part:
    text: str
    starts: list[int]
    unit: str
    page: int | None
    complete: bool = True

    def locate(self, start, stop):
        first, last = bisect_right(self.starts, start), bisect_right(self.starts, stop - 1)
        numbers = str(first) if first == last else f"{first}–{last}"
        prefix = f"PDF 第 {self.page} 页，" if self.page else ""
        return f"{prefix}第 {numbers} {self.unit}（去空白后字符 {start + 1}–{stop}）"


def _paragraphs(path):
    # 仅读主文档，不访问外部关系，不执行宏或解析外部实体。
    with ZipFile(path) as archive:
        member = archive.getinfo("word/document.xml")
        if member.file_size > _TEXT_BYTES:
            raise ValueError("DOCX 正文 XML 超过 8 MiB 上限")
        xml = archive.read(member)
    parser = etree.XMLParser(resolve_entities=False, load_dtd=False, no_network=True)
    root = etree.fromstring(xml, parser)
    ns = etree.QName(root).namespace
    if ns not in {"http://schemas.openxmlformats.org/wordprocessingml/2006/main",
                  "http://purl.oclc.org/ooxml/wordprocessingml/main"} or root.getroottree().docinfo.doctype:
        raise ValueError("DOCX 主文档命名空间异常或含 DTD")
    body = root.find(f"{{{ns}}}body")
    if body is None:
        raise ValueError("DOCX 缺少正文")
    for p in body.iter(f"{{{ns}}}p"):
        # 不重复计算文本框的嵌套段落，不把删除修订当成可见正文。
        if any(a.tag in {f"{{{ns}}}txbxContent", f"{{{ns}}}del", f"{{{ns}}}moveFrom"}
               for a in p.iterancestors()):
            continue
        yield "".join(p.xpath(".//w:t[not(ancestor::w:txbxContent | ancestor::w:del | "
                              "ancestor::w:moveFrom)]/text()", namespaces={"w": ns}))


def _read(path, label, gaps, requested=None):
    parts, left = [], _CHARS
    ext = path.suffix.lower()

    def add(rows, page=None):
        nonlocal left
        starts, chunks = [], []
        budget, before = left, len(gaps)
        location = label + (f"第 {page} 页" if page else "")
        for row in rows:
            starts.append(budget - left)
            line = _normalize(row)
            chunks.append(line[:left])
            if len(line) > left:
                left = 0
                gaps.append(f"{location}触及每份 {_CHARS} 个去空白字符上限，余文未查")
                break
            left -= len(line)
        text = "".join(chunks)
        if "\ufffd" in text:
            gaps.append(f"{location}存在替换字符，需核对原字形或编码")
        if not any(c.isalnum() for c in text):
            gaps.append(f"{location}无可用文字层或内容为空，未做 OCR")
        else:
            parts.append(_Part(text, starts, "段" if ext == ".docx" else "行", page, before == len(gaps)))

    try:
        size = path.stat().st_size
        if size > _FILE_BYTES:
            raise ValueError("文件超过 64 MiB 上限")
        if ext == ".pdf":
            with pymupdf.open(path) as doc:
                if not doc.is_pdf or doc.needs_pass:
                    raise ValueError("PDF 格式无效或需要口令")
                if requested and requested > len(doc):
                    gaps.append(f"{label}登记第 {requested} 页超过 PDF 共 {len(doc)} 页的范围")
                for i in range(len(doc)):
                    if i >= _PAGES or not left:
                        gaps.append(f"{label}达到页数或字数上限，第 {i + 1}–{len(doc)} 页未查")
                        break
                    try:
                        text = doc[i].get_text("text", sort=True)
                    except (RuntimeError, ValueError, OSError):
                        gaps.append(f"{label}第 {i + 1} 页无法抽取文字")
                        continue
                    add(text.splitlines(), i + 1)
                if not len(doc):
                    gaps.append(f"{label}PDF 无页面")
        elif ext == ".docx":
            add(_paragraphs(path))
        else:
            if size > _TEXT_BYTES:
                raise ValueError("文本超过 8 MiB 上限")
            add(path.read_text(encoding="utf-8-sig").splitlines())
    except UnicodeError:
        gaps.append(f"{label}无法按 UTF-8 解码")
    except (OSError, RuntimeError, KeyError, BadZipFile, etree.XMLSyntaxError):
        gaps.append(f"{label}文件不可读或格式异常")
    except ValueError as exc:
        gaps.append(f"{label}读取失败，{exc}")
    return parts


def _quote(path, spec):
    quote = spec.get("quote")
    if not isinstance(quote, str) or len(quote) > 4096 or not any(c.isalnum() for c in quote):
        raise ValueError("quote 须为含文字或数字的直接引文，至多 4096 个字符")
    page = spec.get("page")
    if "page" in spec and (path.suffix.lower() != ".pdf" or type(page) is not int or page < 1):
        raise ValueError("page 仅用于 PDF，须为从 1 起算的文件页序号")
    target = _normalize(quote)
    gaps, evidence = [], []
    parts = _read(path, "来源", gaps, page)
    # 找到原文可作正向定位。要判为未定位，必须可完整检索登记页或未指定页的全文。
    complete = not gaps
    if page:
        parts.sort(key=lambda part: part.page != page)
        complete = any(part.page == page and part.complete for part in parts)
    checked = int(complete)
    flagged = 0
    note = ("登记页无法完整核对，暂不能确认该页是否有这段引文。" if page else
            "来源文字不完整，暂不能确认该来源是否有这段引文。")
    for part in parts:
        start = part.text.find(target)
        if start != -1:
            evidence.append(f"引文共 {len(target)} 字符，定位于" + part.locate(start, start + len(target)))
            if page and part.page != page:
                if complete:
                    flagged = 1
                    note = f"登记第 {page} 页未定位，另见第 {part.page} 页，请核对文件页序和印刷页码。"
                else:
                    note = f"登记第 {page} 页无法完整核对，第 {part.page} 页可定位，页码是否有误尚待核实。"
            else:
                checked = 1
                note = "在指定来源中定位到登记引文。"
            break
    else:
        if complete:
            flagged = 1
            where = f"登记第 {page} 页及其余可读页" if page else "已核文字"
            note = f"{where}未定位该引文，请核对版本、删节、转引和抽取质量。"
            evidence.append(f"登记引文共 {len(target)} 字符，检索了 {sum(len(p.text) for p in parts)} 个来源字符")
    return dict(checked=checked, flagged=flagged, summary=note + _SCOPE,
                evidence=evidence, gaps=gaps)


@dataclass(slots=True)
class _State:
    length: int
    link: int
    end: tuple[int, int] | None
    edges: dict = field(default_factory=dict)


def _index(parts):
    """对乙文建后缀自动机，记录各子串的首个结束位置。页间插入非字符分隔。"""
    states = [_State(0, -1, None)]
    last = 0
    for number, part in enumerate(parts):
        for pos in range(len(part.text) + 1):
            char = part.text[pos] if pos < len(part.text) else None
            current = len(states)
            states.append(_State(states[last].length + 1, 0, (number, pos + 1)))
            p = last
            while p >= 0 and char not in states[p].edges:
                states[p].edges[char] = current
                p = states[p].link
            if p >= 0:
                q = states[p].edges[char]
                if states[p].length + 1 != states[q].length:
                    clone = len(states)
                    states.append(_State(states[p].length + 1, states[q].link,
                                         states[q].end, states[q].edges.copy()))
                    while p >= 0 and states[p].edges.get(char) == q:
                        states[p].edges[char] = clone
                        p = states[p].link
                    states[q].link = clone
                    q = clone
                states[current].link = q
            last = current
    return states


def _segments(text, states, minimum):
    """扫描甲文，只列出无法向任一侧继续扩展的重合段，避免重复列出每个子窗口。"""
    state = length = 0
    last_word = -1
    for pos, char in enumerate(text):
        if char not in states[state].edges:
            if length >= minimum and last_word >= pos - length:
                yield pos, length, states[state].end
            while state and char not in states[state].edges:
                state = states[state].link
            length = states[state].length
        if char in states[state].edges:
            state = states[state].edges[char]
            length += 1
        if char.isalnum():
            last_word = pos
    if length >= minimum and last_word >= len(text) - length:
        yield len(text), length, states[state].end


def _overlap(path, spec):
    other = _path(spec.get("other"))
    minimum = spec.get("min_chars", 32)
    if type(minimum) is not int or not 8 <= minimum <= 256:
        raise ValueError("min_chars 须为 8 至 256 的整数")
    if path == other or (path.is_file() and other.is_file() and path.samefile(other)):
        raise ValueError("overlap 须指定两个不同文件")
    gaps, evidence = [], []
    a = _read(path, "甲文", gaps)
    b = _read(other, "乙文", gaps)
    eligible = True
    for parts, label in ((a, "甲文"), (b, "乙文")):
        if not any(len(p.text) >= minimum for p in parts):
            eligible = False
            gaps.append(f"{label}无达到 {minimum} 个字符的可比文本或单页")
    if not eligible:
        return dict(checked=0, flagged=0, summary="缺少可比文字。" + _SCOPE, evidence=[], gaps=gaps)
    states = _index(b)
    checked = flagged = 0
    longest = []
    for i, part in enumerate(a):
        checked += max(0, len(part.text) - minimum + 1)
        for stop, length, (j, end) in _segments(part.text, states, minimum):
            flagged += 1
            heapq.heappush(longest, (length, -i, -stop, j, end))
            if len(longest) > _EXAMPLES:
                heapq.heappop(longest)
    for length, neg_i, neg_stop, j, end in sorted(longest, reverse=True):
        part, stop = a[-neg_i], -neg_stop
        digest = sha256(part.text[stop - length:stop].encode()).hexdigest()[:12]
        evidence.append(f"连续 {length} 字符，甲文{part.locate(stop - length, stop)}，"
                        f"乙文{b[j].locate(end - length, end)}，归一文字 SHA-256 前 12 位 {digest}")
    if flagged > _EXAMPLES:
        gaps.append(f"共 {flagged} 段，仅展示最长的 {_EXAMPLES} 段，其余定位未列出")
    note = (f"甲文共核对 {checked} 个长度为 {minimum} 的连续字符窗口，定位 {flagged} 段重合。"
            "同一甲文片段仅列乙文首处，不列纯符号段。请核对引注、共同来源和惯用语，重合不代表抄袭。")
    return dict(checked=checked, flagged=flagged, summary=note + _SCOPE, evidence=evidence, gaps=gaps)


def run(spec: dict) -> dict:
    kind = spec.get("kind") if isinstance(spec, dict) else None
    if kind not in ("quote", "overlap"):
        raise ValueError("文字核对类型须为 quote 或 overlap")
    allowed = {"quote", "page"} if kind == "quote" else {"other", "min_chars"}
    if set(spec) - {"kind", "path"} - allowed:
        raise ValueError(f"{kind} 存在未知字段")
    path = _path(spec.get("path"))
    return _quote(path, spec) if kind == "quote" else _overlap(path, spec)
