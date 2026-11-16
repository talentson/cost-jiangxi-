# -*- coding: utf-8 -*-
"""找一条「既有真实换算规则、又有可算基价」的定额（只读两库）。

判据：std_conv_struct 有 target=人工 的规则（可算 ΔU = 人工费×(k−1)），
      且 sjms_quota.quota 里能取到人工/材料/机械三行基价（引擎才出得了 REAL 单价）。
"""
import os
import sqlite3
import sys

WS = r"D:\dsh\计价软件"
GLD = os.path.join(WS, "out", "gld.sqlite")
SQ = os.path.join(WS, "out", "sjms_quota.sqlite")

g = sqlite3.connect("file:%s?mode=ro" % GLD.replace("\\", "/"), uri=True)
g.row_factory = sqlite3.Row
q = sqlite3.connect("file:%s?mode=ro" % SQ.replace("\\", "/"), uri=True)
q.row_factory = sqlite3.Row
print("sjms_quota 表：%s" % [r[0] for r in q.execute(
    "select name from sqlite_master where type='table'")])

# 候选：目标含「人工」且系数可解析的规则
cand = g.execute("""
  select s.series,s.book,s.rec_id,s.target,s.coef,s.base_name,s.conv_name,n.code,n.name
  from std_conv_struct s join norm_item n
    on n.series=s.series and n.book=s.book and n.rec_id=s.rec_id
  where s.target like '%人工%' and s.target not like '%外%'
    and s.coef is not null and s.coef <> ''
  limit 400""").fetchall()
print("候选规则 %d 条（目标含人工、无「外」）" % len(cand))

def prices(code):
    rows = q.execute('select * from quota where "编号"=? limit 1', (code,)).fetchall()
    if not rows:
        rows = q.execute('select * from quota where "编号2"=? limit 1', (code,)).fetchall()
    return rows[0] if rows else None

hits = []
for c in cand:
    p = prices(c["code"])
    if p is None:
        continue
    labor = p["人工费"]
    mat = p["材料费"]
    mac = p["机械费"]
    if labor in (None, "", 0):
        continue
    hits.append((c, p, labor, mat, mac))
    if len(hits) >= 12:
        break

print("同时可取基价的候选：%d" % len(hits))
for c, p, labor, mat, mac in hits:
    print("=" * 70)
    print("%s | %s | rec_id=%s | %s %s" % (c["series"], c["book"], c["rec_id"],
                                           c["code"], c["name"]))
    print("   规则 target=%s coef=%s base=%s conv=%s"
          % (c["target"], c["coef"], c["base_name"], c["conv_name"]))
    print("   基价 人工=%s 材料=%s 机械=%s 单位=%s 库=%s"
          % (labor, mat, mac, p["单位"], p["库"]))
g.close()
q.close()
print("=" * 70)
print("CONV_CANDIDATES_DONE")
