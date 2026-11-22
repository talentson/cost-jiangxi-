# -*- coding: utf-8 -*-
"""Phase 0 统一表格读取适配器（tools/qa/recon/read_sheets.py）。

锁四件事：
  ① `cell_num` 能把**字符串金额**（'355564.14'、'1,234.50'）转成 Decimal，空/破折号给 None；
     非有限值（NaN/Infinity）也给 None；
  ② 锚书（GBQ 老式 .xls）读出的表名与产品解析器 `gbq_xls.read_workbook` 一致，
     且表-04 的「投标报价合计」355564.14 能读出来——
     该值在原表里是**字符串**单元格（表-04 末行「投标报价合计=一+二+三+四+五」的金额(元)列），
     所以 ① 是 ② 的前提；
  ③ **回落链路**：xlrd 抛异常、或 xlrd 读出 0 个单元格（GBQ 老格式）→ 都必须回落 gbq_xls；
     **两条路都失败时必须报错**，不能静默返回「空表」（否则 Task 3 会把「读不出来的书」
     记成「没有数据的书」）；
  ④ `.xlsx` 走 openpyxl：日期 → `YYYY-MM-DD`、`None` → `""`、各行等宽。

锚书路径按仓库根解析（不依赖 pytest 的 CWD），缺书才 skip。
"""
from __future__ import annotations

import os
from decimal import Decimal

import pytest

WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANCHOR = os.path.join(WS, "samples", "nas_工程样本", "建筑工程.xls")


# ---------------------------------------------------------------- ① 金额解析
def test_string_amount_is_parsed():
    from tools.qa.recon.read_sheets import cell_num

    assert cell_num("355564.14") == Decimal("355564.14")
    assert cell_num("1,234.50") == Decimal("1234.50")
    assert cell_num("") is None
    assert cell_num("—") is None


def test_cell_num_rejects_non_finite_decimal():
    """非有限 Decimal 与非有限字符串一样给 None（不能把 NaN 当金额算）。"""
    from tools.qa.recon.read_sheets import cell_num

    assert cell_num(Decimal("NaN")) is None
    assert cell_num(Decimal("Infinity")) is None
    assert cell_num(Decimal("-Infinity")) is None
    assert cell_num(Decimal("2.5")) == Decimal("2.5")


# ---------------------------------------------------------------- ② 锚书
def test_anchor_xls_reads_same_sheets_as_gbq_xls():
    from tools.qa.recon.read_sheets import cell_num, read_sheets
    from tools.import_ import gbq_xls

    p = ANCHOR
    if not os.path.exists(p):
        pytest.skip("缺锚书")
    sheets = read_sheets(p)                       # 锚书只解析一次，下面复用
    ours = {s["name"] for s in sheets}
    theirs = {s["name"] for s in gbq_xls.read_workbook(p)["sheets"]}
    assert ours == theirs
    # 表-04 投标报价合计必须是 355564.14
    t04 = next(s for s in sheets if s["name"].startswith("表-04"))
    nums = [cell_num(v) for row in t04["rows"] for v in row]
    assert Decimal("355564.14") in nums


def test_anchor_falls_back_to_gbq_reader():
    """锚书是 GBQ 老格式：xlrd 读出 0 行 → 实际读取器必须记 `gbq_xls`。"""
    from tools.qa.recon.read_sheets import read_sheets_with_reader

    if not os.path.exists(ANCHOR):
        pytest.skip("缺锚书")
    sheets, reader = read_sheets_with_reader(ANCHOR)

    assert reader == "gbq_xls"
    assert any(s["name"].startswith("表-04") for s in sheets)


# ---------------------------------------------------------------- ③ 回落链路
def _dummy_xls(tmp_path):
    p = tmp_path / "book.xls"
    p.write_bytes(b"not a real workbook")
    return str(p)


def test_xlrd_exception_triggers_gbq_fallback(tmp_path, monkeypatch):
    """xlrd 直接抛异常 → 回落 gbq_xls（不得因异常把整本书丢掉）。"""
    import tools.qa.recon.read_sheets as rs

    seen = {}

    def boom_xlrd(path):
        raise RuntimeError("xlrd 打不开")

    def fake_gbq(path):
        seen["path"] = path
        return [{"name": "表-04 单位工程投标报价汇总表", "rows": [["合计", "355564.14"]]}]

    monkeypatch.setattr(rs, "_read_xls_xlrd", boom_xlrd)
    monkeypatch.setattr(rs, "_read_xls_gbq", fake_gbq)

    p = _dummy_xls(tmp_path)
    sheets, reader = rs.read_sheets_with_reader(p)

    assert reader == "gbq_xls"
    assert seen["path"] == p
    assert sheets[0]["name"].startswith("表-04")
    assert rs.cell_num(sheets[0]["rows"][0][1]) == Decimal("355564.14")


def test_zero_cell_xlrd_triggers_gbq_fallback(tmp_path, monkeypatch):
    """xlrd 打开了却读出 0 个单元格（GBQ 老格式不合规）→ 回落 gbq_xls。"""
    import tools.qa.recon.read_sheets as rs

    def fake_xlrd(path):
        return [{"name": "表-04", "rows": [["", ""]]}], 0

    def fake_gbq(path):
        return [{"name": "表-04 单位工程投标报价汇总表", "rows": [["合计", "355564.14"]]}]

    monkeypatch.setattr(rs, "_read_xls_xlrd", fake_xlrd)
    monkeypatch.setattr(rs, "_read_xls_gbq", fake_gbq)

    p = _dummy_xls(tmp_path)
    sheets, reader = rs.read_sheets_with_reader(p)

    assert reader == "gbq_xls"
    assert sheets[0]["name"].startswith("表-04")
    assert rs.cell_num(sheets[0]["rows"][0][1]) == Decimal("355564.14")


def test_zero_cell_xlrd_plus_failing_gbq_raises(tmp_path, monkeypatch):
    """两条路都读不出内容 → **必须报错**，不能静默返回「空表」。

    静默空表会让 Task 3 把「读不出来的书」记成「没有数据的书」。
    """
    import tools.qa.recon.read_sheets as rs

    def fake_xlrd(path):
        return [{"name": "表-04", "rows": [["", ""]]}], 0

    def boom_gbq(path):
        raise ValueError("不是 OLE2 文件")

    monkeypatch.setattr(rs, "_read_xls_xlrd", fake_xlrd)
    monkeypatch.setattr(rs, "_read_xls_gbq", boom_gbq)

    p = _dummy_xls(tmp_path)
    with pytest.raises(ValueError) as excinfo:
        rs.read_sheets_with_reader(p)

    message = str(excinfo.value)
    assert "不是 OLE2 文件" in message          # 回落失败的原因要透出来
    assert "0 个非空单元格" in message          # xlrd 侧的上下文也要留住


def test_xlrd_and_gbq_both_failing_raises(tmp_path, monkeypatch):
    """xlrd 抛异常 + 回落也抛异常 → 报错，两边原因都在消息里。"""
    import tools.qa.recon.read_sheets as rs

    def boom_xlrd(path):
        raise RuntimeError("xlrd 打不开")

    def boom_gbq(path):
        raise ValueError("不是 OLE2 文件")

    monkeypatch.setattr(rs, "_read_xls_xlrd", boom_xlrd)
    monkeypatch.setattr(rs, "_read_xls_gbq", boom_gbq)

    p = _dummy_xls(tmp_path)
    with pytest.raises(ValueError) as excinfo:
        rs.read_sheets_with_reader(p)

    message = str(excinfo.value)
    assert "xlrd 打不开" in message
    assert "不是 OLE2 文件" in message


# ---------------------------------------------------------------- ④ .xlsx
def test_xlsx_dispatch_normalizes_and_rectifies(tmp_path):
    """`.xlsx` 走 openpyxl：日期 → ISO、`None` → `""`、各行等宽。"""
    import datetime

    import openpyxl

    from tools.qa.recon.read_sheets import read_sheets_with_reader

    p = tmp_path / "book.xlsx"
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "表-08 分部分项"
    sheet.append(["编码", "数量", "日期", "备注"])
    sheet.append(["A1-1", 38.406, datetime.date(2024, 5, 1), None])
    book.save(p)
    book.close()

    sheets, reader = read_sheets_with_reader(str(p))

    assert reader == "openpyxl"
    assert [s["name"] for s in sheets] == ["表-08 分部分项"]
    rows = sheets[0]["rows"]
    assert rows[1][0] == "A1-1"
    assert rows[1][2] == "2024-05-01"        # date -> YYYY-MM-DD
    assert rows[1][3] == ""                  # None -> ""
    assert rows[0][3] == "备注"              # 表头第 4 列原样保留
    assert {len(r) for r in rows} == {4}      # 行宽一致（矩形）
