# -*- coding: utf-8 -*-
"""MARKER_ASSERT 反例：临时标记删掉 判据 与 expected，断言必须红 exit 2；正本必须绿 exit 0。"""
import json, os, subprocess, sys, shutil
B = r'D:\dsh\计价软件'
SRC = os.path.join(B, r'out\reports\表05_批次标记.json')
tmp = os.path.join(B, r'out\_变体\_镜像反转\缺键标记.json')
os.makedirs(os.path.dirname(tmp), exist_ok=True)
m = json.loads(open(SRC, encoding='utf-8').read())
bad = json.loads(json.dumps(m))
bad['批次状态'].pop('判据', None)
bad['批次状态']['expected_after_unfreeze'] = {}
json.dump(bad, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

code = 'import sys;sys.path.insert(0,r"tools\\real");import t05_marker as MK;raise SystemExit(MK.assert_complete())'
def run(env):
    return subprocess.run([sys.executable, '-c', code], cwd=B, env=env, capture_output=True, text=True, encoding='utf-8')
env_bad = dict(os.environ); env_bad['JXJIA_T05_MARKER'] = tmp
env_ok = dict(os.environ)
r1, r2 = run(env_bad), run(env_ok)
print('反例:', r1.stdout.strip(), '｜ exit =', r1.returncode, '（期望 2）')
print('正本:', r2.stdout.strip(), '｜ exit =', r2.returncode, '（期望 0）')
print('\nMARKER_ASSERT 有效性 =', 'PASS（红绿两跑）' if (r1.returncode == 2 and r2.returncode == 0) else 'FAIL')
