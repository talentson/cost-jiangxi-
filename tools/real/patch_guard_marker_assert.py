# -*- coding: utf-8 -*-
"""给守卫加「标记必备键」断言：跑完重写标记前先断言十键，缺键则拒绝写盘并 exit 2。"""
p = r'tools\real\run_t05_guarded.py'
s = open(p, encoding='utf-8').read()

anchor = "    marker = {}\n"
inject = """    # 写标记前先断言必备键（字段清单由断言守，不靠记性）
    sys.path.insert(0, os.path.join(B, r'tools\\real'))
    import t05_marker as MK
    _miss = MK.missing_keys(marker if 'marker' in dir() else MK.load())
    if _miss:
        print('GUARD_MARKER_ASSERT=FAIL 缺键 %s → 拒绝写盘' % _miss)
        print('GUARD_VERDICT=FAIL')
        return 2

"""
if 'GUARD_MARKER_ASSERT' not in s:
    s = s.replace("    prev = marker.get('批次状态')\n",
                  "    prev = marker.get('批次状态')\n" + inject, 1)
    s = s.replace("    json.dump(marker, open(MARKER, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)\n",
                  "    MK.save(marker, tag='guard_batch')\n", 1)
open(p, 'w', encoding='utf-8', newline='\n').write(s)
import ast; ast.parse(s)
print('guard patched, AST OK')
print('含断言:', 'GUARD_MARKER_ASSERT' in s, '｜ 走 MK.save:', 'MK.save(marker' in s)
