# -*- coding: utf-8 -*-
import re
p = r'tools\import_\gccp_xlsx.py'
src = open(p, encoding='utf-8').read().splitlines()
print('== gccp_xlsx.py 共 %d 行 ==' % len(src))
for i, l in enumerate(src, 1):
    if re.match(r'^(def |class |[A-Z_]+ =)', l) or 'read_bill_table' in l:
        print('%4d %s' % (i, l.rstrip()[:140]))
print()
q = r'tools\cli.py'
s2 = open(q, encoding='utf-8').read().splitlines()
print('== cli.py 共 %d 行；import-boq-xlsx 相关 ==' % len(s2))
for i, l in enumerate(s2, 1):
    if 'boq' in l.lower() or 'add_parser' in l or 'def cmd_' in l or 'read_bill_table' in l:
        print('%4d %s' % (i, l.rstrip()[:140]))
