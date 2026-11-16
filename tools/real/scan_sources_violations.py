# -*- coding: utf-8 -*-
"""复扫存量：payload.sources 里出现非语义值（数字/空/其它）的行数。"""
import glob, json, os, sys, sqlite3
sys.path.insert(0, r'tools\lib')
from sqopen import open_ro
bad, libs, rows = [], 0, 0
for p in glob.glob(r'out\**\project.db', recursive=True):
    try:
        con = open_ro(p, row_factory=False)
    except Exception:
        continue
    try:
        tabs = [r[0] for r in con.execute("select name from sqlite_master where type='table'")]
        if 'fee_result' not in tabs:
            continue
        libs += 1
        for (payload,) in con.execute('select payload from fee_result'):
            rows += 1
            try:
                d = json.loads(payload or '{}')
            except Exception:
                continue
            src = d.get('sources')
            if not isinstance(src, dict):
                continue
            viol = {k: v for k, v in src.items() if v not in ('有源', '无源')}
            if viol:
                bad.append((p, viol))
    finally:
        con.close()
print('扫描库 %d 个 ｜ fee_result 行 %d ｜ 违规行 %d' % (libs, rows, len(bad)))
for p, v in bad[:10]:
    print('  %s  %s' % (p, v))
