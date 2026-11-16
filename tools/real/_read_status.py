# -*- coding: utf-8 -*-
src = open(r'tools\cli.py', encoding='utf-8').read().splitlines()
for i in range(1040, 1080): print('%4d %s' % (i+1, src[i].rstrip()[:160]))
print('--- project 表结构 ---')
import re
s = open(r'tools\cli.py', encoding='utf-8').read()
m = re.search(r'CREATE TABLE IF NOT EXISTS project\((.*?)\)', s, re.S)
print(m.group(1).strip() if m else '未找到')
