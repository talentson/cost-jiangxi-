# -*- coding: utf-8 -*-
"""打开 GBQ4.0 / 已导出件，静默找出并只导出「表-09 工程量清单综合单价分析表」。

不启动 GBQ4 / Excel / LibreOffice，不编造定额或金额。
夹具均为仓库内已有真实件；缺失则 skip，不造假容器。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import openpyxl
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.import_.gbq4_table09 import (  # noqa: E402
    Table09Error,
    export_table09,
    find_table09_title,
)

GBQ4_SAMPLE = ROOT / "samples" / "GBQ样本" / "19#楼室外钢梯.GBQ4"
XLS_NO_T09 = (
    ROOT / "out" / "gbq4_export" / "19#楼室外钢梯"
    / "19#楼室外钢梯" / "19#楼室外钢梯.xls"
)
XLS_T09 = ROOT / "samples" / "nas_工程样本" / "建筑工程.xls"
XLSX_T09 = ROOT / "_tmp" / "lo_out" / "建筑工程.xlsx"


def _require(path: Path):
    if not path.is_file():
        pytest.skip("真实件缺失，无法判：%s" % path)
    return path


# ── 表名识别 ─────────────────────────────────────────────
def test_prefers_primary_analysis_over_variants_and_lookalikes():
    titles = [
        "表-08 分部分项工程和单价措施项目清单与计价表",
        "表-09 人材机价差汇总表",
        "表-09-1 技术措施综合单价分析表",
        "表-09 综合单价分析表（不含风险）",
        "（招投标专用）表-09 工程量清单综合单价分析表",
        "表-09 综合单价分析表",
    ]
    assert find_table09_title(titles) == "表-09 综合单价分析表"


def test_accepts_official_full_title():
    assert (
        find_table09_title(["表-09 工程量清单综合单价分析表"])
        == "表-09 工程量清单综合单价分析表"
    )


def test_official_full_title_beats_short_and_variants():
    titles = [
        "表-09 综合单价分析表（不含风险）",
        "表-09 综合单价分析表",
        "表-09 工程量清单综合单价分析表",
    ]
    assert find_table09_title(titles) == "表-09 工程量清单综合单价分析表"


def test_rejects_price_diff_and_measure_tables():
    titles = [
        "表-09 人材机价差汇总表",
        "表-09-1 技术措施综合单价分析表",
        "表-08 分部分项工程和单价措施项目清单与计价表",
    ]
    with pytest.raises(Table09Error) as ei:
        find_table09_title(titles)
    msg = str(ei.value)
    assert "表-09" in msg and "综合单价分析" in msg


def test_falls_back_to_variant_only_when_it_is_the_sole_analysis_sheet():
    assert (
        find_table09_title(["表-09 综合单价分析表（不含风险）"])
        == "表-09 综合单价分析表（不含风险）"
    )


# ── 打开加密 GBQ4 容器 ───────────────────────────────────
def test_opening_encrypted_gbq4_fails_clearly_without_writing(tmp_path):
    src = _require(GBQ4_SAMPLE)
    out = tmp_path / "should_not_exist.xlsx"
    with pytest.raises(Table09Error) as ei:
        export_table09(str(src), str(out))
    msg = str(ei.value)
    assert "GBQ.GSP" in msg or "加密" in msg
    assert "表-09" in msg
    assert "编造" in msg or "不能" in msg
    assert not out.exists()


# ── 已导出 .xls 没有表-09：不得改导出表-08 ───────────────
def test_gbq4_xls_without_table09_fails_and_does_not_export_wrong_sheet(tmp_path):
    src = _require(XLS_NO_T09)
    out = tmp_path / "should_not_exist.xlsx"
    with pytest.raises(Table09Error) as ei:
        export_table09(str(src), str(out))
    msg = str(ei.value)
    assert "表-09" in msg and "综合单价分析" in msg
    if out.exists():
        wb = openpyxl.load_workbook(out, read_only=True, data_only=True)
        try:
            names = list(wb.sheetnames)
        finally:
            wb.close()
        assert not any("表-08" in n for n in names), "不能把表-08 当表-09 导出：%s" % names


# ── 已导出 .xls 含表-09：静默只出这一张 ───────────────────
def test_silent_export_table09_from_gbq4_xls(tmp_path):
    src = _require(XLS_T09)
    out = tmp_path / "table09.xlsx"
    result = export_table09(str(src), str(out))
    assert out.is_file(), "未写出 xlsx：%s" % out
    assert result.output_path == str(out)
    assert result.sheet_title == "表-09 工程量清单综合单价分析表"
    wb = openpyxl.load_workbook(out, data_only=True)
    try:
        assert wb.sheetnames == ["表-09 工程量清单综合单价分析表"], (
            "只能导出主表-09，不能带上「不含风险」或其他表：%s" % wb.sheetnames
        )
        rows = [tuple(c.value for c in row) for row in wb.active.iter_rows()]
    finally:
        wb.close()
    flat = " ".join("" if v is None else str(v) for row in rows for v in row)
    assert "010101001001" in flat
    assert "项目编码" in flat
    assert "A1-130" in flat
    assert "010101003001" in flat
    assert "A1-105" in flat
    assert "A1-18" in flat
    assert "不含风险" not in flat
    import re
    from collections import defaultdict
    bill_re = re.compile(r"^(?:\d{9}|\d{12}|\d{2}[A-Z]\d{3})$")
    quota_re = re.compile(r"^[A-Z]{0,2}\d{1,2}-\d{1,3}$")
    current = None
    hang = defaultdict(list)
    for row in rows:
        for v in row:
            t = "" if v is None else str(v).strip()
            if bill_re.match(t):
                current = t
            if quota_re.match(t) and current and t not in hang[current]:
                hang[current].append(t)
    assert any(len(qs) >= 2 for qs in hang.values()), "应保留一条清单挂多条定额"


# ── 已转换 xlsx（含正式表名与定额行） ────────────────────
def test_silent_export_table09_from_converted_xlsx(tmp_path):
    src = _require(XLSX_T09)
    out = tmp_path / "jz_table09.xlsx"
    result = export_table09(str(src), str(out))
    assert out.is_file()
    assert "综合单价分析" in result.sheet_title
    assert "不含风险" not in result.sheet_title
    assert "表-09-1" not in result.sheet_title
    wb = openpyxl.load_workbook(out, data_only=True)
    try:
        assert len(wb.sheetnames) == 1, "只能导出一张表：%s" % wb.sheetnames
        assert "综合单价分析" in wb.sheetnames[0]
        rows = [tuple(c.value for c in row) for row in wb.active.iter_rows()]
    finally:
        wb.close()
    import re

    bill_re = re.compile(r"^(?:\d{9}|\d{12}|\d{2}[A-Z]\d{3})$")
    quota_re = re.compile(r"^[A-Z]{0,2}\d{1,2}-\d{1,3}$")
    bills, quotas = set(), set()
    for row in rows:
        for v in row:
            t = "" if v is None else str(v).strip()
            if bill_re.match(t):
                bills.add(t)
            if quota_re.match(t):
                quotas.add(t)
    assert len(bills) >= 20, "导出表清单编码过少：%d" % len(bills)
    assert len(quotas) >= 40, "导出表定额编号过少：%d" % len(quotas)
    assert result.n_bill_codes == len(bills)
    assert result.n_quota_nos == len(quotas)


# ── CLI ──────────────────────────────────────────────────
def test_cli_exports_and_prints_output_path(tmp_path, capsys):
    src = _require(XLS_T09)
    out = tmp_path / "cli_table09.xlsx"
    from tools.gbq4_export import main

    rc = main([str(src), "--out", str(out)])
    assert rc == 0
    assert out.is_file()
    # 用例名承诺「prints_output_path」：用户是照着提示去找文件的，这条路径本身就是交付面，
    # 所以必须验它印出来的那个路径 == 真实产物且存在（Chief 2026-11-18 裁决：补断言、不改名）。
    printed = capsys.readouterr().out
    assert "EXPORT_TABLE09" in printed, printed
    assert " out=" in printed, "stdout 未打印输出路径：%r" % printed
    shown = printed.split(" out=", 1)[1].split(" bills=", 1)[0].strip()
    assert Path(shown).is_file(), "印出的路径不存在：%s" % shown
    assert os.path.samefile(shown, str(out)), (
        "印出的路径与实际产物不是同一个文件：printed=%s actual=%s" % (shown, out)
    )


def test_cli_encrypted_gbq4_exits_nonzero(tmp_path, capsys):
    src = _require(GBQ4_SAMPLE)
    out = tmp_path / "cli_no.xlsx"
    from tools.gbq4_export import main

    rc = main([str(src), "--out", str(out)])
    assert rc == 1
    err = capsys.readouterr().err
    assert "表-09" in err or "GBQ.GSP" in err or "加密" in err
    assert not out.exists()
