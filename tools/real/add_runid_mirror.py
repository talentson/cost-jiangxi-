# -*- coding: utf-8 -*-
"""给 批次状态 加 run_id/本数 镜像（与顶层同值），并让守卫今后也写镜像，杜绝"去这层找却找不到"。"""
import sys, json, os, time
sys.path.insert(0, r'tools\real')
import t05_marker as MK
m = MK.load(); st = m['批次状态']
st['run_id'] = m['run_id']
st['本数'] = m['count']
st['_镜像说明'] = '批次状态.run_id / 批次状态.本数 是顶层字段的镜像，与顶层同值、不单独维护；取批次号用任一处均可'
st['_变更'] = (st.get('_变更') or []) + [
    '%s 批次状态 加 run_id/本数 镜像（此前只在顶层与 本批.run_id，按层读取会扑空）' % time.strftime('%H:%M:%S')]
MK.save(m, tag='run_id镜像')

# 守卫今后一并写镜像
p = r'tools\real\run_t05_guarded.py'
s = open(p, encoding='utf-8-sig').read()
old = "    fa['_变更'] = (st.get('_变更') or []) + ["
new = ("    fa['run_id'] = fa['本批']['run_id']\n"
       "    fa['本数'] = len(after)\n"
       "    fa['_镜像说明'] = '批次状态.run_id/本数 为顶层镜像，与顶层同值、不单独维护'\n"
       "    fa['_变更'] = (st.get('_变更') or []) + [")
if "fa['run_id']" not in s:
    s = s.replace(old, new, 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s)
print('守卫写镜像:', "fa['run_id']" in s)
print('当前 批次状态.run_id =', st['run_id'], '｜ 本数 =', st['本数'])
MK.assert_complete()
