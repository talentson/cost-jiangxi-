# -*- coding: utf-8 -*-
"""G9：给 out\\gld_derived.sqlite.material_swap_pool 加五级元数据四列，并**只按证据填值**。

填值规则（不编数字）：
  1) price_source 形如 `材料价格库:价格信息[南昌2011-01].jgs`
     → source_level=1（当期信息价）、source_ref=原串（含期号）、valid_until 留空（.jgs 无有效期字段）；
  2) price_source 形如 `消耗量.csv:xx.des`
     → source_ref=原串（可回查到具体定额库文件），source_level 留空（定额库材料基价，非信息价，级别未定）；
  3) price_source 为空 → 四列全空（无法回查）。
  tax_included：全部留空。理由：2004/2006 序列材料价按含税预算价属口径推定，本表无逐条原文可证，按纪律不填。

产出：
  - 库内四列 + 现状分布
  - out\\real\\G9_材料价元数据_说明.md（规则、计数、未标注比例、边界）
"""
import os
import re
import sqlite3

ROOT = r"D:\dsh\计价软件"
DB = os.path.join(ROOT, "out", "gld_derived.sqlite")
MD = os.path.join(ROOT, "out", "real", "G9_材料价元数据_说明.md")

RE_INFO = re.compile(r"材料价格库:价格信息\[([^\]]+)\]")

con = sqlite3.connect(DB)
c = con.cursor()
cols = [r[1] for r in c.execute("PRAGMA table_info(material_swap_pool)")]
for col, typ in (("source_level", "INTEGER"), ("source_ref", "TEXT"),
                 ("tax_included", "INTEGER"), ("valid_until", "TEXT")):
    if col not in cols:
        c.execute('ALTER TABLE material_swap_pool ADD COLUMN %s %s' % (col, typ))
        print("加列:", col, typ)
con.commit()

total = c.execute("SELECT COUNT(*) FROM material_swap_pool").fetchone()[0]
with_src = c.execute("SELECT COUNT(*) FROM material_swap_pool WHERE price_source IS NOT NULL AND price_source<>''").fetchone()[0]
info_rows = c.execute("SELECT COUNT(*) FROM material_swap_pool WHERE price_source LIKE '材料价格库:价格信息[%'").fetchone()[0]
des_rows = c.execute("SELECT COUNT(*) FROM material_swap_pool WHERE price_source LIKE '消耗量.csv:%'").fetchone()[0]
other_rows = with_src - info_rows - des_rows
print("总行 %d，有 price_source %d（信息价 %d / 消耗量 %d / 其他 %d）"
      % (total, with_src, info_rows, des_rows, other_rows))

# 1) 信息价行：level=1 + 期号回查
rows = c.execute("SELECT id, price_source FROM material_swap_pool "
                 "WHERE price_source LIKE '材料价格库:价格信息[%'").fetchall()
n_info = 0
periods = {}
for i, src in rows:
    m = RE_INFO.search(src or "")
    if not m:
        continue
    period = m.group(1)
    periods[period] = periods.get(period, 0) + 1
    c.execute("UPDATE material_swap_pool SET source_level=1, source_ref=? WHERE id=?", (src, i))
    n_info += 1

# 2) 消耗量行：只回查来源串，级别留空
rows = c.execute("SELECT id, price_source FROM material_swap_pool "
                 "WHERE price_source LIKE '消耗量.csv:%'").fetchall()
n_des = 0
for i, src in rows:
    c.execute("UPDATE material_swap_pool SET source_ref=? WHERE id=?", (src, i))
    n_des += 1

# 3) 其余有来源串的也回查
rows = c.execute("SELECT id, price_source FROM material_swap_pool "
                 "WHERE price_source IS NOT NULL AND price_source<>'' "
                 "AND source_ref IS NULL").fetchall()
for i, src in rows:
    c.execute("UPDATE material_swap_pool SET source_ref=? WHERE id=?", (src, i))
con.commit()

ref_cnt = c.execute("SELECT COUNT(*) FROM material_swap_pool WHERE source_ref IS NOT NULL").fetchone()[0]
print("填入：level=1 %d 行；source_ref %d 行（信息价 %d + 消耗量 %d + 其他 %d）"
      % (n_info, ref_cnt, n_info, n_des, len(rows)))
print("信息价期号:", periods)

# 校验：level 分布 + 未标注比例
dist = c.execute("SELECT source_level, COUNT(*) FROM material_swap_pool GROUP BY source_level ORDER BY source_level").fetchall()
print("source_level 分布:", [(str(a), b) for a, b in dist])
unlabeled = c.execute("SELECT COUNT(*) FROM material_swap_pool WHERE source_level IS NULL").fetchone()[0]
has_price_unlabeled = c.execute("SELECT COUNT(*) FROM material_swap_pool "
                                "WHERE source_level IS NULL AND price>0").fetchone()[0]
print("未标注 level: %d / %d = %.1f%%（其中有价 %d 行）"
      % (unlabeled, total, 100.0 * unlabeled / total, has_price_unlabeled))
tax = c.execute("SELECT COUNT(*) FROM material_swap_pool WHERE tax_included IS NOT NULL").fetchone()[0]
vu = c.execute("SELECT COUNT(*) FROM material_swap_pool WHERE valid_until IS NOT NULL").fetchone()[0]
print("tax_included 非空 %d；valid_until 非空 %d" % (tax, vu))
con.close()

# 说明文档
L = []
L.append("# G9 材料价五级元数据：四列落库说明\n")
L.append("库：`out\\gld_derived.sqlite` 表 `material_swap_pool`（%d 行）。" % total)
L.append("列：`source_level INTEGER` / `source_ref TEXT` / `tax_included INTEGER` / `valid_until TEXT`。\n")
L.append("## 1. 填值规则（只按证据，不推定）\n")
L.append("| price_source 形态 | source_level | source_ref | tax_included | valid_until | 行数 |")
L.append("|---|---|---|---|---|---|")
L.append("| `材料价格库:价格信息[期号].jgs` | **1（当期信息价）** | 原串（含期号） | 空 | 空 | **%d** |" % n_info)
L.append("| `消耗量.csv:<库>/<文件>.des` | 空（定额库材料基价，非信息价，级别未定） | 原串 | 空 | 空 | **%d** |" % n_des)
L.append("| 其他非空 price_source | 空 | 原串 | 空 | 空 | %d |" % other_rows)
L.append("| 空 price_source | 空 | 空 | 空 | 空 | %d |" % (total - with_src))
L.append("")
L.append("信息价期号：%s。" % (periods or "无"))
L.append("")
L.append("## 2. 为什么 tax_included / valid_until 全部留空\n")
L.append("- `tax_included`：2004/2006 序列材料价按「含税预算价」属**口径推定**，本表没有逐条原文可证；按纪律不填（填了就是编数字）。需从 `.jgs` 原始定价口径或信息价文件原文取证后再填。")
L.append("- `valid_until`：`.jgs` 价格信息只有期号（月），没有发布有效期字段；按「期号月末」推算是规则不是文件事实，故不填。")
L.append("")
L.append("## 3. 未标注比例（门禁必须知道）\n")
L.append("- `source_level` 未标注 **%d / %d = %.1f%%**，其中**有价 %d 行**；" % (unlabeled, total, 100.0 * unlabeled / total, has_price_unlabeled))
L.append("- 这意味着：门禁 G9 判 PASS 只能证明「**已标注行**里没有 level≥4 进审定件」，**不能证明全部 3.5 万行都安全**。")
L.append("- 建议门禁补一条：`未标注比例 > 50%` 或 `有价未标注行 > 0` 时降级为 `G9_RESULT=UNVERIFIED`，避免把「没标注」读成「没问题」。")
L.append("")
L.append("## 4. 复现\n")
L.append("```powershell")
L.append("$env:PYTHONUTF8='1'; $env:TEMP='D:\\dsh\\_tmp'; $env:TMP=$env:TEMP")
L.append("& 'D:\\工作\\audit\\.venv\\Scripts\\python.exe' 'D:\\dsh\\计价软件\\tools\\real\\g9_material_meta.py'")
L.append("& 'D:\\工作\\audit\\.venv\\Scripts\\python.exe' 'D:\\dsh\\计价软件\\tools\\real\\material_price_gate.py'")
L.append("```")
open(MD, "w", encoding="utf-8", newline="").write("\n".join(L) + "\n")
print("说明:", MD)
