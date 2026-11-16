# -*- coding: utf-8 -*-
import sqlite3, json, subprocess, sys, os
B = r'D:\dsh\计价软件'
PY = sys.executable
d = os.path.join(B, r'out\_验收\W3_impact')
con = sqlite3.connect(os.path.join(d, 'project.db'))
con.execute("update conversion_instance set status='active' where id=1")
con.execute("delete from operation_log where id > 4")
con.commit(); con.close()
print('换算实例 #1 复位 active，清理 #5+ 日志')

r = subprocess.run([PY, os.path.join(B, 'tools', 'cli.py'), 'revoke-edit', '--dir', d, '--kind', 'conv'],
                   cwd=B, capture_output=True, text=True, encoding='utf-8', errors='ignore')
print(r.stdout.strip()[:300])
con = sqlite3.connect(os.path.join(d, 'project.db')); con.row_factory = sqlite3.Row
row = con.execute('select id,payload from operation_log order by id desc limit 1').fetchone()
imp = json.loads(row['payload'])['impact']
print('revoke-conv impact: before=%s after=%s delta=%s src=%s'
      % (imp['before']['amount'], imp['after']['amount'], imp['delta_amount'], imp['source']))
con.close()
