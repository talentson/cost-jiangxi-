# -*- coding: utf-8 -*-
import sqlite3
c = sqlite3.connect(r'out\_验收\闭环_sjms套\project.db')
for row in c.execute('select id,regime,total,typeof(total),created_at from fee_result order by id'):
    print(row)
c.close()
