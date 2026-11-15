# -*- coding: utf-8 -*-
"""核实：正式标记是否真恢复、run_id 在哪一层、判据/expected 是否在。"""
import json, os, time, sys
sys.path.insert(0, r'tools\real')
import t05_marker as MK
m = MK.load(); st = m['批次状态']
print('文件 mtime =', time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(os.stat(MK.MARKER).st_mtime)))
print('顶层 run_id =', m.get('run_id'), '｜ 顶层 books/count =', m.get('books') and len(m['books']), '/', m.get('count'))
print('批次状态 键数 =', len(st))
print('批次状态 键 =', ' / '.join(st.keys()))
print('批次状态.run_id 存在？', 'run_id' in st, '｜ 批次状态.本数 存在？', '本数' in st)
print('批次状态.本批.run_id =', (st.get('本批') or {}).get('run_id'))
print('判据 条数 =', len(st.get('判据') or {}), '｜ expected 键数 =', len(st.get('expected_after_unfreeze') or {}))
print('回滚能力实测 =', (st.get('回滚能力实测') or {}).get('结论'))
print('_变更 条数 =', len(st.get('_变更') or []))
print('13 本 sha 数 =', len(m.get('books') or []), '｜ 首/末 =', (m['books'][0]['本'], m['books'][-1]['本']) if m.get('books') else None)
print('测试是否留下痕迹（应无 141629/141638 之类 run_id）：', m.get('run_id') in ('20261114140358',))
