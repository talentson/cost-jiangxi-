# -*- coding: utf-8 -*-
import re, json, os
src = open(r'tools\engine\info_price.py', encoding='utf-8').read()
for m in re.finditer(r'^CITY_RELIABILITY_JSON\s*=\s*(.+)$', src, re.M):
    print('常量:', m.group(0))
p = r'out\信息价\_gate\城市列位校验.json'
print('文件存在:', os.path.exists(p), 'mtime?')
if os.path.exists(p):
    import time
    print('mtime =', time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(os.stat(p).st_mtime)))
    d = json.load(open(p, encoding='utf-8'))
    e = (d.get('periods') or {}).get('2021-06') or {}
    print('2021-06 键与值:')
    for k, v in e.items(): print('   %-26s %s' % (k, v))
