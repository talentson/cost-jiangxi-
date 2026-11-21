# -*- coding: utf-8 -*-
"""15 专业的定额库归属验证（只读）：在 sjms_quota / gld 两库里按关键词查，
给出「哪个库有、编号样例、基价是否有」——用于 A/B/C 分类，不猜。"""
import sqlite3
from pathlib import Path

GL = Path(r"D:\dsh\计价软件\out\gld.sqlite")
SJ = Path(r"D:\dsh\计价软件\out\sjms_quota.sqlite")

KEYWORDS = ["桩基", "金属结构", "金属构件", "混凝土木构件", "混凝土、木构件",
            "人工大型土石方", "机械大型土石方",
            "轨交", "地铁", "盾构", "暗挖", "明挖", "桥涵", "轨道",
            "园林"]

s = sqlite3.connect(SJ.as_uri() + "?mode=ro", uri=True)
print("=" * 100)
print("【A】sjms_quota.quota 按关键词 × 库 命中数（基价>0 的也算在里面）")
print("%-18s %s" % ("关键词", "  ".join("%-10s" % x for x in ("az2005", "tj2005", "zs2005", "sz2006", "yl2006"))))
for kw in KEYWORDS:
    cells = []
    for lib in ("az2005", "tj2005", "zs2005", "sz2006", "yl2006"):
        n = s.execute("select count(*) from quota where 库=? and 名称 like ?",
                      (lib, "%" + kw + "%")).fetchone()[0]
        cells.append("%-10d" % n)
    print("%-18s %s" % (kw, "  ".join(cells)))

print()
print("=" * 100)
print("【B】命中样例：编号 / 名称 / 单位 / 基价（每关键词每库最多 3 条）")
for kw in KEYWORDS:
    lines = []
    for lib in ("az2005", "tj2005", "zs2005", "sz2006", "yl2006"):
        rows = s.execute(
            "select 编号, 名称, 单位, 基价 from quota where 库=? and 名称 like ? "
            "order by 基价 desc limit 3", (lib, "%" + kw + "%")).fetchall()
        for code, name, unit, price in rows:
            lines.append("   %-8s %-12s %-26s 单位=%-6s 基价=%s"
                         % (lib, code, (name or "")[:24], unit or "—", price))
    if lines:
        print("  %s：" % kw)
        for ln in lines:
            print(ln)
s.close()

g = sqlite3.connect(GL.as_uri() + "?mode=ro", uri=True)
print()
print("=" * 100)
print("【C】gld.norm_item 按关键词 × 序列/分册 命中数")
for kw in KEYWORDS:
    rows = g.execute(
        "select series, book, count(*) from norm_item where name like ? "
        "group by series, book order by 3 desc limit 4", ("%" + kw + "%",)).fetchall()
    if rows:
        print("  %s：" % kw)
        for series, book, n in rows:
            print("     %-22s %-46s %d" % (series, book[:44], n))

print()
print("=" * 100)
print("【D】轨交册抽样 3 条（gld 江西2004序列定额 / 城市轨道交通…2012）")
rows = g.execute(
    "select rec_id, code, name, book from norm_item "
    "where series='江西2004序列定额' and book like '%轨道交通%' order by rec_id limit 3").fetchall()
for rec_id, code, name, book in rows:
    print("   rec_id=%-6s code=%-12s name=%s" % (rec_id, code, (name or "")[:40]))
print("   → norm_item 列只有 series/book/rec_id/code/name/chapter_hex/guid/byte_off，**无基价/单位列**")

print()
print("【E】2004 序列 27,905 条在 sjms 侧有没有基价可对？按编号前缀交叠测")
# 取 gld 轨交册前 200 个编号，去 sjms 的 5 个库里找
codes = [r[0] for r in g.execute(
    "select code from norm_item where series='江西2004序列定额' and book like '%轨道交通%' "
    "and code is not null limit 200")]
s = sqlite3.connect(SJ.as_uri() + "?mode=ro", uri=True)
hit = 0
for c in codes:
    if s.execute("select 1 from quota where 编号=? limit 1", (c,)).fetchone():
        hit += 1
print("   轨交册抽 200 个编号，在 sjms 任一库命中 = %d" % hit)
# 也测园林册
codes2 = [r[0] for r in g.execute(
    "select code from norm_item where series='江西2004序列定额' and book like '%园林%' "
    "and code is not null limit 200")]
hit2 = 0
for c in codes2:
    if s.execute("select 1 from quota where 编号=? limit 1", (c,)).fetchone():
        hit2 += 1
print("   园林册抽 %d 个编号，在 sjms 任一库命中 = %d" % (len(codes2), hit2))
s.close()
g.close()
