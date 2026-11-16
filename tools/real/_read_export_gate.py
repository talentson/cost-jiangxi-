# -*- coding: utf-8 -*-
import re
src = open(r'tools\interface\p5_gen_v35.py', encoding='utf-8').read().splitlines()
print('== v35 里 M / total 的使用 ==')
for i,l in enumerate(src,1):
    if re.search(r'\bM\b|total|总造价', l): print('%4d %s' % (i, l.rstrip()[:150]))
print('\n== export-xml 门禁 ==')
c = open(r'tools\cli.py', encoding='utf-8').read().splitlines()
i0 = next(i for i,l in enumerate(c) if l.startswith('def cmd_export_xml'))
for i in range(i0, min(i0+40, len(c))): print('%4d %s' % (i+1, c[i].rstrip()[:150]))
