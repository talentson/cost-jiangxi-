# -*- coding: utf-8 -*-
"""Official 2017 unified-price ingest for gld_derived only.

This module creates tables, parses OCR pages, and can load trial rows.
It refuses to touch the read-only official index library (gld.sqlite).
Loaded rows always stay status '待核实' and never invent amounts.
"""
from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

BOOK_FANGJIAN = "jx-2017-fangjian"
BOOK_FANGJIAN_TITLE = "2017江西省房屋建筑与装饰工程消耗量定额及统一基价表"
STATUS_UNVERIFIED = "待核实"

# Read-only official index; never open this path for write via this module.
FORBIDDEN_DB_NAMES = frozenset({"gld.sqlite"})

DDL = """
CREATE TABLE IF NOT EXISTS official_source_2017 (
    id INTEGER PRIMARY KEY,
    book_key TEXT NOT NULL UNIQUE,
    book_title TEXT NOT NULL,
    src_pdf TEXT NOT NULL,
    sha256 TEXT,
    page_count INTEGER,
    ocr_txt TEXT,
    ocr_jsonl TEXT,
    ocr_engine TEXT,
    ocr_run_at TEXT,
    status TEXT NOT NULL DEFAULT '待核实',
    note TEXT
);

CREATE TABLE IF NOT EXISTS official_quota_2017 (
    id INTEGER PRIMARY KEY,
    book_key TEXT NOT NULL,
    chapter TEXT,
    code TEXT NOT NULL,
    name TEXT,
    unit TEXT,
    unit_factor TEXT,
    base_price TEXT,
    labor TEXT,
    material TEXT,
    machine TEXT,
    other TEXT,
    src_page INTEGER,
    raw_line TEXT,
    parse_ok INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT '待核实',
    UNIQUE(book_key, code)
);

CREATE TABLE IF NOT EXISTS official_consumption_2017 (
    id INTEGER PRIMARY KEY,
    book_key TEXT NOT NULL,
    code TEXT NOT NULL,
    seq INTEGER,
    res_type TEXT,
    res_code TEXT,
    res_name TEXT,
    unit TEXT,
    qty TEXT,
    price TEXT,
    amount TEXT,
    src_page INTEGER,
    status TEXT NOT NULL DEFAULT '待核实'
);

CREATE TABLE IF NOT EXISTS official_norm_match_2017 (
    id INTEGER PRIMARY KEY,
    book_key TEXT NOT NULL,
    code TEXT NOT NULL,
    gld_book TEXT,
    gld_name TEXT,
    official_name TEXT,
    match_status TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT '待核实',
    UNIQUE(book_key, code)
);
"""


def assert_writable_derived_db(path: str | Path) -> Path:
    """Reject the read-only official index library by file name."""
    p = Path(path)
    if p.name.lower() in FORBIDDEN_DB_NAMES:
        raise ValueError(
            "official 2017 ingest must use gld_derived.sqlite, "
            "not the read-only official index gld.sqlite"
        )
    return p


def init_schema(path: str | Path) -> None:
    """Create official 2017 price tables in the derived library. No rows loaded."""
    p = assert_writable_derived_db(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(p))
    try:
        con.executescript(DDL)
        con.commit()
    finally:
        con.close()


# ---------------------------------------------------------------------------
# OCR table parser (no database writes)
# ---------------------------------------------------------------------------

TWOPLACES = Decimal("0.01")
CODE_RE = re.compile(r"^\d+-\d+[A-Za-z]*$")
TAG_RE = re.compile(r"<(fcel|lcel|ucel|xcel)>([^<]*)", re.I)
BLANK_AMOUNTS = frozenset({"", "-", "—", "－", "–", "——"})
RES_TYPES = ("人工", "材料", "机械")
UNIT_CELL_RE = re.compile(
    r"^(?:\d+(?:\.\d+)?)?\s*(?:m[²³23]|m²|m³|cm²|cm³|mm|km|t|kg|"
    r"工日|台班|套|樘|株|块|组|个|宗|张|座|处|m)$",
    re.I,
)
CODE_ROW_RE = re.compile(r"<fcel>\s*定\s*额\s*编\s*号", re.I)
SKIP_WATERMARK = ("图像描绘了", "图像中无可阅读")
RUNNING_HEADER_RE = re.compile(
    r"^\s*\d+\s*江西省房屋建筑与装饰工程消耗量定额及统一基价表\s*$"
)


def _compact(s: str) -> str:
    return re.sub(r"[\s\u3000]+", "", s or "")


def _label_key(cell: str) -> str:
    s = _compact(cell).replace("（", "(").replace("）", ")")
    return s.replace("(元)", "")


def _is_blank_amount(s: str | None) -> bool:
    return (s or "").strip() in BLANK_AMOUNTS


def _amount_token(s: str | None) -> str | None:
    """Keep the original token; dashes become None. Never rewrite figures."""
    if s is None:
        return None
    t = str(s).strip().replace(",", "")
    if t in BLANK_AMOUNTS:
        return None
    return t


def unit_factor_from_unit(unit: str) -> str:
    """'100m²'→100, '10m³'→10, 'm2'→1. Keep the printed unit as-is."""
    m = re.match(r"^\s*(\d+(?:\.\d+)?)\s*", unit or "")
    if not m:
        return "1"
    v = Decimal(m.group(1))
    if v == v.to_integral_value():
        return str(int(v))
    return format(v, "f").rstrip("0").rstrip(".")


def _money(s: str | None) -> Decimal:
    if _is_blank_amount(s):
        return Decimal("0.00")
    return Decimal(str(s).replace(",", "").strip()).quantize(
        TWOPLACES, rounding=ROUND_HALF_UP
    )


def _looks_number(s: str | None) -> bool:
    t = (s or "").strip().replace(",", "")
    if t in BLANK_AMOUNTS:
        return False
    try:
        Decimal(t)
        return True
    except Exception:
        return False


def _looks_unit(cell: str) -> bool:
    t = _compact(cell).replace("米", "m")
    t = t.replace("立方米", "m3").replace("平方", "m2")
    return bool(UNIT_CELL_RE.match(t) or UNIT_CELL_RE.match(cell.strip()))


def _row_has_label(row: list[str], name: str) -> bool:
    for cell in row:
        key = _label_key(cell)
        if key and (key == name or key.startswith(name) or name in key):
            return True
    return False


@dataclass
class OfficialQuota:
    book_key: str = BOOK_FANGJIAN
    chapter: str = ""
    code: str = ""
    name: str = ""
    unit: str = ""
    unit_factor: str = "1"
    base_price: str | None = None
    labor: str | None = None
    material: str | None = None
    machine: str | None = None
    other: str | None = None
    src_page: int | None = None
    raw_line: str = ""
    parse_ok: int = 0
    status: str = STATUS_UNVERIFIED
    work_content: str = ""


@dataclass
class OfficialConsumption:
    book_key: str = BOOK_FANGJIAN
    code: str = ""
    seq: int = 0
    res_type: str = ""
    res_code: str = ""
    res_name: str = ""
    unit: str = ""
    qty: str | None = None
    price: str | None = None
    amount: str | None = None
    src_page: int | None = None
    status: str = STATUS_UNVERIFIED


@dataclass
class ParseResult:
    quotas: list[OfficialQuota] = field(default_factory=list)
    consumptions: list[OfficialConsumption] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)


def _identity_ok(q: OfficialQuota) -> bool:
    """True only when printed figures close. Never rewrite or invent amounts."""
    if _is_blank_amount(q.base_price):
        return False
    try:
        total = (
            _money(q.labor)
            + _money(q.material)
            + _money(q.machine)
            + _money(q.other)
        )
        return total == _money(q.base_price)
    except Exception:
        return False


def _finalize(q: OfficialQuota) -> OfficialQuota:
    q.unit_factor = unit_factor_from_unit(q.unit)
    has_core = bool(q.code and q.unit and not _is_blank_amount(q.base_price))
    q.parse_ok = 1 if has_core and _identity_ok(q) else 0
    q.status = STATUS_UNVERIFIED
    return q


def _tokenize_tagged_row(row: str) -> list[tuple[str, str]]:
    return [(m.group(1).lower(), m.group(2).strip()) for m in TAG_RE.finditer(row)]


def _expand_grid(token_rows: list[list[tuple[str, str]]]) -> list[list[str]]:
    grid: list[list[str]] = []
    for r, tokens in enumerate(token_rows):
        cells: list[str] = []
        for c, (tag, val) in enumerate(tokens):
            if tag == "fcel":
                cells.append(val)
            elif tag == "xcel":
                cells.append("")
            elif tag == "lcel":
                cells.append(cells[c - 1] if c and cells else val)
            elif tag == "ucel":
                cells.append(grid[r - 1][c] if r and c < len(grid[r - 1]) else val)
            else:
                cells.append(val)
        grid.append(cells)
    return grid


def _extract_context(prose: str, chapter: str) -> tuple[str, str, str]:
    """Pull 工作内容 / 计量单位 / section title from the text before a table."""
    ch = chapter
    cleaned_lines = []
    for line in (prose or "").splitlines():
        s = line.strip()
        if not s or RUNNING_HEADER_RE.match(s):
            continue
        cleaned_lines.append(s)
    cleaned = "\n".join(cleaned_lines)

    for pat in (
        r"(第[一二三四五六七八九十百零0-9]+章[^\n]*)",
        r"^#{1,3}\s+(.+)$",
        r"^([一二三四五六七八九十]+、[^\n]{2,30})$",
        r"^(\d+\.[^\n]{2,30})$",
    ):
        m = re.search(pat, cleaned, re.M)
        if m:
            title = m.group(1).strip()
            if title and "工作内容" not in title and "计量单位" not in title:
                ch = title

    work = ""
    wm = re.search(r"工作内容[：:]\s*(.*)", cleaned, re.S)
    if wm:
        body = wm.group(1)
        body = re.split(r"\n\s*计量单位[：:]", body, maxsplit=1)[0]
        work = " ".join(ln.strip() for ln in body.splitlines() if ln.strip())

    unit = ""
    um = re.search(r"计量单位[：:]\s*(\S+)", cleaned)
    if um:
        unit = um.group(1).strip()
    return work, unit, ch


def _code_cols(row: list[str]) -> list[tuple[int, str]]:
    found = []
    for c, cell in enumerate(row):
        token = _compact(cell)
        if CODE_RE.match(token):
            found.append((c, token))
    return found


def _collect_name(parts: list[str]) -> str:
    out: list[str] = []
    for p in parts:
        p = p.strip()
        if not p or _label_key(p) in {"项目", "定额编号"}:
            continue
        if p not in out:
            out.append(p)
    return " ".join(out)


def _parse_consumption_stub(
    stub: list[str], current_type: str
) -> tuple[str, str, str, str]:
    cells = [c.strip() for c in stub]
    typ = current_type
    if cells and _compact(cells[0]) in RES_TYPES:
        typ = _compact(cells[0])
        rest = cells[1:]
    else:
        rest = cells[:]
    name, unit, price = "", "", ""
    if len(rest) >= 3:
        name, unit, price = rest[0], rest[1], rest[2]
    elif len(rest) == 2:
        # Markdown pages often drop 单位, leaving 名称 + 单价
        if _looks_number(rest[1]) and not _looks_unit(rest[1]):
            name, price = rest[0], rest[1]
        else:
            name, unit = rest[0], rest[1]
    elif len(rest) == 1:
        name = rest[0]
    return typ, name, unit, price


def _parse_grid(
    grid: list[list[str]],
    *,
    work: str,
    default_unit: str,
    chapter: str,
    src_page: int | None,
    book_key: str,
    raw_line: str,
) -> tuple[list[OfficialQuota], list[OfficialConsumption]]:
    code_row_i = None
    codes: list[str] = []
    cols: list[int] = []
    for i, row in enumerate(grid):
        found = _code_cols(row)
        if found and (_row_has_label(row, "定额编号") or found):
            code_row_i = i
            cols = [c for c, _ in found]
            codes = [tok for _, tok in found]
            break
    if not codes:
        return [], []

    n = len(codes)
    names: list[list[str]] = [[] for _ in range(n)]
    units = [default_unit] * n
    base: list[str | None] = [None] * n
    labor: list[str | None] = [None] * n
    material: list[str | None] = [None] * n
    machine: list[str | None] = [None] * n
    other: list[str | None] = [None] * n

    def values(row: list[str]) -> list[str]:
        return [row[c] if c < len(row) else "" for c in cols]

    in_cons = False
    cons_rows: list[list[str]] = []
    stub_width = cols[0] if cols else 4

    for row in grid[code_row_i + 1 :]:
        if _row_has_label(row, "基价"):
            for i, v in enumerate(values(row)):
                base[i] = _amount_token(v)
            continue
        if _row_has_label(row, "人工费"):
            for i, v in enumerate(values(row)):
                labor[i] = _amount_token(v)
            continue
        if _row_has_label(row, "材料费"):
            for i, v in enumerate(values(row)):
                material[i] = _amount_token(v)
            continue
        if _row_has_label(row, "机械费"):
            for i, v in enumerate(values(row)):
                machine[i] = _amount_token(v)
            continue
        if _row_has_label(row, "其他费") or (
            _row_has_label(row, "其他") and not in_cons
        ):
            for i, v in enumerate(values(row)):
                other[i] = _amount_token(v)
            continue
        if _row_has_label(row, "名称") and (
            _row_has_label(row, "消耗量")
            or _row_has_label(row, "单价")
            or _row_has_label(row, "单位")
        ):
            in_cons = True
            continue
        if in_cons:
            cons_rows.append(row)
            continue

        vals = values(row)
        if vals and any(v.strip() for v in vals) and all(
            (not v.strip() or _looks_unit(v)) for v in vals
        ):
            for i, v in enumerate(vals):
                if v.strip():
                    units[i] = v.strip()
            continue
        for i, v in enumerate(vals):
            part = v.strip()
            if part and _label_key(part) not in {"项目", "定额编号"}:
                if part not in names[i]:
                    names[i].append(part)

    quotas: list[OfficialQuota] = []
    for i, code in enumerate(codes):
        q = OfficialQuota(
            book_key=book_key,
            chapter=chapter,
            code=code,
            name=_collect_name(names[i]),
            unit=units[i],
            base_price=base[i],
            labor=labor[i],
            material=material[i],
            machine=machine[i],
            other=other[i],
            src_page=src_page,
            raw_line=raw_line,
            work_content=work,
        )
        quotas.append(_finalize(q))

    consumptions: list[OfficialConsumption] = []
    seq = {code: 0 for code in codes}
    current_type = ""
    for row in cons_rows:
        if len(row) >= n:
            stub = row[:-n]
            qtys = row[-n:]
        else:
            stub = row[:stub_width]
            qtys = values(row)
        typ, res_name, unit, price = _parse_consumption_stub(stub, current_type)
        if typ:
            current_type = typ
        for i, code in enumerate(codes):
            qty = _amount_token(qtys[i] if i < len(qtys) else "")
            if qty is None:
                continue
            seq[code] += 1
            consumptions.append(
                OfficialConsumption(
                    book_key=book_key,
                    code=code,
                    seq=seq[code],
                    res_type=current_type,
                    res_name=res_name.strip(),
                    unit=unit.strip(),
                    qty=qty,
                    price=_amount_token(price),
                    src_page=src_page,
                )
            )
    return quotas, consumptions


def _parse_tagged_tables(
    text: str,
    *,
    src_page: int | None,
    chapter: str,
    book_key: str,
) -> tuple[list[OfficialQuota], list[OfficialConsumption], str]:
    starts = [m.start() for m in CODE_ROW_RE.finditer(text)]
    if not starts:
        return [], [], chapter
    current_chapter = chapter
    all_q: list[OfficialQuota] = []
    all_c: list[OfficialConsumption] = []
    for i, start in enumerate(starts):
        preface = text[: start] if i == 0 else text[starts[i - 1] : start]
        # For tables after the first, preface includes the previous table; keep
        # only the trailing prose after the last <nl> block... simpler: take
        # text between end of previous table-ish region and this start.
        if i > 0:
            prev = text[starts[i - 1] : start]
            # strip previous tagged rows; leftover is work/unit for this table
            leftover_lines = []
            for line in re.split(r"(?:<nl\s*/?>)|\n", prev):
                if TAG_RE.search(line):
                    leftover_lines = []
                    continue
                leftover_lines.append(line)
            preface = "\n".join(leftover_lines)
        end = starts[i + 1] if i + 1 < len(starts) else len(text)
        block = text[start:end]
        work, unit, current_chapter = _extract_context(preface, current_chapter)
        # If this block also has leading prose after some rows, context already set.
        token_rows = [
            _tokenize_tagged_row(chunk)
            for chunk in re.split(r"<nl\s*/?>", block)
            if TAG_RE.search(chunk)
        ]
        # Stop token rows when a new prose-only region begins: already split by
        # next 定额编号. Trailing prose stays in block but has no tags.
        grid = _expand_grid(token_rows)
        raw = f"p{src_page} {codes_preview(grid)}"
        qs, cs = _parse_grid(
            grid,
            work=work,
            default_unit=unit,
            chapter=current_chapter,
            src_page=src_page,
            book_key=book_key,
            raw_line=raw,
        )
        all_q.extend(qs)
        all_c.extend(cs)
    return all_q, all_c, current_chapter


def codes_preview(grid: list[list[str]]) -> str:
    for row in grid:
        found = _code_cols(row)
        if found:
            return ",".join(tok for _, tok in found[:8])
    return ""


def _is_sep_line(line: str) -> bool:
    s = line.strip()
    if not s.startswith("|"):
        return False
    inner = s.strip("|")
    return bool(re.fullmatch(r"[\s:\-|]+", inner))


def _split_md_cells(line: str) -> list[str]:
    s = line.strip().strip("|")
    return [c.strip() for c in s.split("|")]


def _parse_markdown_tables(
    text: str,
    *,
    src_page: int | None,
    chapter: str,
    book_key: str,
) -> tuple[list[OfficialQuota], list[OfficialConsumption], str]:
    lines = text.splitlines()
    current_chapter = chapter
    all_q: list[OfficialQuota] = []
    all_c: list[OfficialConsumption] = []
    i = 0
    pending_prose: list[str] = []
    while i < len(lines):
        line = lines[i]
        cells_if_table = _split_md_cells(line) if "|" in line else []
        is_code_header = bool(cells_if_table) and (
            _label_key(cells_if_table[0]) == "定额编号"
            or any(CODE_RE.match(_compact(c)) for c in cells_if_table)
        )
        if not is_code_header:
            pending_prose.append(line)
            i += 1
            continue
        work, unit, current_chapter = _extract_context(
            "\n".join(pending_prose), current_chapter
        )
        pending_prose = []
        rows: list[list[str]] = [_split_md_cells(line)]
        i += 1
        while i < len(lines):
            nxt = lines[i]
            if _is_sep_line(nxt):
                i += 1
                continue
            if nxt.strip().startswith("|"):
                rows.append(_split_md_cells(nxt))
                i += 1
                continue
            break
        # Markdown often drops colspan: if a name row has a single value, broadcast.
        if rows:
            found = _code_cols(rows[0])
            if found:
                cols = [c for c, _ in found]
                for r in rows[1:]:
                    # pad
                    if len(r) < (cols[-1] + 1):
                        r.extend([""] * (cols[-1] + 1 - len(r)))
                    vals = [r[c] if c < len(r) else "" for c in cols]
                    filled = [v for v in vals if v.strip()]
                    if len(filled) == 1 and any(not v.strip() for v in vals):
                        # broadcast only when it looks like a full-span title
                        # (first value column filled, the rest empty)
                        if vals[0].strip() and all(not v.strip() for v in vals[1:]):
                            for c in cols:
                                if c < len(r):
                                    r[c] = filled[0]
        qs, cs = _parse_grid(
            rows,
            work=work,
            default_unit=unit,
            chapter=current_chapter,
            src_page=src_page,
            book_key=book_key,
            raw_line=f"p{src_page} md {codes_preview(rows)}",
        )
        all_q.extend(qs)
        all_c.extend(cs)
    return all_q, all_c, current_chapter


def _should_skip(text: str) -> str | None:
    t = (text or "").strip()
    if not t:
        return "empty"
    if t.startswith(SKIP_WATERMARK):
        return "watermark_or_blank"
    compact = _compact(t)
    if "仅用于江西省计价软件测评" in compact and "定额编号" not in compact:
        return "watermark"
    if "定额编号" not in compact and not re.search(r"定\s*额\s*编\s*号", t):
        return "no_table"
    return None


def parse_ocr_text(
    text: str,
    *,
    src_page: int | None = None,
    chapter: str = "",
    book_key: str = BOOK_FANGJIAN,
) -> ParseResult:
    """Parse one official-book OCR page. Never writes a database."""
    reason = _should_skip(text)
    if reason:
        return ParseResult(skipped=[f"p{src_page}:{reason}"])

    current = chapter
    quotas: list[OfficialQuota] = []
    consumptions: list[OfficialConsumption] = []
    if "<fcel>" in text and CODE_ROW_RE.search(text):
        q, c, current = _parse_tagged_tables(
            text, src_page=src_page, chapter=current, book_key=book_key
        )
        quotas.extend(q)
        consumptions.extend(c)
    elif re.search(r"\|\s*定额编号", text) or re.search(r"\|\s*定\s*额\s*编\s*号", text):
        q, c, current = _parse_markdown_tables(
            text, src_page=src_page, chapter=current, book_key=book_key
        )
        quotas.extend(q)
        consumptions.extend(c)
    else:
        return ParseResult(skipped=[f"p{src_page}:no_table"])
    return ParseResult(quotas=quotas, consumptions=consumptions)


def parse_jsonl(
    path: str | Path,
    *,
    book_key: str = BOOK_FANGJIAN,
) -> ParseResult:
    """Parse a .ocr.jsonl sidecar. jsonl page is 0-based; src_page is 1-based PDF."""
    out = ParseResult()
    chapter = ""
    with Path(path).open(encoding="utf-8") as fh:
        records = []
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                out.skipped.append("bad_json")
    # same page may appear twice; keep the longest text
    best: dict[int, dict] = {}
    for rec in records:
        try:
            pg = int(rec.get("page"))
        except (TypeError, ValueError):
            continue
        cur = best.get(pg)
        if cur is None or len(rec.get("text") or "") >= len(cur.get("text") or ""):
            best[pg] = rec
    for pg in sorted(best):
        text = best[pg].get("text") or ""
        page_result = parse_ocr_text(
            text, src_page=pg + 1, chapter=chapter, book_key=book_key
        )
        if page_result.quotas:
            chapter = page_result.quotas[-1].chapter or chapter
        out.quotas.extend(page_result.quotas)
        out.consumptions.extend(page_result.consumptions)
        out.skipped.extend(page_result.skipped)
    return out


# ---------------------------------------------------------------------------
# Trial load into gld_derived only (status always 待核实)
# ---------------------------------------------------------------------------

GLD_BOOK_FANGJIAN = "江西省房屋建筑与装饰工程消耗量定额及统一基价表(2017)"
MATCH_OK = "已对照"
MATCH_MISSING = "缺编号"
MATCH_NAME = "名称不一致"


@dataclass
class LoadReport:
    book_key: str = BOOK_FANGJIAN
    quota_count: int = 0
    consumption_count: int = 0
    parse_ok: int = 0
    parse_fail: int = 0
    skipped: int = 0
    duplicate_codes: int = 0
    matched: int = 0
    missing_code: int = 0
    name_mismatch: int = 0


def _name_key(s: str | None) -> str:
    return _compact(s or "").replace("（", "(").replace("）", ")")


def _dedupe_quotas(
    quotas: list[OfficialQuota],
) -> tuple[list[OfficialQuota], int]:
    best: dict[tuple[str, str], OfficialQuota] = {}
    dups = 0
    for q in quotas:
        key = (q.book_key, q.code)
        if not q.code:
            continue
        if key not in best:
            best[key] = q
            continue
        dups += 1
        if q.parse_ok > best[key].parse_ok:
            best[key] = q
    return list(best.values()), dups


def _consumptions_for_kept(
    consumptions: list[OfficialConsumption],
    kept: list[OfficialQuota],
) -> list[OfficialConsumption]:
    pages = {(q.book_key, q.code): q.src_page for q in kept}
    out: list[OfficialConsumption] = []
    for c in consumptions:
        key = (c.book_key, c.code)
        if key not in pages:
            continue
        page = pages[key]
        if page is None or c.src_page is None or c.src_page == page:
            out.append(c)
    return out


def _open_readonly(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)


def _load_norm_index(gld_path: Path, gld_book: str) -> dict[str, str]:
    con = _open_readonly(gld_path)
    try:
        rows = con.execute(
            "SELECT code, name FROM norm_item WHERE book = ?",
            (gld_book,),
        ).fetchall()
    finally:
        con.close()
    return {str(code): name or "" for code, name in rows}


def _match_status(official_name: str, index_name: str | None) -> str:
    if index_name is None:
        return MATCH_MISSING
    if _name_key(official_name) == _name_key(index_name):
        return MATCH_OK
    return MATCH_NAME


def load_parse_result(
    result: ParseResult,
    db_path: str | Path,
    *,
    book_key: str = BOOK_FANGJIAN,
    book_title: str = BOOK_FANGJIAN_TITLE,
    src_pdf: str = "",
    sha256: str | None = None,
    page_count: int | None = None,
    ocr_txt: str | None = None,
    ocr_jsonl: str | None = None,
    ocr_engine: str | None = None,
    ocr_run_at: str | None = None,
    note: str | None = None,
    gld_path: str | Path | None = None,
    gld_book: str = GLD_BOOK_FANGJIAN,
    replace_book: bool = True,
) -> LoadReport:
    """Write parsed official 2017 rows into the derived library.

    Always stores status '待核实'. Refuses a target named gld.sqlite.
    Does not invent or rewrite amounts. Optionally matches read-only
    norm_item by book name + code; never writes back to the index library.
    """
    p = assert_writable_derived_db(db_path)
    quotas, dups = _dedupe_quotas(
        [q for q in result.quotas if (q.book_key or book_key) == book_key]
    )
    for q in quotas:
        q.book_key = book_key
        q.status = STATUS_UNVERIFIED
    consumptions = _consumptions_for_kept(result.consumptions, quotas)
    for c in consumptions:
        c.book_key = book_key
        c.status = STATUS_UNVERIFIED

    index: dict[str, str] | None = None
    if gld_path is not None:
        index = _load_norm_index(Path(gld_path), gld_book)

    report = LoadReport(
        book_key=book_key,
        skipped=len(result.skipped),
        duplicate_codes=dups,
    )
    init_schema(p)
    con = sqlite3.connect(str(p))
    try:
        con.execute("BEGIN")
        if replace_book:
            con.execute(
                "DELETE FROM official_consumption_2017 WHERE book_key=?",
                (book_key,),
            )
            con.execute(
                "DELETE FROM official_quota_2017 WHERE book_key=?",
                (book_key,),
            )
            con.execute(
                "DELETE FROM official_norm_match_2017 WHERE book_key=?",
                (book_key,),
            )
            con.execute(
                "DELETE FROM official_source_2017 WHERE book_key=?",
                (book_key,),
            )
        con.execute(
            """
            INSERT INTO official_source_2017(
                book_key, book_title, src_pdf, sha256, page_count,
                ocr_txt, ocr_jsonl, ocr_engine, ocr_run_at, status, note
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                book_key,
                book_title,
                src_pdf,
                sha256,
                page_count,
                ocr_txt,
                ocr_jsonl,
                ocr_engine,
                ocr_run_at,
                STATUS_UNVERIFIED,
                note,
            ),
        )
        for q in quotas:
            con.execute(
                """
                INSERT INTO official_quota_2017(
                    book_key, chapter, code, name, unit, unit_factor,
                    base_price, labor, material, machine, other,
                    src_page, raw_line, parse_ok, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    book_key,
                    q.chapter,
                    q.code,
                    q.name,
                    q.unit,
                    q.unit_factor,
                    q.base_price,
                    q.labor,
                    q.material,
                    q.machine,
                    q.other,
                    q.src_page,
                    q.raw_line,
                    int(q.parse_ok),
                    STATUS_UNVERIFIED,
                ),
            )
            report.quota_count += 1
            if q.parse_ok:
                report.parse_ok += 1
            else:
                report.parse_fail += 1
            if index is not None:
                official = q.name or ""
                gld_name = index.get(q.code)
                status = _match_status(official, gld_name)
                con.execute(
                    """
                    INSERT INTO official_norm_match_2017(
                        book_key, code, gld_book, gld_name,
                        official_name, match_status, status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        book_key,
                        q.code,
                        gld_book if gld_name is not None else None,
                        gld_name,
                        official,
                        status,
                        STATUS_UNVERIFIED,
                    ),
                )
                if status == MATCH_OK:
                    report.matched += 1
                elif status == MATCH_MISSING:
                    report.missing_code += 1
                else:
                    report.name_mismatch += 1
        for seq, c in enumerate(consumptions, start=1):
            use_seq = c.seq if c.seq else seq
            con.execute(
                """
                INSERT INTO official_consumption_2017(
                    book_key, code, seq, res_type, res_code, res_name,
                    unit, qty, price, amount, src_page, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    book_key,
                    c.code,
                    use_seq,
                    c.res_type,
                    c.res_code,
                    c.res_name,
                    c.unit,
                    c.qty,
                    c.price,
                    c.amount,
                    c.src_page,
                    STATUS_UNVERIFIED,
                ),
            )
            report.consumption_count += 1
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()
    return report


def load_jsonl(
    jsonl_path: str | Path,
    db_path: str | Path,
    *,
    book_key: str = BOOK_FANGJIAN,
    book_title: str = BOOK_FANGJIAN_TITLE,
    src_pdf: str = "",
    sha256: str | None = None,
    page_count: int | None = None,
    ocr_txt: str | None = None,
    ocr_jsonl: str | None = None,
    ocr_engine: str | None = None,
    ocr_run_at: str | None = None,
    note: str | None = None,
    gld_path: str | Path | None = None,
    gld_book: str = GLD_BOOK_FANGJIAN,
    replace_book: bool = True,
) -> LoadReport:
    """Parse a .ocr.jsonl sidecar and load it as 待核实 rows."""
    jsonl = Path(jsonl_path)
    result = parse_jsonl(jsonl, book_key=book_key)
    return load_parse_result(
        result,
        db_path,
        book_key=book_key,
        book_title=book_title,
        src_pdf=src_pdf,
        sha256=sha256,
        page_count=page_count,
        ocr_txt=ocr_txt,
        ocr_jsonl=ocr_jsonl or str(jsonl),
        ocr_engine=ocr_engine,
        ocr_run_at=ocr_run_at,
        note=note,
        gld_path=gld_path,
        gld_book=gld_book,
        replace_book=replace_book,
    )
