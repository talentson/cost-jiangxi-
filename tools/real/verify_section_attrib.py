# -*- coding: utf-8 -*-
"""验：真实件（丰源路/合盛路）B/B1/O 按段归属的结果；夹具仍能取到 B1。"""
import importlib.util, os, sys
B = r'D:\dsh\计价软件'
spec = importlib.util.spec_from_file_location('cli', B + r'\tools\cli.py')
m = importlib.util.module_from_spec(spec); sys.argv = ['cli']
spec.loader.exec_module(m)
for lib in (r'out\projects\real\白改黑-丰源路', r'out\projects\real\白改黑-合盛路',
            r'out\_验收\W2_合成夹具'):
    con = m._db(os.path.join(B, lib))
    mp, src, sect = m._summary_map(con)
    r = m.compute_fee(con, '2013')
    con.close()
    print('==', lib)
    print('   _summary_map: B=%s B1=%s O=%s A=%s' % (mp.get('B'), mp.get('B1'), mp.get('O'), mp.get('A')))
    print('   来源: B=%s ｜ B1=%s' % (src.get('B'), src.get('B1')))
    print('   compute_fee: O=%s B=%s B1=%s 缺源=%s' % (r['O'], r['B'], r.get('B1'), r['缺源']))
    print('   段归属:', sect)
