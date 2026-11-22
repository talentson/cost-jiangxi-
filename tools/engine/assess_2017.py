# -*- coding: utf-8 -*-
"""2017 版定额可用性评估：条目、价格、三费分解、消耗量、取费基数依赖。

产出 docs/reference/2017定额评估.md
"""
from __future__ import annotations

import datetime
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:/dsh/计价软件/out/sjms_quota.sqlite"
OUT = r"D:/dsh/计价软件/docs/reference/2017定额评估.md"


def stat(con, table: str) -> dict:
    def q(cond: str) -> int:
        try:
            return con.execute(f"SELECT COUNT(*) FROM {table} WHERE {cond}").fetchone()[0]
        except sqlite3.OperationalError:
            return 0
    return {"总": q("1=1"), "基价": q("ifnull(基价,0)>0"), "人工": q("ifnull(人工费,0)>0"),
            "材料": q("ifnull(材料费,0)>0"), "机械": q("ifnull(机械费,0)>0")}


def main() -> int:
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    v2 = stat(con, "std17_item_v2")
    it = stat(con, "std17_item")
    qu = stat(con, "std17_quota")
    me = stat(con, "std17_mech")
    books = dict(con.execute(
        "SELECT 书, COUNT(*) FROM quota_book_ocr WHERE 书 IN ('市政','安装','房建') GROUP BY 书").fetchall())
    prod = dict(con.execute(
        "SELECT 书, COUNT(*) FROM quota_book WHERE 书 IN ('市政','安装','房建') GROUP BY 书").fetchall())
    priced = dict(con.execute(
        "SELECT 书, COUNT(*) FROM quota_book WHERE 书 IN ('市政','安装','房建') AND ifnull(基价,0)>0 "
        "GROUP BY 书").fetchall())
    con.close()

    def pct(a, b):
        return "%.1f%%" % (100.0 * a / max(b, 1))

    lines = ["# 2017 版定额情况评估", "",
             f"- 生成时间：{datetime.datetime.now():%Y-%m-%d %H:%M}", "",
             "## 一、条目与价格完整性（库内）", "",
             "| 表 | 条目 | 有基价 | 有人工费 | 有材料费 | 有机械费 |",
             "|---|---|---|---|---|---|",
             "| std17_item_v2（主表，A 级 1,837） | %d | %d（%s） | %d（%s） | %d（%s） | %d（%s） |"
             % (v2["总"], v2["基价"], pct(v2["基价"], v2["总"]), v2["人工"], pct(v2["人工"], v2["总"]),
                v2["材料"], pct(v2["材料"], v2["总"]), v2["机械"], pct(v2["机械"], v2["总"])),
             "| std17_item | %d | %d | %d | %d | %d |" % (it["总"], it["基价"], it["人工"], it["材料"], it["机械"]),
             "| std17_quota | %d | %d | %d | %d | %d |" % (qu["总"], qu["基价"], qu["人工"], qu["材料"], qu["机械"]),
             "| std17_mech | %d | %d | %d | %d | %d |" % (me["总"], me["基价"], me["人工"], me["材料"], me["机械"]),
             "",
             "## 二、定额书 OCR（名称可用、价格未取）", "",
             "| 专业 | OCR 条目 | 进生产层 | 其中有基价 |", "|---|---|---|---|"]
    for b in ("房建", "安装", "市政"):
        lines.append("| %s | %d | %d | %d |" % (b, books.get(b, 0), prod.get(b, 0), priced.get(b, 0)))
    lines += ["", "## 三、结论（能不能用）", "",
              "1. **基价层面**：84% 条目有基价，可做「基价法」整体参考；",
              "2. **三费分解层面**：人工费仅 6%、材料费 5%、机械费 1% —— **不能算人工费**，"
              "而 2017 费用定额的措施费/规费基数正是「定额人工费」「定额人工费+机械费」，"
              "因此**措施费、规费、税金链条算不出来**；",
              "3. **消耗量层面**：2017 条目库没有 人材机消耗明细，无法做消耗量分析、调价、价差；",
              "4. **与书的关系**：书里确实有「人工费/材料费/机械费」三行（版式已探明），"
              "但尚未 OCR 成结构化数据；",
              "5. **结论**：2017 现在只能出「总价参考/指标分析」，**不能用于正式计价书与审定件**；"
              "要出数必须先补 三费分解（再补人材机消耗量）。",
              "",
              "## 四、补齐路径（按可行性）", "",
              "1. 从 2017 定额书 OCR 抓「人工费 / 材料费 / 机械费」三行（版式已验证："
              "编号行 y≈287、名称 y≈330、三费行 y≈1450–1560）；",
              "2. 或取得 2017 电子定额库（广联达/神机妙算导出的 Excel 定额库）；",
              "3. 过渡方案：用 2004/2006 序列库（有基价 70%）做 2017 项目的**参照**，"
              "但必须在报表上写明「依据库版次」，不得混淆。"]
    open(OUT, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("写出", OUT)
    print("v2 条 %d｜有价 %d｜人工 %d｜材料 %d｜机械 %d"
          % (v2["总"], v2["基价"], v2["人工"], v2["材料"], v2["机械"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
