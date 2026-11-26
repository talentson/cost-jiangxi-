# -*- coding: utf-8 -*-
"""重算/核定定额基价，产出「可计价」判定表 quota_price_calc。

规则（按优先级）：
1. 消耗量齐全且单价非零 → 基价 := Σ(单价×数量)，状态=重算；
2. 消耗量齐全但部分单价为零 → 用 material_price 补价后再算，状态=补价重算；
3. 无消耗量 → 用书内基价（旧序列 dat），状态=书内基价；
4. 两者皆无或基价=0 → 不可计价（禁止用于组价/出数）。

用法：python tools/engine/rebuild_base_price.py
"""
from __future__ import annotations

import datetime
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:/dsh/计价软件/out/sjms_quota.sqlite"
OUT = r"D:/dsh/计价软件/docs/reference/基价核定与可计价.md"


def main() -> int:
    con = sqlite3.connect(DB)
    con.execute("""CREATE TABLE IF NOT EXISTS quota_price_calc(
        库 TEXT, 编号 TEXT, 名称 TEXT, 单位 TEXT,
        原基价 REAL, 计算基价 REAL, 差额 REAL, 缺价行 INTEGER, 状态 TEXT, 可计价 INTEGER)""")
    con.execute("DELETE FROM quota_price_calc")

    # 1a) 单价补全（跨库同名同单位）
    con.execute("""UPDATE consumption SET 单价 = (
        SELECT p.价格 FROM material_price p
        WHERE p.名称=consumption.名称 AND ifnull(p.单位,'')=ifnull(consumption.单位,'')
          AND p.价格>0 LIMIT 1)
        WHERE ifnull(单价,0)=0
          AND EXISTS (SELECT 1 FROM material_price p
                      WHERE p.名称=consumption.名称 AND ifnull(p.单位,'')=ifnull(consumption.单位,'')
                        AND p.价格>0)""")
    con.commit()
    # 1b) 单价补全：单价为 0 的行，用同库 material_price 补齐
    con.execute("""UPDATE consumption SET 单价 = (
        SELECT p.价格 FROM material_price p
        WHERE p.库=consumption.库 AND p.材料编码=consumption.材料编码 LIMIT 1)
        WHERE (单价 IS NULL OR 单价=0)
          AND EXISTS (SELECT 1 FROM material_price p
                      WHERE p.库=consumption.库 AND p.材料编码=consumption.材料编码
                        AND p.价格>0)""")
    con.commit()

    rows = con.execute("""
        WITH s AS (
            SELECT 库, 定额编号, COUNT(*) n,
                   SUM(CASE WHEN ifnull(单价,0)=0 THEN 1 ELSE 0 END) zero,
                   SUM(ifnull(单价,0)*ifnull(数量,0)) t
            FROM consumption GROUP BY 库, 定额编号)
        SELECT q.库, q.编号, q.名称, q.单位, ifnull(q.基价,0),
               s.n, s.zero, s.t
        FROM quota q LEFT JOIN s ON s.库=q.库 AND s.定额编号=q.编号""").fetchall()

    out = []
    stat = {}
    for lib, code, name, unit, base, n, zero, calc in rows:
        n = n or 0
        zero = zero or 0
        calc = round(calc or 0, 2)
        if n == 0:
            status = "书内基价"
            price = base
            ok = 1 if base > 0 else 0
        elif zero > 0:
            status = "补价重算" if calc > 0 else "缺价不可算"
            price = calc
            ok = 1 if calc > 0 else 0
        else:
            status = "重算"
            price = calc
            ok = 1 if calc > 0 else 0
        diff = round(price - base, 2)
        # 有原基价、有重算价且相对差 >1% → 需复核，严格模式按不可计价处理
        if n > 0 and price > 0 and base > 0 and abs(diff) > base * 0.01:
            status = "差额超限"
            ok = 0
        out.append((lib, code, name, unit, base, price, diff, zero, status, ok))
        d = stat.setdefault(lib, {"总": 0, "可计价": 0, "重算": 0, "补价重算": 0,
                                  "缺价不可算": 0, "书内基价": 0, "差额超限": 0})
        d["总"] += 1
        d["可计价"] += ok
        d[status] = d.get(status, 0) + 1

    # 旧序列库/定额书条目：基价已在 quota_book_price 核定，直接按「书内基价」入表
    old = con.execute("""SELECT 书, 编号, 名称, 单位, 基价 FROM quota_book
                         WHERE trim(ifnull(基价,0))<>'' """).fetchall()
    for book, code, name, unit, base in old:
        base = float(base or 0)
        out.append((book, code, name, unit, base, base, 0.0, 0,
                    "书内基价" if base > 0 else "缺价不可算", 1 if base > 0 else 0))
    con.executemany("INSERT INTO quota_price_calc VALUES (?,?,?,?,?,?,?,?,?,?)", out)
    con.commit()

    # 旧序列库（无消耗量）单独统计：用 quota_book_price 的基价
    old = con.execute("""SELECT 书, COUNT(*), SUM(CASE WHEN 基价>0 THEN 1 ELSE 0 END)
                         FROM quota_book GROUP BY 书""").fetchall()

    lines = ["# 基价核定与可计价判定", "",
             f"- 生成时间：{datetime.datetime.now():%Y-%m-%d %H:%M}",
             "- 口径：有消耗量→Σ(单价×数量)；无消耗量→书内基价；两者皆无→不可计价", "",
             "## 一、神机妙算 5 库（有消耗量）", "",
             "| 库 | 定额 | 可计价 | 重算 | 补价重算 | 差额超限 | 缺价不可算 | 书内基价 |",
             "|---|---|---|---|---|---|---|---|"]
    for lib, d in sorted(stat.items()):
        lines.append("| %s | %d | **%d** | %d | %d | %d | %d | %d |"
                     % (lib, d["总"], d["可计价"], d.get("重算", 0), d.get("补价重算", 0),
                        d.get("差额超限", 0), d.get("缺价不可算", 0), d.get("书内基价", 0)))
    lines += ["", "## 二、旧序列库（有书内基价、无消耗量）", "",
              "| 书 | 条目 | 有基价 |", "|---|---|---|"]
    for book, n, priced in old:
        lines.append("| %s | %d | %d |" % (book, n, priced or 0))
    lines += ["", "## 三、重算与书内基价的差额（抽样）", "",
              "| 库 | 编号 | 原基价 | 重算 | 差额 |", "|---|---|---|---|---|"]
    for lib, code, base, price, diff in con.execute(
            "SELECT 库,编号,原基价,计算基价,差额 FROM quota_price_calc "
            "WHERE 状态='重算' AND ABS(差额)>0.01 ORDER BY ABS(差额) DESC LIMIT 10"):
        lines.append("| %s | %s | %.2f | %.2f | %.2f |" % (lib, code, base, price, diff))
    open(OUT, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("写出", OUT)
    for lib, d in sorted(stat.items()):
        print("  %s 可计价 %d/%d" % (lib, d["可计价"], d["总"]))
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
