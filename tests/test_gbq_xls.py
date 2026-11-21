# -*- coding: utf-8 -*-
"""GBQ4 导出件读取器（BIFF8 纯标准库）的独立验收测试。

写域：tests/（计价测试）。**不改实现**——实现归 tools/import_/gbq_xls.py（数据侧）。

用两本真实件做夹具：
  A  19#楼室外钢梯.xls            352 单元格 / 32 行 / 11 列 / 5 条清单
  B  …市政配套工程011.xls         385 单元格 / 35 行 / 11 列 / 4 条清单

三条断言层级：
  ① 结构（单元格/行/列）——证明「读得出」，不是空壳；
  ② 内容逐条（编码/名称/单位/工程量）——证明「读得对」，值不是乱码或 5.3e-315；
  ③ 缺项事实（金额列全空）——把「验不了 Σ合价」变成机检事实：
     将来 GBQ 导出带金额时本条会红，逼着更新验收口径，而不是一直含糊「未验」。
"""
import os
import sys

import pytest

WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(WS, "tools", "import_"))

import gbq_xls  # noqa: E402


REAL = {
    "steel_stair": os.path.join(
        WS, "out", "gbq4_export", "19#楼室外钢梯", "19#楼室外钢梯", "19#楼室外钢梯.xls"),
    "xianghu_011": os.path.join(
        WS, "out", "gbq4_export",
        "1景德镇陶瓷大学湘湖校区扩建工程设计采购施工总承包市政配套工程012",
        "景德镇陶瓷大学湘湖校区扩建工程设计采购施工总承包市政配套工程011",
        "景德镇陶瓷大学湘湖校区扩建工程设计采购施工总承包市政配套工程011.xls"),
}

# 逐条清单基线（我读原始件逐行核对后登记；改这里等于改验收基准）
BOQ_BASELINE = {
    "steel_stair": [
        # (序号, 编码, 名称, 单位, 工程量)
        (1, "011503001001", "镀锌钢管", "m", 12.065),
        (2, "010606008001", "钢梯", "t", 2.13),
        (3, "010606013001", "零星钢构件", "t", 1.468),
        (4, "010516002001", "预埋铁件", "t", 0.09),
        (5, "010516001001", "螺栓", "t", 32),
    ],
    "xianghu_011": [
        (1, "040101001001", "机械平整场地", "m2", 2585.65),
        (2, "040202001001", "路床(槽）整形", "m2", 2585.65),
        (3, "040202011001", "碎石", "m2", 2585.65),
        (4, "050102002001", "栽植灌木", "株", 3),
    ],
}


def _read(key):
    """只读**表-08 那一页**。

    导出件自 2026-11-17 起是「一工程一工作簿、多张报表各占一页」
    （表-08／表-11／表-13／表-21／表-22），`read_xls` 会把各页单元格并进同一个
    字典、不同页的同坐标互相覆盖，所以这里必须按页名选表。
    基线数值仍是原表-08 的实测值，未放宽。
    """
    p = REAL[key]
    if not os.path.isfile(p):
        pytest.skip("真实件缺失，无法判：%s" % p)
    for sheet in gbq_xls.read_workbook(p)["sheets"]:
        if "表-08" in sheet["name"]:
            cells = sheet["cells"]
            rows, nr, nc = gbq_xls.to_rows(cells)
            return cells, rows, nr, nc
    pytest.skip("件内无表-08 页，无法判：%s" % p)


# ── ① 结构 ────────────────────────────────────────────────
@pytest.mark.parametrize("key,cells_n,rows_n,cols_n", [
    ("steel_stair", 352, 32, 11),
    ("xianghu_011", 385, 35, 11),
])
def test_structure(key, cells_n, rows_n, cols_n):
    cells, _rows, nr, nc = _read(key)
    assert len(cells) == cells_n, "单元格数变了：%d != %d" % (len(cells), cells_n)
    assert (nr, nc) == (rows_n, cols_n), "表格尺寸变了：%s" % ((nr, nc),)


def test_sheet_title_and_table_no():
    """表页名与表号能在数据里找到——证明读到的是表-08，不是别的表。"""
    for key in REAL:
        _cells, rows, nr, nc = _read(key)
        flat = " ".join(str(v) for r in rows for v in r)
        assert "分部分项工程和单价措施项目清单与计价表" in flat
        assert "表-08" in flat
        # 表号落在末行、靠右（实测 J 列 = index 9；版式跨行合并时这里最先错位）
        hit = [(r, c) for r in range(nr) for c in range(nc)
               if str(rows[r][c]).strip() == "表-08"]
        assert hit, "表号未定位"
        assert any(c >= nc - 3 for _r, c in hit), "表号不在右侧栏位：%s" % (hit,)


# ── ② 内容逐条 ────────────────────────────────────────────
@pytest.mark.parametrize("key", list(BOQ_BASELINE))
def test_boq_items_match_source(key):
    """清单行逐条对源表：序号/编码/名称/单位/工程量。"""
    _cells, rows, nr, _nc = _read(key)
    got = []
    for r in range(nr):
        seq = str(rows[r][0]).strip()
        code = str(rows[r][1]).strip()
        if seq.isdigit() and code.isdigit() and len(code) == 12:
            got.append((int(seq), code, str(rows[r][2]).strip(),
                        str(rows[r][5]).strip(), rows[r][6]))
    assert len(got) == len(BOQ_BASELINE[key]), \
        "清单条数不符：%d != %d\n%s" % (len(got), len(BOQ_BASELINE[key]), got)
    for g, w in zip(got, BOQ_BASELINE[key]):
        assert g[0] == w[0] and g[1] == w[1] and g[2] == w[2] and g[3] == w[3], \
            "清单字段不符：%s != %s" % (g[:4], w[:4])
        assert abs(float(g[4]) - float(w[4])) <= 1e-6, \
            "工程量不符：%s != %s" % (g[4], w[4])


def test_quantities_not_rk_byte_swapped():
    """回归：RK 的 4 字节是双精度高 4 字节，放低位会解成 5.3e-315。"""
    for key in REAL:
        _cells, rows, nr, nc = _read(key)
        for r in range(nr):
            for c in range(nc):
                v = rows[r][c]
                if isinstance(v, float):
                    assert not (0 < abs(v) < 1e-6), \
                        "R%dC%d 出现疑似 RK 错位值：%r" % (r, c, v)


def test_read_xls_picks_bill_sheet_not_merged():
    """回归：多页工作簿上 read_xls 必须只出「表-08」那一页。

    2026-11-17 批量导出把 4 张报表加进同一个工作簿后，旧 read_xls 把各页 cells
    并进同一字典，同坐标互相覆盖——表头三行被别页清空，`gccp_xlsx._header_map_rows`
    抛「表-08 未找到表头」。这条钉住选页：read_xls == 表-08 页，且多页件总格数更大。
    """
    for key in REAL:
        p = REAL[key]
        if not os.path.isfile(p):
            pytest.skip("真实件缺失，无法判：%s" % p)
        wb = gbq_xls.read_workbook(p)
        bill = [s for s in wb["sheets"] if str(s["name"]).startswith("表-08")]
        assert bill, "件内无表-08 页：%s" % p
        assert gbq_xls.read_xls(p) == bill[0]["cells"], "%s 选错页" % key
        if len(wb["sheets"]) > 1:
            assert wb["n_cells"] > len(bill[0]["cells"]), \
                "%s 多页件总格数 %d 不大于表-08 单页 %d，合并退化的证据不成立" % (
                    key, wb["n_cells"], len(bill[0]["cells"]))


def test_rk_value_high_word():
    """RK 编码单测：整数 1.0 的 RK = 0x3FF00000（高 4 字节在前）。"""
    assert gbq_xls.rk_value(0x3FF00000) == 1.0
    assert gbq_xls.rk_value(0x40000000) == 2.0


# ── ③ 缺项事实（把「验不了」变成机检）──────────────────────
@pytest.mark.parametrize("key", list(REAL))
def test_amount_columns_are_empty(key):
    """本批 GBQ4 导出件**不含金额**：综合单价(H) / 其中(I) / 合价(J) / 暂估价(K) 全空。

    这不是缺陷，是导出口径（只导清单骨架、不导组价结果）。
    后果：`Σ合价 == 表-04 分部分项合计` 在这批件上**无法验证**，已登记「未验·缺源」。
    将来导出件带金额时本条会红——那时才谈得上验合价。

    只查**清单数据行**（序号为数字且编码 12 位）：表头行里 H 列写着「金额（元）」、
    J 列写着「合价」、页脚行右侧写着「第 1 页 共 1 页」，那些是版式文字不是金额。
    """
    _cells, rows, nr, _nc = _read(key)
    filled = []
    for r in range(nr):
        seq, code = str(rows[r][0]).strip(), str(rows[r][1]).strip()
        if not (seq.isdigit() and code.isdigit() and len(code) == 12):
            continue
        for c in (7, 8, 9, 10):
            s = str(rows[r][c]).strip()
            if s:
                filled.append((r, c, s))
    assert not filled, "清单行金额列出现非空内容，验收口径需更新：%s" % filled[:5]
