# -*- coding: utf-8 -*-
"""查「有真实换算规则」∩「引擎能取到基价」的交集（只读两库）。

背景：A6-29 有基价但 std_conv_struct 0 条规则；9-14 有真实规则（人工×1.2）
但它的编号只出现在 sjms_quota.quota 的「编号2」列，quota_lib 按「编号」查不到基价。
两边各缺一半 —— 这份脚本把交集列出来，有交集就能造真对象，没有就是硬事实。
"""
import os
import sqlite3
import sys

WS = r"D:\dsh\计价软件"
g = sqlite3.connect("file:%s?mode=ro" % os.path.join(WS, "out", "gld.sqlite").replace("\\", "/"),
                    uri=True)
g.row_factory = sqlite3.Row
q = sqlite3.connect("file:%s?mode=ro" % os.path.join(WS, "out", "sjms_quota.sqlite").replace("\\", "/"),
                    uri=True)
q.row_factory = sqlite3.Row

# 引擎可见的编号（quota_lib.lookup 走这一列）
codes = {r[0] for r in q.execute('select "编号" from quota')}
print("quota.编号 去重 %d 个" % len(codes))
codes2 = {r[0] for r in q.execute('select "编号2" from quota')}
print("quota.编号2 去重 %d 个" % len(codes2))

rules = g.execute("""
  select n.code, n.name, s.target, s.coef, s.base_name, s.conv_name, s.series, s.book, s.rec_id
  from std_conv_struct s join norm_item n
    on n.series=s.series and n.book=s.book and n.rec_id=s.rec_id
  where s.target like '%人工%' and s.target not like '%外%'
    and s.coef is not null and s.coef <> ''""").fetchall()
print("目标含人工的真实规则 %d 条（去重前）" % len(rules))

by_code = {}
for r in rules:
    by_code.setdefault(r["code"], []).append(r)
print("涉及定额编号 %d 个" % len(by_code))

hit = [c for c in by_code if c in codes]
hit2 = [c for c in by_code if c not in codes and c in codes2]
print("=" * 70)
print("★ 与 quota.编号 相交（引擎可取基价）：%d 个" % len(hit))
for c in hit[:15]:
    r = by_code[c][0]
    row = q.execute('select 库,编号,编号2,名称,单位,单位系数,基价,人工费 from quota '
                    'where "编号"=? order by 库 limit 1', (c,)).fetchone()
    print("  %s | %s | %s %s | coef=%s | 库=%s 人工=%s 材料=%s 机械=%s 系数=%s"
          % (c, r["name"], r["target"], r["coef"], r["conv_name"],
             row["库"], row["人工费"],
             q.execute('select 材料费 from quota where "编号"=? order by 库 limit 1', (c,)).fetchone()[0],
             q.execute('select 机械费 from quota where "编号"=? order by 库 limit 1', (c,)).fetchone()[0],
             row["单位系数"]))
print("=" * 70)
print("仅与 编号2 相交（引擎按 编号 查不到，基价取不到）：%d 个" % len(hit2))
for c in hit2[:8]:
    print("  %s" % c)
print("=" * 70)
print("CONV_PRICE_INTERSECTION=%d" % len(hit))
print("CONV_PRICE_INTERSECTION_DONE")
