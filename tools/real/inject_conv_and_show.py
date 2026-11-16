# -*- coding: utf-8 -*-
import sqlite3, json, os, subprocess, sys
B = r'D:\dsh\计价软件'; PY = sys.executable
d = os.path.join(B, r'out\_验收\W3_payload')
con = sqlite3.connect(os.path.join(d, 'project.db'))
con.execute("""insert into conversion_instance(item_id,cv_id,quota_code,status,rule_uid,rule_desc,
               target,coef,basis_file,link_source,created_at)
               values(1,'RULE','A6-29','active','T1','人工x1.5','人工',1.5,'t','DIRECT',datetime('now'))""")
con.commit(); con.close()
print('注入 applied 换算 OK')
r = subprocess.run([PY, os.path.join(B,'tools','cli.py'), 'fee', '--dir', d, '--mode', 'quota', '--regime', '2013'],
                   cwd=B, capture_output=True, text=True, encoding='utf-8', errors='ignore')
print([l for l in r.stdout.splitlines() if 'TOTAL_GATE' in l or 'OK fee' in l or '换算' in l][:6])
con = sqlite3.connect(os.path.join(d, 'project.db')); con.row_factory = sqlite3.Row
row = con.execute('select payload from fee_result order by id desc limit 1').fetchone()
p = json.loads(row['payload']); con.close()
it = [x for x in p['items'] if x['subs']][0]
sb = it['subs'][0]
print('子目 unit_price =', sb['unit_price'], '｜ amount =', sb['amount'], '｜ traces =', len(sb['traces']))
for t in sb['traces']:
    print('   ', {k: t.get(k) for k in ('类型','对象','前','后','系数','校验')})
print('清单 unit_price =', it['unit_price'])
