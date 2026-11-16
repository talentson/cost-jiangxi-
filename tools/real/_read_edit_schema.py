# -*- coding: utf-8 -*-
import re
s = open(r'tools\cli.py', encoding='utf-8').read()
m = re.search(r'def _ensure_edit_schema\(con\):(.*?)(?=\ndef )', s, re.S)
print(m.group(0)[:1200])
print('--- price_grade 补列出现在 ---')
for i,l in enumerate(s.splitlines(),1):
    if 'price_grade' in l and ('ALTER' in l or 'add column' in l.lower()): print('%4d %s'%(i,l.strip()[:120]))
