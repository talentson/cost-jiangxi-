# -*- coding: utf-8 -*-
import os, sqlite3, json
p = r'out\demo_project\project.db'
con = sqlite3.connect(p)
tabs = [r[0] for r in con.execute("select name from sqlite_master where type='table'")]
print('demo_project 表:', tabs)
for t in ('project','boq_item','fee_result'):
    if t in tabs: print('  %-12s %d 行' % (t, con.execute('select count(*) from %s' % t).fetchone()[0]))
if 'fee_result' in tabs:
    for r in con.execute('select id,regime,total from fee_result order by id'):
        print('   fee_result:', r)
con.close()
print('\n谁写 验收样例_10清单_计算结果.json：')
for root, dirs, files in os.walk('tools'):
    if '_bak' in root: continue
    for f in files:
        if f.endswith('.py'):
            src = open(os.path.join(root,f), encoding='utf-8', errors='ignore').read()
            if '验收样例_10清单' in src or 'p5_engine_report' in src:
                print('  ', os.path.join(root,f))
