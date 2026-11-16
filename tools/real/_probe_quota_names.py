# -*- coding: utf-8 -*-
import sqlite3
con = sqlite3.connect('file:out/sjms_quota.sqlite?mode=ro', uri=True)
for kw in ('钢梯', '栏杆', '钢构件', '预埋铁件', '铁件', '螺栓', '平整场地', '路床', '碎石', '灌木'):
    rows = list(con.execute("select 库,编号,名称,单位,单位系数,基价 from quota where 名称 like ? limit 4", ('%'+kw+'%',)))
    print('-- %s：%d 条' % (kw, len(rows)))
    for r in rows: print('   %-8s %-10s %-24s %-6s 系数%-6s 基价%s' % r)
con.close()
