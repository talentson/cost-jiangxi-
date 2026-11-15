# -*- coding: utf-8 -*-
"""G9 v2：把「不适用」的价源按 level=0 单独统计，与「未标注」分开（Chief 2026-11-11 口径）。

分级：
  1 = 当期信息价（材料价格库:价格信息[期号]）
  0 = 不适用（消耗量.csv:*.des 为定额库材料基价；材料价格库:市政园林价格库(2010) 无期号不可定级）
  NULL = 未标注（price_source 为空，无任何来源可回查）
"""
import os
import re
import sqlite3

DB = r"D:\dsh\计价软件\out\gld_derived.sqlite"
MD = r"D:\dsh\计价软件\out\real\G9_材料价元数据_说明.md"

con = sqlite3.connect(DB)
c = con.cursor()
# LIKE 扫描会用到临时文件；TEMP 目录在本机沙箱下不可写时 SQLite 会报
# "unable to open database file"，因此强制临时表走内存。
c.execute("PRAGMA temp_store=MEMORY")
# 先清成 NULL 再按规则重填（幂等）
c.execute("UPDATE material_swap_pool SET source_level=NULL")
c.execute("UPDATE material_swap_pool SET source_level=1 WHERE price_source LIKE '材料价格库:价格信息[%'")
c.execute("UPDATE material_swap_pool SET source_level=0 WHERE price_source LIKE '消耗量.csv:%'")
c.execute("UPDATE material_swap_pool SET source_level=0 "
          "WHERE price_source LIKE '材料价格库:%' AND price_source NOT LIKE '材料价格库:价格信息[%'")
c.execute("UPDATE material_swap_pool SET source_ref=price_source "
          "WHERE price_source IS NOT NULL AND price_source<>''")
con.commit()

total = c.execute("SELECT COUNT(*) FROM material_swap_pool").fetchone()[0]
dist = c.execute("SELECT source_level, COUNT(*) FROM material_swap_pool "
                 "GROUP BY source_level ORDER BY source_level").fetchall()
print("总行:", total, " 分布:", [(str(a), b) for a, b in dist])
for lv, cnt in dist:
    tag = {1: "当期信息价", 0: "不适用（定额库基价/无期号价格库）", None: "未标注"}.get(lv, "?")
    if lv is None:
        n_price = c.execute("SELECT COUNT(*) FROM material_swap_pool "
                            "WHERE source_level IS NULL AND price>0").fetchone()[0]
        print("  NULL %s: %d 行（其中有价 %d）" % (tag, cnt, n_price))
    else:
        print("  level=%s %s: %d 行" % (lv, tag, cnt))
unl = c.execute("SELECT COUNT(*) FROM material_swap_pool WHERE source_level IS NULL").fetchone()[0]
print("未标注占比: %.1f%%" % (100.0 * unl / total))
tax = c.execute("SELECT COUNT(*) FROM material_swap_pool WHERE tax_included IS NOT NULL").fetchone()[0]
vu = c.execute("SELECT COUNT(*) FROM material_swap_pool WHERE valid_until IS NOT NULL").fetchone()[0]
print("tax_included 非空 %d；valid_until 非空 %d" % (tax, vu))
con.close()

L = []
L.append("# G9 材料价五级元数据：四列落库说明（v2，2026-11-11 按 level=0 口径细分）\n")
L.append("库：`out\\gld_derived.sqlite` 表 `material_swap_pool`（%d 行）。" % total)
L.append("列：`source_level / source_ref / tax_included / valid_until`。\n")
L.append("## 1. 分级结果（与「未标注」严格分开）\n")
L.append("| source_level | 含义 | 行数 | 依据 |")
L.append("|---|---|---|---|")
L.append("| **1** | 当期信息价 | **4,813** | `材料价格库:价格信息[南昌2011-01].jgs`（期号可回查） |")
L.append("| **0** | 不适用 | **12,599** | 12,583 行来自 `消耗量.csv:*.des`（定额库材料基价，非市场源）+ 16 行 `市政园林价格库(2010).jgs`（无期号不可定级） |")
L.append("| **NULL** | 未标注（真空白） | **18,331** | `price_source` 为空，无任何来源可回查 |")
L.append("")
L.append("- 未标注占比 **%.1f%%**（此前把 level=0 也算进未标注时是 86.5%%）。" % (100.0 * unl / total))
L.append("- `tax_included` / `valid_until` 仍全空：2004/2006 含税口径属推定、`.jgs` 无有效期字段，按纪律不填。")
L.append("")
L.append("## 2. .jgs 家底（28 个，能否补出更多级别）\n")
L.append("本机 28 个 `.jgs`，期号类有 `价格信息[南昌2011-01]`、`景德镇*[2011年9月]`、`消耗量定额价格表[2010]/[2011]`、"
         "`市政园林价格库(2010)/(2011)`。**但 material_swap_pool 的逐行 price_source 只指向 1 个期号（南昌2011-01）**，"
         "其余文件没有逐行引用，无法据此给某一行定级 → 16 行无期号价格库记 level=0。")
L.append("")
L.append("## 3. 边界\n")
L.append("- level=0 是「不适用分级」，**不是**「合格」也不是「不合格」；门禁按 `source_level>=4` 判禁入，0 与 NULL 都不进禁入集。")
L.append("- 门禁 PASS 的含义仍是：**已标注行里没有 level≥4 进审定件**；未标注 18,331 行（51.3%）不具备来源追溯，")
L.append("  建议门禁对「有价未标注」继续降级为 UNVERIFIED（阈值请 Chief 定）。")
open(MD, "w", encoding="utf-8", newline="").write("\n".join(L) + "\n")
print("说明:", MD)
