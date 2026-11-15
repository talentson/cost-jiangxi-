# -*- coding: utf-8 -*-
import json, glob, os
for p in sorted(glob.glob(r'out\reports\_bak\表05_批次标记_*.json')):
    m = json.load(open(p, encoding='utf-8'))
    st = m.get('批次状态') or {}
    print('%-52s st_keys=%s' % (os.path.basename(p), list(st.keys()) or 'MISSING'))
    for k in ('判据','解冻条件','expected_after_unfreeze','superseded'):
        print('     %-24s %s' % (k, '有' if k in st else '—'))
