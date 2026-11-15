# -*- coding: utf-8 -*-
"""规格列污染检查：规格列是否出现「纯数字」（如 150）、或价格/单位被写进规格。
输出：_gate/规格污染检查.md（含 10 条样例）
"""
import os, re, sqlite3, sys
from collections import Counter
sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\信息价\info_price.sqlite"
GATE = r"D:\dsh\计价软件\out\信息价\_gate"
NUM = re.compile(r"^\d+(?:\.\d+)?$")
UNITISH = re.compile(r"^(t|kg|m|m2|m3|个|只|套|块|米|吨)$", re.I)

con = sqlite3.connect("file:" + DB + "?mode=ro", uri=True)
cur = con.cursor()
rows = cur.execute("""select period, page, seq, name, ifnull(spec,''), ifnull(unit,''), ifnull(price,0)
                      from info_price""").fetchall()
pure_num = [r for r in rows if r[4].strip() and NUM.fullmatch(r[4].strip())]
unit_in_spec = [r for r in rows if UNITISH.fullmatch((r[4] or "").strip())]
price_like = [r for r in rows if (r[4] or "").strip() and NUM.fullmatch(r[4].strip())
              and float(r[4]) == float(r[6] or 0) and float(r[6] or 0) > 0]
print("总行 %d" % len(rows))
print("规格为纯数字：%d 行（%.2f%%）" % (len(pure_num), 100.0 * len(pure_num) / len(rows)))
print("规格为单位词：%d 行" % len(unit_in_spec))
print("规格数值==价格：%d 行（价格被写进规格的直接证据）" % len(price_like))
lines = ["# 规格列污染检查", "",
         "| 项 | 行数 | 占比 |", "|---|---|---|",
         "| 规格为纯数字 | %d | %.2f%% |" % (len(pure_num), 100.0 * len(pure_num) / len(rows)),
         "| 规格为单位词 | %d | %.2f%% |" % (len(unit_in_spec), 100.0 * len(unit_in_spec) / len(rows)),
         "| **规格数值 == 价格**（价格写进规格） | %d | %.2f%% |" % (len(price_like), 100.0 * len(price_like) / len(rows)),
         "", "## 样例（规格为纯数字，前 10）", "",
         "| 期次 | 页 | 名称 | 规格 | 单位 | 价格 |", "|---|---|---|---|---|---|"]
for r in pure_num[:10]:
    lines.append("| %s | %s | %s | %s | %s | %s |" % (r[0][:10], r[1], r[2][:14], r[4], r[5], r[6]))
lines += ["", "## 样例（规格数值 == 价格，前 10）", "",
          "| 期次 | 页 | 名称 | 规格 | 单位 | 价格 |", "|---|---|---|---|---|---|"]
for r in price_like[:10]:
    lines.append("| %s | %s | %s | %s | %s | %s |" % (r[0][:10], r[1], r[2][:14], r[4], r[5], r[6]))
open(os.path.join(GATE, "规格污染检查.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
print("\n".join(lines[:8]))
print("-> _gate/规格污染检查.md")
con.close()
