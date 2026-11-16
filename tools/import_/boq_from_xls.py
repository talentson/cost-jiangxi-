# -*- coding: utf-8 -*-
"""GBQ4 导出件（.xls）→ 表-08 行结构：**只做适配层**，解析与判类一律复用现成实现。

复用什么（不重写）
  tools/import_/gbq_xls.py      OLE2 + BIFF8 记录链 → 每张表的 cells（纯标准库）
  tools/engine/boq_xlsx.py      detect_header / classify / _parse_aux / parse 的**全部**
判类不写第二份：直接调 boq_xlsx.parse()，用两个壳把「行列表」当成 openpyxl 的 worksheet。

为什么需要壳：parse() 只用到 worksheet 的四个接口（title / max_row / max_column / cell().value /
iter_rows(values_only=True)）。给它一个同形状的壳，就能原样复用，不必复制判定逻辑；
判定一旦有第二份，改一处漏一处——今天是第七次了。

用法
  python tools\\import_\\boq_from_xls.py <文件.xls> [--json out\\x.json]
  或 import：from import_.boq_from_xls import parse_gbq_xls
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))       # tools\import_
WS = os.path.dirname(os.path.dirname(HERE))              # 工程根
for _p in (WS, os.path.join(WS, "tools"), os.path.join(WS, "tools", "engine"), HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import gbq_xls                      # noqa: E402  (tools/import_)
import boq_xlsx                     # noqa: E402  (tools/engine)


class _Cell:
    """openpyxl 单元格的最小形状：只要 .value。"""
    __slots__ = ("value",)

    def __init__(self, value):
        self.value = value


class RowSheet:
    """把 list[list] 包成 worksheet。行列均 1 基，越界返回 None（与 openpyxl 一致）。"""

    def __init__(self, title, rows):
        self.title = title
        self._rows = rows
        self.max_row = len(rows)
        self.max_column = max((len(r) for r in rows), default=0)

    def cell(self, row, column):
        if not (1 <= row <= self.max_row):
            return _Cell(None)
        r = self._rows[row - 1]
        if not (1 <= column <= len(r)):
            return _Cell(None)
        return _Cell(r[column - 1])

    def iter_rows(self, min_row=1, max_row=None, values_only=True):
        hi = self.max_row if max_row is None else min(max_row, self.max_row)
        for i in range(max(1, min_row), hi + 1):
            r = self._rows[i - 1]
            yield tuple(r) if values_only else tuple(_Cell(v) for v in r)


class RowWorkbook:
    def __init__(self, sheets):
        self.worksheets = sheets


def load_sheets(path):
    """GBQ4 .xls → [(表名, 行列表)]。行列表由 gbq_xls.to_rows 出，不另写。"""
    wb = gbq_xls.read_workbook(path)
    out = []
    for s in wb["sheets"]:
        rows, nr, nc = gbq_xls.to_rows(s["cells"])
        out.append((s["name"], rows, {"n_cells": len(s["cells"]), "n_rows": nr, "n_cols": nc}))
    return out


def parse_gbq_xls(path):
    """调 boq_xlsx.parse()，把结果原样返回（含 sheets/boq/summary/aux/checks）。"""
    sheets = load_sheets(path)
    shim = RowWorkbook([RowSheet(name, rows) for name, rows, _m in sheets])
    res = boq_xlsx.parse(path, workbook=shim)
    res["xls_meta"] = {name: meta for name, _rows, meta in sheets}
    res["source_format"] = "gbq4-xls"
    return res


def table08_rows(res):
    """表-08 行结构（清单项）。只取 boq，不重算合价。"""
    return [{"编码": r.get("code"), "名称": r.get("name"), "单位": r.get("unit"),
             "工程量": r.get("qty"), "综合单价": r.get("price"), "合价": r.get("amount"),
             "分部": r.get("section") or r.get("part"), "行号": r.get("row")}
            for r in res.get("boq") or []]


def main(argv):
    if not argv:
        print("用法：boq_from_xls.py <文件.xls> [--json 输出]")
        return 2
    path = argv[0]
    res = parse_gbq_xls(path)
    rows = table08_rows(res)
    print("文件 %s" % os.path.basename(path))
    for name, meta in res["xls_meta"].items():
        print("  表页 %-40s cells %-4d %d 行 × %d 列"
              % (name, meta["n_cells"], meta["n_rows"], meta["n_cols"]))
    for name, rec in res["sheets"].items():
        print("  判类 %-40s type=%s type_ex=%s header_row=%s rows=%d"
              % (name, rec["type"], rec.get("type_ex"), rec.get("header_row"),
                 rec.get("n_rows", 0)))
    print("清单行 %d ｜ Σ合价 %s ｜ checks %s"
          % (len(rows), round(sum(r["合价"] or 0 for r in rows), 2), res.get("checks")))
    for r in rows[:5]:
        print("   %s %s %s %s %s %s" % (r["编码"], r["名称"], r["单位"],
                                        r["工程量"], r["综合单价"], r["合价"]))
    if "--json" in argv:
        out = argv[argv.index("--json") + 1]
        os.makedirs(os.path.dirname(out), exist_ok=True)
        json.dump({"file": path, "rows": rows, "checks": res.get("checks"),
                   "sheets": {k: {"type": v["type"], "type_ex": v.get("type_ex"),
                                  "header_row": v.get("header_row")}
                              for k, v in res["sheets"].items()}},
                  open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        print("  → %s" % out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
