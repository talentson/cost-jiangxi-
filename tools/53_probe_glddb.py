# -*- coding: utf-8 -*-
"""摸清 gld.sqlite：表结构、std_conv 重复形态、material 字段；为换算结构化定口径。"""
import sqlite3, os, collections

DB = r"D:\dsh\计价软件\out\gld.sqlite"
print('存在:', os.path.exists(DB), '大小 %.1f MB' % (os.path.getsize(DB)/1048576 if os.path.exists(DB) else 0))
con = sqlite3.connect(DB)
con.row_factory = sqlite3.Row
for r in con.execute("SELECT type,name,sql FROM sqlite_master WHERE type IN ('table','view')"):
    n = con.execute('SELECT COUNT(*) FROM "%s"' % r['name']).fetchone()[0]
    print('\n== %s (%d 行)' % (r['name'], n))
    print('  ', (r['sql'] or '').replace('\n', ' ')[:300])
    cols = [c[1] for c in con.execute('PRAGMA table_info("%s")' % r['name'])]
    print('   列:', cols)

# std_conv 重复形态
print('\n===== std_conv 重复分析 =====')
cols = [c[1] for c in con.execute('PRAGMA table_info(std_conv)')]
print('列:', cols)
rows = [dict(r) for r in con.execute('SELECT * FROM std_conv')]
print('总行数', len(rows))
for key in ('rec_id', 'id', 'norm_code', 'code', 'book', 'file'):
    if key in cols:
        c = collections.Counter(str(r.get(key)) for r in rows)
        dup = {k: v for k, v in c.items() if v > 1}
        print('  按 %-10s 去重 %6d，重复键 %5d，最大重复 %d' % (key, len(c), len(dup), max(c.values())))
print('\n前 3 行:')
for r in rows[:3]:
    print('  ', {k: (str(r[k])[:40] if r[k] is not None else None) for k in cols})

# material 字段
print('\n===== material 抽样 =====')
for r in con.execute('SELECT * FROM material LIMIT 5'):
    print('  ', {k: str(r[k])[:30] for k in r.keys()})
print('material 列:', [c[1] for c in con.execute('PRAGMA table_info(material)')])
