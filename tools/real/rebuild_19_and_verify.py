# -*- coding: utf-8 -*-
"""重建 19# 库 + 独立进程当场读回（page_count / integrity_check / 各表行数）。
判据：page_count>0、sqlite_master 非空、关键表行数>0，任一不满足即 FAIL exit 2。
"""
import hashlib, json, os, shutil, sqlite3, subprocess, sys, urllib.parse

B = r'D:\dsh\计价软件'
PY = sys.executable
CLI = os.path.join(B, 'tools', 'cli.py')
XLS19 = os.path.join(B, r'out\gbq4_export\19#楼室外钢梯\19#楼室外钢梯\19#楼室外钢梯.xls')
D19 = os.path.join(B, r'out\_验收\闭环_19#钢梯')


def run(*args, expect=0):
    r = subprocess.run([PY, CLI] + list(args), cwd=B, capture_output=True,
                       text=True, encoding='utf-8', errors='ignore')
    assert r.returncode == expect, '%s rc=%d\n%s%s' % (args, r.returncode, r.stdout, r.stderr)
    return r.stdout


def readback(db, keys=('project', 'boq_item', 'boq_subitem', 'project_summary', 'fee_result')):
    assert os.path.exists(db), '库不存在：%s' % db
    uri = 'file:%s?mode=ro' % urllib.parse.quote(db.replace('\\', '/'), safe='/')
    con = sqlite3.connect(uri, uri=True)
    try:
        pc = con.execute('pragma page_count').fetchone()[0]
        ps = con.execute('pragma page_size').fetchone()[0]
        fl = con.execute('pragma freelist_count').fetchone()[0]
        integ = con.execute('pragma integrity_check').fetchone()[0]
        master = [r[0] for r in con.execute(
            "select name from sqlite_master where type='table' order by name")]
        counts = {}
        for t in keys:
            if t in master:
                counts[t] = con.execute('select count(*) from %s' % t).fetchone()[0]
    finally:
        con.close()
    return {'page_count': pc, 'page_size': ps, 'freelist': fl, 'integrity': integ,
            'tables': len(master), 'table_names': master[:14], 'counts': counts,
            'size': os.path.getsize(db),
            'sha8': hashlib.sha256(open(db, 'rb').read()).hexdigest()[:8].upper()}


if os.path.isdir(D19):
    shutil.rmtree(D19)
run('init', '--dir', D19, '--name', '19#楼室外钢梯（2004序列·骨架）')
run('import-boq-xlsx', '--dir', D19, '--fmt', 'gbq-xls', '--file', XLS19)
info = readback(os.path.join(D19, 'project.db'))
print('== 19# 闭环库当场读回（独立进程，只读打开）==')
for k, v in info.items():
    print('  %-12s %s' % (k, v))
ok = (info['page_count'] > 0 and info['tables'] > 0
      and info['integrity'] == 'ok' and info['counts'].get('boq_item', 0) > 0
      and info['counts'].get('fee_result', 0) == 0)
print('判据 page_count>0 ∧ 表非空 ∧ integrity=ok ∧ boq_item>0 ∧ fee_result=0 →',
      'PASS' if ok else 'FAIL')
json.dump(info, open(os.path.join(B, r'out\_验收\闭环_19#钢梯\读回证据.json'), 'w',
                     encoding='utf-8'), ensure_ascii=False, indent=1)
sys.exit(0 if ok else 2)
