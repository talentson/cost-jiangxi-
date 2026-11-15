# -*- coding: utf-8 -*-
import sys, time
sys.path.insert(0, r'tools\real')
import t05_marker as MK
m = MK.load(); st = m['批次状态']
st['_事实源'] = {'唯一事实源': '顶层 run_id / 顶层 books',
                 '派生字段': ['批次状态.run_id', '批次状态.本数', '批次状态.本批.run_id', '批次状态.本批.本数'],
                 '守卫': 'MARKER_MIRROR_CONSISTENT：三处 run_id 与本数必须同值，不等即红（tools\\real\\t05_marker.py:assert_mirror）'}
st['_变更'] = (st.get('_变更') or []) + ['%s 加 MARKER_MIRROR_CONSISTENT 镜像断言与 _事实源 字段（容错字段自带守卫）' % time.strftime('%H:%M:%S')]
MK.save(m, tag='镜像断言')
MK.assert_mirror()
raise SystemExit(MK.assert_complete())
