# -*- coding: utf-8 -*-
import sqlite3, os
p = r'out\sjms_quota.sqlite'
con = sqlite3.connect('file:%s?mode=ro' % p.replace('\\','/'), uri=True)
tabs = [r[0] for r in con.execute("select name from sqlite_master where type='table' order by name")]
print('表：', tabs[:20])
for t in ('quota',):
    if t in tabs:
        cols = [r[1] for r in con.execute('PRAGMA table_info(%s)' % t)]
        n = con.execute('select count(*) from %s' % t).fetchone()[0]
        print('\n%s 列=%s 行=%d' % (t, cols, n))
        for r in con.execute('select * from %s limit 2' % t): print('  样例:', r)
        # 搜钢梯/栏杆
        if 'name' in cols:
            print('  -- 名称含「钢梯」--')
            for r in con.execute("select * from quota where name like '%钢梯%' limit 5"): print('   ', r)
            print('  -- 名称含「栏杆」--')
            for r in con.execute("select * from quota where name like '%栏杆%' limit 5"): print('   ', r)
con.close()
