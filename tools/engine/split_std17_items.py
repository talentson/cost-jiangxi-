# -*- coding: utf-8 -*-
"""把 17 定额 OCR 索引的「块行」拆成「条目行」：编号列表 × 金额列表 逐位对齐。

原始形态（一行一块）：
  定额编号 = "1-1、1-2、1-3"   基价 = "178.16/257.04/288.32"
拆后：每个编号一行，带自己的基价/人工费/材料费/机械费（仅当分项金额个数与编号个数相等）。
"""
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8")
DB = r"D:\dsh\计价软件\out\sjms_quota.sqlite"
con = sqlite3.connect(DB)
cur = con.cursor()
cur.executescript("""
DROP TABLE IF EXISTS std17_item;
CREATE TABLE std17_item(
  定额编号 TEXT, 名称 TEXT, 单位 TEXT, 章节 TEXT, 页码 TEXT,
  基价 REAL, 人工费 REAL, 材料费 REAL, 机械费 REAL, 拆自块号 TEXT);
""")

rows = cur.execute(
    'SELECT "定额编号","名称候选","计量单位","章节","页码","基价","人工费","材料费","机械费","块号" FROM std17_quota'
).fetchall()


def split_list(s):
    if s is None:
        return []
    s = str(s).strip()
    if not s:
        return []
    for sep in ("、", "/", "，", ","):
        if sep in s:
            return [x.strip() for x in s.replace("，", "、").replace(",", "、").split("/") if x.strip()] if sep in "/," else [x.strip() for x in s.split(sep) if x.strip()]
    return [s]


def split_money(s):
    if s is None:
        return []
    s = str(s).strip()
    if not s:
        return []
    parts = [p for p in s.replace("，", "/").split("/") if p.strip()]
    out = []
    for p in parts:
        try:
            out.append(float(p.replace(",", "")))
        except ValueError:
            out.append(None)
    return out


added = 0
for no, name, unit, sec, page, base, rg, cl, jx, blk in rows:
    codes = split_list(no)
    bases = split_money(base)
    if not codes:
        continue
    # 只有个数相等才逐位对齐；否则整块保留为一条（标记待拆）
    if bases and len(bases) == len(codes):
        rgs, cls, jxs = split_money(rg), split_money(cl), split_money(jx)
        for i, c in enumerate(codes):
            cur.execute(
                "INSERT INTO std17_item VALUES (?,?,?,?,?,?,?,?,?,?)",
                (c, name, unit, sec, page, bases[i],
                 rgs[i] if len(rgs) == len(codes) else None,
                 cls[i] if len(cls) == len(codes) else None,
                 jxs[i] if len(jxs) == len(codes) else None,
                 blk),
            )
            added += 1
    else:
        cur.execute(
            "INSERT INTO std17_item VALUES (?,?,?,?,?,?,?,?,?,?)",
            (no, name, unit, sec, page, bases[0] if len(bases) == 1 else None,
             None, None, None, blk),
        )
        added += 1
con.commit()
print("std17_item 行数:", cur.execute("SELECT COUNT(*) FROM std17_item").fetchone()[0], "（块 %d）" % len(rows))
print("有基价的条目:", cur.execute("SELECT COUNT(*) FROM std17_item WHERE 基价 IS NOT NULL").fetchone()[0])
print("有完整人材机的条目:", cur.execute("SELECT COUNT(*) FROM std17_item WHERE 人工费 IS NOT NULL").fetchone()[0])
for r in cur.execute("SELECT * FROM std17_item WHERE 基价 IS NOT NULL ORDER BY 基价 DESC LIMIT 5"):
    print(" ", r)
