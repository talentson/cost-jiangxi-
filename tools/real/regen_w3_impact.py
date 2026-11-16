# -*- coding: utf-8 -*-
"""① 用修复后的代码重新生成 out\_验收\W3_impact（合成库，不是历史行逐个改）。"""
import os, shutil, subprocess, sys
B = r'D:\dsh\计价软件'; PY = sys.executable
CLI = os.path.join(B, 'tools', 'cli.py')
D = os.path.join(B, r'out\_验收\W3_impact')

def run(*a, expect=0):
    r = subprocess.run([PY, CLI] + list(a), cwd=B, capture_output=True,
                       text=True, encoding='utf-8', errors='ignore')
    assert r.returncode == expect, '%s rc=%d\n%s%s' % (a, r.returncode, r.stdout, r.stderr)
    return r.stdout

if os.path.isdir(D):
    shutil.rmtree(D)
run('init', '--dir', D, '--name', 'impact 验证（重生成）', '--classification', 'sjms-04/06')
os.makedirs(os.path.join(D, 'src'), exist_ok=True)
csv = os.path.join(D, 'src', 'boq.csv')
open(csv, 'w', encoding='utf-8').write(
    '编码,名称,单位,工程量,组价\n010606008001,钢梯,t,2.13,A6-29:1|A6-157:1\n')
run('import-csv', '--dir', D, '--csv', csv)
run('oplog', '--dir', D)
run('set-composition', '--dir', D, '--code', '010606008001', '--comps', 'A6-29:1')

import sqlite3
con = sqlite3.connect(os.path.join(D, 'project.db'))
con.execute("""insert into conversion_instance(item_id,cv_id,quota_code,status,rule_uid,rule_desc,
               target,coef,basis_file,link_source,created_at)
               values((select id from boq_item where code='010606008001'),'RULE','A6-29','active',
                      'T1','人工x1.5','人工',1.5,'t','DIRECT',datetime('now'))""")
con.commit(); con.close()
print('已重建 W3_impact：init → import → oplog → set-composition → 注入 applied 换算')
