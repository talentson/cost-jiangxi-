# -*- coding: utf-8 -*-
"""给 t05_marker 加镜像一致性断言 MARKER_MIRROR_CONSISTENT，并写 _事实源；守卫跑完也过这条。"""
p = r'tools\real\t05_marker.py'
s = open(p, encoding='utf-8-sig').read()

add = '''

def mirror_values(m):
    st = m.get('批次状态') or {}
    ben = st.get('本批') or {}
    return {
        '顶层.run_id': m.get('run_id'),
        '批次状态.run_id': st.get('run_id'),
        '批次状态.本批.run_id': ben.get('run_id'),
        '顶层.books数': len(m.get('books') or []) if isinstance(m.get('books'), list) else m.get('count'),
        '批次状态.本数': st.get('本数'),
        '批次状态.本批.本数': ben.get('本数'),
    }


def assert_mirror():
    """run_id 与 本数 各三处必须同值；不等即红并打印三处值。唯一事实源=顶层。"""
    m = load()
    v = mirror_values(m)
    rid = (v['顶层.run_id'], v['批次状态.run_id'], v['批次状态.本批.run_id'])
    cnt = (v['顶层.books数'], v['批次状态.本数'], v['批次状态.本批.本数'])
    ok = len(set(rid)) == 1 and len(set(cnt)) == 1 and rid[0] not in (None, '') and cnt[0] not in (None, '')
    print('MARKER_MIRROR_CONSISTENT=%s' % ('PASS' if ok else 'FAIL'))
    print('  run_id 三处 = %s' % (rid,))
    print('  本数   三处 = %s' % (cnt,))
    if not ok:
        print('  不等 → 红；唯一事实源为顶层 run_id/books，另两处是派生')
    return 0 if ok else 2
'''
if 'def assert_mirror' not in s:
    s = s + add
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s); print('t05_marker 加断言 OK')

# 守卫：写镜像 + 过镜像断言
q = r'tools\real\run_t05_guarded.py'
t = open(q, encoding='utf-8-sig').read()
if 'assert_mirror' not in t:
    t = t.replace("        print('GUARD_MARKER run_id=%s count=%d 由本次运行产出' % (m['run_id'], m['count']))",
                  "        print('GUARD_MARKER run_id=%s count=%d 由本次运行产出' % (m['run_id'], m['count']))\n"
                  "        _mir = MK.assert_mirror()\n"
                  "        if _mir != 0:\n"
                  "            print('GUARD_MIRROR=FAIL')\n"
                  "            return 2")
open(q, 'w', encoding='utf-8', newline='\n').write(t)
import ast as a2; a2.parse(t); print('守卫过镜像断言:', 'assert_mirror' in t)
