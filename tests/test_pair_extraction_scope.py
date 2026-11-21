# -*- coding: utf-8 -*-
"""表-09 配对抽取：**页内重复保留，跨页变体去掉**（外援 2026-11-19 定位）。

同一文件里 ``seen`` 出现过 4 次，先前删错了函数；`pairs_from_book` 里那处才是
nas 那条路径真正走的。两种「重复」长得一样、含义相反：

    页内重复   同一张表页里 B5-259 出现两次（钢吊车梁「刷防锈漆两遍」）  → **保留**
    跨页重复   表-09 与 表-09（不含风险）两版都有同一行                  → **去掉**

一律保留会把多表页件整体翻倍；一律去掉会把「两遍」吃成「一遍」（本件 67 → 64）。

判据（Chief 采纳，两条并列，缺一不可）：
    ① 挂接行数 == 源件出现次数（本件 67）—— 防「吃掉重复」
    ② 唯一 (清单, 定额) 对数 == 源件对数（本件 64）—— 防「虚增」
"""
import os
from decimal import Decimal

import openpyxl
import pytest

from tools.engine.extract_nas_pairs import pairs_from_book

WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAS = os.path.join(WS, "samples", "nas_工程样本", "建筑工程.xls")


def _mk_book(path, sheets):
    """sheets: [(title, rows)]，rows 为二维列表。"""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for title, rows in sheets:
        ws = wb.create_sheet(title[:31])
        for r in rows:
            ws.append(r)
    wb.save(path)
    return path


HEAD = ["序号", "项目编码", "项目名称", "项目特征", "单位", "数量"]
BILL = ["", "010604002001", "钢吊车梁", "刷防锈漆两遍", "t", "10"]
Q1 = ["", "B5-259", "红丹防锈漆一遍", "", "", "0.1"]
Q2 = ["", "B5-259", "红丹防锈漆一遍", "", "", "0.1"]
Q3 = ["", "B5-260", "红丹防锈漆增一遍", "", "", "0.05"]


def test_variant_selection_keeps_one_group():
    """变体选择：含风险/不含风险两组只取一组，且取**整组**（不是一页）。

    合成表页构造真实版式成本高、且我第一版造错了（返回 []），所以这里直接测
    选择函数本身；端到端由 nas 那条真样本守。
    """
    from tools.engine.extract_nas_pairs import _pick_variant_sheets

    class _S:
        def __init__(self, t):
            self.title = t

    sheets = [
        _S("表-09 工程量清单综合单价分析表（含风险）1"),
        _S("表-09 工程量清单综合单价分析表（含风险）2"),
        _S("表-09 工程量清单综合单价分析表（不含风险）1"),
    ]
    picked = [s.title for s in _pick_variant_sheets(sheets)]
    assert len(picked) == 2, picked                     # 整组 2 页，不是 1 页
    assert all("不含风险" not in t for t in picked)


@pytest.mark.skipif(not os.path.isfile(NAS), reason="缺 nas 样本")
def test_nas_two_criteria():
    """端到端：nas 本件必须同时满足 行数 67 与 唯一对 64。"""
    import subprocess
    import sys
    import tempfile

    from tools.import_.gbq_source import export_table09

    tmp = tempfile.mkdtemp()
    out = os.path.join(tmp, "t09.xlsx")
    export_table09(NAS, out)
    pairs = pairs_from_book(out)
    uniq = {(b, q) for b, q, _n, _h in pairs}
    assert len(uniq) == 64, len(uniq)
    assert len(pairs) == 67, len(pairs)
