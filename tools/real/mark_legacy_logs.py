# -*- coding: utf-8 -*-
"""把 impact 落地前的旧日志标 legacy（不追补、不推定），供台账区分。
   幂等：反复跑只在没标过时写一次。改前对每个库留 .bak_legacy 备份。"""
import glob, json, os, shutil, sqlite3, sys
sys.path.insert(0, r'tools\lib')
from sqopen import open_ro

changed = libs = 0
for p in glob.glob(r'out\**\project.db', recursive=True):
    try:
        con = open_ro(p, row_factory=False)
        tabs = [r[0] for r in con.execute("select name from sqlite_master where type='table'")]
        con.close()
    except Exception:
        continue
    if 'operation_log' not in tabs:
        continue
    libs += 1
    c = sqlite3.connect(p)
    c.row_factory = sqlite3.Row
    rows = [(r['id'], r['payload']) for r in c.execute('select id,payload from operation_log')]
    todo = []
    for rid, payload in rows:
        try:
            d = json.loads(payload or '{}')
        except Exception:
            d = {}
        if isinstance(d, dict) and 'impact' not in d and not d.get('legacy'):
            d['legacy'] = True
            d['legacy_note'] = 'impact 字段落地（2026-11-16）之前的旧日志：无前后金额，不追补、不推定'
            todo.append((json.dumps(d, ensure_ascii=False), rid))
    if todo:
        shutil.copy2(p, p + '.bak_legacy')
        c.executemany('update operation_log set payload=? where id=?', todo)
        c.commit()
        changed += len(todo)
    c.close()
print('扫描 %d 个含 operation_log 的库，标记 legacy 日志 %d 条' % (libs, changed))
