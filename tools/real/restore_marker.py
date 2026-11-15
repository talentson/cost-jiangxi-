# -*- coding: utf-8 -*-
"""恢复正式标记（取测试污染前那份 16 键正本），并让 t05_marker 认 JXJIA_T05_MARKER 覆盖。"""
import json, shutil, os, time, hashlib
SRC = r'out\reports\_bak\表05_批次标记_20261114141637_guard_自产标记.json'
DST = r'out\reports\表05_批次标记.json'
shutil.copy2(DST, r'out\reports\_bak\表05_批次标记_%s_被测试污染前.json' % time.strftime('%Y%m%d%H%M%S'))
shutil.copy2(SRC, DST)
m = json.load(open(DST, encoding='utf-8'))
st = m['批次状态']
print('恢复后 run_id=%s books=%s 键=%d 有判据=%s 有expected=%s'
      % (m.get('run_id'), m.get('count'), len(st), '判据' in st, 'expected_after_unfreeze' in st))
print('判据条数=%d ｜ superseded=%d' % (len(st.get('判据') or {}), len(st.get('superseded') or [])))

# t05_marker 认环境变量
p = r'tools\real\t05_marker.py'
s = open(p, encoding='utf-8').read()
s = s.replace("MARKER = os.path.join(B, r'out\\reports\\表05_批次标记.json')",
              "MARKER = os.environ.get('JXJIA_T05_MARKER') or os.path.join(B, r'out\\reports\\表05_批次标记.json')")
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s)
print('t05_marker 认 env:', 'JXJIA_T05_MARKER' in s)
