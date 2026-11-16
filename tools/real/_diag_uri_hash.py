# -*- coding: utf-8 -*-
import sqlite3, os, urllib.parse
p = r'out\_验收\闭环_19#钢梯\project.db'
print('路径含 # :', '#' in p)
print('--- ① 普通 connect（正确）---')
con = sqlite3.connect(p)
print('  page_count =', con.execute('pragma page_count').fetchone()[0])
print('  integrity  =', con.execute('pragma integrity_check').fetchone()[0])
tabs = [r[0] for r in con.execute("select name from sqlite_master where type='table' order by name")]
print('  tables=%d %s' % (len(tabs), tabs[:6]))
for t in ('project', 'boq_item', 'boq_subitem', 'fee_result'):
    if t in tabs: print('    %-16s %d 行' % (t, con.execute('select count(*) from %s' % t).fetchone()[0]))
con.close()
print('--- ② URI 拼接（我之前用的，含 # 就错）---')
bad = 'file:%s?mode=ro' % p.replace('\\', '/')
print('  拼出:', bad)
print('  等价路径被截断到:', bad.split('#')[0] if '#' in bad else '—')
print('--- ③ URI + 转义（正确写法）---')
good = 'file:%s?mode=ro' % urllib.parse.quote(p.replace('\\', '/'), safe='/')
con = sqlite3.connect(good, uri=True)
print('  转义后:', good)
print('  page_count =', con.execute('pragma page_count').fetchone()[0])
print('  tables =', con.execute("select count(*) from sqlite_master where type='table'").fetchone()[0])
con.close()
