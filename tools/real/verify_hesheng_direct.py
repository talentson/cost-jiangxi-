# -*- coding: utf-8 -*-
"""合盛路直价路径验收（固化版）：副本上跑 fee --mode direct，判据：
   ① 工程总造价 == 源表 9,699,371.21（±0.01）
   ② 税基互证一致
   ③ 四个组成项 source 均为 copied_from_source，税金为 computed
   ④ 下浮后差 = 0.00，且 TOTAL_STATUS 明示下浮依据待核实
退出码 0=PASS / 2=FAIL。
"""
import os, re, shutil, subprocess, sys

B = r'D:\dsh\计价软件'
PY = sys.executable
CLI = os.path.join(B, 'tools', 'cli.py')
SRC = os.path.join(B, r'out\projects\real\白改黑-合盛路\project.db')
D = os.path.join(B, r'out\_验收\W2_直价验收')
EXPECT_TOTAL = 9699371.21

if os.path.isdir(D):
    shutil.rmtree(D)
os.makedirs(D, exist_ok=True)
shutil.copy2(SRC, os.path.join(D, 'project.db'))

r = subprocess.run([PY, CLI, 'fee', '--dir', D, '--mode', 'direct', '--regime', '2013'],
                   cwd=B, capture_output=True, text=True, encoding='utf-8', errors='ignore')
out = (r.stdout or '') + (r.stderr or '')
print(out.strip()[:1200])

checks = []
def chk(name, ok, detail=''):
    checks.append(ok)
    print('  %-34s %s %s' % (name, 'PASS' if ok else 'FAIL', detail))

m = re.search(r'工程总造价\s+([\d.]+)\s+source=(\w+)', out)
total = float(m.group(1)) if m else None
chk('exit=0', r.returncode == 0, 'rc=%d' % r.returncode)
chk('总造价 = 9,699,371.21', total is not None and abs(total - EXPECT_TOTAL) <= 0.01, total)
chk('总造价 source=computed', bool(m) and m.group(2) == 'computed', m.group(2) if m else '')
chk('税基互证=一致', '税基互证=一致' in out, '')
chk('下浮后差=0.00', '下浮后差=0.00' in out, '')
chk('下浮依据明示待核实', '0.945' in out and '待核实' in out, '')
chk('四个组成项 copied_from_source',
    out.count('source=copied_from_source') >= 4, out.count('source=copied_from_source'))
print('\nHESHENG_DIRECT_RESULT=%s' % ('PASS' if all(checks) else 'FAIL'))
sys.exit(0 if all(checks) else 2)
