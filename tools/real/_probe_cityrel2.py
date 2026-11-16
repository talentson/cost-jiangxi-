# -*- coding: utf-8 -*-
import json, os, time, glob
p = r'out\信息价\城市列位校验.json'
print('存在:', os.path.exists(p))
if os.path.exists(p):
    print('mtime =', time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(os.stat(p).st_mtime)))
    d = json.load(open(p, encoding='utf-8'))
    print('顶层键:', list(d.keys()))
    e = (d.get('periods') or {}).get('2021-06') or {}
    print('2021-06（%d 键）:' % len(e))
    for k, v in e.items(): print('   %-26s %s' % (k, v))
else:
    print('候选：')
    for f in glob.glob(r'out\信息价\**\*城市列位*', recursive=True): print('  ', f)
