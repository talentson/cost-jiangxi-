# -*- coding: utf-8 -*-
import glob, sys
sys.path.insert(0, r'tools\lib')
from sqopen import open_ro
bad = []
for p in glob.glob(r'out\**\project.db', recursive=True):
    try: con = open_ro(p, row_factory=False)
    except Exception: continue
    try:
        tabs = [r[0] for r in con.execute("select name from sqlite_master where type='table'")]
        if 'fee_result' not in tabs: continue
        for t, ty in con.execute("select total, typeof(total) from fee_result"):
            if ty == 'text' and str(t).strip() in ('None', 'null'):
                bad.append((p, t))
    finally:
        con.close()
print('total 列被写成字符串 "None" 的行：', len(bad))
for p, t in bad[:8]: print('  ', p, repr(t))
