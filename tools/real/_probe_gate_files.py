# -*- coding: utf-8 -*-
import json, os, time
for p in [r'out\信息价\_gate\表05_合盛路_五个数.json', r'out\信息价\_gate\表05_合盛路_未覆盖五档.json']:
    print('==', p)
    if not os.path.exists(p):
        print('   不存在'); continue
    d = json.load(open(p, encoding='utf-8'))
    print('   mtime =', time.strftime('%H:%M:%S', time.localtime(os.stat(p).st_mtime)), '｜ 顶层键 =', list(d.keys())[:14])
    ft = d.get('未覆盖五档')
    print('   未覆盖五档 存在=%s 类型=%s' % (ft is not None, type(ft).__name__))
    if isinstance(ft, list):
        for x in ft[:8]: print('     ', {k: x.get(k) for k in ('档','条数')})
        s = sum(int(x.get('条数') or 0) for x in ft if x.get('档') != '合计')
        print('      合计(排除"合计"行) =', s)
    print('   版本 =', d.get('版本') or d.get('未覆盖五档版本'))
