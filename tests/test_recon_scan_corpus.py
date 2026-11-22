# -*- coding: utf-8 -*-
"""Phase 0 语料扫描（tools/qa/recon/scan_corpus.py）——报表族 / 行数 / 金额 / 不可读书。

锁四件事：
  ① `classify` 按表名前缀分「清单族 / 取费表族 / 其他」；
  ② 取费表族：明细行数（表-01 行数）、取费表的直接工程费/总造价、rows 的定额编号；
  ③ 空价书 `priced == 0`（有数量但无金额，不算已计价）；
  ④ 读表抛异常时收进 `errors`，不让异常冒到 `scan_dir`（Task 2 双读器失败会抛）。

测试片段按 task-3-brief.md 原文；仅补 `from decimal import Decimal`（片段里用了 `Decimal`
却没 import，照抄会 NameError，与 Task 2 片段同类问题）。

Fix round 1 追加 5 条覆盖测试（表-09 定额行 / 多块求和 / 无全局行 / 缺值 None+warning /
混合目录 scan_dir），锁定评审的 2 Critical + 3 Important；原 4 条逐字保留。
Fix round 2 追加 1 条：全局「工程造价合计」跟在末块之后必须作整本合计，不覆盖末块合计。
"""
from __future__ import annotations

import os
from decimal import Decimal

from tests._recon_fixtures import make_xlsx


def test_classify_two_families():
    from tools.qa.recon.scan_corpus import classify
    assert classify(["表-08 分部分项", "表-09 综合单价分析"]) == "清单族"
    assert classify(["(3)工程预（结）算表", "(1)工程造价取费表"]) == "取费表族"
    assert classify(["Sheet1"]) == "其他"


def test_scan_blocks_and_amounts(tmp_path):
    from tools.qa.recon.scan_corpus import scan_book
    p = make_xlsx(tmp_path, "a.xlsx", {
        "(3)工程预（结）算表": [["序","定额","项目名称","单位","数量","单价","工资","总价","工资"],
                              ["1","A1-1","人工平整场地","100m2","38.406","238.53","238.53","9160.98","9160.98"]],
        "(1)工程造价取费表": [["一","直接工程费","","","2508038.13"],["六","总造价","","","3000000.00"]],
    })
    b = scan_book(p)
    assert b["family"] == "取费表族"
    assert b["t01_rows"] == 1
    assert b["t04_a"] == Decimal("2508038.13")
    assert b["t04_total"] == Decimal("3000000.00")
    assert b["rows"][0]["code"] == "A1-1"


def test_empty_price_book_is_not_priced(tmp_path):
    from tools.qa.recon.scan_corpus import scan_book
    p = make_xlsx(tmp_path, "b.xlsx", {"(3)工程预（结）算表": [["1","A1-1","x","m2","1","","","",""]]})
    assert scan_book(p)["priced"] == 0


def test_unreadable_book_records_error_and_does_not_raise(tmp_path, monkeypatch):
    import tools.qa.recon.scan_corpus as sc
    monkeypatch.setattr(sc, "read_sheets_with_reader",
                        lambda p: (_ for _ in ()).throw(ValueError("boom")))
    b = sc.scan_book(str(tmp_path / "missing.xlsx"))
    assert b["rows"] == []
    assert b["family"] == "其他"
    assert b["errors"]


# ---------------------------------------------------------------- Fix round 1
def test_qingdan_uses_t09_quota_rows(tmp_path):
    """清单族取 表-09 定额行（不是 表-08 清单行）；L1 = 人工+材料+机械，不含管理费。"""
    from tools.qa.recon.scan_corpus import scan_book
    p = make_xlsx(tmp_path, "qingdan.xlsx", {
        "表-08 分部分项工程量清单与计价表": [
            ["序号", "项目编码", "项目名称", "计量单位", "工程量", "综合单价", "合价"],
            ["1", "010101001001", "平整场地", "m2", "146.36", "0.65", "95.13"],
        ],
        "表-09 工程量清单综合单价分析表": [
            ["项目编码", "010101001001", "项目名称", "平整场地", "", "", "", "", "", "", "", "", "计量单位", "m2"],
            ["清单综合单价组成明细", "", "", "", "", "", "", "", "", "", "", "", "", ""],
            ["编码", "名称", "定额单位", "数量", "", "单价", "", "", "", "合价", "", "", "", ""],
            ["", "", "", "", "", "人工费", "材料费", "机械费", "管理费和利润", "人工费", "", "材料费", "机械费", "管理费和利润"],
            # 三个单价齐全 → L1 = qty × (人工+材料+机械)；合价列留空以锁定该分支
            ["A1-130", "场地平整30cm内 推土机(75kw)", "1000m2", "0.001", "",
             "60", "100", "200", "30", "", "", "", "", "0.03"],
            ["风险费用", "", "", "", "", "", "", "", "", "", "", "", "", ""],
            ["人工单价", "", "小计", "", "", "", "", "", "", "0.06", "", "", "0.57", "0.02"],
            ["清单项目综合单价", "", "", "", "", "", "", "", "", "0.65", "", "", "", ""],
            # 材料单价缺失（col6 空）→ 回落 col9+col11+col12，仍不含管理费
            ["A1-131", "人工挖土", "100m3", "0.01", "", "50", "", "80", "10", "0.50", "", "0.20", "0.30", "0.05"],
        ],
    })
    b = scan_book(p)
    assert b["family"] == "清单族"
    assert b["t09_rows"] == 2
    assert b["t01_rows"] == 0
    assert b["priced"] == 2
    assert len(b["rows"]) == 2
    r0, r1 = b["rows"]
    assert r0["code"] == "A1-130"
    assert r0["unit"] == "1000m2"
    assert r0["qty"] == Decimal("0.001")
    assert r0["amount"] == Decimal("0.36")       # 0.001 × (60+100+200)，不含 30
    assert r0["price"] == Decimal("360")          # amount/qty
    assert r1["code"] == "A1-131"
    assert r1["unit"] == "100m3"
    assert r1["qty"] == Decimal("0.01")
    assert r1["amount"] == Decimal("1.00")       # 0.50+0.20+0.30，不含 0.05
    assert r1["price"] == Decimal("100")          # 1.00/0.01
    # 12 位清单编码（表-08 的清单行）绝不能混进 rows
    assert all(not row["code"].startswith("010101") for row in b["rows"])


def test_two_block_summary_sums_book_a_and_uses_global_total(tmp_path):
    """两块书：t04_a = 各块 a 之和；全局「总计」优先于块合计；blocks[*] 保持块级原值。"""
    from tools.qa.recon.scan_corpus import scan_book
    p = make_xlsx(tmp_path, "two_blocks.xlsx", {
        "(3)工程预（结）算表": [["序", "定额", "项目名称", "单位", "数量", "单价", "工资", "总价", "工资"]],
        "表-04 单位工程投标报价汇总表": [
            ["序号", "项目名称", "金额(元)"],
            ["", "〖建筑工程部分〗", ""],
            ["一", "直接工程费", "1000000.00"],
            ["", "建筑工程造价合计", "1200000.00"],
            ["", "〖装饰工程部分〗", ""],
            ["一", "直接工程费", "18518.95"],
            ["", "装饰工程造价合计", "20000.00"],
            ["", "工程总计", "1220000.00"],
        ],
    })
    b = scan_book(p)
    assert b["family"] == "取费表族"
    assert len(b["blocks"]) == 2
    assert [x["name"] for x in b["blocks"]] == ["建筑工程部分", "装饰工程部分"]
    assert b["blocks"][0]["a"] == Decimal("1000000.00")
    assert b["blocks"][1]["a"] == Decimal("18518.95")
    assert b["blocks"][0]["total"] == Decimal("1200000.00")
    assert b["blocks"][1]["total"] == Decimal("20000.00")
    assert b["t04_a"] == Decimal("1018518.95")       # 两块之和，不是首块
    assert b["t04_total"] == Decimal("1220000.00")   # 全局「总计」，不是最后块合计


def test_multi_block_without_global_total_sums_block_totals(tmp_path):
    """无全局总造价行：t04_total = 各块合计之和（块合计不得冒充整本合计）。"""
    from tools.qa.recon.scan_corpus import scan_book
    p = make_xlsx(tmp_path, "no_global.xlsx", {
        "(3)工程预（结）算表": [["序", "定额", "项目名称", "单位", "数量", "单价", "工资", "总价", "工资"]],
        "表-04 单位工程投标报价汇总表": [
            ["序号", "项目名称", "金额(元)"],
            ["", "〖建筑工程部分〗", ""],
            ["一", "直接工程费", "1000000.00"],
            ["", "建筑工程造价合计", "1200000.00"],
            ["", "〖装饰工程部分〗", ""],
            ["一", "直接工程费", "18518.95"],
            ["", "装饰工程造价合计", "20000.00"],
        ],
    })
    b = scan_book(p)
    assert len(b["blocks"]) == 2
    assert b["t04_a"] == Decimal("1018518.95")
    assert b["t04_total"] == Decimal("1220000.00")   # 1200000 + 20000，不是 20000


def test_multi_block_missing_values_are_none_with_warning(tmp_path):
    """缺任一块 a / 无全局行且块合计不全 → None + warning，不伪造。"""
    from tools.qa.recon.scan_corpus import scan_book
    p = make_xlsx(tmp_path, "missing_blocks.xlsx", {
        "(3)工程预（结）算表": [["序", "定额", "项目名称", "单位", "数量", "单价", "工资", "总价", "工资"]],
        "表-04 单位工程投标报价汇总表": [
            ["序号", "项目名称", "金额(元)"],
            ["", "〖建筑工程部分〗", ""],
            ["一", "直接工程费", "1000000.00"],
            ["", "建筑工程造价合计", "1200000.00"],
            ["", "〖装饰工程部分〗", ""],           # 缺 a、缺合计
        ],
    })
    b = scan_book(p)
    assert len(b["blocks"]) == 2
    assert b["t04_a"] is None
    assert b["t04_total"] is None
    assert any("直接工程费" in w for w in b["warnings"])
    assert any("总造价" in w for w in b["warnings"])


def test_scan_dir_isolates_unreadable_book(tmp_path):
    """混合目录：好书 + 损坏 .xls；scan_dir 不崩、坏书记 errors、好书仍扫。"""
    from tools.qa.recon.scan_corpus import scan_dir
    root = tmp_path / "corpus"
    root.mkdir()
    make_xlsx(root, "good.xlsx", {
        "(3)工程预（结）算表": [["序", "定额", "项目名称", "单位", "数量", "单价", "工资", "总价", "工资"],
                              ["1", "A1-1", "人工平整场地", "100m2", "38.406",
                               "238.53", "238.53", "9160.98", "9160.98"]],
        "(1)工程造价取费表": [["一", "直接工程费", "", "", "2508038.13"], ["六", "总造价", "", "", "3000000.00"]],
    })
    (root / "bad.xls").write_bytes(b"garbage: not a real workbook")
    books = scan_dir(str(root))
    assert len(books) == 2
    by = {os.path.basename(b["path"]): b for b in books}
    assert set(by) == {"bad.xls", "good.xlsx"}
    assert by["bad.xls"]["errors"]
    assert by["bad.xls"]["rows"] == []
    assert by["bad.xls"]["family"] == "其他"
    assert by["bad.xls"]["priced"] == 0
    assert by["good.xlsx"]["errors"] == []
    assert by["good.xlsx"]["family"] == "取费表族"
    assert by["good.xlsx"]["priced"] == 1


# ---------------------------------------------------------------- Fix round 2
def test_global_gongcheng_zaojia_heji_after_final_block_is_book_total(tmp_path):
    """全局「工程造价合计」跟在末块之后：作整本合计 140，不得覆盖末块合计 20。

    评审锚：块合计 120 / 20 + 全局「工程造价合计 140」→ t04_total 必须是 140，
    而不是把 140 当成末块合计后求和得到的 260。
    """
    from tools.qa.recon.scan_corpus import scan_book
    p = make_xlsx(tmp_path, "global_heji.xlsx", {
        "(3)工程预（结）算表": [["序", "定额", "项目名称", "单位", "数量", "单价", "工资", "总价", "工资"]],
        "表-04 单位工程投标报价汇总表": [
            ["序号", "项目名称", "金额(元)"],
            ["", "〖土建工程部分〗", ""],
            ["一", "直接工程费", "100"],
            ["", "土建工程造价合计", "120"],
            ["", "〖装饰工程部分〗", ""],
            ["一", "直接工程费", "15"],
            ["", "装饰工程造价合计", "20"],
            ["", "工程造价合计", "140"],
        ],
    })
    b = scan_book(p)
    assert b["t04_total"] == Decimal("140")
    assert b["t04_a"] == Decimal("115")
    assert b["blocks"] == [
        {"name": "土建工程部分", "a": Decimal("100"), "total": Decimal("120")},
        {"name": "装饰工程部分", "a": Decimal("15"), "total": Decimal("20")},
    ]
    assert b["errors"] == []
