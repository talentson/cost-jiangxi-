# -*- coding: utf-8 -*-
"""列出白改黑各 project.db 的表与行数，并搜出含「注：」的 other-item 类表。"""
import sqlite3, os
ROOT = r'D:\dsh\计价软件\out\projects\real'
for dn in sorted(os.listdir(ROOT)):
    db = os.path.join(ROOT, dn, 'project.db')
    if not os.path.exists(db):
        continue
    con = sqlite3.connect(db)
    tabs = [r[0] for r in con.execute("select name from sqlite_master where type='table' order by name")]
    if dn in ('白改黑-合盛路',):
        print('##', dn, tabs)
    hits = []
    for t in tabs:
        try:
            cols = [c[1] for c in con.execute('pragma table_info("%s")' % t)]
            if not cols:
                continue
            for col in cols:
                q = 'select count(*) from "%s" where cast("%s" as text) like \'%%不汇总%%\'' % (t, col)
                n = con.execute(q).fetchone()[0]
                if n:
                    hits.append((t, col, n))
        except Exception as e:
            hits.append((t, 'ERR', str(e)[:40]))
    print('%-14s 表 %d  含「不汇总」: %s' % (dn, len(tabs), hits))
    con.close()
