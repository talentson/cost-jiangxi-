# -*- coding: utf-8 -*-
import sys; sys.path.insert(0, r'tools\lib')
from sqopen import open_ro
for lib in (r'out\projects\real\白改黑-丰源路\project.db', r'out\projects\real\白改黑-合盛路\project.db'):
    con = open_ro(lib)
    print('=====', lib)
    for r in con.execute('select id,label,amount from project_summary order by id'):
        print('  id=%-3s %-40s %s' % (r['id'], str(r['label'])[:40], r['amount']))
    con.close()
