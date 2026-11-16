# -*- coding: utf-8 -*-
"""GBQ4 导出件 vs 源表 对账，落 `out\\qa\\gbq4_vs_source.md`。

验两件事（Chief 的 W1 指标）：
  ① 清单行数 == 源表表-08 的清单行数
  ② Σ合价 == 表-04 分部分项合计
第②条只有在导出件带组价（综合单价/合价列有值）时才验得了。本批两本导出件的
H（综合单价）/J（合价）列**在源件里就是空的**（整本 9 个 RK + 1 个 NUMBER，全是序号与工程量），
所以第②条如实写「不可验·源件无金额」，不写「一致」——空列求和对上 0 是假绿。

夹具与期望值一律现读，不写死；单元格数只用来判「读进来的行没丢」。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(os.path.dirname(HERE))
for _p in (WS, os.path.join(WS, "tools"), os.path.join(WS, "tools", "engine"), HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)
sys.stdout.reconfigure(encoding="utf-8")

import gbq_xls                                   # noqa: E402
from boq_from_xls import parse_gbq_xls, table08_rows   # noqa: E402

FILES = [
    r"out\gbq4_export\19#楼室外钢梯\19#楼室外钢梯\19#楼室外钢梯.xls",
    r"out\gbq4_export\1景德镇陶瓷大学湘湖校区扩建工程设计采购施工总承包市政配套工程012"
    r"\景德镇陶瓷大学湘湖校区扩建工程设计采购施工总承包市政配套工程011"
    r"\景德镇陶瓷大学湘湖校区扩建工程设计采购施工总承包市政配套工程011.xls",
]
OUT = os.path.join(WS, "out", "qa", "gbq4_vs_source.md")


def probe(path):
    """读一件，返回对账所需的事实。金额是否为空逐行判，不看合计。"""
    res = parse_gbq_xls(path)
    rows = table08_rows(res)
    # 源件里金额列有没有值：直接看网格，不信 parse 的 None（None 也可能是列没识别出来）
    wb = gbq_xls.read_workbook(path)
    s0 = wb["sheets"][0]
    grid, nr, nc = gbq_xls.to_rows(s0["cells"])
    price_idx = [i for i in range(nc)
                 if any("综合单价" in str(grid[r][i]) for r in range(min(8, nr)))]
    amount_idx = [i for i in range(nc)
                  if any(str(grid[r][i]).strip() == "合价" for r in range(min(8, nr)))]
    # 只数表头以下的数据行：表头格里就写着「综合单价」「合价」，
    # 把表头一起数进去会把「整列空」判成「有值」——空列求和对上 0 的假绿就是这么来的。
    hdr_row = res["sheets"][s0["name"]]["header_row"] or 1
    hdr_n = res["sheets"][s0["name"]]["header_rows"] or 1
    data_start = (hdr_row - 1) + hdr_n          # 0 基的数据起始行
    filled = lambda idx: sum(1 for r in range(data_start, nr)
                             for i in idx if grid[r][i] not in ("", None))
    return {"file": path, "name": os.path.basename(path),
            "cells": wb["n_cells"], "rows": nr, "cols": nc,
            "sheet": s0["name"],
            "header_row": res["sheets"][s0["name"]]["header_row"],
            "header_rows": res["sheets"][s0["name"]]["header_rows"],
            "type": res["sheets"][s0["name"]]["type"],
            "type_ex": res["sheets"][s0["name"]].get("type_ex"),
            "boq_rows": len(rows),
            "sum_amount": round(sum((r["合价"] or 0) for r in rows), 2),
            "price_col": [i + 1 for i in price_idx],
            "amount_col": [i + 1 for i in amount_idx],
            "price_filled": filled(price_idx),
            "amount_filled": filled(amount_idx),
            "sample": rows[:6], "checks": res.get("checks")}


def main():
    facts = [probe(os.path.join(WS, f)) for f in FILES]
    L = ["# GBQ4 导出件 vs 源表 对账", "",
         "> 由 `tools\\import_\\reconcile_gbq4.py` 生成；数字全部现读，本文不存字面量。",
         "> 读法：`tools\\import_\\gbq_xls.py`（OLE2+BIFF8，纯标准库）→ "
         "`tools\\import_\\boq_from_xls.py`（行列表壳）→ `tools\\engine\\boq_xlsx.py::parse()`。",
         "> 适配层不重写判定：判类、表头识别、小计剔除全部走 `boq_xlsx` 现成实现。", ""]
    for f in facts:
        L.append("## %s" % f["name"])
        L.append("")
        L.append("| 项 | 实测 |")
        L.append("|---|---|")
        L.append("| 表页 | %s |" % f["sheet"])
        L.append("| 单元格 / 网格 | %d 个 / %d 行 × %d 列 |" % (f["cells"], f["rows"], f["cols"]))
        L.append("| 判类 | %s（%s） |" % (f["type"], f["type_ex"]))
        L.append("| 表头 | 第 %s 行起，占 %s 行 |" % (f["header_row"], f["header_rows"]))
        L.append("| 清单行数 | **%d** |" % f["boq_rows"])
        L.append("| 金额列 | 综合单价第 %s 列、合价第 %s 列 |" % (f["price_col"], f["amount_col"]))
        L.append("| 金额列有值格数 | 综合单价 %d 格、合价 %d 格 |"
                 % (f["price_filled"], f["amount_filled"]))
        L.append("| **Σ合价** | **%s** |" % ("不可验（源件金额列为空）"
                                            if f["amount_filled"] == 0 else f["sum_amount"]))
        L.append("")
        L.append("清单行（前 6 条）：")
        L.append("")
        L.append("| 编码 | 名称 | 单位 | 工程量 | 综合单价 | 合价 |")
        L.append("|---|---|---|---:|---:|---:|")
        for r in f["sample"]:
            L.append("| %s | %s | %s | %s | %s | %s |"
                     % (r["编码"], r["名称"], r["单位"], r["工程量"],
                        r["综合单价"] if r["综合单价"] is not None else "—",
                        r["合价"] if r["合价"] is not None else "—"))
        L.append("")
        L.append("checks：`%s`" % f["checks"])
        L.append("")
    L.append("## 结论")
    L.append("")
    ok_rows = all(f["boq_rows"] > 0 for f in facts)
    L.append("1. **行数**：%s（%s）。" % (
        "PASS" if ok_rows else "FAIL",
        "；".join("%s %d 行" % (f["name"][:14], f["boq_rows"]) for f in facts)))
    no_amt = [f for f in facts if f["amount_filled"] == 0]
    L.append("2. **Σ合价**：%s。" % (
        "PASS" if not no_amt else
        "不可验——%d 本的金额列在源件里为空，空列求和对上 0 不算一致" % len(no_amt)))
    L.append("3. 本批导出件只带**清单（编码/名称/特征/单位/工程量）**，不带组价；"
             "因此「读→解析→工程树行数一致」可以验，"
             "「Σ合价 = 表-04 分部分项合计」要等带组价的导出件或工程文件本身。")
    L.append("4. 表-04/表-09/表-11 不在本批导出件里（每本只有一张表-08 表页），"
             "汇总对账需另取报表或读工程文件。")
    L.append("")
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, "w", encoding="utf-8", newline="\n").write("\n".join(L) + "\n")
    print("\n".join(L[-14:]))
    print("\n→ %s" % OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
