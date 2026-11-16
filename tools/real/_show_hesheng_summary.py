# -*- coding: utf-8 -*-
import sys; sys.path.insert(0, r'tools\lib')
from sqopen import open_ro
p = r'out\projects\real\白改黑-合盛路\project.db'
con = open_ro(p)
print('合盛路 project_summary（有值的）：')
for r in con.execute("select label, amount from project_summary where amount is not null order by id"):
    print('  %-46s %s' % (str(r['label'])[:46], r['amount']))
con.close()
