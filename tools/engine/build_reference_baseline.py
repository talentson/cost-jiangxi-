# -*- coding: utf-8 -*-
"""以白改黑参考件建立「表格样式基线」：逐 sheet 抽表头/列数/合并数，并用 sheet_registry 判定类型。

产物：
  out\\参考表格样式基线_20261115.json   机器读（每 sheet 一条，含列头原文）
  out\\参考表格样式基线_20261115.md     人读（按 sheet 名聚合）
"""
import glob
import json
import os
import sys
from collections import Counter, OrderedDict

sys.stdout.reconfigure(encoding="utf-8")
import openpyxl  # noqa: E402

WS = r"D:\dsh\计价软件"
sys.path.insert(0, os.path.join(WS, "tools", "engine"))
import sheet_registry as SR  # noqa: E402

ROOT = os.path.join(WS, "samples", "白改黑")


def header_of(ws):
    """取前 8 行里非空单元格最多的一行当表头。"""
    best, best_n = None, 0
    for row in ws.iter_rows(min_row=1, max_row=min(8, ws.max_row), values_only=True):
        vals = [("" if v is None else str(v).strip()) for v in row]
        n = sum(1 for v in vals if v)
        if n > best_n:
            best, best_n = vals, n
    return [v for v in (best or []) if True], best_n


records = []
for p in sorted(glob.glob(os.path.join(ROOT, "**", "*.xlsx"), recursive=True)):
    rel = os.path.relpath(p, ROOT)
    try:
        wb = openpyxl.load_workbook(p, data_only=True, read_only=False)
    except Exception as e:
        records.append({"file": rel, "error": str(e)[:120]})
        continue
    for ws in wb.worksheets:
        cols, n = header_of(ws)
        cols_trim = [c for c in cols]
        while cols_trim and not cols_trim[-1]:
            cols_trim.pop()
        kind = "n/a"
        try:
            kind = SR.classify_sheet(ws.title, [c for c in cols_trim if c])
        except Exception:
            pass
        records.append({
            "file": rel,
            "sheet": ws.title,
            "rows": ws.max_row,
            "cols": ws.max_column,
            "header_cells": n,
            "header": cols_trim,
            "merged": len(list(ws.merged_cells.ranges)),
            "kind": kind,
        })
    wb.close()

out_json = os.path.join(WS, "out", "参考表格样式基线_20261115.json")
with open(out_json, "w", encoding="utf-8") as f:
    json.dump(records, f, ensure_ascii=False, indent=1)
print("records:", len(records), "->", out_json)

# 聚合（按 sheet 名）
agg = OrderedDict()
for r in records:
    if "error" in r:
        continue
    key = r["sheet"]
    a = agg.setdefault(key, {"sheets": 0, "kinds": Counter(), "cols_seen": [], "merges": [], "rows": []})
    a["sheets"] += 1
    a["kinds"][r["kind"]] += 1
    a["cols_seen"].append(tuple(r["header"]))
    a["merges"].append(r["merged"])
    a["rows"].append(r["rows"])

lines = ["# 白改黑参考件 · 表格样式基线（2026-11-15）", "",
         "来源：`samples\\白改黑\\**\\*.xlsx`（%d 个工作簿 / %d 个 sheet）。机器读件：`out\\参考表格样式基线_20261115.json`。" % (
             len({r["file"] for r in records if "file" in r}), len([r for r in records if "sheet" in r])),
         "", "## 按 sheet 名聚合", "",
         "| sheet 名 | 出现次数 | 行数范围 | 列数(表头非空) | 合并区(中位) | 解析器判定 | 表头首 8 列 |",
         "|---|---:|---|---:|---:|---|---|"]
for name, a in agg.items():
    common_cols = a["cols_seen"][0]
    ncol = sum(1 for c in common_cols if c)
    rows = sorted(a["rows"])
    merges = sorted(a["merges"])
    kind = a["kinds"].most_common(1)[0][0]
    head8 = " / ".join(common_cols[:8])
    lines.append("| %s | %d | %d–%d | %d | %d | %s | %s |" % (
        name.replace("|", "\\|"), a["sheets"], rows[0], rows[-1], ncol,
        merges[len(merges) // 2], kind, head8.replace("|", "\\|")))

lines += ["", "## 未识别的 sheet（需要补 sheet_registry 指纹或确认非计价表）", ""]
unknown = [r for r in records if r.get("kind") in ("未知", "n/a")]
for r in unknown[:40]:
    lines.append("- `%s` / %s :: %s" % (r["file"], r.get("sheet"), " / ".join(r.get("header", [])[:6])))
if not unknown:
    lines.append("- 无")

out_md = os.path.join(WS, "out", "参考表格样式基线_20261115.md")
with open(out_md, "w", encoding="utf-8", newline="") as f:
    f.write("\n".join(lines) + "\n")
print("->", out_md, "sheets:", len(agg), "unknown:", len(unknown))
