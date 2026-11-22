# -*- coding: utf-8 -*-
"""Phase 0 清单落盘（tools/qa/recon/write_manifest.py）——corpus.tsv 读写。

Round A：task-5-brief.md Step 1 的测试**逐字照抄**（原样保留，不改一字符）：
  `write_tsv` 写出的 TSV 是 UTF-8 **无 BOM**，`read_tsv` 能把中文原样读回。

Round B：简报正文写了、但 Step 1 片段没锁的规则（先红后绿，见报告 §4）：
  ① `rows` 列写的是**明细行数**（`len(book["rows"])`），不是那个 list 本身；
  ② 缺列补空串（`""`）；
  ③ 列顺序固定 = `COLUMNS`（spec §4），表头第一行；
  ④ 金额（Decimal）按定点落盘，不出现科学计数法；
  ⑤ `write_tsv` **不排序**（排序由调用方负责，保证两跑可复现）。

Fix round 1（评审 findings，见报告 §13）：
  · Critical 1：体系三列**不得留空**——缺 `system_id` → `待核实` / `未判定（Phase 0 无注释来源）`
    / `待核实`；有 `system_id` 但来源/置信度缺 → `未标注` / `待核实`（spec §4 规则 6）。
  · Important 1：表头用**独立写死的 16 名元组**断言，不从 `COLUMNS` 反推。
  · Important 2：数值口径覆盖真边界——`Decimal("1E+2")` → `"100"`；非有限
    `Decimal("NaN")`/`Decimal("Infinity")` → `""`；有限 float → `format(Decimal(str(v)), "f")`；
    非有限 float → `""`。
  · Minor 1：补转义往返（tab/换行/引号）、空输入、短行。
  · Minor 2：`read_tsv(path, strict=True)` 表头不是 `COLUMNS` 时抛 `ValueError`。
"""
from __future__ import annotations

import math
from decimal import Decimal


# ---------------------------------------------------------------------------
# Round A：task-5-brief.md Step 1 片段（逐字照抄）
# ---------------------------------------------------------------------------


def test_roundtrip_keeps_columns_and_utf8(tmp_path):
    from tools.qa.recon.write_manifest import COLUMNS, write_tsv, read_tsv
    rows = [{c: ("值" if c == "family" else "1") for c in COLUMNS}]
    p = tmp_path / "corpus.tsv"
    assert write_tsv(rows, str(p)) == 1
    raw = p.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert read_tsv(str(p))[0]["family"] == "值"


# ---------------------------------------------------------------------------
# Round B：简报正文里写了、但 Step 1 片段没锁的规则（补覆盖）
# ---------------------------------------------------------------------------


def test_rows_column_is_row_count_and_missing_columns_blank(tmp_path):
    from tools.qa.recon.write_manifest import write_tsv, read_tsv
    book = {
        "book_id": "工程_1234abcd",
        "path": "d/工程.xlsx",
        "sha256": "a" * 64,
        "family": "清单族",
        "profession": "装饰",
        "rows": [{"code": "A1-1"}, {"code": "A1-2"}, {"code": "A1-3"}],
        "t01_rows": 0,
        "t09_rows": 3,
        "t04_a": Decimal("1000.00"),
        "t04_total": Decimal("1234.56"),
        "priced": 3,
        "usable": True,
        "exclude_reason": "",
    }
    p = tmp_path / "corpus.tsv"
    assert write_tsv([book], str(p)) == 1
    got = read_tsv(str(p))[0]
    # rows 列是行数，不是 list 的 repr
    assert got["rows"] == "3"
    assert got["t09_rows"] == "3"
    assert got["t01_rows"] == "0"
    # 金额原样落盘（不科学计数法）
    assert got["t04_a"] == "1000.00"
    assert got["t04_total"] == "1234.56"
    assert "E+" not in got["t04_total"]
    # 布尔列可读
    assert got["usable"] == "true"
    # profession（Task 4 的字段）落到 profession_block 列
    assert got["profession_block"] == "装饰"
    # 已有列原样
    assert got["book_id"] == "工程_1234abcd"
    assert got["path"] == "d/工程.xlsx"
    assert got["sha256"] == "a" * 64
    assert got["family"] == "清单族"
    assert got["priced"] == "3"


# ---------------------------------------------------------------------------
# Fix round 1 · Critical 1：体系三列不得留空（spec §4 规则 6）
# ---------------------------------------------------------------------------


def test_system_columns_explicit_when_absent(tmp_path):
    """体系三列全缺 → 显式「未判定」标签，不留空串。"""
    from tools.qa.recon.write_manifest import write_tsv, read_tsv
    p = tmp_path / "corpus.tsv"
    assert write_tsv([{"book_id": "B", "path": "b.xlsx"}], str(p)) == 1
    got = read_tsv(str(p))[0]
    assert got["system_id"] == "待核实"
    assert got["system_source"] == "未判定（Phase 0 无注释来源）"
    assert got["system_confidence"] == "待核实"


def test_system_columns_partial_metadata_never_blank(tmp_path):
    """有 system_id 但来源/置信度缺 → 未标注 / 待核实；**不得有空串**。"""
    from tools.qa.recon.write_manifest import write_tsv, read_tsv
    p = tmp_path / "corpus.tsv"
    rows = [
        {"book_id": "A", "path": "a.xlsx", "system_id": "jx-2013-2004"},
        {"book_id": "B", "path": "b.xlsx", "system_id": "sz2006",
         "system_source": "注释", "system_confidence": Decimal("0.80")},
        {"book_id": "C", "path": "c.xlsx", "system_id": "sz2006",
         "system_source": "人工", "system_confidence": ""},
    ]
    assert write_tsv(rows, str(p)) == 3
    got = read_tsv(str(p))
    assert got[0]["system_id"] == "jx-2013-2004"
    assert got[0]["system_source"] == "未标注"
    assert got[0]["system_confidence"] == "待核实"
    assert got[1]["system_source"] == "注释"
    assert got[1]["system_confidence"] == "0.80"
    assert got[2]["system_source"] == "人工"
    assert got[2]["system_confidence"] == "待核实"
    for row in got:
        for col in ("system_id", "system_source", "system_confidence"):
            assert row[col] != ""


# ---------------------------------------------------------------------------
# Fix round 1 · Important 1：独立写死的表头断言（不从 COLUMNS 反推）
# ---------------------------------------------------------------------------

_LITERAL_HEADER = (
    "book_id", "path", "sha256", "family", "profession_block",
    "system_id", "system_source", "system_confidence",
    "rows", "t01_rows", "t09_rows", "t04_a", "t04_total",
    "priced", "usable", "exclude_reason",
)


def test_header_line_matches_literal_column_names(tmp_path):
    """表头第一行 == 写死的 16 名元组（tab 连接），且 COLUMNS 没漂。"""
    from tools.qa.recon.write_manifest import COLUMNS, write_tsv
    assert COLUMNS == _LITERAL_HEADER
    p = tmp_path / "corpus.tsv"
    write_tsv([], str(p))
    first_line = p.read_bytes().split(b"\n")[0].decode("utf-8")
    assert first_line == "\t".join(_LITERAL_HEADER)
    assert first_line.count("\t") == 15


# ---------------------------------------------------------------------------
# Fix round 1 · Important 2：数值口径的真边界
# ---------------------------------------------------------------------------


def test_decimal_policy_edges(tmp_path):
    """Decimal：定点化；科学计数法展开；非有限 → 空串。"""
    from tools.qa.recon.write_manifest import write_tsv, read_tsv
    p = tmp_path / "corpus.tsv"
    rows = [
        {"book_id": "1", "t04_total": Decimal("1E+2")},
        {"book_id": "2", "t04_total": Decimal("NaN")},
        {"book_id": "3", "t04_total": Decimal("Infinity")},
        {"book_id": "4", "t04_total": Decimal("-Infinity")},
        {"book_id": "5", "t04_total": Decimal("0.00001")},
        {"book_id": "6", "t04_total": Decimal("-12.30")},
    ]
    assert write_tsv(rows, str(p)) == 6
    got = read_tsv(str(p))
    assert got[0]["t04_total"] == "100"
    assert got[1]["t04_total"] == ""
    assert got[2]["t04_total"] == ""
    assert got[3]["t04_total"] == ""
    assert got[4]["t04_total"] == "0.00001"
    assert got[5]["t04_total"] == "-12.30"


def test_float_policy_edges(tmp_path):
    """float：有限 → format(Decimal(str(v)), "f")；非有限 → 空串。

    口径：**金额字段预期是 Decimal**；float 只是兜底（避免二进制尾数噪声）。
    """
    from tools.qa.recon.write_manifest import write_tsv, read_tsv
    p = tmp_path / "corpus.tsv"
    rows = [
        {"book_id": "1", "t04_total": 238.53},
        {"book_id": "2", "t04_total": 0.1},
        {"book_id": "3", "t04_total": 1e20},
        {"book_id": "4", "t04_total": float("nan")},
        {"book_id": "5", "t04_total": float("inf")},
        {"book_id": "6", "t04_total": float("-inf")},
    ]
    assert write_tsv(rows, str(p)) == 6
    got = read_tsv(str(p))
    assert got[0]["t04_total"] == format(Decimal(str(238.53)), "f")
    assert got[1]["t04_total"] == format(Decimal(str(0.1)), "f")
    assert got[2]["t04_total"] == format(Decimal(str(1e20)), "f")
    assert "e" not in got[2]["t04_total"].lower()
    assert got[3]["t04_total"] == ""
    assert got[4]["t04_total"] == ""
    assert got[5]["t04_total"] == ""
    assert math.isfinite(238.53)


# ---------------------------------------------------------------------------
# Fix round 1 · Minor 1：转义往返 / 空输入 / 短行
# ---------------------------------------------------------------------------


def test_embedded_tab_newline_quote_roundtrip(tmp_path):
    """值里带 tab / 换行 / 引号 → csv 转义后仍能原样读回。"""
    from tools.qa.recon.write_manifest import write_tsv, read_tsv
    p = tmp_path / "corpus.tsv"
    nasty = 'a\tb\nc"d'
    assert write_tsv([{"book_id": "B", "exclude_reason": nasty}], str(p)) == 1
    got = read_tsv(str(p))[0]
    assert got["exclude_reason"] == nasty
    assert got["book_id"] == "B"


def test_empty_rows_writes_header_only(tmp_path):
    """空输入 → 返回 0，文件只有表头一行。"""
    from tools.qa.recon.write_manifest import write_tsv
    p = tmp_path / "corpus.tsv"
    assert write_tsv([], str(p)) == 0
    raw = p.read_bytes()
    assert raw == ("\t".join(_LITERAL_HEADER) + "\n").encode("utf-8")
    assert raw.count(b"\n") == 1


def test_read_tsv_fills_short_rows(tmp_path):
    """短行（列数不足）→ 缺的列补空串，不抛错。"""
    from tools.qa.recon.write_manifest import read_tsv
    p = tmp_path / "corpus.tsv"
    p.write_bytes(("\t".join(_LITERAL_HEADER) + "\nA\tB\n").encode("utf-8"))
    got = read_tsv(str(p))
    assert len(got) == 1
    assert got[0]["book_id"] == "A"
    assert got[0]["path"] == "B"
    assert got[0]["sha256"] == ""
    assert got[0]["exclude_reason"] == ""


# ---------------------------------------------------------------------------
# Fix round 1 · Minor 2：read_tsv 的 strict 表头校验
# ---------------------------------------------------------------------------


def test_read_tsv_strict_validates_header(tmp_path):
    """strict=True 且表头 != COLUMNS → ValueError；默认 strict=False 不抛。"""
    import pytest
    from tools.qa.recon.write_manifest import read_tsv
    p = tmp_path / "bad.tsv"
    p.write_bytes(("a\tb\n1\t2\n").encode("utf-8"))
    assert read_tsv(str(p)) == [{"a": "1", "b": "2"}]          # 默认宽松
    with pytest.raises(ValueError):
        read_tsv(str(p), strict=True)
    ok = tmp_path / "ok.tsv"
    ok.write_bytes(("\t".join(_LITERAL_HEADER) + "\n").encode("utf-8"))
    assert read_tsv(str(ok), strict=True) == []


# ---------------------------------------------------------------------------
# Fix round 2 · Minor 2：空行不是数据行（默认解析行为必须与 DictReader 一致）
# ---------------------------------------------------------------------------


def test_read_tsv_skips_blank_lines(tmp_path):
    """数据行之间的空行 → 默认与 strict 都**跳过**，只返回真正的数据行。

    `csv.DictReader` 会跳过空行；`csv.reader` 不会——Fix round 1 换成 `csv.reader`
    后，空行会变成一条「全空 dict」的**伪数据行**。本测试锁住「默认行为不变」。
    """
    import pytest
    from tools.qa.recon.write_manifest import read_tsv
    p = tmp_path / "corpus.tsv"
    # 两行数据，中间夹一个物理空行 + 一行「全是空字段」的行
    p.write_bytes(("\t".join(_LITERAL_HEADER)
                   + "\nA\tB\n"
                   + "\n"
                   + "\t" * 15 + "\n"
                   + "C\tD\n").encode("utf-8"))
    default = read_tsv(str(p))
    strict = read_tsv(str(p), strict=True)
    assert len(default) == 2
    assert len(strict) == 2
    assert default[0]["book_id"] == "A"
    assert default[1]["book_id"] == "C"
    assert strict[0]["book_id"] == "A"
    assert strict[1]["book_id"] == "C"
    # 表头错 → strict 仍必须抛
    bad = tmp_path / "bad.tsv"
    bad.write_bytes(("a\tb\n1\t2\n").encode("utf-8"))
    with pytest.raises(ValueError):
        read_tsv(str(bad), strict=True)
