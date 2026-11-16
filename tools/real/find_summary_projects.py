# -*- coding: utf-8 -*-
import glob, os, sqlite3, sys
sys.path.insert(0, r'tools\lib')
from sqopen import open_ro
rows = []
for p in glob.glob(r'out\projects\real\**\project.db', recursive=True):
    try:
        con = open_ro(p, row_factory=False)
    except Exception as e:
        continue
    try:
        tabs = [r[0] for r in con.execute("select name from sqlite_master where type='table'")]
        if 'project_summary' not in tabs:
            continue
        n = con.execute('select count(*) from project_summary').fetchone()[0]
        amt = con.execute('select count(*) from project_summary where amount is not null').fetchone()[0]
        if n:
            lab = [r[0] for r in con.execute('select label from project_summary limit 4')]
            rows.append((amt, n, p, lab))
    finally:
        con.close()
rows.sort(reverse=True)
print('有 project_summary 的真实库 %d 个（按有值行数排序）：' % len(rows))
for amt, n, p, lab in rows[:8]:
    print('  有值 %-3d / 共 %-3d  %s' % (amt, n, p.replace('\\','/')[-52:]))
    print('     标签样例:', [str(x)[:22] for x in lab])
