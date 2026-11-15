# -*- coding: utf-8 -*-
import json, os, time, sys
sys.path.insert(0, r'tools\real')
import t05_marker as MK
m = MK.load()
st = m['批次状态']
print('文件 mtime =', time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(os.stat(MK.MARKER).st_mtime)))
print('run_id =', m['run_id'], '｜ books =', m['count'])
print('\n[判据]'); 
for k, v in st['判据'].items(): print('  %-22s %s' % (k, v))
print('\n[金额口径]', st['金额口径'])
print('\n[解冻条件]', st['解冻条件'])
print('\n[expected_after_unfreeze]')
for k, v in st['expected_after_unfreeze'].items():
    if k in ('实测逐本',): print('  %-20s <%d 本>' % (k, len(v))); continue
    print('  %-20s %s' % (k, v))
print('\n[superseded] %d 条' % len(st['superseded']))
print('\n[十键断言]', end=' '); MK.assert_complete()
