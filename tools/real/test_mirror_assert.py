# -*- coding: utf-8 -*-
"""反例验证：临时标记里把 批次状态.run_id 改成别的值，断言必须红。"""
import json, os, subprocess, sys, shutil, time
B = r'D:\dsh\计价软件'
tmp = os.path.join(B, r'out\_变体\_镜像反转\_坏标记.json')
os.makedirs(os.path.dirname(tmp), exist_ok=True)
m = json.load(open(os.path.join(B, r'out\reports\表05_批次标记.json'), encoding='utf-8'))
shutil.copy2(os.path.join(B, r'out\reports\表05_批次标记.json'), tmp)
bad = json.loads(json.dumps(m))
bad['批次状态']['run_id'] = '99999999999999'
bad['批次状态']['本数'] = 12
json.dump(bad, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
env = dict(os.environ); env['JXJIA_T05_MARKER'] = tmp; env['PYTHONUTF8'] = '1'
code = 'import sys;sys.path.insert(0,r"tools\\real");import t05_marker as MK;raise SystemExit(MK.assert_mirror())'
r = subprocess.run([sys.executable, '-c', code], cwd=B, env=env, capture_output=True, text=True, encoding='utf-8')
print('反例输出:'); print(r.stdout.strip())
print('反例退出码 =', r.returncode, '（期望 2）')
r2 = subprocess.run([sys.executable, '-c', code], cwd=B, capture_output=True, text=True, encoding='utf-8')
print('\n正本输出:'); print(r2.stdout.strip())
print('正本退出码 =', r2.returncode, '（期望 0）')
ok = (r.returncode == 2 and r2.returncode == 0)
print('\n镜像断言有效性 =', 'PASS（红绿都验过）' if ok else 'FAIL')
